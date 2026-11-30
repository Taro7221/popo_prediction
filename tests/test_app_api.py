"""T-46：其他前端 API（app/server.py）。

對應案例：test-cases.md 第 11.5d 節 TC-APP-01～TC-APP-13。
依據：D-007、D-018、D-051、D-054、D-055、D-074、D-075、D-076、D-077、D-087、D-101、D-102、D-103。

API（規格見 D-102、D-103；伺服器以 create_server(..., storage=, model_dir=, clock=) 建立，同 T-45）：
- GET /api/elder；POST /api/elder {nickname}
- POST /api/bowel-logs；GET /api/bowel-logs?page=N
- GET /api/incontinence/daily?date=YYYY-MM-DD
- POST /api/notifications/{id}/acknowledge；POST /api/notifications/{id}/report {option}
- GET /api/notifications/current
- GET /api/ui

測試用的時間、稱呼、紀錄是範例資料（fixture）。
"""

import http.client
import importlib
import json
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

from app.config import load_settings

TAIPEI = ZoneInfo("Asia/Taipei")
NOW = datetime(2026, 11, 30, 12, 0, tzinfo=TAIPEI)
ROOT = Path(__file__).resolve().parent.parent

server = importlib.import_module("app.server")
storage_mod = importlib.import_module("app.storage")
notification = importlib.import_module("app.rules.notification")
stats = importlib.import_module("app.rules.incontinence_stats")


def at(minutes=0):
    return NOW + timedelta(minutes=minutes)


def iso(t):
    return t.isoformat()


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


class Running:
    def __init__(self, db_path, clock):
        self.storage = storage_mod.Storage(db_path)
        self.httpd = server.create_server(
            "127.0.0.1", 0, static_dir=db_path.parent, storage=self.storage,
            model_dir=db_path.parent / "no_model", clock=clock,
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


class AppApiTestCase(unittest.TestCase):
    with_elder = True

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.clock = Clock(NOW)
        self.app = Running(Path(self.tmp.name) / "test.db", self.clock)
        if self.with_elder:
            self.app.storage.add_elder("阿嬤", at(-60 * 24 * 30))

    def tearDown(self):
        self.app.stop()
        self.tmp.cleanup()

    def get(self, path):
        return self.app.call("GET", path)

    def post(self, path, payload=None, raw=None):
        return self.app.call("POST", path, payload, raw)

    def log(self, bowel_time=None, bristol=4, incontinent=False, unrecorded=False):
        return self.post("/api/bowel-logs", {
            "unrecorded": unrecorded,
            "bowel_time": None if bowel_time is None else iso(bowel_time),
            "bristol": bristol,
            "incontinent": incontinent,
        })


# ---------------------------------------------------------------- 長者
class TestElder(AppApiTestCase):
    with_elder = False

    def test_TC_APP_01_create_and_read(self):
        self.assertEqual(self.get("/api/elder"), (200, {"exists": False}))
        status, data = self.post("/api/elder", {"nickname": "  阿嬤 "})
        self.assertEqual(status, 201)
        self.assertIsInstance(data["id"], int)
        self.assertEqual(self.get("/api/elder"), (200, {"exists": True, "nickname": "阿嬤"}))
        self.assertEqual(self.app.storage.get_elder()["created_at"], NOW)

    def test_TC_APP_02_invalid_nickname(self):
        for payload in ({"nickname": ""}, {"nickname": "   "}, {}, {"nickname": 123}, {"nickname": None}):
            with self.subTest(payload=payload):
                status, data = self.post("/api/elder", payload)
                self.assertEqual(status, 422)
                self.assertEqual(data, {"error": "validation", "invalid_fields": ["nickname"]})
        self.assertIsNone(self.app.storage.get_elder())

    def test_TC_APP_03_second_elder(self):
        self.post("/api/elder", {"nickname": "阿嬤"})
        self.assertEqual(self.post("/api/elder", {"nickname": "阿公"}), (409, {"error": "second_elder"}))
        self.assertEqual(self.get("/api/elder")[1]["nickname"], "阿嬤")

    def test_bad_json(self):
        self.assertEqual(self.post("/api/elder", raw=b"x"), (400, {"error": "bad_request"}))
        self.assertEqual(self.post("/api/elder", ["阿嬤"]), (400, {"error": "bad_request"}))

    def test_TC_APP_06_bowel_log_without_elder(self):
        self.assertEqual(self.log(bowel_time=at(-10)), (409, {"error": "no_elder"}))


# ---------------------------------------------------------------- 新增排便日誌
class TestBowelLogCreate(AppApiTestCase):
    def test_TC_APP_04_create(self):
        status, data = self.log(bowel_time=at(-10), bristol=5, incontinent=True)
        self.assertEqual(status, 201)
        stored = self.app.storage.list_bowel_logs()
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0]["id"], data["id"])
        self.assertEqual(stored[0]["bowel_time"], at(-10))
        self.assertEqual(stored[0]["submitted_at"], NOW)
        self.assertTrue(stored[0]["incontinent"])

    def test_TC_APP_05_validation(self):
        status, data = self.post("/api/bowel-logs", {"unrecorded": False})
        self.assertEqual(status, 422)
        self.assertEqual(data["error"], "validation")
        self.assertEqual(data["missing_fields"], ["bowel_time", "bristol", "incontinent"])
        status, data = self.log(bowel_time=at(-10), bristol=8)
        self.assertEqual((status, data["invalid_fields"]), (422, ["bristol"]))
        status, data = self.log(bowel_time=at(1))  # 晚於伺服器時鐘
        self.assertEqual((status, data["invalid_fields"]), (422, ["bowel_time"]))
        for bad in ("12:00", "2026-11-30T11:00:00"):
            with self.subTest(bowel_time=bad):
                status, data = self.post("/api/bowel-logs", {"unrecorded": False, "bowel_time": bad,
                                                              "bristol": 4, "incontinent": False})
                self.assertEqual((status, data["invalid_fields"]), (422, ["bowel_time"]))
        self.assertEqual(self.app.storage.list_bowel_logs(), [])
        status, _ = self.post("/api/bowel-logs", {"unrecorded": True})
        self.assertEqual(status, 201)

    def test_device_time_is_ignored(self):
        status, _ = self.post("/api/bowel-logs", {"unrecorded": False, "bowel_time": iso(at(-5)), "bristol": 4,
                                                  "incontinent": False, "submitted_at": iso(at(-60))})
        self.assertEqual(status, 201)
        self.assertEqual(self.app.storage.list_bowel_logs()[0]["submitted_at"], NOW)

    def test_bad_json(self):
        self.assertEqual(self.post("/api/bowel-logs", raw=b"x"), (400, {"error": "bad_request"}))


# ---------------------------------------------------------------- 查看排便日誌
class TestBowelLogList(AppApiTestCase):
    def add_logs(self, n):
        for i in range(n):
            self.log(bowel_time=at(-60 * (n - i)))  # 越後面新增的越新

    def page(self, n=None):
        return self.get("/api/bowel-logs" if n is None else f"/api/bowel-logs?page={n}")

    def test_TC_APP_07_empty(self):
        self.assertEqual(self.page(), (200, {"items": [], "page": 1, "total_pages": 0}))

    def test_TC_APP_07_exactly_page_size(self):
        self.assertEqual(load_settings().get("bowel_log.page_size"), 10)
        self.add_logs(10)
        status, data = self.page(1)
        self.assertEqual((status, len(data["items"]), data["total_pages"]), (200, 10, 1))

    def test_TC_APP_07_eleven_logs(self):
        self.add_logs(11)
        _, first = self.page(1)
        _, second = self.page(2)
        self.assertEqual(first["total_pages"], 2)
        self.assertEqual(len(first["items"]), 10)
        self.assertEqual(first["items"][0]["bowel_time"], iso(at(-60)))  # 最新在上
        self.assertEqual([i["bowel_time"] for i in second["items"]], [iso(at(-60 * 11))])  # 最舊的 1 筆
        self.assertEqual(self.page(3)[1]["items"], [])

    def test_item_fields(self):
        _, created = self.log(bowel_time=at(-10), bristol=6, incontinent=True)
        _, data = self.page()
        self.assertEqual(data["items"], [{
            "id": created["id"], "unrecorded": False, "bowel_time": iso(at(-10)), "bristol": 6,
            "incontinent": True, "submitted_at": iso(NOW),
        }])

    def test_TC_APP_08_ordering(self):
        _, a = self.log(bowel_time=at(-30))
        self.clock.now = at(10)
        _, b = self.log(bowel_time=at(-300))  # 補登的舊紀錄
        self.clock.now = at(20)
        _, c = self.post("/api/bowel-logs", {"unrecorded": True})  # 沒有時間 → 用送出時間 at(20)
        self.clock.now = at(30)
        _, d = self.log(bowel_time=at(-30))  # 與 a 同時間、較晚送出
        _, data = self.page()
        self.assertEqual([i["id"] for i in data["items"]], [c["id"], d["id"], a["id"], b["id"]])

    def test_invalid_page(self):
        for bad in ("0", "-1", "abc", "1.5"):
            with self.subTest(page=bad):
                self.assertEqual(self.get(f"/api/bowel-logs?page={bad}"), (400, {"error": "bad_request"}))


# ---------------------------------------------------------------- 每日失禁
class TestDailyIncontinence(AppApiTestCase):
    def test_TC_APP_09_matches_R9(self):
        self.log(bowel_time=at(-60), incontinent=True)
        self.log(bowel_time=at(-60 * 24), incontinent=True)  # 前一天
        n = self.app.storage.add_notification(at(-120), at(-119))
        self.app.storage.add_report(n, "沒去—有排便", at(-100))
        today = NOW.date()
        expected = stats.daily_incontinence_count(
            today,
            [{"option": "沒去—有排便", "notified_at": at(-119)}],
            [{"unrecorded": False, "bowel_time": at(-60), "incontinent": True, "submitted_at": NOW},
             {"unrecorded": False, "bowel_time": at(-60 * 24), "incontinent": True, "submitted_at": NOW}],
        )
        self.assertEqual(expected, 2)
        self.assertEqual(self.get("/api/incontinence/daily"), (200, {"date": today.isoformat(), "count": 2}))
        yesterday = (today - timedelta(days=1)).isoformat()
        self.assertEqual(self.get(f"/api/incontinence/daily?date={yesterday}"), (200, {"date": yesterday, "count": 1}))

    def test_invalid_date(self):
        self.assertEqual(self.get("/api/incontinence/daily?date=2026-13-01"), (400, {"error": "bad_request"}))


# ---------------------------------------------------------------- 通知：按鈕、回報、目前通知
class TestNotifications(AppApiTestCase):
    def note(self, first=None):
        return self.app.storage.add_notification(at(-1), first or NOW)

    def test_TC_APP_10_acknowledge(self):
        n = self.note()
        self.clock.now = at(3)
        self.assertEqual(self.post(f"/api/notifications/{n}/acknowledge")[0], 201)
        self.clock.now = at(7)
        self.post(f"/api/notifications/{n}/acknowledge")
        self.assertEqual(self.app.storage.first_acknowledged_at(n), at(3))
        self.assertEqual(self.post("/api/notifications/999/acknowledge"), (404, {"error": "not_found"}))
        self.assertEqual(self.post("/api/notifications/abc/acknowledge"), (404, {"error": "not_found"}))

    def test_TC_APP_11_report(self):
        n = self.note()
        path = f"/api/notifications/{n}/report"
        self.assertEqual(self.post(path, {"option": "很好"}), (422, {"error": "unknown_option"}))
        self.assertEqual(self.post(path, {}), (422, {"error": "no_option"}))
        self.assertEqual(self.post(path, {"option": None}), (422, {"error": "no_option"}))
        self.clock.now = at(20)
        self.assertEqual(self.post(path, {"option": "去了且有排便"})[0], 201)
        self.assertEqual(self.app.storage.get_report(n), {"option": "去了且有排便", "reported_at": at(20)})
        self.assertEqual(self.post(path, {"option": "沒去—其他"}), (409, {"error": "already_reported"}))
        self.assertEqual(self.post("/api/notifications/999/report", {"option": "去了且有排便"}),
                         (404, {"error": "not_found"}))
        self.assertEqual(self.post(path, raw=b"x"), (400, {"error": "bad_request"}))

    def test_TC_APP_12_current_notification(self):
        self.assertEqual(self.get("/api/notifications/current"), (200, {"notification": None}))
        self.note(first=at(-30))
        n = self.note(first=NOW)  # 最新一則
        scheduled = [iso(t) for t in notification.scheduled_times(NOW, at(-1))]
        _, data = self.get("/api/notifications/current")
        self.assertEqual(data["notification"], {
            "id": n, "meal_time": iso(at(-1)), "scheduled_times": scheduled, "shown_times": scheduled,
            "in_progress_until": iso(notification.in_progress_until(NOW)),  # D-108
            "acknowledged_at": None, "report": None,
        })
        self.clock.now = at(2)
        self.post(f"/api/notifications/{n}/acknowledge")
        self.post(f"/api/notifications/{n}/report", {"option": "去了但沒排便"})
        _, data = self.get("/api/notifications/current")
        shown = [iso(t) for t in notification.shown_times(NOW, at(-1), at(2))]
        self.assertEqual(data["notification"]["shown_times"], shown)
        self.assertEqual(data["notification"]["acknowledged_at"], iso(at(2)))
        self.assertEqual(data["notification"]["report"], {"option": "去了但沒排便", "reported_at": iso(at(2))})


# ---------------------------------------------------------------- 畫面內容
class TestUi(AppApiTestCase):
    def test_TC_APP_13_ui_content(self):
        status, data = self.get("/api/ui")
        self.assertEqual(status, 200)
        text = json.loads((ROOT / "content" / "ui-text.zh-TW.json").read_text(encoding="utf-8"))
        food = json.loads((ROOT / "content" / "food-examples.json").read_text(encoding="utf-8"))
        text.pop("_meta")
        food.pop("_meta")
        self.assertEqual(data["text"], text)
        self.assertEqual(data["food_examples"], food)
        settings = load_settings()
        self.assertEqual(data["settings"], {
            "min_font_px": settings.get("ui.min_font_px"),
            "water_upper_limit_ml": settings.get("water.upper_limit_ml"),
            "late_entry_limit_minutes": settings.get("risk.late_entry_limit_minutes"),
            "window_minutes": settings.get("risk.window_minutes"),
            "notification_poll_ms": settings.get("ui.notification_poll_seconds") * 1000,  # D-108
        })
        icons = {f"icons/{p.name}": p.read_text(encoding="utf-8") for p in (ROOT / "content" / "icons").glob("*.svg")}
        self.assertEqual(data["icons"], icons)
        for path in ("icons/notify-a-clock.svg", "icons/food-fiber.svg"):
            self.assertIn(path, data["icons"])


if __name__ == "__main__":
    unittest.main()
