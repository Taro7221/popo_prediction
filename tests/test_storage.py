"""T-30：R11 資料存取（app/storage.py）。

對應案例：test-cases.md TC-R11-01～TC-R11-07；TC-R1-24（伺服器層）。
TC-R1-23（畫面沒有修改、刪除按鈕）屬前端，於 T-60 測試。
依據：NFR-02、NFR-06；D-022、D-029、D-055、D-059、D-075、D-082、D-087。

R11 的介面（本測試同時定義）：
- default_db_path() -> Path：專案內的設定檔 storage.db_path（data/popo.db）。
- Storage(path=None)：path 省略時用 default_db_path()；第一次使用時建立資料夾與資料表。
    .add_elder(nickname, created_at) -> int；第二位 → SecondElderError（D-055）
    .get_elder() -> {"id", "nickname", "created_at"} 或 None
    .add_bowel_log(entry, submitted_at) -> int；entry 有 unrecorded、bowel_time、bristol、incontinent（可為 None）
    .list_bowel_logs() -> [{"id", "unrecorded", "bowel_time", "bristol", "incontinent", "submitted_at"}]（依新增順序）
    .add_notification(meal_time, first_notified_at) -> int
    .list_notifications() -> [{"id", "meal_time", "first_notified_at"}]
    .add_acknowledgement(notification_id, acknowledged_at) -> int
    .first_acknowledged_at(notification_id) -> 最早的按鈕時間或 None
    .add_report(notification_id, option, reported_at) -> int；第二次 → AlreadyReportedError（D-075）
    .get_report(notification_id) -> {"option", "reported_at"} 或 None
  還沒有長者就新增排便日誌或通知 → NoElderError；通知編號不存在 → UnknownNotificationError。
  以上錯誤都是 StorageError 的子類別。沒有時區的時間 → ValueError。
  不提供任何修改、刪除的方法；資料庫以觸發器擋下 UPDATE、DELETE（D-029、D-087）。
- 伺服器（R20）收到 PUT、PATCH、DELETE 一律回 405 {"error": "method_not_allowed"}（D-087）。

案例中的時間、稱呼是測試用的範例資料（fixture）。
"""

import http.client
import importlib
import json
import sqlite3
import subprocess
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from app.config import load_settings

ROOT = Path(__file__).resolve().parent.parent
TAIPEI = ZoneInfo("Asia/Taipei")
T0 = datetime(2026, 11, 30, 12, 0, tzinfo=TAIPEI)
TABLES = ("elders", "bowel_logs", "notifications", "acknowledgements", "reports")

try:
    storage = importlib.import_module("app.storage")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    storage = None


def at(minutes):
    return T0 + timedelta(minutes=minutes)


class StorageTestCase(unittest.TestCase):
    def setUp(self):
        if storage is None:
            self.fail("app/storage.py 尚未實作")
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.path = Path(self.tmp.name) / "sub" / "test.db"
        self.db = storage.Storage(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def with_elder(self):
        return self.db.add_elder("阿嬤", at(0))

    def raw(self, sql, params=()):
        """繞過 R11，直接對資料庫下指令。"""
        conn = sqlite3.connect(self.path)
        try:
            with conn:
                return conn.execute(sql, params).fetchall()
        finally:
            conn.close()

    def snapshot(self):
        return {t: self.raw(f"SELECT * FROM {t} ORDER BY id") for t in TABLES}


class TestLocation(unittest.TestCase):
    def setUp(self):
        if storage is None:
            self.fail("app/storage.py 尚未實作")

    def test_TC_R11_01_database_is_local_and_not_in_git(self):
        self.assertEqual(load_settings().get("storage.db_path"), "data/popo.db")
        self.assertEqual(storage.default_db_path(), ROOT / "data" / "popo.db")
        # D-120：.gitignore 改為 data/* 加 !data/model/；資料庫仍不進版本庫
        result = subprocess.run(["git", "check-ignore", "-q", "data/popo.db"], cwd=ROOT)
        self.assertEqual(result.returncode, 0)

    def test_creates_folder_and_tables(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            path = Path(tmp) / "a" / "b" / "x.db"
            storage.Storage(path)
            self.assertTrue(path.exists())
            conn = sqlite3.connect(path)
            try:
                names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            finally:
                conn.close()
            self.assertTrue(set(TABLES) <= names)

    def test_reopening_keeps_data(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            path = Path(tmp) / "x.db"
            storage.Storage(path).add_elder("阿公", at(0))
            self.assertEqual(storage.Storage(path).get_elder()["nickname"], "阿公")


class TestElder(StorageTestCase):
    def test_TC_R11_07_nickname_round_trip(self):
        elder_id = self.with_elder()
        self.assertEqual(self.db.get_elder(), {"id": elder_id, "nickname": "阿嬤", "created_at": at(0)})

    def test_no_elder_yet(self):
        self.assertIsNone(self.db.get_elder())

    def test_TC_R11_02_second_elder_is_rejected(self):
        self.with_elder()
        with self.assertRaises(storage.SecondElderError):
            self.db.add_elder("阿公", at(1))
        self.assertEqual(self.db.get_elder()["nickname"], "阿嬤")

    def test_TC_R11_02_second_elder_rejected_by_database_too(self):
        self.with_elder()
        with self.assertRaises(sqlite3.DatabaseError):
            self.raw("INSERT INTO elders (nickname, created_at) VALUES (?, ?)", ("阿公", at(1).isoformat()))
        self.assertEqual(len(self.raw("SELECT * FROM elders")), 1)


class TestRoundTrip(StorageTestCase):
    def test_TC_R11_03_bowel_logs(self):
        self.with_elder()
        full = {"unrecorded": False, "bowel_time": at(-30), "bristol": 4, "incontinent": True}
        blank = {"unrecorded": True, "bowel_time": None, "bristol": None, "incontinent": None}
        first = self.db.add_bowel_log(full, at(1))
        second = self.db.add_bowel_log(blank, at(2))
        self.assertEqual(
            self.db.list_bowel_logs(),
            [
                {"id": first, **full, "submitted_at": at(1)},
                {"id": second, **blank, "submitted_at": at(2)},
            ],
        )
        log = self.db.list_bowel_logs()[0]
        self.assertIs(type(log["unrecorded"]), bool)
        self.assertIs(type(log["incontinent"]), bool)
        self.assertIs(type(log["bristol"]), int)

    def test_TC_R11_03_notifications_acknowledgements_reports(self):
        self.with_elder()
        n = self.db.add_notification(at(0), at(1))
        self.assertEqual(self.db.list_notifications(), [{"id": n, "meal_time": at(0), "first_notified_at": at(1)}])
        self.assertIsNone(self.db.first_acknowledged_at(n))
        self.db.add_acknowledgement(n, at(7))
        self.db.add_acknowledgement(n, at(3))
        self.assertEqual(self.db.first_acknowledged_at(n), at(3))
        self.assertIsNone(self.db.get_report(n))
        self.db.add_report(n, "去了且有排便", at(20))
        self.assertEqual(self.db.get_report(n), {"option": "去了且有排便", "reported_at": at(20)})

    def test_time_zone_is_kept(self):
        self.with_elder()
        utc_time = datetime(2026, 11, 30, 4, 0, tzinfo=ZoneInfo("UTC"))
        self.db.add_notification(utc_time, utc_time)
        stored = self.db.list_notifications()[0]["meal_time"]
        self.assertEqual(stored, utc_time)
        self.assertIsNotNone(stored.tzinfo)

    def test_naive_time_is_rejected(self):
        self.with_elder()
        with self.assertRaises(ValueError):
            self.db.add_notification(datetime(2026, 11, 30, 12, 0), at(1))
        with self.assertRaises(ValueError):
            self.db.add_elder("阿公", datetime(2026, 11, 30, 12, 0))


class TestAppendOnly(StorageTestCase):
    def fill(self):
        self.with_elder()
        self.db.add_bowel_log({"unrecorded": False, "bowel_time": at(-30), "bristol": 4, "incontinent": False}, at(1))
        n = self.db.add_notification(at(0), at(1))
        self.db.add_acknowledgement(n, at(3))
        self.db.add_report(n, "去了但沒排便", at(20))

    def test_TC_R11_04_update_and_delete_are_blocked_by_database(self):
        self.fill()
        before = self.snapshot()
        for table in TABLES:
            with self.subTest(table=table, sql="UPDATE"):
                with self.assertRaises(sqlite3.DatabaseError):
                    self.raw(f"UPDATE {table} SET id = id")
            with self.subTest(table=table, sql="DELETE"):
                with self.assertRaises(sqlite3.DatabaseError):
                    self.raw(f"DELETE FROM {table}")
        self.assertEqual(self.snapshot(), before)

    def test_no_update_or_delete_methods(self):
        names = [n for n in dir(storage.Storage) if not n.startswith("_")]
        for prefix in ("update", "delete", "remove", "edit", "modify", "set_", "clear"):
            with self.subTest(prefix=prefix):
                self.assertEqual([n for n in names if n.startswith(prefix)], [])


class TestReports(StorageTestCase):
    def test_TC_R11_05_second_report_is_rejected(self):
        self.with_elder()
        n = self.db.add_notification(at(0), at(1))
        self.db.add_report(n, "去了且有排便", at(20))
        with self.assertRaises(storage.AlreadyReportedError):
            self.db.add_report(n, "沒去—其他", at(25))
        self.assertEqual(self.db.get_report(n)["option"], "去了且有排便")

    def test_TC_R11_05_second_report_rejected_by_database_too(self):
        self.with_elder()
        n = self.db.add_notification(at(0), at(1))
        self.db.add_report(n, "去了且有排便", at(20))
        with self.assertRaises(sqlite3.DatabaseError):
            self.raw(
                "INSERT INTO reports (notification_id, option, reported_at) VALUES (?, ?, ?)",
                (n, "沒去—其他", at(25).isoformat()),
            )

    def test_unknown_notification_is_rejected(self):
        self.with_elder()
        with self.assertRaises(storage.UnknownNotificationError):
            self.db.add_report(999, "去了且有排便", at(20))
        with self.assertRaises(storage.UnknownNotificationError):
            self.db.add_acknowledgement(999, at(3))


class TestNeedsElder(StorageTestCase):
    def test_TC_R11_06_no_elder_yet(self):
        with self.assertRaises(storage.NoElderError):
            self.db.add_bowel_log({"unrecorded": True, "bowel_time": None, "bristol": None, "incontinent": None}, at(1))
        with self.assertRaises(storage.NoElderError):
            self.db.add_notification(at(0), at(1))

    def test_errors_share_a_base_class(self):
        for name in ("SecondElderError", "NoElderError", "AlreadyReportedError", "UnknownNotificationError"):
            with self.subTest(error=name):
                self.assertTrue(issubclass(getattr(storage, name), storage.StorageError))


class TestServerRejectsChanges(unittest.TestCase):
    """TC-R1-24：直接對伺服器送出修改或刪除請求 → 405（D-087）。"""

    def setUp(self):
        if storage is None:
            self.fail("app/storage.py 尚未實作")
        server = importlib.import_module("app.server")
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        static = Path(self.tmp.name)
        (static / "app").mkdir()
        (static / "app" / "index.html").write_text("<!doctype html>", encoding="utf-8")
        self.httpd = server.create_server("127.0.0.1", 0, static_dir=static)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)
        self.tmp.cleanup()

    def test_TC_R1_24_put_patch_delete_are_405(self):
        port = self.httpd.server_address[1]
        for method in ("PUT", "PATCH", "DELETE"):
            for path in ("/", "/api/diet-records/1", "/api/admin/session", "/api/bowel-logs/1"):
                with self.subTest(method=method, path=path):
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    conn.request(method, path, body=b"{}", headers={"Content-Type": "application/json"})
                    resp = conn.getresponse()
                    body = resp.read()
                    conn.close()
                    self.assertEqual(resp.status, 405)
                    self.assertTrue((resp.getheader("Content-Type") or "").startswith("application/json"))
                    self.assertEqual(json.loads(body), {"error": "method_not_allowed"})


if __name__ == "__main__":
    unittest.main()
