"""T-42：R18 後台登入（app/admin_auth.py）。

對應案例：test-cases.md 第 11.5 節 TC-R18-01～TC-R18-07、TC-R18-09～TC-R18-13。
TC-R18-08（前端沒有後台入口）屬 T-62；TC-R18-06 的 HTTP 層另於 T-44 測試。
依據：FR-12；D-065、D-073、D-081、D-120；design DQ-11。

R18 的介面（本測試同時定義）：
- configured_pin() -> str 或 None（D-120）
    依序讀環境變數 POPO_ADMIN_PIN、SECRETS_FILE（設定檔 admin.pin_file，預設 config/secrets.json，不進版本庫）的 "admin_pin"；
    都沒有時為 None。每次呼叫都重新讀取。
- check_pin(pin) -> bool
    與 configured_pin() 完全一致才為 True（不去空格、不轉全形，D-081）；沒有設定 PIN 時一律 False。不是字串時為 False。
- AdminSessions()：伺服器記憶體中的登入狀態；建立新的實例＝伺服器重開（D-081）。
    .login(pin) -> 憑證字串；PIN 不對時為 None。每次登入的憑證都不同。輸錯不鎖定。
    .is_authorized(token) -> bool；沒有憑證、空字串或不存在的憑證為 False。憑證不設期限。
"""

import importlib
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import app.config

ROOT = Path(__file__).resolve().parent.parent
PIN = "0000"  # 測試用的 PIN（以環境變數提供）；舊 PIN 不得出現在程式碼中（TC-R18-07）

try:
    admin_auth = importlib.import_module("app.admin_auth")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    admin_auth = None


class AdminAuthTestCase(unittest.TestCase):
    def setUp(self):
        if admin_auth is None:
            self.fail("app/admin_auth.py 尚未實作")
        env = mock.patch.dict(os.environ, {"POPO_ADMIN_PIN": PIN})
        env.start()
        self.addCleanup(env.stop)


class TestPin(AdminAuthTestCase):
    def test_TC_R18_01_correct_pin_enters(self):
        self.assertTrue(admin_auth.check_pin("0000"))

    def test_TC_R18_02_blank_is_rejected(self):
        self.assertFalse(admin_auth.check_pin(""))
        self.assertFalse(admin_auth.check_pin(None))

    def test_TC_R18_03_three_digits_rejected(self):
        self.assertFalse(admin_auth.check_pin("000"))

    def test_TC_R18_04_five_digits_rejected(self):
        self.assertFalse(admin_auth.check_pin("00000"))

    def test_TC_R18_05_wrong_digit_rejected(self):
        self.assertFalse(admin_auth.check_pin("0001"))

    def test_TC_R18_09_surrounding_spaces_rejected(self):
        self.assertFalse(admin_auth.check_pin(" 0000 "))
        self.assertFalse(admin_auth.check_pin("0000 "))

    def test_TC_R18_10_full_width_digits_rejected(self):
        self.assertFalse(admin_auth.check_pin("００００"))

    def test_number_instead_of_text_rejected(self):
        self.assertFalse(admin_auth.check_pin(0))

    def test_TC_R18_13_pin_is_read_from_environment(self):
        """環境變數的 PIN 改掉 → 新 PIN 可以進入，舊的不能進入（D-120）。"""
        with mock.patch.dict(os.environ, {"POPO_ADMIN_PIN": "4821"}):
            self.assertEqual(admin_auth.configured_pin(), "4821")
            self.assertTrue(admin_auth.check_pin("4821"))
            self.assertFalse(admin_auth.check_pin("0000"))
            self.assertIsNotNone(admin_auth.AdminSessions().login("4821"))


class TestPinSource(unittest.TestCase):
    """D-120：PIN 依序讀環境變數、不進版本庫的 secrets 檔；都沒有就不能登入。"""

    def setUp(self):
        if admin_auth is None:
            self.fail("app/admin_auth.py 尚未實作")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.secrets = Path(self.tmp.name) / "secrets.json"
        patcher = mock.patch.object(admin_auth, "SECRETS_FILE", self.secrets)
        patcher.start()
        self.addCleanup(patcher.stop)
        env = {k: v for k, v in os.environ.items() if k != "POPO_ADMIN_PIN"}
        patcher = mock.patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_secrets_file_is_used_without_environment(self):
        self.secrets.write_text(json.dumps({"admin_pin": "7392"}), encoding="utf-8")
        self.assertEqual(admin_auth.configured_pin(), "7392")
        self.assertTrue(admin_auth.check_pin("7392"))

    def test_environment_wins_over_file(self):
        self.secrets.write_text(json.dumps({"admin_pin": "7392"}), encoding="utf-8")
        with mock.patch.dict(os.environ, {"POPO_ADMIN_PIN": "1586"}):
            self.assertEqual(admin_auth.configured_pin(), "1586")
            self.assertFalse(admin_auth.check_pin("7392"))

    def test_not_configured_rejects_everything(self):
        self.assertIsNone(admin_auth.configured_pin())
        for pin in ("", "0000", "None", None):
            with self.subTest(pin=pin):
                self.assertFalse(admin_auth.check_pin(pin))
        self.assertIsNone(admin_auth.AdminSessions().login("0000"))

    def test_file_without_pin_or_with_non_text_is_not_configured(self):
        for content in ({}, {"admin_pin": ""}, {"admin_pin": 1234}):
            with self.subTest(content=content):
                self.secrets.write_text(json.dumps(content), encoding="utf-8")
                self.assertIsNone(admin_auth.configured_pin())

    def test_default_secrets_file_comes_from_settings(self):
        expected = ROOT / app.config.load_settings().get("admin.pin_file")
        self.assertEqual(Path(importlib.reload(admin_auth).SECRETS_FILE).resolve(), expected.resolve())


class TestSessions(AdminAuthTestCase):
    def test_login_with_correct_pin_gives_token(self):
        sessions = admin_auth.AdminSessions()
        token = sessions.login("0000")
        self.assertIsInstance(token, str)
        self.assertTrue(token)
        self.assertTrue(sessions.is_authorized(token))

    def test_login_with_wrong_pin_gives_nothing(self):
        sessions = admin_auth.AdminSessions()
        for pin in ("", "000", "00000", "0001", " 0000 ", "００００", None):
            with self.subTest(pin=pin):
                self.assertIsNone(sessions.login(pin))

    def test_TC_R18_06_no_token_is_rejected(self):
        sessions = admin_auth.AdminSessions()
        sessions.login("0000")
        self.assertFalse(sessions.is_authorized(None))
        self.assertFalse(sessions.is_authorized(""))

    def test_TC_R18_11_unknown_token_is_rejected(self):
        sessions = admin_auth.AdminSessions()
        token = sessions.login("0000")
        self.assertFalse(sessions.is_authorized(token + "x"))
        self.assertFalse(sessions.is_authorized("not-a-real-token"))

    def test_TC_R18_12_restart_invalidates_tokens(self):
        token = admin_auth.AdminSessions().login("0000")
        restarted = admin_auth.AdminSessions()
        self.assertFalse(restarted.is_authorized(token))

    def test_each_login_gets_a_different_token(self):
        sessions = admin_auth.AdminSessions()
        first = sessions.login("0000")
        second = sessions.login("0000")
        self.assertNotEqual(first, second)
        self.assertTrue(sessions.is_authorized(first))
        self.assertTrue(sessions.is_authorized(second))

    def test_no_lockout_after_wrong_attempts(self):
        """輸錯不鎖定（D-081）。"""
        sessions = admin_auth.AdminSessions()
        for _ in range(20):
            self.assertIsNone(sessions.login("1234"))
        self.assertIsNotNone(sessions.login("0000"))

    def test_wrong_attempt_does_not_affect_existing_login(self):
        sessions = admin_auth.AdminSessions()
        token = sessions.login("0000")
        sessions.login("9999")
        self.assertTrue(sessions.is_authorized(token))


class TestNoHardcodedPin(AdminAuthTestCase):
    """TC-R18-07：PIN 只出現在 config/settings.json，程式碼中沒有寫死（design DQ-11、D-073）。"""

    SOURCE_DIRS = ("app", "devtools", "frontend/app", "frontend/admin")
    SOURCE_SUFFIXES = {".py", ".ts", ".js", ".html", ".css", ".json"}
    EXCLUDED_PARTS = {"static", "__pycache__", "node_modules"}

    def source_files(self):
        for folder in self.SOURCE_DIRS:
            for path in (ROOT / folder).rglob("*"):
                if not path.is_file() or path.suffix not in self.SOURCE_SUFFIXES:
                    continue
                if self.EXCLUDED_PARTS & set(path.relative_to(ROOT).parts):
                    continue
                yield path
        config = ROOT / "frontend" / "vite.config.ts"
        if config.exists():
            yield config

    def test_TC_R18_07_pin_not_in_source_code(self):
        literal = re.compile(r"""["'`]""" + re.escape(PIN) + r"""["'`]""")
        files = list(self.source_files())
        self.assertIn(ROOT / "app" / "admin_auth.py", files)
        offenders = [
            str(path.relative_to(ROOT))
            for path in files
            if literal.search(path.read_text(encoding="utf-8"))
        ]
        self.assertEqual(offenders, [])

    def test_settings_file_has_no_pin(self):
        """D-120：PIN 不再放在會進版本庫的設定檔。"""
        raw = json.loads(app.config.SETTINGS_PATH.read_text(encoding="utf-8"))
        self.assertNotIn("pin", raw.get("admin", {}))
        self.assertEqual(app.config.load_settings().source("admin.pin_file"), "D-120")


if __name__ == "__main__":
    unittest.main()
