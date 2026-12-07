"""T-63：後台四項內容的資料 API（GET /api/admin/summary）。

依據：D-039、D-067、D-068、D-090、D-094、D-101、D-105；design B5、B6；REQ-5-12、REQ-6-06。

回應（本測試同時定義）：
{
  "model_performance": null 或 {precision, recall, precision_met, recall_met, passed,
                                precision_text, recall_text, target_precision_text, target_recall_text},
  "incontinence_trend": null 或 R19 的趨勢 ＋ {baseline_mean_text, followup_mean_text, reduction_text, target_text},
  "computation": {attempts, failures, durations_seconds, max_ms_text, mean_ms_text},
  "monitoring": {sufficient, hits, total, precision, flagged, precision_text, threshold_text, window}
}
- 百分比用 R6 的 percent_text；每日平均四捨五入到小數 1 位、花費時間換成整數毫秒（一般四捨五入，D-106）。沒有值時文字為 null。
- 模型效能讀 model_dir/acceptance.json；「不計算」的計算紀錄不算一次計算。

測試用的資料是範例資料（fixture）。
"""

import http.client
import importlib
import json
import os
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

TAIPEI = ZoneInfo("Asia/Taipei")
CREATED = datetime(2026, 11, 1, 9, 0, tzinfo=TAIPEI)
NOW = datetime(2026, 11, 30, 12, 0, tzinfo=TAIPEI)  # 第 30 天：兩期都滿

server = importlib.import_module("app.server")
storage_mod = importlib.import_module("app.storage")


def day(n, hour=12):
    return CREATED.replace(hour=hour) + timedelta(days=n - 1)


class AdminApiTestCase(unittest.TestCase):
    acceptance = None
    with_elder = True

    def setUp(self):
        env = mock.patch.dict(os.environ, {"POPO_ADMIN_PIN": "0000"})  # 測試用的 PIN（D-120）
        env.start()
        self.addCleanup(env.stop)
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        root = Path(self.tmp.name)
        self.model_dir = root / "model"
        self.model_dir.mkdir()
        if self.acceptance is not None:
            (self.model_dir / "acceptance.json").write_text(json.dumps(self.acceptance), encoding="utf-8")
        self.storage = storage_mod.Storage(root / "x.db")
        if self.with_elder:
            self.storage.add_elder("阿嬤", CREATED)
        self.httpd = server.create_server("127.0.0.1", 0, static_dir=root, storage=self.storage,
                                          model_dir=self.model_dir, clock=lambda: NOW)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)
        self.tmp.cleanup()

    def call(self, method, path, payload=None, token=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        conn.request(method, path, body=None if payload is None else json.dumps(payload), headers=headers)
        resp = conn.getresponse()
        text = resp.read().decode("utf-8")
        set_cookie = resp.getheader("Set-Cookie")
        conn.close()
        return resp.status, json.loads(text), set_cookie

    def summary(self):
        _, login, _ = self.call("POST", "/api/admin/login", {"pin": "0000"})
        status, data, _ = self.call("GET", "/api/admin/summary", token=login["token"])
        self.assertEqual(status, 200)
        return data


class TestAccess(AdminApiTestCase):
    def test_requires_login(self):
        status, data, _ = self.call("GET", "/api/admin/summary")
        self.assertEqual((status, data), (401, {"error": "unauthorized"}))

    def test_no_identifying_fields(self):
        text = json.dumps(self.summary(), ensure_ascii=False)
        self.assertNotIn("阿嬤", text)
        self.assertNotIn("nickname", text)


class TestEmpty(AdminApiTestCase):
    with_elder = False

    def test_empty_system(self):
        data = self.summary()
        self.assertIsNone(data["model_performance"])
        self.assertIsNone(data["incontinence_trend"])
        self.assertEqual(data["computation"], {
            "attempts": 0, "failures": 0, "durations_seconds": [], "max_ms_text": None, "mean_ms_text": None,
        })
        self.assertEqual(data["monitoring"], {
            "sufficient": False, "hits": None, "total": None, "precision": None, "flagged": False,
            "precision_text": None, "threshold_text": "50%", "window": 20,
        })


class TestModelPerformance(AdminApiTestCase):
    acceptance = {"t_high": 0.15, "h0": 0.06, "meals": 4891, "tp": 19, "fp": 77, "fn": 290, "tn": 4505,
                  "precision": 0.19791666666666666, "recall": 0.061488673139158574,
                  "precision_met": False, "recall_met": False, "passed": False}

    def test_reads_acceptance_file(self):
        self.assertEqual(self.summary()["model_performance"], {
            "precision": 0.19791666666666666, "recall": 0.061488673139158574,
            "precision_met": False, "recall_met": False, "passed": False,
            "precision_text": "20%", "recall_text": "6%", "target_precision_text": "70%", "target_recall_text": "80%",
        })


class TestTrend(AdminApiTestCase):
    def test_complete_periods_with_texts(self):
        for n in range(1, 15):  # 基準期每天 2 次
            for h in (8, 9):
                self.storage.add_bowel_log({"unrecorded": False, "bowel_time": day(n, h), "bristol": 5,
                                            "incontinent": True}, day(n, 20))
        for n in range(15, 29):  # 追蹤期每天 1 次
            self.storage.add_bowel_log({"unrecorded": False, "bowel_time": day(n, 8), "bristol": 5,
                                        "incontinent": True}, day(n, 20))
        trend = self.summary()["incontinence_trend"]
        self.assertEqual(trend["status"], "complete")
        self.assertEqual(len(trend["baseline"]), 14)
        self.assertEqual(len(trend["followup"]), 14)
        self.assertEqual(trend["baseline_mean_text"], "2.0")
        self.assertEqual(trend["followup_mean_text"], "1.0")
        self.assertEqual(trend["reduction_text"], "50%")
        self.assertEqual(trend["target_text"], "30%")
        self.assertTrue(trend["target_met"])

    def test_reports_count_and_zero_baseline(self):
        n = self.storage.add_notification(day(20, 8), day(20, 9))
        self.storage.add_report(n, "沒去—有排便", day(20, 10))
        trend = self.summary()["incontinence_trend"]
        self.assertEqual(trend["status"], "baseline_zero")
        self.assertEqual(sum(d["count"] for d in trend["followup"]), 1)
        self.assertIsNone(trend["reduction_text"])
        self.assertEqual(trend["baseline_mean_text"], "0.0")


class TestComputation(AdminApiTestCase):
    def test_counts_and_seconds(self):
        rid = self.storage.add_diet_record({"meal_time": NOW, "fiber": "多", "fat": "少", "stimulant": "少",
                                            "water_ml": 200, "confirmed_over_limit": False}, None, NOW)
        base = {"diet_record_id": rid, "probability": None, "level": None, "window_start": None,
                "window_end": None, "notification_id": None, "message": None}
        for seconds, status in ((0.0025, "ok"), (0.0005, "failed"), (0, "not_computed")):
            self.storage.add_computation({**base, "started_at": NOW, "finished_at": NOW + timedelta(seconds=seconds),
                                          "status": status})
        self.assertEqual(self.summary()["computation"], {
            "attempts": 2, "failures": 1, "durations_seconds": [0.0025, 0.0005],
            "max_ms_text": "3", "mean_ms_text": "2",  # 整數毫秒、一般四捨五入：2.5→3、1.5→2（D-106）
        })


class TestMonitoring(AdminApiTestCase):
    def test_low_precision_is_flagged(self):
        for i in range(20):
            n = self.storage.add_notification(NOW - timedelta(hours=40 - i), NOW - timedelta(hours=40 - i))
            self.storage.add_report(n, "去了且有排便" if i < 9 else "去了但沒排便", NOW)
        monitoring = self.summary()["monitoring"]
        self.assertEqual(monitoring["precision_text"], "45%")
        self.assertTrue(monitoring["flagged"])
        self.assertEqual((monitoring["hits"], monitoring["total"], monitoring["window"]), (9, 20, 20))


if __name__ == "__main__":
    unittest.main()
