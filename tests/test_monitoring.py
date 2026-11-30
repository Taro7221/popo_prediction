"""T-41：R17 模型監控（app/rules/monitoring.py）。

對應案例：test-cases.md 第 11.4 節 TC-R17-01～TC-R17-11。
依據：FR-11；REQ-5-12；D-052、D-067、D-068、D-080。

R17 的介面（本測試同時定義）：
- compute_precision(notifications) -> 監控結果，具有：
    .sufficient   有回報的通知達到設定檔 monitoring.window_notifications（20）次為 True
    .hits         最近 20 次中「有排便」的次數；資料不足時為 None
    .total        用來計算的次數（20）；資料不足時為 None
    .precision    hits ÷ total；資料不足時為 None
    .flagged      precision 低於設定檔 monitoring.alert_precision_below（0.5）為 True；資料不足時為 False
    .message      資料不足時為「資料不足」（D-068）；否則為 None
  notifications 每筆是 {"notified_at": 第一次通知時間, "report": 回報選項或 None}。
  沒有回報的不計入（D-052）；依 notified_at 取最近的（D-080）；「有排便」依 R8 標籤（D-020）。
  R17 只回傳數值，「75%」這類文字由後台畫面產生（D-080）。
- needs_recompute(last_computed_at, now) -> bool
    上次計算之後已經跨過某個 00:00（Asia/Taipei，設定檔 monitoring.recompute_time）就為 True（D-068、D-080）。

案例中的時間是測試用的範例資料（fixture），不是規格數值。
"""

import importlib
import unittest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.rules.report_label import NOT_HAD, NOT_NO_URGE, WENT_HAD, WENT_NONE

TAIPEI = ZoneInfo("Asia/Taipei")
INSUFFICIENT = "資料不足"
START = datetime(2026, 11, 1, 8, 0, tzinfo=TAIPEI)

try:
    monitoring = importlib.import_module("app.rules.monitoring")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    monitoring = None


def notifications(hits, misses, start=START):
    """依時間先後產生通知：先 hits 次有排便，再 misses 次沒有排便，每次間隔 1 小時。"""
    reports = [WENT_HAD] * hits + [WENT_NONE] * misses
    return [
        {"notified_at": start + timedelta(hours=i), "report": r}
        for i, r in enumerate(reports)
    ]


def at(month, day, hh, mm, ss=0):
    return datetime(2026, month, day, hh, mm, ss, tzinfo=TAIPEI)


class MonitoringTestCase(unittest.TestCase):
    def setUp(self):
        if monitoring is None:
            self.fail("app/rules/monitoring.py 尚未實作")

    def assertComputed(self, result, hits, total, flagged):
        self.assertTrue(result.sufficient)
        self.assertEqual(result.hits, hits)
        self.assertEqual(result.total, total)
        self.assertAlmostEqual(result.precision, hits / total, places=12)
        self.assertEqual(result.flagged, flagged)
        self.assertIsNone(result.message)

    def assertInsufficient(self, result):
        self.assertFalse(result.sufficient)
        self.assertIsNone(result.hits)
        self.assertIsNone(result.total)
        self.assertIsNone(result.precision)
        self.assertFalse(result.flagged)
        self.assertEqual(result.message, INSUFFICIENT)


class TestPrecision(MonitoringTestCase):
    def test_TC_R17_01_normal_75_percent_not_flagged(self):
        result = monitoring.compute_precision(notifications(15, 5))
        self.assertComputed(result, 15, 20, flagged=False)
        self.assertEqual(result.precision, 0.75)

    def test_TC_R17_02_exactly_50_percent_not_flagged(self):
        """規則是「低於」50% 才標註（REQ-5-12）。"""
        self.assertComputed(monitoring.compute_precision(notifications(10, 10)), 10, 20, flagged=False)

    def test_TC_R17_03_45_percent_flagged(self):
        self.assertComputed(monitoring.compute_precision(notifications(9, 11)), 9, 20, flagged=True)

    def test_both_bowel_options_count_as_hits(self):
        """「去了且有排便」與「沒去—有排便」都是有排便（D-020）。"""
        items = notifications(0, 20)
        for i in range(8):
            items[i]["report"] = WENT_HAD
        for i in range(8, 12):
            items[i]["report"] = NOT_HAD
        items[12]["report"] = NOT_NO_URGE
        self.assertComputed(monitoring.compute_precision(items), 12, 20, flagged=False)


class TestEnoughData(MonitoringTestCase):
    def test_TC_R17_04_exactly_20_is_computed(self):
        self.assertComputed(monitoring.compute_precision(notifications(12, 8)), 12, 20, flagged=False)

    def test_TC_R17_05_19_is_insufficient(self):
        self.assertInsufficient(monitoring.compute_precision(notifications(12, 7)))

    def test_TC_R17_06_unreported_are_not_counted(self):
        """25 次通知，其中 6 次沒有回報 → 只有 19 次 → 資料不足（D-052、D-068）。"""
        items = notifications(15, 10)
        for i in (1, 4, 9, 13, 18, 22):
            items[i]["report"] = None
        self.assertInsufficient(monitoring.compute_precision(items))

    def test_no_notifications_is_insufficient(self):
        self.assertInsufficient(monitoring.compute_precision([]))


class TestMostRecent(MonitoringTestCase):
    def test_TC_R17_07_only_most_recent_20_are_used(self):
        """30 次：較早的 10 次都沒有排便，最近 20 次有 15 次 → 75%（全部 30 次會是 50%）。"""
        older = notifications(0, 10)
        recent = notifications(15, 5, start=START + timedelta(days=2))
        self.assertComputed(monitoring.compute_precision(older + recent), 15, 20, flagged=False)

    def test_order_follows_first_notification_time_not_list_order(self):
        """依第一次通知時間排序（D-080），不看清單順序。"""
        older = notifications(0, 10)
        recent = notifications(15, 5, start=START + timedelta(days=2))
        mixed = list(reversed(recent)) + older
        self.assertComputed(monitoring.compute_precision(mixed), 15, 20, flagged=False)

    def test_unreported_recent_ones_are_skipped(self):
        """最近的幾次沒有回報 → 往前取，湊滿 20 次有回報的（D-052、D-068）。"""
        older = notifications(0, 3)
        recent = notifications(15, 5, start=START + timedelta(days=2))
        newest_unreported = [
            {"notified_at": START + timedelta(days=5, hours=i), "report": None} for i in range(4)
        ]
        # 有回報的共 23 次；最近 20 次就是 recent 的 20 次（older 的 3 次被排除）
        self.assertComputed(
            monitoring.compute_precision(older + recent + newest_unreported), 15, 20, flagged=False
        )

    def test_naive_time_is_rejected(self):
        items = notifications(15, 5)
        items[0]["notified_at"] = datetime(2026, 11, 1, 8, 0)
        with self.assertRaises(ValueError):
            monitoring.compute_precision(items)


class TestRecomputeTime(MonitoringTestCase):
    """D-068、D-080：上次計算之後跨過 00:00（Asia/Taipei）就重新計算一次。"""

    def test_TC_R17_08_midnight_triggers_recompute(self):
        self.assertTrue(monitoring.needs_recompute(at(11, 29, 0, 0), at(11, 30, 0, 0, 0)))

    def test_TC_R17_09_235959_does_not_recompute(self):
        self.assertFalse(monitoring.needs_recompute(at(11, 29, 0, 0), at(11, 29, 23, 59, 59)))

    def test_TC_R17_10_missed_midnight_is_caught_up_after_startup(self):
        self.assertTrue(monitoring.needs_recompute(at(11, 29, 0, 0), at(11, 30, 9, 15)))

    def test_TC_R17_11_only_once_per_day(self):
        self.assertFalse(monitoring.needs_recompute(at(11, 30, 0, 0, 0), at(11, 30, 0, 0, 1)))

    def test_midnight_is_taipei_time(self):
        """UTC 16:00 ＝ 台北 00:00。"""
        utc = ZoneInfo("UTC")
        last = datetime(2026, 11, 29, 10, 0, tzinfo=utc)  # 台北 11/29 18:00
        self.assertFalse(monitoring.needs_recompute(last, datetime(2026, 11, 29, 15, 59, 59, tzinfo=utc)))
        self.assertTrue(monitoring.needs_recompute(last, datetime(2026, 11, 29, 16, 0, 0, tzinfo=utc)))

    def test_naive_time_is_rejected(self):
        with self.assertRaises(ValueError):
            monitoring.needs_recompute(datetime(2026, 11, 29, 0, 0), at(11, 30, 0, 0))


if __name__ == "__main__":
    unittest.main()
