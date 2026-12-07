"""R10 風險計算流程（FR-04），流程邏輯部分。

規則來源：
- D-008：每筆飲食紀錄新增後計算一次；沒有其他觸發，也不定時重算。
- D-049、D-091（TQ-16）：送出時間 ≥ 進食時間＋risk.late_entry_limit_minutes（30）→ 儲存但不計算、不通知。
- D-028、D-079：計算失敗或逾時 →「目前無法計算」、不通知、可重算；每一次計算各自計時。
- D-053、D-091：第一次之外最多重算 risk.max_retries（3）次；都失敗 →「請改用原本的照顧方式」；
  重算的時窗仍從進食時間起算；時窗結束（≥ 進食時間＋30 分鐘）後不再重算。
- 每次計算：模型 → R4 換算 → R5 檢查 → R6 等級 → R7 通知。
- 模型、H0、T_high、時鐘由呼叫端傳入；資料表、API、真正的模型在 T-45 接上（D-091）。
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable, Optional

from app.config import load_settings
from app.rules.notification import NO_NOTIFICATION, on_new_result
from app.rules.output_check import check_output
from app.rules.probability import convert
from app.rules.risk_level import display

OK, FAILED, GAVE_UP, NOT_COMPUTED = "ok", "failed", "gave_up", "not_computed"
NO_DIET_RECORD, NOT_STARTED = "no_diet_record", "not_started"
UNAVAILABLE_MESSAGE = "目前無法計算"  # D-028
GAVE_UP_MESSAGE = "請改用原本的照顧方式"  # D-053


class RetryNotAllowed(Exception):
    """現在不能重新計算。"""


@dataclass(frozen=True)
class Outcome:
    status: str
    probability: Optional[float] = None
    percent_text: Optional[str] = None
    level: Optional[str] = None
    window_start: Optional[datetime] = None
    window_end: Optional[datetime] = None
    notification: str = NO_NOTIFICATION
    message: Optional[str] = None
    retry_available: bool = False


class MealComputation:
    """一筆飲食紀錄的風險計算與重算狀態。"""

    def __init__(
        self,
        meal_time: datetime,
        submitted_at: datetime,
        model: Callable[[], float],
        h0: float,
        clock: Callable[[], datetime],
        t_high: Optional[float] = None,
    ):
        settings = load_settings()
        self.meal_time = meal_time
        self.submitted_at = submitted_at
        self._model = model
        self._h0 = h0
        self._clock = clock
        self._t_high = t_high
        self._late_limit = timedelta(minutes=settings.get("risk.late_entry_limit_minutes"))
        self._window_end = meal_time + timedelta(minutes=settings.get("risk.window_minutes"))
        self._max_retries = settings.get("risk.max_retries")
        self._started = False
        self.retries_used = 0
        self.status = NOT_STARTED

    @classmethod
    def resume(
        cls,
        meal_time: datetime,
        submitted_at: datetime,
        model: Callable[[], float],
        h0: float,
        clock: Callable[[], datetime],
        t_high: Optional[float],
        status: str,
        retries_used: int,
    ) -> "MealComputation":
        """依資料庫的紀錄還原狀態（已經 start 過；D-101）。"""
        computation = cls(meal_time, submitted_at, model, h0, clock, t_high)
        computation._started = True
        computation.status = status
        computation.retries_used = retries_used
        return computation

    @classmethod
    def interrupted(
        cls,
        meal_time: datetime,
        submitted_at: datetime,
        model: Callable[[], float],
        h0: float,
        clock: Callable[[], datetime],
        t_high: Optional[float],
    ) -> "MealComputation":
        """飲食紀錄已存、卻沒有任何計算紀錄（兩次寫入之間中斷；D-109）。

        補登已超過時間 → 不計算（D-049、D-091）；其他 → 視為第一次計算失敗，尚未重試（D-028、D-053）。
        """
        computation = cls(meal_time, submitted_at, model, h0, clock, t_high)
        late = submitted_at >= meal_time + computation._late_limit
        return cls.resume(meal_time, submitted_at, model, h0, clock, t_high, NOT_COMPUTED if late else FAILED, 0)

    # ---- 觸發 ----
    def start(self, active_first_notified_at: Optional[datetime] = None) -> Outcome:
        if self._started:
            raise RuntimeError("每筆飲食紀錄只計算一次（D-008）")
        self._started = True
        if self.submitted_at >= self.meal_time + self._late_limit:
            self.status = NOT_COMPUTED  # D-049、D-091
            return Outcome(status=NOT_COMPUTED)
        return self._attempt(active_first_notified_at)

    def can_retry(self, now: datetime) -> bool:
        return self.status == FAILED and self.retries_used < self._max_retries and now < self._window_end

    def retry(self, active_first_notified_at: Optional[datetime] = None) -> Outcome:
        if not self.can_retry(self._clock()):
            raise RetryNotAllowed("現在不能重新計算")
        self.retries_used += 1
        return self._attempt(active_first_notified_at)

    # ---- 一次計算 ----
    def _attempt(self, active_first_notified_at: Optional[datetime]) -> Outcome:
        started_at = self._clock()  # 每一次各自計時（D-079）
        r, result = None, None
        try:
            r = self._model()
        except Exception:
            r = None
        finished_at = self._clock()
        if r is not None:
            try:
                result = convert(self._h0, r, self.meal_time)  # 時窗從進食時間起算
            except Exception:
                result = None

        check = check_output(r, result, started_at, finished_at)
        if not check.ok:
            return self._failure(finished_at)

        shown = display(check.probability, self._t_high)
        self.status = OK
        return Outcome(
            status=OK,
            probability=check.probability,
            percent_text=shown.percent_text,
            level=shown.level,
            window_start=check.window_start,
            window_end=check.window_end,
            notification=on_new_result(shown.level, active_first_notified_at, finished_at),
        )

    def _failure(self, now: datetime) -> Outcome:
        if self.retries_used >= self._max_retries:
            self.status = GAVE_UP
            return Outcome(status=GAVE_UP, message=GAVE_UP_MESSAGE)
        self.status = FAILED
        return Outcome(status=FAILED, message=UNAVAILABLE_MESSAGE, retry_available=self.can_retry(now))


def assess_now(
    model: Callable[[], float],
    h0: float,
    clock: Callable[[], datetime],
    t_high: Optional[float] = None,
    active_first_notified_at: Optional[datetime] = None,
) -> Outcome:
    """D-121、D-123：「從現在起 30 分鐘」；時窗起點＝開始計算的現在。失敗可隨時重算，沒有「放棄計算」。"""
    started_at = clock()
    r, result = None, None
    try:
        r = model()
    except Exception:
        r = None
    finished_at = clock()
    if r is not None:
        try:
            result = convert(h0, r, started_at)  # 時窗從現在起算（D-121）
        except Exception:
            result = None

    check = check_output(r, result, started_at, finished_at)
    if not check.ok:
        return Outcome(status=FAILED, message=UNAVAILABLE_MESSAGE, retry_available=True)

    shown = display(check.probability, t_high)
    return Outcome(
        status=OK,
        probability=check.probability,
        percent_text=shown.percent_text,
        level=shown.level,
        window_start=check.window_start,
        window_end=check.window_end,
        notification=on_new_result(shown.level, active_first_notified_at, finished_at),
    )


def display_state(computation: Optional[MealComputation]) -> str:
    """畫面狀態；還沒有任何飲食紀錄時為 no_diet_record（說明文字待 D-062）。"""
    if computation is None:
        return NO_DIET_RECORD
    return computation.status
