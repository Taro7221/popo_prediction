"""T-71：範例情境整合測試（真的伺服器＋資料庫＋模型，經由 HTTP API）。

對應案例：test-cases.md TC-000（阿公的午餐）、TC-R10-08（模型失敗期間其他功能照常）；
NFR-01（瀏覽器可使用 FR-01～FR-07，D-082）的伺服器端部分：前端程式呼叫的每個 API 都存在。
前端畫面接上真的伺服器的部分在 frontend/tests/e2e.test.ts。

TC-000 的「模型輸出固定為高風險」：用固定種子的未訓練網路＋很大的 H0，機率接近 1（與 test_risk_api 相同的替身）。
TC-000 的「12:01 顯示結果與第一次通知」：測試時鐘在伺服器收到飲食紀錄時是 12:01，
代表 12:00 進食、12:01 算完（計算花費的時間不是本案例要驗證的，D-009 由 TC-R10 系列驗證）。
D-121、D-123：風險改為「從現在起 30 分鐘」，12:01 送出時時窗＝12:01～12:31；模型替身為 38 個特徵。
時間、稱呼、飲水量都是範例資料（fixture）。
"""

import http.client
import json
import os
import re
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

import torch

from app import server, storage as storage_mod
from app.model import deepsurv
from app.rules.report_label import training_label
from devtools.evaluate import evaluate

ROOT = Path(__file__).resolve().parent.parent
TAIPEI = ZoneInfo("Asia/Taipei")
TODAY = datetime(2026, 11, 30, tzinfo=TAIPEI)


def at(hhmm: str, day: datetime = TODAY) -> datetime:
    hh, mm = hhmm.split(":")
    return day.replace(hour=int(hh), minute=int(mm))


YESTERDAY = TODAY - timedelta(days=1)


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


class IntegrationTestCase(unittest.TestCase):
    with_model = True

    def setUp(self):
        env = mock.patch.dict(os.environ, {"POPO_ADMIN_PIN": "0000"})  # 測試用的 PIN（D-120）
        env.start()
        self.addCleanup(env.stop)
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        root = Path(self.tmp.name)
        model_dir = root / "model"
        if self.with_model:
            torch.manual_seed(0)
            deepsurv.save_model(model_dir, deepsurv.DeepSurv(deepsurv.N_NOW_FEATURES), 5.0)  # 機率接近 1 → 高風險
        self.clock = Clock(at("07:00", YESTERDAY))
        self.storage = storage_mod.Storage(root / "x.db")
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
        conn = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=30)
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        conn.request(method, path, body=data, headers={"Content-Type": "application/json"} if data else {})
        resp = conn.getresponse()
        text = resp.read().decode("utf-8")
        conn.close()
        return resp.status, (json.loads(text) if text else None)

    def call_at(self, hhmm, method, path, payload=None, day=TODAY):
        self.clock.now = at(hhmm, day)
        return self.call(method, path, payload)

    def prepare(self):
        """前置資料：長者、昨天兩筆飲食紀錄（200、300 毫升）、今天 08:00 失禁一次。"""
        self.assertEqual(self.call_at("07:00", "POST", "/api/elder", {"nickname": "阿公"}, YESTERDAY)[0], 201)
        for hhmm, water in (("08:00", 200), ("18:00", 300)):  # 經由 API 新增，每筆都有自己的計算紀錄
            status, _ = self.call_at(hhmm, "POST", "/api/diet-records", {
                "meal_time": at(hhmm, YESTERDAY).isoformat(), "fiber": "適中", "fat": "適中", "stimulant": "少",
                "water_ml": water,
            }, YESTERDAY)
            self.assertEqual(status, 201)
        status, _ = self.call_at("08:05", "POST", "/api/bowel-logs", {
            "unrecorded": False, "bowel_time": at("08:00").isoformat(), "bristol": 6, "incontinent": True,
        })
        self.assertEqual(status, 201)


# ---------------------------------------------------------------- TC-000
class TestTC000(IntegrationTestCase):
    def test_TC_000_grandpa_lunch(self):
        self.prepare()

        # 12:00 進食；飲水量留空（步驟 1）；12:01 算完（步驟 3～5）
        status, data = self.call_at("12:01", "POST", "/api/diet-records", {
            "meal_time": at("12:00").isoformat(), "fiber": "多", "fat": "適中", "stimulant": "少", "water_ml": None,
        })
        self.assertEqual(status, 201)
        record = self.storage.list_diet_records()[-1]
        self.assertIsNone(record["water_ml"])  # 原始輸入仍是留空（design B2）
        self.assertEqual(record["water_imputed_ml"], 250)  # 步驟 2：(200＋300)÷2
        risk = data["risk"]
        self.assertEqual((risk["status"], risk["level"]), ("ok", "高"))
        self.assertEqual(risk["window_start"], at("12:01").isoformat())  # 步驟 5（D-121：從現在起算）
        self.assertEqual(risk["window_end"], at("12:31").isoformat())
        self.assertEqual(len(self.storage.list_computations(record["id"])), 1)  # 步驟 3：計算 1 次

        # 步驟 6：第一次通知 12:01，再提醒 12:06、12:11
        scheduled = [at(t).isoformat() for t in ("12:01", "12:06", "12:11")]
        self.assertEqual(risk["notification"]["scheduled_times"], scheduled)
        _, current = self.call_at("12:06", "GET", "/api/notifications/current")
        note = current["notification"]
        self.assertEqual(note["shown_times"], scheduled)
        self.assertIsNone(note["acknowledged_at"])

        # 步驟 7：12:07 按「知道了」→ 12:11 不再提醒，共出現 2 次
        status, _ = self.call_at("12:07", "POST", f"/api/notifications/{note['id']}/acknowledge")
        self.assertEqual(status, 201)
        _, current = self.call_at("12:12", "GET", "/api/notifications/current")
        self.assertEqual(current["notification"]["shown_times"], scheduled[:2])

        # 步驟 8～9：12:40 回報「沒去—有排便」→ 標籤＝有排便；排便日誌不新增
        status, _ = self.call_at("12:40", "POST", f"/api/notifications/{note['id']}/report", {"option": "沒去—有排便"})
        self.assertEqual(status, 201)
        option = self.storage.get_report(note["id"])["option"]
        self.assertIs(training_label(option), True)
        _, logs = self.call_at("12:41", "GET", "/api/bowel-logs")
        self.assertEqual(len(logs["items"]), 1)

        # 步驟 10：今天失禁＝回報 1＋日誌 1＝2
        _, daily = self.call_at("12:41", "GET", "/api/incontinence/daily")
        self.assertEqual(daily, {"date": "2026-11-30", "count": 2})

        # 步驟 11：以餐次計算，這一餐是 TP
        result = evaluate([risk["level"] == "高"], [training_label(option)])
        self.assertEqual((result.tp, result.fp, result.fn, result.tn), (1, 0, 0, 0))

        # 後台看得到同樣的結果（去識別化）
        _, token = self._login()
        status, summary = self._admin_summary(token)
        self.assertEqual(status, 200)
        self.assertEqual(summary["computation"]["attempts"], 3)  # 前置的 2 餐＋這一餐
        self.assertNotIn("阿公", json.dumps(summary, ensure_ascii=False))

    def _login(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        conn.request("POST", "/api/admin/login", body=json.dumps({"pin": "0000"}), headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        token = json.loads(resp.read().decode("utf-8"))["token"]
        conn.close()
        return resp.status, token

    def _admin_summary(self, token):
        conn = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        conn.request("GET", "/api/admin/summary", headers={"Authorization": f"Bearer {token}"})
        resp = conn.getresponse()
        data = json.loads(resp.read().decode("utf-8"))
        conn.close()
        return resp.status, data


# ---------------------------------------------------------------- TC-R10-08
class TestTCR1008(IntegrationTestCase):
    with_model = False  # 沒有模型檔 → 計算一律失敗

    def test_TC_R10_08_other_features_work_while_model_fails(self):
        self.prepare()
        status, data = self.call_at("12:01", "POST", "/api/diet-records", {
            "meal_time": at("12:00").isoformat(), "fiber": "多", "fat": "適中", "stimulant": "少", "water_ml": 250,
        })
        self.assertEqual(status, 201)
        self.assertEqual(data["risk"]["status"], "failed")
        self.assertEqual(data["risk"]["message"], "目前無法計算")  # D-028
        self.assertIsNone(data["risk"]["notification"])

        # 新增排便日誌、查看日誌、查看統計都照常
        status, _ = self.call_at("12:10", "POST", "/api/bowel-logs", {
            "unrecorded": False, "bowel_time": at("12:05").isoformat(), "bristol": 4, "incontinent": True,
        })
        self.assertEqual(status, 201)
        status, logs = self.call_at("12:11", "GET", "/api/bowel-logs")
        self.assertEqual(status, 200)
        self.assertEqual(len(logs["items"]), 2)
        status, daily = self.call_at("12:11", "GET", "/api/incontinence/daily")
        self.assertEqual((status, daily["count"]), (200, 2))
        status, current = self.call_at("12:11", "GET", "/api/risk/current")
        self.assertEqual((status, current["state"]), (200, "failed"))


# ---------------------------------------------------------------- NFR-01（伺服器端）
class TestFrontendApiCoverage(IntegrationTestCase):
    """前端程式（frontend/app/*.ts）呼叫的每個 API，伺服器都有對應的路徑（不會回 not_found）。"""

    def frontend_calls(self, notification_id):
        found = set()
        for path in sorted((ROOT / "frontend" / "app").glob("*.ts")):
            code = path.read_text(encoding="utf-8")
            for url in re.findall(r"[\"'`](/api/[^\"'`?]*)", code):
                found.add(re.sub(r"\$\{[^}]*\}", str(notification_id), url))
        return found

    def test_NFR_01_every_frontend_api_exists(self):
        self.prepare()
        nid = self.storage.add_notification(at("11:59"), at("12:00"))  # 網址中的通知編號用這一則
        calls = self.frontend_calls(nid)
        for expected in ("/api/ui", "/api/elder", "/api/diet-records", "/api/risk/current", "/api/risk/retry",
                         "/api/bowel-logs", "/api/incontinence/daily", "/api/notifications/current",
                         f"/api/notifications/{nid}/acknowledge", f"/api/notifications/{nid}/report"):
            self.assertIn(expected, calls)
        for url in sorted(calls):
            with self.subTest(url=url):
                method = "POST" if url.endswith(("/acknowledge", "/report", "/retry", "/diet-records")) else "GET"
                status, data = self.call_at("12:00", method, url, {} if method == "POST" else None)
                self.assertNotEqual(status, 404, (url, status, data))
                self.assertLess(status, 500, (url, status, data))


if __name__ == "__main__":
    unittest.main()
