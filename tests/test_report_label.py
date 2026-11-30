"""T-34：R8 回報與標籤（app/rules/report_label.py）。

對應案例：test-cases.md 第 9 節 TC-R8-01～TC-R8-10、TC-R8-13。
依據：FR-07；D-018、D-020、D-023、D-029、D-052、D-075。

R8 的介面（本測試同時定義）：
- REPORT_OPTIONS：六個回報選項（AC-FR-07.1，用字依 D-020）。
- validate_report(selected, existing_report) -> 結果，具有：
    .ok     可以儲存為 True
    .error  None，或 "no_option"／"multiple_options"／"already_reported"
  selected 是照顧者勾選的選項清單；existing_report 是這則通知已存的回報（沒有則 None）。
  回報沒有期限（D-075），所以不需要傳入時間。
- training_label(report) -> True（有排便）／False（沒有排便）／None（沒有回報，不用於訓練與評估）
- is_incontinence(report) -> bool；「沒去—有排便」計為一次失禁（D-018、AC-FR-07.3）
"""

import importlib
import unittest
from datetime import datetime, timedelta, timezone

TAIPEI = timezone(timedelta(hours=8))

try:
    report_label = importlib.import_module("app.rules.report_label")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    report_label = None

WENT_HAD = "去了且有排便"
WENT_NONE = "去了但沒排便"
NOT_REFUSED = "沒去—長者拒絕"
NOT_NO_URGE = "沒去—沒有便意"
NOT_HAD = "沒去—有排便"
NOT_OTHER = "沒去—其他"


class ReportLabelTestCase(unittest.TestCase):
    def setUp(self):
        if report_label is None:
            self.fail("app/rules/report_label.py 尚未實作")

    def assertLabel(self, option, expected_label, expected_incontinence=False):
        result = report_label.validate_report([option], None)
        self.assertTrue(result.ok)
        self.assertIsNone(result.error)
        self.assertIs(report_label.training_label(option), expected_label)
        self.assertIs(report_label.is_incontinence(option), expected_incontinence)


class TestOptions(ReportLabelTestCase):
    def test_options_are_exactly_the_six_in_ac_fr_07_1(self):
        self.assertEqual(
            tuple(report_label.REPORT_OPTIONS),
            (WENT_HAD, WENT_NONE, NOT_REFUSED, NOT_NO_URGE, NOT_HAD, NOT_OTHER),
        )


class TestLabels(ReportLabelTestCase):
    """D-020：標籤從回報選項推得。"""

    def test_TC_R8_01_went_and_had_bowel_movement(self):
        self.assertLabel(WENT_HAD, True)

    def test_TC_R8_02_went_but_none(self):
        self.assertLabel(WENT_NONE, False)

    def test_TC_R8_03_did_not_go_elder_refused(self):
        self.assertLabel(NOT_REFUSED, False)

    def test_TC_R8_04_did_not_go_no_urge(self):
        self.assertLabel(NOT_NO_URGE, False)

    def test_TC_R8_05_did_not_go_had_bowel_movement_counts_as_incontinence(self):
        """有排便；計入失禁（D-018）。"""
        self.assertLabel(NOT_HAD, True, expected_incontinence=True)

    def test_TC_R8_06_did_not_go_other(self):
        self.assertLabel(NOT_OTHER, False)

    def test_only_did_not_go_had_counts_as_incontinence(self):
        """AC-FR-07.3：六個選項中只有「沒去—有排便」計為失禁。"""
        flagged = [o for o in report_label.REPORT_OPTIONS if report_label.is_incontinence(o)]
        self.assertEqual(flagged, [NOT_HAD])


class TestValidation(ReportLabelTestCase):
    def test_TC_R8_07_no_option_rejected(self):
        result = report_label.validate_report([], None)
        self.assertFalse(result.ok)
        self.assertEqual(result.error, "no_option")

    def test_TC_R8_08_two_options_rejected(self):
        result = report_label.validate_report([WENT_HAD, WENT_NONE], None)
        self.assertFalse(result.ok)
        self.assertEqual(result.error, "multiple_options")

    def test_TC_R8_13_second_report_rejected_and_first_label_kept(self):
        """D-075：一則通知只能回報一次；標籤維持第一次的回報。"""
        first = WENT_NONE
        result = report_label.validate_report([WENT_HAD], first)
        self.assertFalse(result.ok)
        self.assertEqual(result.error, "already_reported")
        self.assertIs(report_label.training_label(first), False)


class TestMissingReport(ReportLabelTestCase):
    def test_TC_R8_09_acknowledged_but_never_reported_not_used(self):
        """D-052：按了「知道了」但沒有回報 → 不用於訓練與評估。"""
        self.assertIsNone(report_label.training_label(None))
        self.assertIs(report_label.is_incontinence(None), False)


class TestBowelLogNotLinked(ReportLabelTestCase):
    def test_TC_R8_10_self_toileting_log_saved_and_not_linked(self):
        """D-023：沒有通知時，長者自行如廁記在日誌；日誌儲存，不連結任何通知。

        這裡檢查兩件事：日誌不需要任何通知欄位就能通過 R3；R8 也沒有任何
        接收排便日誌的函式。資料庫中沒有連結欄位，由 T-30（R11）測試。
        """
        bowel_log = importlib.import_module("app.rules.bowel_log")
        submitted_at = datetime(2026, 11, 30, 15, 0, tzinfo=TAIPEI)
        log = {
            "unrecorded": False,
            "bowel_time": submitted_at - timedelta(minutes=5),
            "bristol": 4,
            "incontinent": False,
        }
        self.assertTrue(bowel_log.validate_bowel_log(log, submitted_at).ok)
        public = [n for n in dir(report_label) if not n.startswith("_")]
        self.assertEqual([n for n in public if "bowel" in n.lower() or "log" in n.lower()], [])


if __name__ == "__main__":
    unittest.main()
