"""T-32：R2 飲水量補值（app/rules/water_imputation.py）。

對應案例：test-cases.md 第 3 節 TC-R2-01～TC-R2-09。
TC-R2-04、TC-R2-05 需要 W0（D-071「每日餐次」待確認）：W0 決定前先確認會報錯、不用暫定值（D-073）。
依據：FR-01；D-004、D-005、D-046、D-071、D-092；design B2。

R2 的介面（本測試同時定義）：
- water_feature(meal_time, recorded_ml, history) -> 結果，具有 .value 與 .imputed
    recorded_ml 不是 None → 直接用填寫值，imputed＝False（TC-R2-08）。
    否則用 history 中「進食時間往前 7 天（含剛好 7 天前）、早於進食時間」實際填寫值的平均，不四捨五入；
    天數讀自設定檔 water.average_days。沒有任何值 → W0 ＝ water.default_daily_ml ÷ water.default_meals_per_day。
    history 每筆是 {"time": 進食時間, "water_ml": 照顧者填寫的值或 None}；補過的值不在 water_ml 裡，所以不會被納入（TC-R2-05）。
    不修改 history（補值另存，design B2）。沒有時區的時間 → ValueError。

案例中的時間與飲水量是測試用的範例資料（fixture）。
"""

import copy
import importlib
import unittest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.config import UndecidedValueError, load_settings

TAIPEI = ZoneInfo("Asia/Taipei")
MEAL = datetime(2026, 11, 30, 12, 0, tzinfo=TAIPEI)

try:
    water = importlib.import_module("app.rules.water_imputation")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    water = None


def ago(days=0, minutes=0):
    return MEAL - timedelta(days=days, minutes=minutes)


def rec(time, ml):
    return {"time": time, "water_ml": ml}


class WaterTestCase(unittest.TestCase):
    def setUp(self):
        if water is None:
            self.fail("app/rules/water_imputation.py 尚未實作")

    def impute(self, history):
        result = water.water_feature(MEAL, None, history)
        self.assertTrue(result.imputed)
        return result.value

    def assertNeedsW0(self, history):
        settings = load_settings()
        if settings.is_decided("water.default_meals_per_day"):
            expected = settings.get("water.default_daily_ml") / settings.get("water.default_meals_per_day")
            self.assertAlmostEqual(self.impute(history), expected, places=9)
        else:
            with self.assertRaises(UndecidedValueError):
                water.water_feature(MEAL, None, history)


class TestAverage(WaterTestCase):
    def test_TC_R2_01_average_of_recent_values(self):
        self.assertEqual(self.impute([rec(ago(1), 200), rec(ago(1, 30), 300)]), 250)

    def test_TC_R2_02_exactly_7_days_ago_is_included(self):
        self.assertEqual(self.impute([rec(ago(7), 100), rec(ago(1), 300)]), 200)

    def test_TC_R2_03_7_days_1_minute_ago_is_excluded(self):
        self.assertEqual(self.impute([rec(ago(7, 1), 100), rec(ago(1), 300)]), 300)

    def test_TC_R2_06_confirmed_value_above_limit_is_included(self):
        """超過上限 U、經確認後送出的值照樣納入（D-005 限制）。"""
        self.assertEqual(self.impute([rec(ago(1), 5000), rec(ago(2), 1000)]), 3000)

    def test_TC_R2_09_same_time_as_meal_is_excluded(self):
        self.assertEqual(self.impute([rec(MEAL, 900), rec(ago(1), 300)]), 300)

    def test_later_records_are_excluded(self):
        self.assertEqual(self.impute([rec(MEAL + timedelta(hours=1), 900), rec(ago(1), 300)]), 300)

    def test_average_is_not_rounded(self):
        self.assertEqual(self.impute([rec(ago(1), 200), rec(ago(2), 301)]), 250.5)

    def test_average_days_from_settings(self):
        self.assertEqual(load_settings().get("water.average_days"), 7)


class TestRecorded(WaterTestCase):
    def test_TC_R2_08_recorded_value_is_used_directly(self):
        result = water.water_feature(MEAL, 180, [rec(ago(1), 300)])
        self.assertEqual(result.value, 180)
        self.assertFalse(result.imputed)

    def test_TC_R2_07_history_is_not_modified(self):
        history = [rec(ago(1), 200), rec(ago(2), None), rec(ago(3), 300)]
        before = copy.deepcopy(history)
        self.impute(history)
        self.assertEqual(history, before)


class TestNeedsW0(WaterTestCase):
    def test_TC_R2_04_no_records_uses_W0(self):
        self.assertNeedsW0([])

    def test_TC_R2_05_only_imputed_or_blank_records_uses_W0(self):
        """最近 7 天只有留空（補過值）的紀錄 → 補過的值不納入，改用 W0（D-046）。"""
        self.assertNeedsW0([rec(ago(1), None), rec(ago(2), None)])

    def test_only_old_records_uses_W0(self):
        self.assertNeedsW0([rec(ago(8), 300)])


class TestInput(WaterTestCase):
    def test_naive_time_is_rejected(self):
        with self.assertRaises(ValueError):
            water.water_feature(datetime(2026, 11, 30, 12, 0), None, [rec(ago(1), 300)])
        with self.assertRaises(ValueError):
            water.water_feature(MEAL, None, [rec(datetime(2026, 11, 29, 12, 0), 300)])


if __name__ == "__main__":
    unittest.main()
