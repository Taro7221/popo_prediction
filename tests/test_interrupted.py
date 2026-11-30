"""T-74：計算中斷的飲食紀錄；伺服器非預期錯誤（D-109；T-71 發現的問題）。

本測試同時定義的介面：
- R10（app/rules/risk_pipeline.py）新增：
    MealComputation.interrupted(meal_time, submitted_at, model, h0, clock, t_high) -> MealComputation
        飲食紀錄已存、卻沒有任何計算紀錄時還原狀態：
        送出時間 ≥ 進食時間＋30 分鐘 → status＝"not_computed"；其他 → status＝"failed"，retries_used＝0。
- R20（app/server.py）：處理 API 時發生非預期錯誤 → 500 {"error": "server_error"}，錯誤記到 log；之後照常服務。
    log 的錯誤追蹤分行顯示，每一行中換行以外的控制字元仍轉成「反斜線、x、兩位十六進位」（D-110）。

「計算中斷」的狀態以直接寫入資料庫（只存飲食紀錄、不存計算紀錄）來模擬。
時間、模型（固定種子的未訓練網路）都是範例資料（fixture）。
"""

import contextlib
import http.client
import io
import json
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import torch

from app import server, storage as storage_mod
from app.model import deepsurv
from app.rules import risk_pipeline as pipeline

TAIPEI = ZoneInfo("Asia/Taipei")
MEAL = datetime(2026, 11, 30, 12, 0, tzinfo=TAIPEI)


def at(minutes=0, seconds=0):
    return MEAL + timedelta(minutes=minutes, seconds=seconds)


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


def failing_model():
    raise RuntimeError("模型失敗（測試替身）")


# ---------------------------------------------------------------- R10 規則
class TestInterruptedRule(unittest.TestCase):
    def make(self, submitted_at, now, model=failing_model):
        clock = Clock(now)
        return pipeline.MealComputation.interrupted(MEAL, submitted_at, model, 1.0, clock, 0.15), clock

    def test_on_time_is_failed_with_no_retries_used(self):
        c, _ = self.make(at(1), at(5))
        self.assertEqual(c.status, pipeline.FAILED)
        self.assertEqual(c.retries_used, 0)
        self.assertTrue(c.can_retry(at(5)))

    def test_late_entry_is_not_computed(self):
        """送出時間剛好是進食＋30 分鐘 → 不計算（D-049、D-091）。"""
        c, _ = self.make(at(30), at(31))
        self.assertEqual(c.status, pipeline.NOT_COMPUTED)
        self.assertFalse(c.can_retry(at(31)))

    def test_just_before_late_limit_is_failed(self):
        c, _ = self.make(at(29, 59), at(29, 59))
        self.assertEqual(c.status, pipeline.FAILED)
        self.assertTrue(c.can_retry(at(29, 59)))

    def test_no_retry_at_window_end(self):
        c, _ = self.make(at(1), at(30))
        self.assertFalse(c.can_retry(at(30)))  # D-091：剛好 30 分鐘不計算

    def test_three_retries_then_gave_up(self):
        """中斷的那一次算第一次計算；之後最多重試 3 次（D-053）。"""
        c, clock = self.make(at(1), at(2))
        statuses = []
        for minute in (2, 3, 4):
            clock.now = at(minute)
            statuses.append(c.retry().status)
        self.assertEqual(statuses, [pipeline.FAILED, pipeline.FAILED, pipeline.GAVE_UP])
        self.assertFalse(c.can_retry(at(5)))

    def test_retry_can_succeed(self):
        torch.manual_seed(0)
        model = deepsurv.DeepSurv()
        c, clock = self.make(at(1), at(2), model=lambda: deepsurv.predict(model, [0.0] * deepsurv.N_FEATURES))
        outcome = c.retry()
        self.assertEqual(outcome.status, pipeline.OK)
        self.assertEqual(outcome.window_start, MEAL)  # 時窗仍從進食時間起算（D-053）


# ---------------------------------------------------------------- API
class ServerTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        root = Path(self.tmp.name)
        model_dir = root / "model"
        torch.manual_seed(0)
        deepsurv.save_model(model_dir, deepsurv.DeepSurv(), 5.0)  # 機率接近 1 → 高風險
        self.clock = Clock(at(1))
        self.storage = storage_mod.Storage(root / "x.db")
        self.storage.add_elder("阿嬤", at(-60 * 24))
        self.httpd = server.create_server("127.0.0.1", 0, static_dir=root, storage=self.storage,
                                          model_dir=model_dir, clock=self.clock)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)
        self.tmp.cleanup()

    def call(self, method, path, payload=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        conn.request(method, path, body=data, headers={"Content-Type": "application/json"} if data else {})
        resp = conn.getresponse()
        text = resp.read().decode("utf-8")
        conn.close()
        return resp.status, (json.loads(text) if text else None)

    def interrupted_record(self, submitted_at):
        """只存飲食紀錄、沒有計算紀錄（模擬伺服器在兩次寫入之間中斷）。"""
        entry = {"meal_time": MEAL, "fiber": "多", "fat": "適中", "stimulant": "少", "water_ml": 250,
                 "confirmed_over_limit": False}
        return self.storage.add_diet_record(entry, None, submitted_at)


class TestInterruptedApi(ServerTestCase):
    def test_current_shows_unavailable_with_retry(self):
        rid = self.interrupted_record(at(1))
        self.clock.now = at(5)
        status, data = self.call("GET", "/api/risk/current")
        self.assertEqual(status, 200)
        self.assertEqual((data["state"], data["record_id"]), ("failed", rid))
        risk = data["risk"]
        self.assertEqual(risk["status"], "failed")
        self.assertEqual(risk["message"], "目前無法計算")  # D-028
        self.assertTrue(risk["retry_available"])
        self.assertIsNone(risk["probability"])
        self.assertIsNone(risk["notification"])
        self.assertEqual(self.storage.list_computations(rid), [])  # 不補寫計算紀錄

    def test_retry_computes_normally(self):
        rid = self.interrupted_record(at(1))
        self.clock.now = at(6)
        status, data = self.call("POST", "/api/risk/retry")
        self.assertEqual(status, 200)
        risk = data["risk"]
        self.assertEqual((risk["status"], risk["level"]), ("ok", "高"))
        self.assertEqual(risk["window_start"], MEAL.isoformat())
        self.assertIsNotNone(risk["notification"])
        self.assertEqual(len(self.storage.list_computations(rid)), 1)
        _, current = self.call("GET", "/api/risk/current")
        self.assertEqual(current["state"], "ok")

    def test_no_retry_at_window_end(self):
        self.interrupted_record(at(1))
        self.clock.now = at(30)
        _, data = self.call("GET", "/api/risk/current")
        self.assertEqual(data["state"], "failed")
        self.assertFalse(data["risk"]["retry_available"])
        self.assertEqual(self.call("POST", "/api/risk/retry"), (409, {"error": "retry_not_allowed"}))

    def test_late_entry_is_not_computed(self):
        self.interrupted_record(at(30))
        self.clock.now = at(31)
        _, data = self.call("GET", "/api/risk/current")
        self.assertEqual((data["state"], data["risk"]["status"]), ("not_computed", "not_computed"))
        self.assertFalse(data["risk"]["retry_available"])
        self.assertEqual(self.call("POST", "/api/risk/retry"), (409, {"error": "retry_not_allowed"}))


class TestUnexpectedError(ServerTestCase):
    def break_storage(self, name):
        def boom(*args, **kwargs):
            raise RuntimeError("非預期錯誤（測試替身）")

        setattr(self.storage, name, boom)

    def test_get_returns_500_and_server_keeps_running(self):
        self.break_storage("list_diet_records")
        status, data = self.call("GET", "/api/risk/current")
        self.assertEqual((status, data), (500, {"error": "server_error"}))
        self.assertEqual(self.call("GET", "/api/elder")[0], 200)  # 之後照常服務

    def test_post_returns_500(self):
        self.break_storage("add_bowel_log")
        status, data = self.call("POST", "/api/bowel-logs", {
            "unrecorded": False, "bowel_time": at(0).isoformat(), "bristol": 4, "incontinent": False,
        })
        self.assertEqual((status, data), (500, {"error": "server_error"}))
        self.assertEqual(self.call("GET", "/api/bowel-logs")[0], 200)

    def test_log_is_multiline(self):
        """D-110：錯誤追蹤分行顯示，不再把換行顯示成 \\x0a。"""
        self.break_storage("list_diet_records")
        buffer = io.StringIO()
        with contextlib.redirect_stderr(buffer):
            status, _ = self.call("GET", "/api/risk/current")
        self.assertEqual(status, 500)
        lines = buffer.getvalue().splitlines()
        header = [line for line in lines if "非預期錯誤：GET /api/risk/current" in line]
        self.assertEqual(len(header), 1)
        start = lines.index(header[0])
        self.assertEqual(lines[start + 1], "Traceback (most recent call last):")
        self.assertIn("RuntimeError: 非預期錯誤（測試替身）", lines)
        self.assertNotIn("\\x0a", buffer.getvalue())

    def test_log_escapes_other_control_characters(self):
        """錯誤訊息中的控制字元（換行以外）仍轉成 \\x..，避免偽造 log 行。"""
        def boom(*args, **kwargs):
            raise RuntimeError("假的\r第二行")

        self.storage.list_diet_records = boom
        buffer = io.StringIO()
        with contextlib.redirect_stderr(buffer):
            self.call("GET", "/api/risk/current")
        self.assertIn("RuntimeError: 假的\\x0d第二行", buffer.getvalue().splitlines())


if __name__ == "__main__":
    unittest.main()
