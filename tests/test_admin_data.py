"""T-43：R19 後台資料彙整（app/admin_data.py），彙整規則部分。

對應案例：test-cases.md 第 11.6 節 TC-R19-03～TC-R19-11（TC-R19-01、02 已於 T-62 測試）。
依據：FR-12；REQ-1-07、REQ-6-06；D-009、D-017、D-018、D-058、D-067、D-068、D-076、D-094；design B6。

R19 的介面（本測試同時定義）：
- incontinence_trend(elder_created_at, now, reports, bowel_logs) -> dict
    {"baseline": [{"date": "YYYY-MM-DD", "count": 次數}, ...], "followup": [...],
     "baseline_mean", "followup_mean", "reduction", "target_met", "status"}
    第 1 天＝長者建立日（Asia/Taipei）；基準期第 1～14 天、追蹤期第 15～28 天（incontinence.*_days）。
    每日次數用 R9（daily_incontinence_count）；列出到今天為止（含今天）。
    status："period_incomplete"（今天還沒晚於追蹤期最後一天）／"baseline_zero"／"complete"。
    只有 complete 時有 reduction；period_incomplete 時 mean 與 reduction 為 None；baseline_zero 時 reduction 為 None。
    target_met：reduction ≥ incontinence.target_reduction（以分數比較）。
- computation_status(records) -> {"attempts", "failures", "durations_seconds"}
    records 每筆 {"started_at", "finished_at", "status"}（R10 的結果："ok"／"failed"／"gave_up"）。
- monitoring_status(notifications) -> {"sufficient", "hits", "total", "precision", "flagged"}（R17）
- admin_summary(elder, now, reports, bowel_logs, computation_records, notifications, model_performance=None)
    -> {"model_performance", "incontinence_trend", "computation", "monitoring"}；全部可轉成 JSON；
    不含稱呼、任何編號（REQ-6-06）。model_performance 只保留 precision、recall、precision_met、recall_met、passed。

案例中的日期與次數是測試用的範例資料（fixture）。
"""

import importlib
import json
import unittest
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.config import load_settings

TAIPEI = ZoneInfo("Asia/Taipei")
CREATED = datetime(2026, 11, 1, 9, 0, tzinfo=TAIPEI)  # 第 1 天＝11/1
DAY1 = date(2026, 11, 1)
AFTER = datetime(2026, 11, 29, 8, 0, tzinfo=TAIPEI)  # 第 29 天：兩期都滿
NOT_HAD = "沒去—有排便"

try:
    admin_data = importlib.import_module("app.admin_data")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    admin_data = None


def day(n, hour=12):
    """第 n 天（從 1 起算）的某個時間。"""
    d = DAY1 + timedelta(days=n - 1)
    return datetime(d.year, d.month, d.day, hour, 0, tzinfo=TAIPEI)


def logs_per_day(counts):
    """counts[i] 是第 i+1 天的失禁次數；一半用日誌、一半用回報，兩種來源都會被 R9 計入。"""
    reports, logs = [], []
    for i, n in enumerate(counts):
        for k in range(n):
            if k % 2 == 0:
                logs.append({"unrecorded": False, "bowel_time": day(i + 1, 8 + k), "bristol": 5,
                             "incontinent": True, "submitted_at": day(i + 1, 20)})
            else:
                reports.append({"option": NOT_HAD, "notified_at": day(i + 1, 8 + k)})
    return reports, logs


def spread(total, days=14):
    """把 total 次平均分到 days 天（前面幾天多 1 次）。"""
    base, extra = divmod(total, days)
    return [base + (1 if i < extra else 0) for i in range(days)]


class AdminDataTestCase(unittest.TestCase):
    def setUp(self):
        if admin_data is None:
            self.fail("app/admin_data.py 尚未實作")

    def trend(self, baseline_total, followup_total, now=AFTER):
        reports, logs = logs_per_day(spread(baseline_total) + spread(followup_total))
        return admin_data.incontinence_trend(CREATED, now, reports, logs)


class TestReduction(AdminDataTestCase):
    def test_TC_R19_06_halved_is_met(self):
        t = self.trend(28, 14)
        self.assertEqual(t["status"], "complete")
        self.assertAlmostEqual(t["baseline_mean"], 2.0, places=12)
        self.assertAlmostEqual(t["followup_mean"], 1.0, places=12)
        self.assertAlmostEqual(t["reduction"], 0.5, places=12)
        self.assertTrue(t["target_met"])

    def test_TC_R19_07_exactly_30_percent_is_met(self):
        t = self.trend(20, 14)
        self.assertAlmostEqual(t["reduction"], 0.3, places=12)
        self.assertTrue(t["target_met"])

    def test_TC_R19_08_25_percent_is_not_met(self):
        t = self.trend(20, 15)
        self.assertAlmostEqual(t["reduction"], 0.25, places=12)
        self.assertFalse(t["target_met"])

    def test_TC_R19_09_baseline_zero_cannot_be_computed(self):
        t = self.trend(0, 3)
        self.assertEqual(t["status"], "baseline_zero")
        self.assertIsNone(t["reduction"])
        self.assertFalse(t["target_met"])
        self.assertEqual(t["baseline_mean"], 0.0)

    def test_TC_R19_11_increase_is_negative(self):
        t = self.trend(10, 14)
        self.assertAlmostEqual(t["reduction"], -0.4, places=12)
        self.assertFalse(t["target_met"])

    def test_target_from_settings(self):
        settings = load_settings()
        self.assertEqual(settings.get("incontinence.target_reduction"), 0.3)
        self.assertEqual(settings.get("incontinence.baseline_days"), 14)
        self.assertEqual(settings.get("incontinence.followup_days"), 14)


class TestPeriods(AdminDataTestCase):
    def test_TC_R19_10_day_28_is_incomplete_day_29_is_complete(self):
        last_moment_of_day_28 = day(28, 23).replace(minute=59, second=59)
        t = self.trend(28, 14, now=last_moment_of_day_28)
        self.assertEqual(t["status"], "period_incomplete")
        self.assertIsNone(t["reduction"])
        self.assertIsNone(t["baseline_mean"])
        self.assertIsNone(t["followup_mean"])
        self.assertFalse(t["target_met"])
        t = self.trend(28, 14, now=day(29, 0))
        self.assertEqual(t["status"], "complete")

    def test_daily_lists_cover_periods_up_to_today(self):
        t = self.trend(28, 14, now=day(20))
        self.assertEqual([d["date"] for d in t["baseline"]], [(DAY1 + timedelta(days=i)).isoformat() for i in range(14)])
        self.assertEqual([d["date"] for d in t["followup"]], [(DAY1 + timedelta(days=14 + i)).isoformat() for i in range(6)])
        self.assertEqual([d["count"] for d in t["baseline"]], [2] * 14)

    def test_complete_lists_have_14_days_each_including_zero_days(self):
        counts = [3] + [0] * 13 + [0] * 13 + [1]
        reports, logs = logs_per_day(counts)
        t = admin_data.incontinence_trend(CREATED, AFTER, reports, logs)
        self.assertEqual([d["count"] for d in t["baseline"]], [3] + [0] * 13)
        self.assertEqual([d["count"] for d in t["followup"]], [0] * 13 + [1])

    def test_days_follow_taipei_date_of_creation(self):
        """建立時間 UTC 11/1 17:00 ＝ 台北 11/2 01:00 → 第 1 天是 11/2。"""
        created = datetime(2026, 11, 1, 17, 0, tzinfo=ZoneInfo("UTC"))
        t = admin_data.incontinence_trend(created, AFTER, [], [])
        self.assertEqual(t["baseline"][0]["date"], "2026-11-02")


class TestComputation(AdminDataTestCase):
    def test_TC_R19_04_failures_and_durations(self):
        t0 = datetime(2026, 11, 30, 12, 0, tzinfo=TAIPEI)
        records = [
            {"started_at": t0, "finished_at": t0 + timedelta(seconds=30), "status": "ok"},
            {"started_at": t0, "finished_at": t0 + timedelta(seconds=121), "status": "failed"},
            {"started_at": t0, "finished_at": t0 + timedelta(seconds=5), "status": "gave_up"},
        ]
        self.assertEqual(
            admin_data.computation_status(records),
            {"attempts": 3, "failures": 2, "durations_seconds": [30.0, 121.0, 5.0]},
        )

    def test_TC_R19_05_exactly_2_minutes_counts_as_success(self):
        """用 R10 實際算一次：模型剛好花 2 分鐘 → R5 通過 → 計入成功。"""
        pipeline = importlib.import_module("app.rules.risk_pipeline")
        meal = datetime(2026, 11, 30, 12, 0, tzinfo=TAIPEI)
        clock_state = {"now": meal + timedelta(minutes=1)}

        def clock():
            return clock_state["now"]

        def model():
            clock_state["now"] += timedelta(minutes=2)
            return 0.0

        comp = pipeline.MealComputation(meal, clock(), model, 0.2, clock, t_high=0.3)
        started = clock()
        outcome = comp.start()
        record = {"started_at": started, "finished_at": clock(), "status": outcome.status}
        self.assertEqual(
            admin_data.computation_status([record]),
            {"attempts": 1, "failures": 0, "durations_seconds": [120.0]},
        )

    def test_no_records(self):
        self.assertEqual(admin_data.computation_status([]), {"attempts": 0, "failures": 0, "durations_seconds": []})


class TestMonitoring(AdminDataTestCase):
    def notes(self, hits, misses):
        start = datetime(2026, 11, 1, 8, 0, tzinfo=TAIPEI)
        options = ["去了且有排便"] * hits + ["去了但沒排便"] * misses
        return [{"notified_at": start + timedelta(hours=i), "report": o} for i, o in enumerate(options)]

    def test_wraps_R17(self):
        self.assertEqual(
            admin_data.monitoring_status(self.notes(9, 11)),
            {"sufficient": True, "hits": 9, "total": 20, "precision": 0.45, "flagged": True},
        )

    def test_insufficient(self):
        self.assertEqual(
            admin_data.monitoring_status(self.notes(5, 5)),
            {"sufficient": False, "hits": None, "total": None, "precision": None, "flagged": False},
        )


class TestSummary(AdminDataTestCase):
    ELDER = {"id": 1, "nickname": "阿嬤", "created_at": CREATED}
    BANNED_KEYS = {"id", "elder_id", "nickname", "name", "meal_id", "notification_id"}
    EXCLUDED = ("report_distribution", "data_quality", "通知回報分布", "資料品質")

    def summary(self, model_performance=None):
        reports, logs = logs_per_day(spread(28) + spread(14))
        t0 = datetime(2026, 11, 30, 12, 0, tzinfo=TAIPEI)
        records = [{"started_at": t0, "finished_at": t0 + timedelta(seconds=30), "status": "ok"}]
        notes = [{"notified_at": t0 + timedelta(hours=i), "report": "去了且有排便"} for i in range(20)]
        return admin_data.admin_summary(self.ELDER, AFTER, reports, logs, records, notes, model_performance)

    def keys(self, value):
        if isinstance(value, dict):
            for k, v in value.items():
                yield k
                yield from self.keys(v)
        elif isinstance(value, list):
            for v in value:
                yield from self.keys(v)

    def test_four_sections(self):
        self.assertEqual(
            set(self.summary()),
            {"model_performance", "incontinence_trend", "computation", "monitoring"},
        )

    def test_TC_R19_03_no_identifying_fields(self):
        s = self.summary()
        text = json.dumps(s, ensure_ascii=False)  # 也確認可以轉成 JSON
        self.assertNotIn("阿嬤", text)
        self.assertFalse(self.BANNED_KEYS & set(self.keys(s)))
        for word in self.EXCLUDED:
            self.assertNotIn(word, text)

    def test_model_performance_passthrough(self):
        self.assertIsNone(self.summary()["model_performance"])
        given = {"precision": 0.75, "recall": 0.82, "precision_met": True, "recall_met": True, "passed": True,
                 "tp": 1, "fp": 2, "meal_id": "E001-M00001"}
        self.assertEqual(
            self.summary(given)["model_performance"],
            {"precision": 0.75, "recall": 0.82, "precision_met": True, "recall_met": True, "passed": True},
        )


if __name__ == "__main__":
    unittest.main()
