"""R18 後台登入（FR-12）。

規則來源：
- D-065：後台以 PIN 登入；前端不需登入。
- D-073：PIN 放在 config/settings.json（admin.pin），程式碼中不寫死；每次比對都重新讀取。
- D-081：PIN 完全一致才算正確（不去空格、不轉全形）；
         正確時發隨機憑證，只存在伺服器記憶體、不設期限，伺服器重開後失效；
         輸錯不鎖定。
"""

import hmac
import secrets
from typing import Any, Optional

from app.config import load_settings


def check_pin(pin: Any) -> bool:
    """與設定檔的 PIN 完全一致才為 True。"""
    if not isinstance(pin, str):
        return False
    expected = load_settings().get("admin.pin")
    return hmac.compare_digest(pin.encode("utf-8"), str(expected).encode("utf-8"))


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
