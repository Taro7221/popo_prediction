"""T-33：R3 排便日誌驗證（app/rules/bowel_log.py）。

對應案例：test-cases.md 第 4 節 TC-R3-01～TC-R3-16。
依據：FR-02；D-006、D-024、D-029、D-036、D-048、D-050、D-074。

R3 的介面（本測試同時定義）：
- 一筆排便日誌是一個 dict：
    {"unrecorded": bool, "bowel_time": datetime | None,
     "bristol": int | None, "incontinent": bool | None}
  「是否失禁」的「是／否」對應 True／False；留空為 None。
- validate_bowel_log(entry, submitted_at) -> 結果，具有：
    .ok              可以儲存為 True
    .missing_fields  沒填的欄位名稱（tuple，依 FIELDS 的順序）；D-074
    .invalid_fields  值不合規則的欄位名稱（tuple）
- is_used_for_training(entry) -> bool；「未記錄」為 False（D-006）
- FIELDS = ("bowel_time", "bristol", "incontinent")

案例中的時間是測試用的範例資料（fixture），不是規格數值。
"""

import importlib
import unittest
from datetime import datetime, timedelta, timezone

# Asia/Taipei 沒有日光節約時間，測試資料用固定 +08:00 表示（D-040）
TAIPEI = timezone(timedelta(hours=8))
SUBMITTED_AT = datetime(2026, 11, 30, 12, 30, 0, tzinfo=TAIPEI)

try:
    bowel_log = importlib.import_module("app.rules.bowel_log")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    bowel_log = None


def entry(unrecorded=False, bowel_time=None, bristol=None, incontinent=None):
    return {
        "unrecorded": unrecorded,
        "bowel_time": bowel_time,
        "bristol": bristol,
        "incontinent": incontinent,
    }


def normal(**overrides):
    """一筆三欄都正確填寫的一般紀錄（排便時間 10 分鐘前）。"""
    values = {
        "bowel_time": SUBMITTED_AT - timedelta(minutes=10),
        "bristol": 4,
        "incontinent": False,
    }
    values.update(overrides)
    return entry(**values)


class BowelLogTestCase(unittest.TestCase):
    def setUp(self):
        if bowel_log is None:
            self.fail("app/rules/bowel_log.py 尚未實作")

    def validate(self, e):
        return bowel_log.validate_bowel_log(e, SUBMITTED_AT)

    def assertAccepted(self, e):
        result = self.validate(e)
        self.assertTrue(result.ok)
        self.assertEqual(tuple(result.missing_fields), ())
        self.assertEqual(tuple(result.invalid_fields), ())
        return result

    def assertRejected(self, e, missing=(), invalid=()):
        result = self.validate(e)
        self.assertFalse(result.ok)
        self.assertEqual(tuple(result.missing_fields), tuple(missing))
        self.assertEqual(tuple(result.invalid_fields), tuple(invalid))
        return result


class TestNormalRecord(BowelLogTestCase):
    def test_TC_R3_01_normal_record_saved(self):
        """排便時間、Bristol 4、失禁＝否 → 儲存成功（失禁＝否不能被當成沒填）。"""
        e = normal(bristol=4, incontinent=False)
        self.assertAccepted(e)
        self.assertTrue(bowel_log.is_used_for_training(e))


class TestBristol(BowelLogTestCase):
    """AC-FR-02.2：只能選 type 1～7 其中之一。"""

    def test_TC_R3_02_bristol_1_accepted(self):
        self.assertAccepted(normal(bristol=1))

    def test_TC_R3_03_bristol_7_accepted(self):
        self.assertAccepted(normal(bristol=7))

    def test_TC_R3_04_bristol_0_rejected(self):
        self.assertRejected(normal(bristol=0), invalid=("bristol",))

    def test_TC_R3_05_bristol_8_rejected(self):
        self.assertRejected(normal(bristol=8), invalid=("bristol",))

    def test_TC_R3_06_bristol_3_5_rejected(self):
        self.assertRejected(normal(bristol=3.5), invalid=("bristol",))


class TestUnrecorded(BowelLogTestCase):
    """D-006、D-050、D-074：「未記錄」其他欄位可留空，填了也不檢查、照存。"""

    def test_TC_R3_07_unrecorded_with_blank_fields_saved(self):
        e = entry(unrecorded=True)
        self.assertAccepted(e)
        self.assertFalse(bowel_log.is_used_for_training(e))

    def test_TC_R3_10_unrecorded_with_incontinent_yes_saved(self):
        """可以儲存、不用於訓練。計入每日失禁屬於 R9，見 TC-R9-06。"""
        e = entry(unrecorded=True, incontinent=True)
        self.assertAccepted(e)
        self.assertFalse(bowel_log.is_used_for_training(e))

    def test_TC_R3_14_unrecorded_with_bristol_9_saved_unchecked(self):
        e = entry(unrecorded=True, bristol=9)
        self.assertAccepted(e)
        self.assertFalse(bowel_log.is_used_for_training(e))

    def test_TC_R3_15_unrecorded_with_future_time_saved_unchecked(self):
        e = entry(unrecorded=True, bowel_time=SUBMITTED_AT + timedelta(hours=1))
        self.assertAccepted(e)
        self.assertFalse(bowel_log.is_used_for_training(e))


class TestRequiredFields(BowelLogTestCase):
    """D-036：沒選「未記錄」時三欄必填；D-074：標示是哪一欄沒填。"""

    def test_TC_R3_08_all_blank_rejected_and_marks_three_fields(self):
        self.assertRejected(
            entry(unrecorded=False),
            missing=("bowel_time", "bristol", "incontinent"),
        )

    def test_TC_R3_09_only_time_rejected_and_marks_missing_fields(self):
        self.assertRejected(
            entry(unrecorded=False, bowel_time=SUBMITTED_AT - timedelta(minutes=10)),
            missing=("bristol", "incontinent"),
        )


class TestTime(BowelLogTestCase):
    def test_TC_R3_11_two_hours_ago_accepted(self):
        """D-024：可以填過去的排便時間。"""
        self.assertAccepted(normal(bowel_time=SUBMITTED_AT - timedelta(hours=2)))

    def test_TC_R3_16_time_equal_to_submission_accepted(self):
        """D-048：只擋「晚於」送出時間；剛好等於送出時間要接受。"""
        self.assertAccepted(normal(bowel_time=SUBMITTED_AT))

    def test_TC_R3_12_future_time_rejected(self):
        """D-048：晚於送出時間就擋下（這裡用晚 1 秒）。"""
        self.assertRejected(
            normal(bowel_time=SUBMITTED_AT + timedelta(seconds=1)),
            invalid=("bowel_time",),
        )


class TestNoModifyOrDelete(BowelLogTestCase):
    def test_TC_R3_13_no_modify_or_delete(self):
        """D-029：R3 不提供修改或刪除。伺服器拒絕的部分由 T-30（R11）與 T-44（R20）測試。"""
        public = [name for name in dir(bowel_log) if not name.startswith("_")]
        forbidden = ("update", "modify", "edit", "delete", "remove")
        offenders = [n for n in public if any(w in n.lower() for w in forbidden)]
        self.assertEqual(offenders, [])


class TestFieldsConstant(BowelLogTestCase):
    def test_fields_order(self):
        """缺欄標示的順序依照 FIELDS（TC-R3-08、09 依賴這個順序）。"""
        self.assertEqual(bowel_log.FIELDS, ("bowel_time", "bristol", "incontinent"))


if __name__ == "__main__":
    unittest.main()
