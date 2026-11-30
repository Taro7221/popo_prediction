"""飲食紀錄與風險 API 的流程（D-101）：R1 → R11 → R2 → M2 → R10（R4～R7）→ R11。

- 送出時間一律用伺服器時鐘（D-101）。
- 飲水量留空時用 R2 補值，以先前的飲食紀錄為歷史；補值另存（design B2）。
- 每一次計算（含重算、含不計算）都存一筆計算紀錄；重算狀態依紀錄還原。
- 高風險時依 R7 新增通知或沿用進行中的通知。
- 沒有模型時計算一律失敗（「目前無法計算」）。
- 回傳 (HTTP 狀態碼, 可轉成 JSON 的內容)；時間一律 ISO 8601（帶時區）；收到的時間換算成台北時間（D-104）。
"""

from datetime import datetime
from typing import Any, Callable, Optional
from zoneinfo import ZoneInfo

from app.config import load_settings
from app.model.deepsurv import encode_features, predict
from app.rules.diet_record import validate_diet_record
from app.rules.notification import NEW_NOTIFICATION, REUSE, scheduled_times
from app.rules.risk_level import percent_text
from app.rules.risk_pipeline import FAILED, NOT_COMPUTED, UNAVAILABLE_MESSAGE, MealComputation, RetryNotAllowed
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

    def _features(self, record: dict) -> list:
        water = record["water_ml"] if record["water_ml"] is not None else record["water_imputed_ml"]
        return encode_features(record["meal_time"], record["fiber"], record["fat"], record["stimulant"], water)

    def _run(self, record: dict, computation: MealComputation, action: Callable) -> tuple:
        """執行一次計算（start 或 retry），處理通知並存計算紀錄。"""
        storage = self._storage()
        latest = self._latest_notification()
        active_first = latest["first_notified_at"] if latest else None
        started = self._clock()
        outcome = action(active_first)
        finished = self._clock()

        notification_id = None
        if outcome.notification == NEW_NOTIFICATION:
            notification_id = storage.add_notification(record["meal_time"], finished)
        elif outcome.notification == REUSE and latest is not None:
            notification_id = latest["id"]

        row = {
            "diet_record_id": record["id"],
            "started_at": started,
            "finished_at": finished,
            "status": outcome.status,
            "probability": outcome.probability,
            "level": outcome.level,
            "window_start": outcome.window_start,
            "window_end": outcome.window_end,
            "notification_id": notification_id,
            "message": outcome.message,
        }
        storage.add_computation(row)
        return self._risk_json(row, outcome.retry_available)

    def _restore(self, record: dict) -> tuple:
        computations = self._storage().list_computations(record["id"])
        if not computations:
            # D-109：計算中斷，沒有計算紀錄；依 R10 還原，不補寫紀錄
            restored = MealComputation.interrupted(
                record["meal_time"], record["submitted_at"], self._model_for(self._features(record)),
                self._h0, self._clock, self._t_high(),
            )
            last = {
                "status": restored.status, "probability": None, "level": None, "window_start": None,
                "window_end": None, "notification_id": None,
                "message": UNAVAILABLE_MESSAGE if restored.status == FAILED else None,
            }
            return restored, last
        last = computations[-1]
        restored = MealComputation.resume(
            record["meal_time"], record["submitted_at"], self._model_for(self._features(record)),
            self._h0, self._clock, self._t_high(), last["status"], len(computations) - 1,
        )
        return restored, last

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
        record = storage.list_diet_records()[-1]
        assert record["id"] == record_id

        computation = MealComputation(
            record["meal_time"], submitted_at, self._model_for(self._features(record)),
            self._h0, self._clock, self._t_high(),
        )
        risk = self._run(record, computation, lambda active: computation.start(active))
        return 201, {"record_id": record_id, "risk": risk}

    def current(self) -> tuple:
        records = self._storage().list_diet_records()
        if not records:
            return 200, {"state": "no_diet_record", "risk": None}
        record = records[-1]
        restored, last = self._restore(record)
        risk = self._risk_json(last, restored.can_retry(self._clock()))
        return 200, {"state": last["status"], "record_id": record["id"], "risk": risk}

    def retry(self) -> tuple:
        records = self._storage().list_diet_records()
        if not records:
            return 409, {"error": "retry_not_allowed"}
        record = records[-1]
        restored, last = self._restore(record)
        if last["status"] == NOT_COMPUTED or not restored.can_retry(self._clock()):
            return 409, {"error": "retry_not_allowed"}
        try:
            risk = self._run(record, restored, lambda active: restored.retry(active))
        except RetryNotAllowed:
            return 409, {"error": "retry_not_allowed"}
        return 200, {"record_id": record["id"], "risk": risk}
