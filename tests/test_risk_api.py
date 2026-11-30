"""T-45：飲食紀錄與風險 API（app/server.py、app/storage.py、app/rules/risk_pipeline.py）。

對應案例：test-cases.md 第 11.5c 節 TC-API-01～TC-API-16。
依據：D-008、D-028、D-048、D-053、D-077、D-087、D-091、D-092、D-097、D-099、D-101；design B1、B2。

本測試同時定義的介面：
- R11（app/storage.py）新增：
    .add_diet_record(entry, water_imputed_ml, submitted_at) -> int
        entry：{meal_time, fiber, fat, stimulant, water_ml（可 None）, confirmed_over_limit}
    .list_diet_records() -> [{id, meal_time, fiber, fat, stimulant, water_ml, water_imputed_ml,
                              confirmed_over_limit, submitted_at}]（依新增順序）
    .add_computation(record) -> int；record：{diet_record_id, started_at, finished_at, status, probability,
                              level, window_start, window_end, notification_id, message}
    .list_computations(diet_record_id=None) -> [{id, 以上欄位}]（依新增順序）
- R10（app/rules/risk_pipeline.py）新增：
    MealComputation.resume(meal_time, submitted_at, model, h0, clock, t_high, status, retries_used)
        依資料庫的紀錄還原狀態（已經 start 過）。
- R20（app/server.py）：create_server(host, port, static_dir=None, storage=None, model_dir=None, clock=None)
    storage 省略時用 data/popo.db（第一次用到時才開啟）；model_dir 省略時用設定檔 storage.model_dir，
    沒有模型檔時計算一律失敗；clock 省略時用 Asia/Taipei 的現在時間。

測試用的模型（固定種子的未訓練網路）、H0、時間都是範例資料（fixture）。
"""

import http.client
import importlib
import json
import sqlite3
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import torch

from app.config import load_settings

TAIPEI = ZoneInfo("Asia/Taipei")
MEAL = datetime(2026, 11, 30, 12, 0, tzinfo=TAIPEI)
HIGH_H0 = 5.0  # 機率接近 1 → 高風險
LOW_H0 = 1e-6  # 機率接近 0 → 低風險

server = importlib.import_module("app.server")
storage_mod = importlib.import_module("app.storage")
pipeline = importlib.import_module("app.rules.risk_pipeline")
deepsurv = importlib.import_module("app.model.deepsurv")
probability = importlib.import_module("app.rules.probability")
notification = importlib.import_module("app.rules.notification")
risk_level = importlib.import_module("app.rules.risk_level")


def at(minutes=0, seconds=0):
    return MEAL + timedelta(minutes=minutes, seconds=seconds)


def iso(t):
    return t.isoformat()


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


def make_model_dir(root: Path, h0: float) -> Path:
    path = root / f"model_{h0}"
    torch.manual_seed(0)
    deepsurv.save_model(path, deepsurv.DeepSurv(), h0)
    return path


def body(**changes):
    b = {"meal_time": iso(at(0)), "fiber": "多", "fat": "適中", "stimulant": "少", "water_ml": 250}
    b.update(changes)
    return b


class Running:
    def __init__(self, db_path, model_dir, clock):
        self.storage = storage_mod.Storage(db_path)
        self.httpd = server.create_server(
            "127.0.0.1", 0, static_dir=db_path.parent, storage=self.storage, model_dir=model_dir, clock=clock
        )
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def call(self, method, path, payload=None, raw=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        data = raw if raw is not None else (None if payload is None else json.dumps(payload).encode("utf-8"))
        headers = {"Content-Type": "application/json"} if data is not None else {}
        conn.request(method, path, body=data, headers=headers)
        resp = conn.getresponse()
        text = resp.read().decode("utf-8")
        conn.close()
        return resp.status, (json.loads(text) if text else None)

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)


class ApiTestCase(unittest.TestCase):
    h0 = HIGH_H0
    with_model = True
    with_elder = True

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        root = Path(self.tmp.name)
        self.db_path = root / "test.db"
        self.model_dir = make_model_dir(root, self.h0) if self.with_model else root / "no_model"
        self.clock = Clock(at(1))
        self.app = Running(self.db_path, self.model_dir, self.clock)
        if self.with_elder:
            self.app.storage.add_elder("阿嬤", at(-60 * 24))

    def tearDown(self):
        self.app.stop()
        self.tmp.cleanup()

    def post_record(self, **changes):
        return self.app.call("POST", "/api/diet-records", body(**changes))

    def retry(self):
        return self.app.call("POST", "/api/risk/retry")

    def current(self):
        return self.app.call("GET", "/api/risk/current")

    def restart(self):
        self.app.stop()
        self.app = Running(self.db_path, self.model_dir, self.clock)

    def expected_probability(self, meal_time, water, fiber="多", fat="適中", stimulant="少"):
        model, h0 = deepsurv.load_model(self.model_dir)
        r = deepsurv.predict(model, deepsurv.encode_features(meal_time, fiber, fat, stimulant, water))
        return probability.event_probability(h0, r)


# ---------------------------------------------------------------- 新增飲食紀錄
class TestCreate(ApiTestCase):
    def test_TC_API_01_complete_record(self):
        status, data = self.post_record()
        self.assertEqual(status, 201)
        risk = data["risk"]
        p = self.expected_probability(at(0), 250)
        self.assertEqual(risk["status"], "ok")
        self.assertAlmostEqual(risk["probability"], p, places=12)
        self.assertEqual(risk["percent_text"], risk_level.percent_text(p))
        self.assertEqual(risk["level"], risk_level.risk_level(p))
        self.assertEqual(risk["window_start"], iso(at(0)))
        self.assertEqual(risk["window_end"], iso(at(30)))
        self.assertIsNone(risk["message"])
        self.assertFalse(risk["retry_available"])

        records = self.app.storage.list_diet_records()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["id"], data["record_id"])
        self.assertEqual(records[0]["water_ml"], 250)
        self.assertIsNone(records[0]["water_imputed_ml"])
        self.assertEqual(records[0]["submitted_at"], at(1))
        comps = self.app.storage.list_computations(data["record_id"])
        self.assertEqual(len(comps), 1)
        self.assertEqual(comps[0]["status"], "ok")
        self.assertAlmostEqual(comps[0]["probability"], p, places=12)

    def test_TC_API_02_blank_water_uses_W0_then_average(self):
        status, data = self.post_record(water_ml=None)
        self.assertEqual(status, 201)
        first = self.app.storage.list_diet_records()[0]
        self.assertIsNone(first["water_ml"])  # 原始輸入不變（design B2）
        self.assertEqual(first["water_imputed_ml"], 500)  # W0＝1,500 ÷ 3（D-097）
        self.assertAlmostEqual(data["risk"]["probability"], self.expected_probability(at(0), 500), places=12)

        self.clock.now = at(60 * 5)
        self.post_record(meal_time=iso(at(60 * 4)), water_ml=300)
        self.clock.now = at(60 * 9)
        self.post_record(meal_time=iso(at(60 * 8)), water_ml=None)
        third = self.app.storage.list_diet_records()[2]
        self.assertEqual(third["water_imputed_ml"], 300)  # 補過的值不納入平均（D-046）

    def test_TC_API_03_validation_errors_store_nothing(self):
        b = body(stimulant="高")
        del b["fat"]
        status, data = self.app.call("POST", "/api/diet-records", b)
        self.assertEqual(status, 422)
        self.assertEqual(data["error"], "validation")
        self.assertEqual(data["missing_fields"], ["fat"])
        self.assertEqual(data["invalid_fields"], ["stimulant"])
        self.assertFalse(data["needs_confirmation"])
        self.assertEqual(self.app.storage.list_diet_records(), [])
        self.assertEqual(self.app.storage.list_computations(), [])

    def test_TC_API_04_over_limit_needs_confirmation(self):
        status, data = self.post_record(water_ml=2001)
        self.assertEqual(status, 422)
        self.assertTrue(data["needs_confirmation"])
        self.assertEqual(data["invalid_fields"], [])
        status, _ = self.post_record(water_ml=2001, confirmed_over_limit=True)
        self.assertEqual(status, 201)
        self.assertTrue(self.app.storage.list_diet_records()[0]["confirmed_over_limit"])

    def test_TC_API_06_malformed(self):
        status, data = self.app.call("POST", "/api/diet-records", raw=b"not json")
        self.assertEqual((status, data), (400, {"error": "bad_request"}))
        status, data = self.app.call("POST", "/api/diet-records", ["x"])
        self.assertEqual((status, data), (400, {"error": "bad_request"}))
        for bad in ("12:20", "2026-11-30T12:00:00", "not a time"):
            with self.subTest(meal_time=bad):
                status, data = self.post_record(meal_time=bad)
                self.assertEqual(status, 422)
                self.assertIn("meal_time", data["invalid_fields"])

    def test_TC_API_07_exactly_30_minutes_late_is_not_computed(self):
        self.clock.now = at(30)
        status, data = self.post_record()
        self.assertEqual(status, 201)
        self.assertEqual(data["risk"]["status"], "not_computed")
        self.assertIsNone(data["risk"]["notification"])
        self.assertIsNone(data["risk"]["probability"])
        self.assertEqual(self.app.storage.list_computations()[0]["status"], "not_computed")
        self.assertEqual(self.app.storage.list_notifications(), [])

    def test_TC_API_15_device_time_is_ignored(self):
        status, data = self.post_record(meal_time=iso(at(5)), submitted_at=iso(at(10)))
        self.assertEqual(status, 422)
        self.assertIn("meal_time", data["invalid_fields"])
        status, _ = self.post_record(meal_time=iso(at(0)), submitted_at=iso(at(-10)))
        self.assertEqual(status, 201)
        self.assertEqual(self.app.storage.list_diet_records()[0]["submitted_at"], at(1))


class TestNoElder(ApiTestCase):
    with_elder = False

    def test_TC_API_05_no_elder(self):
        status, data = self.post_record()
        self.assertEqual((status, data), (409, {"error": "no_elder"}))


# ---------------------------------------------------------------- 通知
class TestNotification(ApiTestCase):
    def test_TC_API_08_high_risk_creates_then_reuses_notification(self):
        status, data = self.post_record()
        risk = data["risk"]
        self.assertEqual(risk["level"], "高")
        note = risk["notification"]
        self.assertIsNotNone(note)
        expected = [iso(t) for t in notification.scheduled_times(at(1), at(0))]
        self.assertEqual(note["scheduled_times"], expected)
        stored = self.app.storage.list_notifications()
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0]["id"], note["id"])
        self.assertEqual(stored[0]["first_notified_at"], at(1))
        self.assertEqual(self.app.storage.list_computations()[0]["notification_id"], note["id"])

        self.clock.now = at(4)  # 第一次通知後 3 分鐘，仍在進行中（D-077）
        _, second = self.post_record(meal_time=iso(at(3)))
        self.assertEqual(second["risk"]["notification"]["id"], note["id"])
        self.assertEqual(len(self.app.storage.list_notifications()), 1)


class TestLowRisk(ApiTestCase):
    h0 = LOW_H0

    def test_TC_API_09_low_risk_no_notification(self):
        _, data = self.post_record()
        self.assertEqual(data["risk"]["level"], "低")
        self.assertIsNone(data["risk"]["notification"])
        self.assertEqual(self.app.storage.list_notifications(), [])


# ---------------------------------------------------------------- 沒有模型與重算
class TestNoModel(ApiTestCase):
    with_model = False

    def test_TC_API_10_missing_model_fails_but_saves(self):
        status, data = self.post_record()
        self.assertEqual(status, 201)
        risk = data["risk"]
        self.assertEqual(risk["status"], "failed")
        self.assertEqual(risk["message"], "目前無法計算")
        self.assertTrue(risk["retry_available"])
        self.assertIsNone(risk["probability"])
        self.assertIsNone(risk["notification"])
        self.assertEqual(len(self.app.storage.list_diet_records()), 1)
        self.assertEqual(self.app.storage.list_computations()[0]["status"], "failed")

    def test_TC_API_11_three_retries_then_gave_up(self):
        self.post_record()
        for minute, expected in ((5, "failed"), (8, "failed"), (11, "gave_up")):
            self.clock.now = at(minute)
            status, data = self.retry()
            self.assertEqual(status, 200)
            self.assertEqual(data["risk"]["status"], expected)
        self.assertEqual(data["risk"]["message"], "請改用原本的照顧方式")
        self.assertFalse(data["risk"]["retry_available"])
        self.clock.now = at(12)
        self.assertEqual(self.retry(), (409, {"error": "retry_not_allowed"}))
        self.assertEqual(len(self.app.storage.list_computations()), 4)

    def test_TC_API_12_retry_after_window_is_rejected(self):
        self.post_record()
        self.clock.now = at(30)
        self.assertEqual(self.retry(), (409, {"error": "retry_not_allowed"}))
        self.assertEqual(len(self.app.storage.list_computations()), 1)

    def test_TC_API_13_retry_count_survives_restart(self):
        self.post_record()
        for minute in (5, 8):
            self.clock.now = at(minute)
            self.retry()
        self.restart()
        self.clock.now = at(11)
        status, data = self.retry()
        self.assertEqual(status, 200)
        self.assertEqual(data["risk"]["status"], "gave_up")
        _, now = self.current()
        self.assertEqual(now["state"], "gave_up")


class TestRetryRejected(ApiTestCase):
    def test_TC_API_12_no_record_or_latest_ok(self):
        self.assertEqual(self.retry(), (409, {"error": "retry_not_allowed"}))
        self.post_record()
        self.clock.now = at(5)
        self.assertEqual(self.retry(), (409, {"error": "retry_not_allowed"}))


# ---------------------------------------------------------------- 目前風險
class TestCurrent(ApiTestCase):
    def test_TC_API_14_current_risk(self):
        self.assertEqual(self.current(), (200, {"state": "no_diet_record", "risk": None}))
        _, created = self.post_record()
        status, data = self.current()
        self.assertEqual(status, 200)
        self.assertEqual(data["state"], "ok")
        self.assertEqual(data["record_id"], created["record_id"])
        self.assertEqual(data["risk"]["probability"], created["risk"]["probability"])
        self.assertEqual(data["risk"]["notification"], created["risk"]["notification"])

    def test_current_shows_latest_record(self):
        self.post_record()
        self.clock.now = at(60 * 5)
        _, second = self.post_record(meal_time=iso(at(60 * 4)))
        _, data = self.current()
        self.assertEqual(data["record_id"], second["record_id"])

    def test_current_after_restart(self):
        _, created = self.post_record()
        self.restart()
        _, data = self.current()
        self.assertEqual(data["record_id"], created["record_id"])
        self.assertEqual(data["state"], "ok")


# ---------------------------------------------------------------- 資料表與 R10 還原
class TestStorageAndResume(unittest.TestCase):
    def test_TC_API_16_new_tables_are_append_only(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            path = Path(tmp) / "x.db"
            s = storage_mod.Storage(path)
            s.add_elder("阿嬤", at(-10))
            rid = s.add_diet_record(
                {"meal_time": at(0), "fiber": "多", "fat": "適中", "stimulant": "少", "water_ml": None,
                 "confirmed_over_limit": False}, 500, at(1))
            s.add_computation({"diet_record_id": rid, "started_at": at(1), "finished_at": at(1), "status": "failed",
                               "probability": None, "level": None, "window_start": None, "window_end": None,
                               "notification_id": None, "message": "目前無法計算"})
            conn = sqlite3.connect(path)
            try:
                for table in ("diet_records", "computations"):
                    for sql in (f"UPDATE {table} SET id = id", f"DELETE FROM {table}"):
                        with self.subTest(sql=sql), self.assertRaises(sqlite3.DatabaseError):
                            with conn:
                                conn.execute(sql)
            finally:
                conn.close()
            names = [n for n in dir(storage_mod.Storage) if not n.startswith("_")]
            for prefix in ("update", "delete", "remove", "edit", "modify", "set_", "clear"):
                self.assertEqual([n for n in names if n.startswith(prefix)], [])

    def test_diet_record_needs_an_elder(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            s = storage_mod.Storage(Path(tmp) / "x.db")
            with self.assertRaises(storage_mod.NoElderError):
                s.add_diet_record({"meal_time": at(0), "fiber": "多", "fat": "適中", "stimulant": "少",
                                   "water_ml": 250, "confirmed_over_limit": False}, None, at(1))

    def test_resume_restores_retry_state(self):
        clock = Clock(at(10))

        def broken():
            raise RuntimeError("x")

        comp = pipeline.MealComputation.resume(at(0), at(1), broken, 0.1, clock, 0.3, "failed", 2)
        self.assertTrue(comp.can_retry(at(10)))
        self.assertEqual(comp.retry().status, "gave_up")
        self.assertFalse(comp.can_retry(at(11)))
        done = pipeline.MealComputation.resume(at(0), at(1), broken, 0.1, clock, 0.3, "ok", 0)
        self.assertFalse(done.can_retry(at(10)))
        with self.assertRaises(RuntimeError):
            done.start()

    def test_t_high_from_settings(self):
        self.assertEqual(load_settings().get("risk.t_high"), 0.15376342145405156)


if __name__ == "__main__":
    unittest.main()
