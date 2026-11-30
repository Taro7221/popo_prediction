"""其他前端 API 的流程（D-102、D-103）：長者、排便日誌、每日失禁、通知的按鈕與回報、畫面內容。

- 送出時間一律用伺服器時鐘；時間一律 ISO 8601（帶時區）。
- 排便日誌：R3 檢查 → R11；查看時依排便時間（沒有則送出時間）新的在上，同時間後送出的在上；
  每頁 bowel_log.page_size 筆（D-007、D-054、D-103）。
- 每日失禁：R9（D-018、D-076）。
- 按鈕紀錄（D-051）、回報（R8、D-075）、目前通知（R7 的 scheduled_times、shown_times）。
- 畫面內容：content/ 的文字與食物舉例（不含 _meta，每次重新讀檔）、圖示 SVG、設定檔數值（D-102）。
- 回傳 (HTTP 狀態碼, 可轉成 JSON 的內容)。
"""

import json
import math
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable, Optional
from zoneinfo import ZoneInfo

from app.config import load_settings
from app.risk_service import _iso, _parse_time
from app.rules.bowel_log import validate_bowel_log
from app.rules.incontinence_stats import daily_incontinence_count
from app.rules.notification import in_progress_until, scheduled_times, shown_times
from app.rules.report_label import validate_report
from app.storage import AlreadyReportedError, SecondElderError, Storage, UnknownNotificationError

CONTENT_DIR = Path(__file__).resolve().parent.parent / "content"
_PAGE = re.compile(r"^[1-9][0-9]*$")


class AppService:
    def __init__(self, storage: Callable[[], Storage], clock: Callable[[], datetime]):
        self._storage = storage
        self._clock = clock

    # ---- 長者 ----
    def elder(self) -> tuple:
        elder = self._storage().get_elder()
        if elder is None:
            return 200, {"exists": False}
        return 200, {"exists": True, "nickname": elder["nickname"]}

    def create_elder(self, payload: Any) -> tuple:
        if not isinstance(payload, dict):
            return 400, {"error": "bad_request"}
        nickname = payload.get("nickname")
        if not isinstance(nickname, str) or not nickname.strip():
            return 422, {"error": "validation", "invalid_fields": ["nickname"]}
        try:
            elder_id = self._storage().add_elder(nickname.strip(), self._clock())
        except SecondElderError:
            return 409, {"error": "second_elder"}
        return 201, {"id": elder_id}

    # ---- 排便日誌 ----
    def create_bowel_log(self, payload: Any) -> tuple:
        if not isinstance(payload, dict):
            return 400, {"error": "bad_request"}
        storage = self._storage()
        if storage.get_elder() is None:
            return 409, {"error": "no_elder"}
        entry = {
            "unrecorded": payload.get("unrecorded") is True,
            "bowel_time": _parse_time(payload.get("bowel_time")),
            "bristol": payload.get("bristol"),
            "incontinent": payload.get("incontinent"),
        }
        submitted_at = self._clock()  # 伺服器時鐘
        check = validate_bowel_log(entry, submitted_at)
        if not check.ok:
            return 422, {
                "error": "validation",
                "missing_fields": list(check.missing_fields),
                "invalid_fields": list(check.invalid_fields),
            }
        if entry["unrecorded"]:
            # D-074：「未記錄」時其他欄位不檢查；只存得下格式正確的值
            entry = {
                "unrecorded": True,
                "bowel_time": entry["bowel_time"] if isinstance(entry["bowel_time"], datetime) else None,
                "bristol": entry["bristol"] if type(entry["bristol"]) is int else None,
                "incontinent": entry["incontinent"] if type(entry["incontinent"]) is bool else None,
            }
        return 201, {"id": storage.add_bowel_log(entry, submitted_at)}

    def list_bowel_logs(self, page_text: Optional[str]) -> tuple:
        if page_text is None:
            page_text = "1"
        if not _PAGE.match(page_text):
            return 400, {"error": "bad_request"}
        page = int(page_text)
        size = load_settings().get("bowel_log.page_size")
        logs = sorted(
            self._storage().list_bowel_logs(),
            key=lambda log: (log["bowel_time"] or log["submitted_at"], log["id"]),
            reverse=True,
        )
        chosen = logs[(page - 1) * size: page * size]
        items = [
            {
                "id": log["id"],
                "unrecorded": log["unrecorded"],
                "bowel_time": _iso(log["bowel_time"]),
                "bristol": log["bristol"],
                "incontinent": log["incontinent"],
                "submitted_at": _iso(log["submitted_at"]),
            }
            for log in chosen
        ]
        return 200, {"items": items, "page": page, "total_pages": math.ceil(len(logs) / size)}

    # ---- 每日失禁 ----
    def daily_incontinence(self, date_text: Optional[str]) -> tuple:
        if date_text is None:
            zone = ZoneInfo(load_settings().get("time.timezone"))
            day = self._clock().astimezone(zone).date()
        else:
            try:
                day = date.fromisoformat(date_text)
            except ValueError:
                return 400, {"error": "bad_request"}
        storage = self._storage()
        reports = []
        for note in storage.list_notifications():
            report = storage.get_report(note["id"])
            if report is not None:
                reports.append({"option": report["option"], "notified_at": note["first_notified_at"]})
        count = daily_incontinence_count(day, reports, storage.list_bowel_logs())
        return 200, {"date": day.isoformat(), "count": count}

    # ---- 通知 ----
    def acknowledge(self, notification_id: int) -> tuple:
        try:
            self._storage().add_acknowledgement(notification_id, self._clock())
        except UnknownNotificationError:
            return 404, {"error": "not_found"}
        return 201, {}

    def report(self, notification_id: int, payload: Any) -> tuple:
        if not isinstance(payload, dict):
            return 400, {"error": "bad_request"}
        storage = self._storage()
        if not any(n["id"] == notification_id for n in storage.list_notifications()):
            return 404, {"error": "not_found"}
        option = payload.get("option")
        existing = storage.get_report(notification_id)
        check = validate_report([] if option is None else [option], None if existing is None else existing["option"])
        if not check.ok:
            return (409 if check.error == "already_reported" else 422), {"error": check.error}
        try:
            storage.add_report(notification_id, option, self._clock())
        except AlreadyReportedError:
            return 409, {"error": "already_reported"}
        return 201, {}

    def current_notification(self) -> tuple:
        storage = self._storage()
        notes = storage.list_notifications()
        if not notes:
            return 200, {"notification": None}
        note = max(notes, key=lambda n: (n["first_notified_at"], n["id"]))
        acknowledged = storage.first_acknowledged_at(note["id"])
        report = storage.get_report(note["id"])
        first, meal = note["first_notified_at"], note["meal_time"]
        return 200, {"notification": {
            "id": note["id"],
            "meal_time": _iso(meal),
            "scheduled_times": [_iso(t) for t in scheduled_times(first, meal)],
            "shown_times": [_iso(t) for t in shown_times(first, meal, acknowledged)],
            "in_progress_until": _iso(in_progress_until(first)),  # D-108
            "acknowledged_at": _iso(acknowledged),
            "report": None if report is None else {"option": report["option"], "reported_at": _iso(report["reported_at"])},
        }}

    # ---- 畫面內容 ----
    def ui(self) -> tuple:
        def read(name: str) -> dict:
            data = json.loads((CONTENT_DIR / name).read_text(encoding="utf-8"))
            data.pop("_meta", None)
            return data

        settings = load_settings()
        icons = {f"icons/{p.name}": p.read_text(encoding="utf-8") for p in sorted((CONTENT_DIR / "icons").glob("*.svg"))}
        return 200, {
            "text": read("ui-text.zh-TW.json"),
            "food_examples": read("food-examples.json"),
            "icons": icons,
            "settings": {
                "min_font_px": settings.get("ui.min_font_px"),
                "water_upper_limit_ml": settings.get("water.upper_limit_ml"),
                "late_entry_limit_minutes": settings.get("risk.late_entry_limit_minutes"),
                "window_minutes": settings.get("risk.window_minutes"),
                "notification_poll_ms": settings.get("ui.notification_poll_seconds") * 1000,  # D-108：前端不換算
            },
        }
