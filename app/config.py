"""讀取 config/settings.json（D-073）。

設定檔格式：兩層分類，每個參數為 {"value": ..., "source": "決策或 REQ 編號"}。
尚未決定的值寫 null；讀取時一律報錯，不得以暫定值代替（CLAUDE.md 規則 2）。
"""

import json
from pathlib import Path
from typing import Any

SETTINGS_PATH = Path(__file__).resolve().parent.parent / "config" / "settings.json"


class SettingsError(Exception):
    """設定檔格式錯誤。"""


class UndecidedValueError(SettingsError):
    """參數尚未決定（值為 null）。"""


class Settings:
    def __init__(self, entries: dict[str, dict[str, Any]]):
        self._entries = entries

    def keys(self) -> list[str]:
        return list(self._entries)

    def _entry(self, key: str) -> dict[str, Any]:
        if key not in self._entries:
            raise KeyError(f"設定檔沒有參數 {key}")
        return self._entries[key]

    def source(self, key: str) -> str:
        return self._entry(key)["source"]

    def is_decided(self, key: str) -> bool:
        return self._entry(key)["value"] is not None

    def get(self, key: str) -> Any:
        entry = self._entry(key)
        if entry["value"] is None:
            raise UndecidedValueError(
                f"參數 {key} 尚未決定（出處：{entry['source']}），請先在 decisions.md 決定後填入設定檔"
            )
        return entry["value"]


def load_settings(path: Path | None = None) -> Settings:
    path = SETTINGS_PATH if path is None else Path(path)
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)

    entries: dict[str, dict[str, Any]] = {}
    for group, params in raw.items():
        if not isinstance(params, dict):
            raise SettingsError(f"分類 {group} 的格式錯誤")
        for name, entry in params.items():
            key = f"{group}.{name}"
            if not isinstance(entry, dict) or "value" not in entry:
                raise SettingsError(f"參數 {key} 缺少 value 欄位")
            source = entry.get("source")
            if not isinstance(source, str) or not source.strip():
                raise SettingsError(f"參數 {key} 缺少出處（source）")
            entries[key] = {"value": entry["value"], "source": source}
    return Settings(entries)
