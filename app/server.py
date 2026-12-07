"""R20 API 伺服器骨架（NFR-01、FR-12）。

規則來源：
- D-059：Python 標準函式庫 http.server。
- D-066：提供 app/static/ 內編譯後的前端與後台頁面。
- D-081：後台登入狀態存在記憶體；每建立一次伺服器就清空。
- D-082：
  - 只聽設定檔 server.host、server.port（127.0.0.1:8000）。
  - 前端 /、後台 /admin/（/admin 也是）；其他靜態檔案依 static_dir 內的相對路徑；
    不得讀取 static_dir 以外的檔案，一律 404。
  - API 在 /api/，後台 API 在 /api/admin/；回應一律 JSON，錯誤為 {"error": 代碼}。
  - POST /api/admin/login：PIN 正確 200 {"token": 憑證}；PIN 錯 401；格式錯 400；
    沒有設定 PIN 時 503 pin_not_configured（D-120，不再設 Cookie）。
  - 後台 API 的憑證放在 Authorization: Bearer 標頭（D-120）。
  - GET /api/admin/session：已登入 200 {"logged_in": true}。
  - /api/admin/ 底下：先檢查登入（未登入 401），已登入但路徑不存在 404。
- D-087：PUT、PATCH、DELETE（任何路徑）一律 405 {"error": "method_not_allowed"}。
- D-101：POST /api/diet-records、GET /api/risk/current、POST /api/risk/retry（流程在 app/risk_service.py）；
  資料庫第一次用到時才開啟；沒有模型檔時照樣啟動，計算一律失敗。
- D-105：GET /api/admin/summary（需登入）→ 後台四項內容（流程在 app/admin_service.py）。
- D-102、D-103：長者、排便日誌、每日失禁、通知按鈕與回報、目前通知、畫面內容（流程在 app/app_service.py）。
- D-125：示範模式（python -m app.server --demo <稱呼>）：前台用該長者的展示資料庫；
  GET /api/admin/summary?case=all|1～5 看整體或個案；非示範模式帶 case 參數回 400。
- D-120：只對設定檔 server.allowed_origins（GitHub Pages）回跨網站（CORS）標頭；OPTIONS 預檢回 204；
  瀏覽器要求存取本機網路時回 Access-Control-Allow-Private-Network: true。

各功能的 API 在對應任務（T-30 之後）加入。
啟動：python -m app.server
"""

import json
import re
import sys
import threading
import traceback
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import parse_qs, unquote, urlsplit
from zoneinfo import ZoneInfo

from app import admin_auth, admin_service
from app.admin_auth import AdminSessions
from app.app_service import AppService
from app.config import load_settings
from app.model.deepsurv import load_model
from app.risk_service import RiskService
from app.storage import Storage

PROJECT_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).resolve().parent / "static"
BEARER = "Bearer "
ADMIN_API = "/api/admin"
# D-110：log 中換行以外的控制字元轉成 \x..，避免請求內容偽造出假的 log 行
_CONTROL_CHARS = {c: f"\\x{c:02x}" for c in (*range(0x20), *range(0x7F, 0xA0)) if c != 0x0A}

NOTIFICATION_ACTION = re.compile(r"^/api/notifications/([^/]+)/(acknowledge|report)$")

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
}

PAGES = {
    "/": Path("app") / "index.html",
    "/admin": Path("admin") / "index.html",
    "/admin/": Path("admin") / "index.html",
}


def server_address() -> tuple[str, int]:
    settings = load_settings()
    return settings.get("server.host"), settings.get("server.port")


class AppServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(
        self,
        address: tuple[str, int],
        static_dir: Path,
        storage: Optional[Storage] = None,
        model_dir: Optional[Path] = None,
        clock: Optional[Callable[[], datetime]] = None,
        demo_storages: Optional[list] = None,
    ):
        super().__init__(address, RequestHandler)
        self.demo_storages = demo_storages  # D-125：有值就是示範模式
        self.static_dir = Path(static_dir).resolve()
        self.sessions = AdminSessions()  # D-081：重開即清空
        self.lock = threading.Lock()  # 一次處理一個資料寫入的請求
        self._storage = storage
        if clock is None:
            zone = ZoneInfo(load_settings().get("time.timezone"))
            clock = lambda: datetime.now(zone)  # noqa: E731
        if model_dir is None:
            model_dir = PROJECT_DIR / load_settings().get("storage.model_dir")
        self.model_dir = Path(model_dir)
        self.clock = clock
        try:
            self.model, h0 = load_model(model_dir)
        except (OSError, ValueError, KeyError):
            self.model, h0 = None, None  # D-101：沒有模型檔時計算一律失敗
        self.risk = RiskService(self.get_storage, self.model, h0, clock)
        self.app = AppService(self.get_storage, clock)

    def get_storage(self) -> Storage:
        if self._storage is None:
            self._storage = Storage()  # 第一次用到時才開啟 data/popo.db
        return self._storage


class RequestHandler(BaseHTTPRequestHandler):
    server: AppServer

    # ---- 回應 ----
    def _cors_headers(self) -> dict:
        """D-120：只對允許的來源（GitHub Pages）回跨網站標頭。"""
        origin = self.headers.get("Origin")
        if origin is None or origin not in load_settings().get("server.allowed_origins"):
            return {}
        headers = {
            "Access-Control-Allow-Origin": origin,
            "Vary": "Origin",
            "Access-Control-Allow-Methods": "GET, POST",
            "Access-Control-Allow-Headers": "Content-Type, Authorization",
        }
        if (self.headers.get("Access-Control-Request-Private-Network") or "").lower() == "true":
            headers["Access-Control-Allow-Private-Network"] = "true"
        return headers

    def _send(self, status: int, content_type: str, body: bytes, headers: Optional[dict] = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for name, value in {**self._cors_headers(), **(headers or {})}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data: Any, headers: Optional[dict] = None) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self._send(status, CONTENT_TYPES[".json"], body, headers)

    def _error(self, status: int, code: str) -> None:
        self._json(status, {"error": code})

    # ---- 路徑 ----
    def _path(self) -> str:
        return urlsplit(self.path).path

    def _query(self, name: str) -> Optional[str]:
        values = parse_qs(urlsplit(self.path).query, keep_blank_values=True).get(name)
        return values[0] if values else None

    def _is_admin_api(self, path: str) -> bool:
        return path == ADMIN_API or path.startswith(ADMIN_API + "/")

    def _token(self) -> Optional[str]:
        """D-120：Authorization: Bearer 憑證。"""
        header = self.headers.get("Authorization") or ""
        if not header.startswith(BEARER):
            return None
        return header[len(BEARER):] or None

    # ---- 方法 ----
    def _safely(self, handler: Callable[[], None]) -> None:
        """非預期錯誤：記到 log，回 500 server_error，不中斷連線（D-109）。"""
        try:
            handler()
        except Exception:
            self.log_error("非預期錯誤：%s %s", self.command, self.path)
            # D-110：錯誤追蹤分行顯示；一次寫入，避免和其他請求的 log 交錯
            lines = traceback.format_exc().rstrip("\n").split("\n")
            sys.stderr.write("".join(line.translate(_CONTROL_CHARS) + "\n" for line in lines))
            try:
                self._error(500, "server_error")
            except Exception:
                pass

    def do_GET(self) -> None:
        self._safely(self._get)

    def do_POST(self) -> None:
        self._safely(self._post)

    def do_OPTIONS(self) -> None:
        self._safely(self._preflight)

    def _preflight(self) -> None:
        """D-120：跨網站預檢；不是允許的來源就不回 CORS 標頭（瀏覽器會擋下）。"""
        self._discard_body()
        self.send_response(204)
        for name, value in self._cors_headers().items():
            self.send_header(name, value)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _get(self) -> None:
        path = self._path()
        if self._is_admin_api(path):
            self._admin_api("GET", path)
        elif path == "/api/risk/current":
            self._service(self.server.risk.current)
        elif path == "/api/elder":
            self._service(self.server.app.elder)
        elif path == "/api/bowel-logs":
            page = self._query("page")
            self._service(lambda: self.server.app.list_bowel_logs(page))
        elif path == "/api/incontinence/daily":
            day = self._query("date")
            self._service(lambda: self.server.app.daily_incontinence(day))
        elif path == "/api/notifications/current":
            self._service(self.server.app.current_notification)
        elif path == "/api/ui":
            self._service(self.server.app.ui)
        elif path == "/api" or path.startswith("/api/"):
            self._error(404, "not_found")
        else:
            self._static(path)

    def _post(self) -> None:
        path = self._path()
        if path == "/api/diet-records":
            ok, payload = self._read_json()
            if not ok:
                self._error(400, "bad_request")
                return
            self._service(lambda: self.server.risk.create(payload))
        elif path == "/api/risk/retry":
            self._discard_body()
            self._service(self.server.risk.retry)
        elif path in ("/api/elder", "/api/bowel-logs"):
            ok, payload = self._read_json()
            if not ok:
                self._error(400, "bad_request")
                return
            action = self.server.app.create_elder if path == "/api/elder" else self.server.app.create_bowel_log
            self._service(lambda: action(payload))
        elif NOTIFICATION_ACTION.match(path):
            self._notification_action(*NOTIFICATION_ACTION.match(path).groups())
        elif path == ADMIN_API + "/login":
            self._login()
        elif self._is_admin_api(path):
            self._admin_api("POST", path)
        else:
            self._error(404, "not_found")

    def _discard_body(self) -> None:
        """先讀完請求內容再回應；否則 Windows 會在關閉連線時中止連線。"""
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length > 0:
            self.rfile.read(length)

    def _notification_action(self, id_text: str, action: str) -> None:
        if not id_text.isdigit():
            self._discard_body()
            self._error(404, "not_found")
            return
        notification_id = int(id_text)
        if action == "acknowledge":
            self._discard_body()
            self._service(lambda: self.server.app.acknowledge(notification_id))
            return
        ok, payload = self._read_json()
        if not ok:
            self._error(400, "bad_request")
            return
        self._service(lambda: self.server.app.report(notification_id, payload))

    def _read_json(self) -> tuple:
        try:
            length = int(self.headers.get("Content-Length") or 0)
            return True, json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return False, None

    def _service(self, call: Callable[[], tuple]) -> None:
        with self.server.lock:
            status, data = call()
        self._json(status, data)

    def _method_not_allowed(self) -> None:
        self._discard_body()
        self._error(405, "method_not_allowed")  # D-087：不提供修改、刪除

    do_PUT = do_PATCH = do_DELETE = _method_not_allowed

    # ---- 後台 API ----
    def _admin_api(self, method: str, path: str) -> None:
        if not self.server.sessions.is_authorized(self._token()):
            self._error(401, "unauthorized")  # 先檢查登入，不透露路徑是否存在
            return
        if method == "GET" and path == ADMIN_API + "/session":
            self._json(200, {"logged_in": True})
            return
        if method == "GET" and path == ADMIN_API + "/summary":
            server = self.server
            case = self._query("case")
            if server.demo_storages is None:
                if case is not None:
                    self._error(400, "bad_request")  # D-125：非示範模式沒有個案選單
                    return
                self._service(lambda: (200, admin_service.summary(server.get_storage(), server.clock(), server.model_dir)))
                return
            try:
                data = admin_service.demo_summary(server.demo_storages, server.clock(), case or admin_service.ALL_CASES)
            except ValueError:
                self._error(400, "bad_request")
                return
            self._json(200, data)
            return
        self._error(404, "not_found")

    def _login(self) -> None:
        try:
            length = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._error(400, "bad_request")
            return
        if not isinstance(data, dict) or "pin" not in data:
            self._error(400, "bad_request")
            return
        if admin_auth.configured_pin() is None:
            self._error(503, "pin_not_configured")  # D-120
            return
        token = self.server.sessions.login(data["pin"])
        if token is None:
            self._error(401, "wrong_pin")
            return
        self._json(200, {"token": token})

    # ---- 靜態檔案 ----
    def _resolve_static(self, path: str) -> Optional[Path]:
        root = self.server.static_dir
        if path in PAGES:
            relative = PAGES[path]
        else:
            decoded = unquote(path)
            if "\\" in decoded or "\x00" in decoded:
                return None
            parts = [p for p in decoded.split("/") if p]
            if not parts or any(p in (".", "..") for p in parts):
                return None
            relative = Path(*parts)
        candidate = (root / relative).resolve()
        if not candidate.is_relative_to(root) or not candidate.is_file():
            return None
        return candidate

    def _static(self, path: str) -> None:
        file = self._resolve_static(path)
        if file is None:
            self._error(404, "not_found")
            return
        content_type = CONTENT_TYPES.get(file.suffix.lower(), "application/octet-stream")
        self._send(200, content_type, file.read_bytes())


def create_server(
    host: str,
    port: int,
    static_dir: Optional[Path] = None,
    storage: Optional[Storage] = None,
    model_dir: Optional[Path] = None,
    clock: Optional[Callable[[], datetime]] = None,
    demo_storages: Optional[list] = None,
) -> AppServer:
    return AppServer(
        (host, port), STATIC_DIR if static_dir is None else static_dir, storage=storage, model_dir=model_dir, clock=clock,
        demo_storages=demo_storages,
    )


def demo_setup(name: str, demo_dir) -> tuple:
    """D-125：依稱呼找展示資料庫；回傳 (前台用的資料庫, 五位的資料庫)。"""
    paths = sorted(Path(demo_dir).glob("case*.db"), key=lambda p: int(p.stem[len("case"):]))
    storages = [Storage(p) for p in paths]
    names = [s.get_elder()["nickname"] for s in storages]
    if name not in names:
        available = "、".join(names) if names else "（沒有展示資料，請先執行 python -m devtools.demo_data）"
        raise ValueError(f"找不到「{name}」的展示資料；可用的稱呼：{available}")
    return storages[names.index(name)], storages


def main(argv=None) -> None:
    import argparse

    parser = argparse.ArgumentParser(description="API 伺服器")
    parser.add_argument("--demo", metavar="稱呼", help="示範模式：使用展示資料庫（D-125）")
    args = parser.parse_args(argv)
    host, port = server_address()
    if args.demo:
        try:
            storage, storages = demo_setup(args.demo, PROJECT_DIR / load_settings().get("demo.dir"))
        except ValueError as error:
            raise SystemExit(str(error))
        httpd = create_server(host, port, storage=storage, demo_storages=storages)
        print(f"示範模式（示範資料，非實際結果）：前台為「{args.demo}」；後台可看整體與個案 1～{len(storages)}")
    else:
        httpd = create_server(host, port)
    print(f"伺服器已啟動：http://{host}:{port}/（後台：/admin/）")
    if httpd.model is None:
        print("提醒：找不到模型檔（data/model/），風險計算會一律失敗；請先執行 python -m devtools.train")
    if admin_auth.configured_pin() is None:
        print(f"提醒：還沒有設定後台 PIN，後台無法登入；請設定環境變數 {admin_auth.ENV_VAR}，"
              f"或建立 {load_settings().get('admin.pin_file')}，內容為 {{\"admin_pin\": \"你的 PIN\"}}（D-120）")
    print(f"允許跨網站呼叫的來源：{', '.join(load_settings().get('server.allowed_origins'))}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
