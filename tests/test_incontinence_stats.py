"""T-35：R9 每日失禁統計（app/rules/incontinence_stats.py）。

對應案例：test-cases.md 第 10 節 TC-R9-01～TC-R9-09；第 1 節 TC-000 步驟 10。
依據：FR-10；D-018、D-040、D-050、D-076；AC-FR-07.3（經由 R8 的 is_incontinence）。

R9 的介面（本測試同時定義）：
- daily_incontinence_count(day, reports, bowel_logs) -> int
    day         datetime.date，Asia/Taipei 的一天（D-040）
    reports     通知回報清單，每筆：
                  {"option": 回報選項或 None, "notified_at": 第一次通知時間, "reported_at": 回報送出時間或 None}
    bowel_logs  排便日誌清單，每筆是 R3 的格式再加上 "submitted_at"（日誌送出時間）
- 計算規則：
    回報「沒去—有排便」的次數，依 notified_at 所在的那一天（D-076）
  ＋ 日誌「失禁＝是」的筆數（含「未記錄」，D-050），依 bowel_time；「未記錄」且 bowel_time 留空時依 submitted_at（D-076）
- 所有時間都是有時區的 datetime；一律換算成 Asia/Taipei 再判斷是哪一天。

案例中的時間是測試用的範例資料（fixture），不是規格數值。
"""

import importlib
import unittest
from datetime import date, datetime
from zoneinfo import ZoneInfo

TAIPEI = ZoneInfo("Asia/Taipei")
UTC = ZoneInfo("UTC")
TODAY = date(2026, 11, 30)
TOMORROW = date(2026, 12, 1)

try:
    stats = importlib.import_module("app.rules.incontinence_stats")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    stats = None


def at(day, hh, mm, ss=0, tz=TAIPEI):
    return datetime(day.year, day.month, day.day, hh, mm, ss, tzinfo=tz)


def report(option, notified_at, reported_at=None):
    return {"option": option, "notified_at": notified_at, "reported_at": reported_at}


def log(incontinent, bowel_time, unrecorded=False, submitted_at=None, bristol=4):
    if submitted_at is None:
        submitted_at = bowel_time
    return {
        "unrecorded": unrecorded,
        "bowel_time": bowel_time,
        "bristol": None if unrecorded else bristol,
        "incontinent": incontinent,
        "submitted_at": submitted_at,
    }


NOT_HAD = "沒去—有排便"
WENT_HAD = "去了且有排便"


class IncontinenceStatsTestCase(unittest.TestCase):
    def setUp(self):
        if stats is None:
            self.fail("app/rules/incontinence_stats.py 尚未實作")

    def count(self, day, reports=(), bowel_logs=()):
        return stats.daily_incontinence_count(day, list(reports), list(bowel_logs))


class TestDailyCount(IncontinenceStatsTestCase):
    def test_TC_R9_01_report_plus_log(self):
        """回報「沒去—有排便」1 次＋日誌「失禁＝是」1 筆 → 2（D-018）。"""
        n = self.count(
            TODAY,
            reports=[report(NOT_HAD, at(TODAY, 12, 1), at(TODAY, 12, 40))],
            bowel_logs=[log(True, at(TODAY, 8, 0))],
        )
        self.assertEqual(n, 2)

    def test_TC_R9_02_no_records_is_zero(self):
        self.assertEqual(self.count(TODAY), 0)

    def test_TC_R9_03_midnight_boundary_asia_taipei(self):
        """23:59:59 與 00:00:00（Asia/Taipei）分屬兩天（D-040）。"""
        logs = [
            log(True, at(TODAY, 23, 59, 59)),
            log(True, at(TOMORROW, 0, 0, 0)),
        ]
        self.assertEqual(self.count(TODAY, bowel_logs=logs), 1)
        self.assertEqual(self.count(TOMORROW, bowel_logs=logs), 1)

    def test_TC_R9_03_utc_input_is_converted_to_asia_taipei(self):
        """UTC 15:59:59 是台北 23:59:59；UTC 16:00:00 是台北隔天 00:00:00。"""
        logs = [
            log(True, at(TODAY, 15, 59, 59, tz=UTC)),
            log(True, at(TODAY, 16, 0, 0, tz=UTC)),
        ]
        self.assertEqual(self.count(TODAY, bowel_logs=logs), 1)
        self.assertEqual(self.count(TOMORROW, bowel_logs=logs), 1)

    def test_TC_R9_04_same_event_recorded_twice_counts_twice(self):
        """同一次失禁既回報又記日誌 → 2（D-018 限制：系統不擋重複）。"""
        n = self.count(
            TODAY,
            reports=[report(NOT_HAD, at(TODAY, 12, 1), at(TODAY, 12, 40))],
            bowel_logs=[log(True, at(TODAY, 12, 15))],
        )
        self.assertEqual(n, 2)

    def test_TC_R9_05_log_not_incontinent_is_zero(self):
        self.assertEqual(self.count(TODAY, bowel_logs=[log(False, at(TODAY, 9, 0))]), 0)

    def test_TC_R9_06_unrecorded_with_incontinent_yes_is_counted(self):
        """「未記錄」且失禁＝是 → 計入（D-050）。"""
        logs = [log(True, at(TODAY, 9, 0), unrecorded=True)]
        self.assertEqual(self.count(TODAY, bowel_logs=logs), 1)

    def test_TC_R9_07_count_includes_reports_not_shown_in_log_view(self):
        """日誌畫面上沒有失禁紀錄，但每日統計含回報來源 → 1，屬正常（D-018 限制）。"""
        n = self.count(
            TODAY,
            reports=[report(NOT_HAD, at(TODAY, 12, 1), at(TODAY, 12, 40))],
            bowel_logs=[],
        )
        self.assertEqual(n, 1)

    def test_TC_R9_08_report_counted_on_notification_day(self):
        """通知 23:51 發出、隔天 00:10 回報 → 算在通知那一天（D-076）。"""
        reports = [report(NOT_HAD, at(TODAY, 23, 51), at(TOMORROW, 0, 10))]
        self.assertEqual(self.count(TODAY, reports=reports), 1)
        self.assertEqual(self.count(TOMORROW, reports=reports), 0)

    def test_TC_R9_09_unrecorded_without_time_uses_submitted_at(self):
        """「未記錄」、失禁＝是、排便時間留空 → 算在送出那一天（D-076）。"""
        logs = [log(True, None, unrecorded=True, submitted_at=at(TODAY, 10, 0))]
        self.assertEqual(self.count(TODAY, bowel_logs=logs), 1)
        self.assertEqual(self.count(TOMORROW, bowel_logs=logs), 0)


class TestOnlyIncontinenceIsCounted(IncontinenceStatsTestCase):
    def test_other_report_options_and_missing_reports_are_not_counted(self):
        """只有「沒去—有排便」計入（AC-FR-07.3）；其他選項、沒有回報都不計。"""
        reports = [
            report(WENT_HAD, at(TODAY, 9, 1), at(TODAY, 9, 30)),
            report("去了但沒排便", at(TODAY, 13, 1), at(TODAY, 13, 30)),
            report(None, at(TODAY, 18, 1)),
        ]
        self.assertEqual(self.count(TODAY, reports=reports), 0)

    def test_unrecorded_with_incontinent_blank_is_not_counted(self):
        logs = [log(None, None, unrecorded=True, submitted_at=at(TODAY, 10, 0))]
        self.assertEqual(self.count(TODAY, bowel_logs=logs), 0)


class TestTC000(IncontinenceStatsTestCase):
    def test_TC_000_step_10_lunch_scenario(self):
        """TC-000：今天 08:00 日誌失禁＝是；12:01 通知、12:40 回報「沒去—有排便」→ 今天 2 次。"""
        n = self.count(
            TODAY,
            reports=[report(NOT_HAD, at(TODAY, 12, 1), at(TODAY, 12, 40))],
            bowel_logs=[log(True, at(TODAY, 8, 0))],
        )
        self.assertEqual(n, 2)


if __name__ == "__main__":
    unittest.main()
