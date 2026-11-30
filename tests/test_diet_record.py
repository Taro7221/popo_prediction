"""T-31：R1 飲食紀錄驗證（app/rules/diet_record.py）。

對應案例：test-cases.md 第 2 節 TC-R1-01～TC-R1-22、TC-R1-25～TC-R1-26。
TC-R1-23（畫面沒有修改、刪除按鈕）屬前端 T-60；TC-R1-24 已於 T-30 測試。
依據：FR-01；D-001、D-002、D-003、D-005、D-024、D-035、D-045、D-047、D-048、D-091、D-097、D-099。

R1 的介面（本測試同時定義）：
- validate_diet_record(entry, submitted_at, confirmed_over_limit=False) -> 結果，具有：
    .ok                   可以儲存
    .missing_fields       沒填的必填欄位（依 meal_time、fiber、fat、stimulant 的順序，D-045）
    .invalid_fields       有填但格式或數值錯誤的欄位（同上順序，water_ml 排最後）
    .needs_confirmation   飲水量 > 設定檔 water.upper_limit_ml（2,000，D-097），要照顧者確認
  一筆飲食紀錄：{"meal_time": datetime, "fiber": "少"／"適中"／"多", "fat": …, "stimulant": …,
                 "water_ml": 整數或 None}
  - 等級只能是「少」「適中」「多」其中一個字串（D-001、D-002）；清單（同時選兩個）不接受。
  - 飲水量可留空（D-003）；只收整數（D-099）；≤ 0 不接受（D-035）；> U 需確認，確認後（confirmed_over_limit＝True）才能儲存（D-047）。
  - 進食時間晚於送出時間不接受；等於或早於都接受（D-024、D-048、D-099）。是否計算與通知由 R10 判斷（D-049、D-091）。

案例中的時間與飲水量是測試用的範例資料（fixture）。
"""

import importlib
import unittest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.config import load_settings

TAIPEI = ZoneInfo("Asia/Taipei")
SUBMITTED = datetime(2026, 11, 30, 12, 30, tzinfo=TAIPEI)
U = 2000

try:
    diet = importlib.import_module("app.rules.diet_record")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    diet = None


def entry(**changes):
    base = {
        "meal_time": datetime(2026, 11, 30, 12, 20, tzinfo=TAIPEI),
        "fiber": "多",
        "fat": "適中",
        "stimulant": "少",
        "water_ml": 250,
    }
    base.update(changes)
    return base


class DietTestCase(unittest.TestCase):
    def setUp(self):
        if diet is None:
            self.fail("app/rules/diet_record.py 尚未實作")

    def check(self, confirmed=False, **changes):
        return diet.validate_diet_record(entry(**changes), SUBMITTED, confirmed_over_limit=confirmed)

    def assertAccepted(self, result):
        self.assertTrue(result.ok)
        self.assertEqual(result.missing_fields, ())
        self.assertEqual(result.invalid_fields, ())
        self.assertFalse(result.needs_confirmation)

    def assertInvalid(self, result, *fields):
        self.assertFalse(result.ok)
        self.assertEqual(result.invalid_fields, fields)


class TestRequired(DietTestCase):
    def test_TC_R1_01_all_filled(self):
        self.assertAccepted(self.check())

    def test_TC_R1_02_water_left_blank(self):
        """飲水量留空可以送出；補值由 R2 另外處理（D-004）。"""
        self.assertAccepted(self.check(water_ml=None))

    def test_TC_R1_03_everything_blank(self):
        result = diet.validate_diet_record(
            {"meal_time": None, "fiber": None, "fat": None, "stimulant": None, "water_ml": None}, SUBMITTED
        )
        self.assertFalse(result.ok)
        self.assertEqual(result.missing_fields, ("meal_time", "fiber", "fat", "stimulant"))

    def test_TC_R1_04_only_time_and_fiber(self):
        result = self.check(fat=None, stimulant=None)
        self.assertFalse(result.ok)
        self.assertEqual(result.missing_fields, ("fat", "stimulant"))

    def test_TC_R1_05_missing_meal_time(self):
        result = self.check(meal_time=None)
        self.assertFalse(result.ok)
        self.assertEqual(result.missing_fields, ("meal_time",))

    def test_missing_keys_count_as_blank(self):
        result = diet.validate_diet_record({"meal_time": SUBMITTED}, SUBMITTED)
        self.assertEqual(result.missing_fields, ("fiber", "fat", "stimulant"))

    def test_TC_R1_06_two_levels_selected(self):
        self.assertInvalid(self.check(fiber=["多", "少"]), "fiber")


class TestLevels(DietTestCase):
    def test_TC_R1_07_moderate(self):
        self.assertAccepted(self.check(fiber="適中"))

    def test_TC_R1_08_each_level_used_once(self):
        self.assertAccepted(self.check(fiber="多", fat="適中", stimulant="少"))

    def test_TC_R1_09_risk_word_is_not_a_level(self):
        self.assertInvalid(self.check(fiber="高"), "fiber")

    def test_invalid_fields_follow_field_order(self):
        self.assertInvalid(self.check(stimulant="高", fiber="很多", water_ml=0), "fiber", "stimulant", "water_ml")


class TestWaterLower(DietTestCase):
    def test_TC_R1_10_250(self):
        self.assertAccepted(self.check(water_ml=250))

    def test_TC_R1_11_zero(self):
        self.assertInvalid(self.check(water_ml=0), "water_ml")

    def test_TC_R1_12_one(self):
        self.assertAccepted(self.check(water_ml=1))

    def test_TC_R1_13_negative(self):
        self.assertInvalid(self.check(water_ml=-1), "water_ml")

    def test_TC_R1_14_not_a_number(self):
        self.assertInvalid(self.check(water_ml="一杯"), "water_ml")

    def test_TC_R1_25_decimal(self):
        self.assertInvalid(self.check(water_ml=250.5), "water_ml")

    def test_whole_number_written_as_float_is_still_not_an_integer(self):
        self.assertInvalid(self.check(water_ml=250.0), "water_ml")

    def test_boolean_is_not_a_number(self):
        self.assertInvalid(self.check(water_ml=True), "water_ml")


class TestWaterUpper(DietTestCase):
    def test_upper_limit_from_settings(self):
        self.assertEqual(load_settings().get("water.upper_limit_ml"), U)

    def test_TC_R1_15_far_below_limit(self):
        self.assertAccepted(self.check(water_ml=300))

    def test_TC_R1_16_exactly_limit(self):
        self.assertAccepted(self.check(water_ml=U))

    def test_TC_R1_17_above_limit_confirmed(self):
        first = self.check(water_ml=U + 1)
        self.assertFalse(first.ok)
        self.assertTrue(first.needs_confirmation)
        self.assertEqual(first.invalid_fields, ())
        second = self.check(water_ml=U + 1, confirmed=True)
        self.assertTrue(second.ok)
        self.assertTrue(second.needs_confirmation)

    def test_TC_R1_18_above_limit_cancelled(self):
        """取消就不再送出；未確認時不能儲存。"""
        result = self.check(water_ml=U + 1)
        self.assertFalse(result.ok)
        self.assertTrue(result.needs_confirmation)

    def test_confirmation_does_not_override_other_errors(self):
        result = self.check(water_ml=U + 1, fat=None, confirmed=True)
        self.assertFalse(result.ok)
        self.assertEqual(result.missing_fields, ("fat",))


class TestTime(DietTestCase):
    def test_TC_R1_19_ten_minutes_ago(self):
        self.assertAccepted(self.check(meal_time=datetime(2026, 11, 30, 12, 20, tzinfo=TAIPEI)))

    def test_TC_R1_20_exactly_30_minutes_ago_is_saved(self):
        """儲存；不計算、不通知由 R10 判斷（D-091）。"""
        self.assertAccepted(self.check(meal_time=datetime(2026, 11, 30, 12, 0, tzinfo=TAIPEI)))

    def test_TC_R1_21_31_minutes_ago_is_saved(self):
        self.assertAccepted(self.check(meal_time=datetime(2026, 11, 30, 11, 59, tzinfo=TAIPEI)))

    def test_TC_R1_22_future_time(self):
        self.assertInvalid(self.check(meal_time=datetime(2026, 11, 30, 13, 0, tzinfo=TAIPEI)), "meal_time")

    def test_TC_R1_26_equal_to_submitted_time(self):
        self.assertAccepted(self.check(meal_time=SUBMITTED))

    def test_one_second_in_the_future(self):
        self.assertInvalid(self.check(meal_time=SUBMITTED + timedelta(seconds=1)), "meal_time")

    def test_not_a_time(self):
        self.assertInvalid(self.check(meal_time="12:20"), "meal_time")


if __name__ == "__main__":
    unittest.main()
