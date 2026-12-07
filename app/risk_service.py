"""飲食紀錄與風險 API 的流程（D-101；D-121、D-123 起改為「從現在起 30 分鐘」）。

- 送出時間一律用伺服器時鐘（D-101）。
- 飲水量留空時用 R2 補值，以先前的飲食紀錄為歷史；補值另存（design B2）。
- 每次查詢目前風險、送出飲食紀錄、按重新計算，都以「現在」重算（D-121）：
  R21 挑最近 180 分鐘內最近 3 餐 → M2 encode_now_features → R10 assess_now（R4～R7）。
- 計算紀錄只在 (狀態, 等級) 與上一筆不同、或新發通知時存（D-123）。
- 高風險時依 R7 新增通知或沿用進行中的通知；通知表的 meal_time 欄存時窗起點（D-123）。
- 沒有模型時計算一律失敗（「目前無法計算」），可隨時重算。
- 回傳 (HTTP 狀態碼, 可轉成 JSON 的內容)；時間一律 ISO 8601（帶時區）；收到的時間換算成台北時間（D-104）。
"""

from datetime import datetime
from typing import Any, Callable, Optional
from zoneinfo import ZoneInfo

from app.config import load_settings
from app.model.deepsurv import encode_now_features, predict
from app.rules.diet_record import validate_diet_record
from app.rules.notification import NEW_NOTIFICATION, REUSE, scheduled_times
from app.rules.recent_meals import select_recent_meals
from app.rules.risk_level import percent_text
from app.rules.risk_pipeline import assess_now
from app.rules.water_imputation import water_feature
from app.storage import Storage

LEVEL_FIELDS = ("fiber", "fat", "stimulant")


def _iso(value: Optional[datetime]) -> Optional[str]:
    return None if value is None else value.isoformat()


def _parse_time(value: Any) -> Any:
    """帶時區的 ISO 8601 → 台北時間的 datetime（D-104）；無法解析或沒有時區時原樣回傳，交給 R1／R3 判為格式錯誤。"""
    if not isinstance(value, str):
        return value
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return value
    if parsed.tzinfo is None:
        return value
    return parsed.astimezone(ZoneInfo(load_settings().get("time.timezone")))


class RiskService:
    def __init__(self, storage: Callable[[], Storage], model, h0: Optional[float], clock: Callable[[], datetime]):
        self._storage = storage
        self._model = model
        self._h0 = h0 if h0 is not None else 0.0
        self._clock = clock

    # ---- 共用 ----
    def _model_for(self, features):
        def run():
            if self._model is None:
                raise RuntimeError("沒有模型檔（data/model/）")
            return predict(self._model, features)
        return run

    def _t_high(self) -> float:
        return load_settings().get("risk.t_high")

    def _notification_json(self, notification_id: Optional[int]) -> Optional[dict]:
        if notification_id is None:
            return None
        for note in self._storage().list_notifications():
            if note["id"] == notification_id:
                times = scheduled_times(note["first_notified_at"], note["meal_time"])
                return {"id": note["id"], "scheduled_times": [_iso(t) for t in times]}
        return None

    def _latest_notification(self) -> Optional[dict]:
        notes = self._storage().list_notifications()
        return max(notes, key=lambda n: n["first_notified_at"]) if notes else None

    def _risk_json(self, computation: dict, retry_available: bool) -> dict:
        p = computation["probability"]
        return {
            "status": computation["status"],
            "probability": p,
            "percent_text": None if p is None else percent_text(p),
            "level": computation["level"],
            "window_start": _iso(computation["window_start"]),
            "window_end": _iso(computation["window_end"]),
            "message": computation["message"],
            "retry_available": retry_available,
            "notification": self._notification_json(computation["notification_id"]),
        }

    def _recent(self, records: list, now: datetime) -> list:
        """R21：最近幾餐；飲水量用填寫值，留空用已存的補值（D-121）。"""
        items = [
            {**r, "time": r["meal_time"], "water_ml": r["water_ml"] if r["water_ml"] is not None else r["water_imputed_ml"]}
            for r in records
        ]
        return select_recent_meals(now, items)

    def _assess(self) -> Optional[dict]:
        """以現在重算；沒有紀錄或沒有近期進食時回傳只有 state 的內容。"""
        storage = self._storage()
        records = storage.list_diet_records()
        if not records:
            return {"state": "no_diet_record", "risk": None}
        now = self._clock()
        recent = self._recent(records, now)
        if not recent:
            return {"state": "no_recent_meal", "risk": None}  # D-121
        features = encode_now_features(
            now, [{k: m[k] for k in ("time", "fiber", "fat", "stimulant", "water_ml")} for m in recent]
        )
        latest = self._latest_notification()
        active_first = latest["first_notified_at"] if latest else None
        outcome = assess_now(self._model_for(features), self._h0, self._clock, self._t_high(), active_first)
        finished = self._clock()

        notification_id = None
        if outcome.notification == NEW_NOTIFICATION:
            notification_id = storage.add_notification(outcome.window_start, finished)  # D-123：存時窗起點
        elif outcome.notification == REUSE and latest is not None:
            notification_id = latest["id"]

        row = {
            "diet_record_id": recent[0]["id"],
            "started_at": now,
            "finished_at": finished,
            "status": outcome.status,
            "probability": outcome.probability,
            "level": outcome.level,
            "window_start": outcome.window_start,
            "window_end": outcome.window_end,
            "notification_id": notification_id,
            "message": outcome.message,
        }
        computations = storage.list_computations()
        last = computations[-1] if computations else None
        changed = last is None or (last["status"], last["level"]) != (row["status"], row["level"])
        if changed or outcome.notification == NEW_NOTIFICATION:  # D-123
            storage.add_computation(row)
        return {"state": outcome.status, "record_id": recent[0]["id"], "risk": self._risk_json(row, outcome.retry_available)}

    # ---- API ----
    def create(self, payload: Any) -> tuple:
        if not isinstance(payload, dict):
            return 400, {"error": "bad_request"}
        storage = self._storage()
        if storage.get_elder() is None:
            return 409, {"error": "no_elder"}

        entry = {
            "meal_time": _parse_time(payload.get("meal_time")),
            **{f: payload.get(f) for f in LEVEL_FIELDS},
            "water_ml": payload.get("water_ml"),
        }
        confirmed = payload.get("confirmed_over_limit") is True
        submitted_at = self._clock()  # 伺服器時鐘；不用裝置送來的時間（D-101）
        check = validate_diet_record(entry, submitted_at, confirmed_over_limit=confirmed)
        if not check.ok:
            return 422, {
                "error": "validation",
                "missing_fields": list(check.missing_fields),
                "invalid_fields": list(check.invalid_fields),
                "needs_confirmation": check.needs_confirmation,
            }

        imputed = None
        if entry["water_ml"] is None:
            history = [{"time": r["meal_time"], "water_ml": r["water_ml"]} for r in storage.list_diet_records()]
            imputed = water_feature(entry["meal_time"], None, history).value
        record_id = storage.add_diet_record({**entry, "confirmed_over_limit": confirmed}, imputed, submitted_at)
        result = self._assess()
        return 201, {"record_id": record_id, "state": result["state"], "risk": result["risk"]}

    def current(self) -> tuple:
        return 200, self._assess()

    def retry(self) -> tuple:
        """D-123：以現在再算一次；沒有近期進食時不能重算。"""
        result = self._assess()
        if result["risk"] is None:
            return 409, {"error": "retry_not_allowed"}
        return 200, result
