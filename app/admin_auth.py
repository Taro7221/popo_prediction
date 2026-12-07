"""R18 後台登入（FR-12）。

規則來源：
- D-065：後台以 PIN 登入；前端不需登入。
- D-120（修正 D-073）：PIN 不進版本庫。依序讀環境變數 POPO_ADMIN_PIN、
  secrets 檔（設定檔 admin.pin_file，預設 config/secrets.json，已加入 .gitignore）的 "admin_pin"；
  每次比對都重新讀取，程式碼中不寫死。都沒有時視為「沒有設定 PIN」，一律不能登入。
- D-081：PIN 完全一致才算正確（不去空格、不轉全形）；
         正確時發隨機憑證，只存在伺服器記憶體、不設期限，伺服器重開後失效；
         輸錯不鎖定。
"""

import hmac
import json
import os
import secrets
from pathlib import Path
from typing import Any, Optional

from app.config import load_settings

PROJECT_DIR = Path(__file__).resolve().parent.parent
ENV_VAR = "POPO_ADMIN_PIN"
SECRETS_FILE = PROJECT_DIR / load_settings().get("admin.pin_file")


def configured_pin() -> Optional[str]:
    """目前設定的 PIN；沒有設定時為 None。"""
    value = os.environ.get(ENV_VAR)
    if value:
        return value
    try:
        data = json.loads(Path(SECRETS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    pin = data.get("admin_pin") if isinstance(data, dict) else None
    return pin if isinstance(pin, str) and pin else None


def check_pin(pin: Any) -> bool:
    """與設定的 PIN 完全一致才為 True；沒有設定 PIN 時一律 False。"""
    expected = configured_pin()
    if expected is None or not isinstance(pin, str):
        return False
    return hmac.compare_digest(pin.encode("utf-8"), expected.encode("utf-8"))


class AdminSessions:
    """伺服器記憶體中的後台登入狀態；建立新的實例等於伺服器重開。"""

    def __init__(self) -> None:
        self._tokens: set[str] = set()

    def login(self, pin: Any) -> Optional[str]:
        if not check_pin(pin):
            return None  # D-081：不鎖定
        token = secrets.token_urlsafe(32)
        self._tokens.add(token)
        return token

    def is_authorized(self, token: Any) -> bool:
        return isinstance(token, str) and token != "" and token in self._tokens
