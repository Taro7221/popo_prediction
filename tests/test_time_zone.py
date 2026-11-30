"""T-60 前置：伺服器把收到的時間換算成台北時間再存、再回傳（D-104）。

同一個時刻、不同時區的寫法（例如 UTC 的 Z）送進來，回傳時一律是 +08:00。
"""

import http.client
import importlib
import json
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

TAIPEI = ZoneInfo("Asia/Taipei")
NOW = datetime(2026, 11, 30, 12, 0, tzinfo=TAIPEI)

server = importlib.import_module("app.server")
storage_mod = importlib.import_module("app.storage")


class TestTaipeiTime(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        root = Path(self.tmp.name)
        self.storage = storage_mod.Storage(root / "x.db")
        self.storage.add_elder("阿嬤", NOW - timedelta(days=1))
        self.httpd = server.create_server("127.0.0.1", 0, static_dir=root, storage=self.storage,
                                          model_dir=root / "no_model", clock=lambda: NOW)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)
        self.tmp.cleanup()

    def call(self, method, path, payload=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        conn.request(method, path, body=None if payload is None else json.dumps(payload),
                     headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        data = json.loads(resp.read().decode("utf-8"))
        conn.close()
        return resp.status, data

    def test_bowel_log_time_in_utc_comes_back_in_taipei(self):
        status, _ = self.call("POST", "/api/bowel-logs", {"unrecorded": False, "bowel_time": "2026-11-30T03:50:00Z",
                                                          "bristol": 4, "incontinent": False})
        self.assertEqual(status, 201)
        _, data = self.call("GET", "/api/bowel-logs")
        self.assertEqual(data["items"][0]["bowel_time"], "2026-11-30T11:50:00+08:00")

    def test_meal_time_in_utc_comes_back_in_taipei(self):
        status, data = self.call("POST", "/api/diet-records", {"meal_time": "2026-11-30T03:50:00.000Z", "fiber": "多",
                                                               "fat": "少", "stimulant": "少", "water_ml": 200})
        self.assertEqual(status, 201)
        self.assertIsNone(data["risk"]["window_start"])  # 沒有模型 → 失敗，沒有時窗
        record = self.storage.list_diet_records()[0]
        self.assertEqual(record["meal_time"].isoformat(), "2026-11-30T11:50:00+08:00")


if __name__ == "__main__":
    unittest.main()
