"""T-44：R20 API 伺服器骨架（app/server.py）。

對應案例：test-cases.md 第 11.5b 節 TC-R20-01～TC-R20-14；第 11.5 節 TC-R18-06（HTTP 層）。
依據：NFR-01；FR-12；D-059、D-065、D-081、D-082、D-120。

R20 的介面（本測試同時定義）：
- server_address() -> (host, port)，讀自設定檔 server.host、server.port（D-082）。
- create_server(host, port, static_dir=None) -> http.server.ThreadingHTTPServer
    static_dir 省略時為 app/static/（D-066），存在回傳物件的 .static_dir。每建立一次＝伺服器重開，登入狀態全部清空（D-081）。
    路徑：/ → static_dir/app/index.html；/admin/、/admin → static_dir/admin/index.html；
          其他 → static_dir 內同一相對路徑的檔案；不得讀取 static_dir 以外的檔案（D-082）。
    API：POST /api/admin/login {"pin": …}；GET /api/admin/session；錯誤 {"error": 代碼}（D-082）。
    後台憑證（D-120）：登入成功回 200 {"token": 憑證}，不設 Cookie；後台 API 看 Authorization: Bearer 憑證。
    沒有設定 PIN 時登入回 503 {"error": "pin_not_configured"}。
    跨網站（D-120）：Origin 在設定檔 server.allowed_origins 中才回 Access-Control-Allow-Origin（與 Vary: Origin），
    允許 GET、POST 與 Content-Type、Authorization；OPTIONS 預檢回 204；
    請求帶 Access-Control-Request-Private-Network: true 時回 Access-Control-Allow-Private-Network: true。
    測試的 PIN 以環境變數 POPO_ADMIN_PIN 提供。

測試在暫存資料夾放假的編譯產出，不依賴 npm run build；用埠號 0 讓系統指定空的埠號。
"""

import http.client
import importlib
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from app.config import load_settings

try:
    server = importlib.import_module("app.server")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    server = None

APP_HTML = "<!doctype html><title>app-page</title>"
ADMIN_HTML = "<!doctype html><title>admin-page</title>"
SECRET = "secret-outside-static"


def make_site(root: Path) -> Path:
    """root/static 為假的編譯產出；root/secret.txt 在 static 之外，不得被讀到。"""
    static = root / "static"
    (static / "app").mkdir(parents=True)
    (static / "admin").mkdir()
    (static / "assets").mkdir()
    (static / "app" / "index.html").write_text(APP_HTML, encoding="utf-8")
    (static / "admin" / "index.html").write_text(ADMIN_HTML, encoding="utf-8")
    (static / "assets" / "app.js").write_text("console.log(1);", encoding="utf-8")
    (static / "assets" / "app.css").write_text("body{}", encoding="utf-8")
    (root / "secret.txt").write_text(SECRET, encoding="utf-8")
    return static


class RunningServer:
    def __init__(self, static_dir: Path):
        self.httpd = server.create_server("127.0.0.1", 0, static_dir=static_dir)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def request(self, method, path, body=None, token=None, raw_body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = dict(headers or {})
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if raw_body is not None:
            data = raw_body
            headers["Content-Type"] = "application/json"
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        conn.request(method, path, body=data, headers=headers)
        resp = conn.getresponse()
        content = resp.read()
        self.last_headers = {k.lower(): v for k, v in resp.getheaders()}
        result = (resp.status, resp.getheader("Content-Type") or "", resp.getheader("Set-Cookie"), content)
        conn.close()
        return result

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)


class ServerTestCase(unittest.TestCase):
    def setUp(self):
        if server is None:
            self.fail("app/server.py 尚未實作")
        env = mock.patch.dict(os.environ, {"POPO_ADMIN_PIN": "0000"})  # 測試用的 PIN（D-120）
        env.start()
        self.addCleanup(env.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.static = make_site(Path(self.tmp.name))
        self.srv = RunningServer(self.static)

    def tearDown(self):
        self.srv.stop()
        self.tmp.cleanup()

    def get(self, path, token=None):
        return self.srv.request("GET", path, token=token)

    def login(self, pin="0000"):
        return self.srv.request("POST", "/api/admin/login", body={"pin": pin})

    def token(self):
        status, _, _, content = self.login()
        self.assertEqual(status, 200)
        return json.loads(content)["token"]

    def assertJsonError(self, response, status, code):
        got_status, content_type, _, content = response
        self.assertEqual(got_status, status)
        self.assertTrue(content_type.startswith("application/json"), content_type)
        self.assertEqual(json.loads(content), {"error": code})


class TestPages(ServerTestCase):
    def test_TC_R20_01_front_page_without_login(self):
        status, content_type, _, content = self.get("/")
        self.assertEqual(status, 200)
        self.assertTrue(content_type.startswith("text/html"), content_type)
        self.assertEqual(content.decode("utf-8"), APP_HTML)

    def test_TC_R20_02_admin_page_without_login(self):
        for path in ("/admin/", "/admin"):
            with self.subTest(path=path):
                status, content_type, _, content = self.get(path)
                self.assertEqual(status, 200)
                self.assertTrue(content_type.startswith("text/html"), content_type)
                self.assertEqual(content.decode("utf-8"), ADMIN_HTML)

    def test_TC_R20_03_assets_with_content_types(self):
        status, content_type, _, content = self.get("/assets/app.js")
        self.assertEqual(status, 200)
        self.assertIn("javascript", content_type)
        self.assertEqual(content, b"console.log(1);")
        status, content_type, _, _ = self.get("/assets/app.css")
        self.assertEqual(status, 200)
        self.assertTrue(content_type.startswith("text/css"), content_type)

    def test_TC_R20_04_missing_file_is_404(self):
        self.assertEqual(self.get("/assets/nope.js")[0], 404)
        self.assertEqual(self.get("/nope.html")[0], 404)

    def test_TC_R20_05_cannot_read_outside_static(self):
        for path in (
            "/../secret.txt",
            "/assets/../../secret.txt",
            "/assets/%2e%2e/%2e%2e/secret.txt",
            "/assets/%2E%2E%2F%2E%2E%2Fsecret.txt",
            "/assets/..%5c..%5csecret.txt",
            "/assets/..\\..\\secret.txt",
        ):
            with self.subTest(path=path):
                status, _, _, content = self.get(path)
                self.assertEqual(status, 404)
                self.assertNotIn(SECRET.encode("utf-8"), content)


class TestAdminLogin(ServerTestCase):
    def test_TC_R20_06_correct_pin_returns_token(self):
        """D-120：憑證放在回應內容，不設 Cookie。"""
        status, content_type, set_cookie, content = self.login("0000")
        self.assertEqual(status, 200)
        self.assertTrue(content_type.startswith("application/json"), content_type)
        self.assertIsNone(set_cookie)
        token = json.loads(content)["token"]
        self.assertIsInstance(token, str)
        self.assertTrue(token)

    def test_pin_not_configured_is_503(self):
        from app import admin_auth

        env = {k: v for k, v in os.environ.items() if k != "POPO_ADMIN_PIN"}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(admin_auth, "SECRETS_FILE", Path(self.tmp.name) / "missing.json"):
            self.assertJsonError(self.login("0000"), 503, "pin_not_configured")

    def test_TC_R20_07_wrong_pin_is_401_without_cookie(self):
        response = self.login("0001")
        self.assertJsonError(response, 401, "wrong_pin")
        self.assertIsNone(response[2])

    def test_TC_R20_08_malformed_body_is_400(self):
        self.assertJsonError(
            self.srv.request("POST", "/api/admin/login", raw_body=b"not json"), 400, "bad_request"
        )
        self.assertJsonError(
            self.srv.request("POST", "/api/admin/login", body={"code": "0000"}), 400, "bad_request"
        )
        self.assertJsonError(
            self.srv.request("POST", "/api/admin/login", body=["0000"]), 400, "bad_request"
        )

    def test_pin_rules_follow_R18(self):
        """比對規則沿用 R18（D-081）：前後有空格、全形數字都不行。"""
        self.assertJsonError(self.login(" 0000 "), 401, "wrong_pin")
        self.assertJsonError(self.login("００００"), 401, "wrong_pin")


class TestAdminApi(ServerTestCase):
    def test_TC_R18_06_no_login_is_rejected(self):
        self.assertJsonError(self.get("/api/admin/session"), 401, "unauthorized")

    def test_TC_R20_09_logged_in_session(self):
        status, content_type, _, content = self.get("/api/admin/session", token=self.token())
        self.assertEqual(status, 200)
        self.assertTrue(content_type.startswith("application/json"), content_type)
        self.assertEqual(json.loads(content), {"logged_in": True})

    def test_TC_R20_10_forged_token_is_rejected(self):
        self.token()
        self.assertJsonError(self.get("/api/admin/session", token="forged"), 401, "unauthorized")

    def test_cookie_is_no_longer_accepted(self):
        """D-120：只看 Authorization 標頭。"""
        token = self.token()
        response = self.srv.request("GET", "/api/admin/session", headers={"Cookie": f"admin_token={token}"})
        self.assertJsonError(response, 401, "unauthorized")

    def test_authorization_must_be_bearer(self):
        token = self.token()
        for value in (token, f"Basic {token}", f"bearer{token}", "Bearer "):
            with self.subTest(value=value):
                response = self.srv.request("GET", "/api/admin/session", headers={"Authorization": value})
                self.assertJsonError(response, 401, "unauthorized")

    def test_TC_R20_11_unknown_admin_path(self):
        self.assertJsonError(self.get("/api/admin/nothing-here"), 401, "unauthorized")
        self.assertJsonError(self.get("/api/admin/nothing-here", token=self.token()), 404, "not_found")

    def test_TC_R20_12_unknown_api_path_is_404(self):
        self.assertJsonError(self.get("/api/nothing-here"), 404, "not_found")

    def test_TC_R20_14_restart_invalidates_token(self):
        token = self.token()
        restarted = RunningServer(self.static)
        try:
            self.assertJsonError(restarted.request("GET", "/api/admin/session", token=token), 401, "unauthorized")
        finally:
            restarted.stop()


class TestCors(ServerTestCase):
    """D-120：只允許設定檔中的 GitHub Pages 網址跨網站呼叫。"""

    def setUp(self):
        super().setUp()
        self.origin = load_settings().get("server.allowed_origins")[0]

    def test_preflight_from_allowed_origin(self):
        status, _, _, content = self.srv.request("OPTIONS", "/api/admin/login", headers={
            "Origin": self.origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization, content-type",
            "Access-Control-Request-Private-Network": "true",
        })
        h = self.srv.last_headers
        self.assertEqual(status, 204)
        self.assertEqual(content, b"")
        self.assertEqual(h.get("access-control-allow-origin"), self.origin)
        self.assertIn("Origin", h.get("vary", ""))
        methods = {m.strip() for m in h.get("access-control-allow-methods", "").split(",")}
        self.assertTrue({"GET", "POST"} <= methods, methods)
        allowed = {x.strip().lower() for x in h.get("access-control-allow-headers", "").split(",")}
        self.assertTrue({"authorization", "content-type"} <= allowed, allowed)
        self.assertEqual(h.get("access-control-allow-private-network"), "true")
        self.assertNotIn("access-control-allow-credentials", h)

    def test_private_network_header_only_when_asked(self):
        self.srv.request("OPTIONS", "/api/ui", headers={"Origin": self.origin, "Access-Control-Request-Method": "GET"})
        self.assertNotIn("access-control-allow-private-network", self.srv.last_headers)

    def test_actual_requests_from_allowed_origin(self):
        self.srv.request("GET", "/api/admin/session", headers={"Origin": self.origin})
        self.assertEqual(self.srv.last_headers.get("access-control-allow-origin"), self.origin)
        status, _, _, content = self.srv.request("POST", "/api/admin/login", body={"pin": "0000"},
                                                  headers={"Origin": self.origin})
        self.assertEqual(status, 200)
        self.assertEqual(self.srv.last_headers.get("access-control-allow-origin"), self.origin)
        token = json.loads(content)["token"]
        self.srv.request("GET", "/api/admin/session", token=token, headers={"Origin": self.origin})
        self.assertEqual(self.srv.last_headers.get("access-control-allow-origin"), self.origin)

    def test_other_origins_get_no_cors_headers(self):
        for origin in ("https://evil.example", "http://127.0.0.1:9999", self.origin + ".evil.example"):
            with self.subTest(origin=origin):
                self.srv.request("OPTIONS", "/api/admin/login", headers={
                    "Origin": origin, "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Private-Network": "true",
                })
                self.assertNotIn("access-control-allow-origin", self.srv.last_headers)
                self.assertNotIn("access-control-allow-private-network", self.srv.last_headers)
                self.srv.request("GET", "/api/admin/session", headers={"Origin": origin})
                self.assertNotIn("access-control-allow-origin", self.srv.last_headers)

    def test_same_site_requests_need_no_cors(self):
        self.get("/api/admin/session")
        self.assertNotIn("access-control-allow-origin", self.srv.last_headers)


class TestAddress(unittest.TestCase):
    def setUp(self):
        if server is None:
            self.fail("app/server.py 尚未實作")

    def test_TC_R20_13_address_from_settings(self):
        self.assertEqual(server.server_address(), ("127.0.0.1", 8000))

    def test_default_static_dir_is_app_static(self):
        httpd = server.create_server("127.0.0.1", 0)
        try:
            expected = Path(server.__file__).resolve().parent / "static"
            self.assertEqual(Path(httpd.static_dir).resolve(), expected)
        finally:
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
