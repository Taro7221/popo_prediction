"""R5 模型輸出檢查（FR-04）。

規則來源：
- D-028：檢查不通過 → 顯示「目前無法計算」，不顯示任何機率（也不沿用舊結果），不發通知。
- D-009：每一次計算最長時間讀自設定檔 risk.compute_timeout_seconds；剛好等於仍通過。
- D-079：R5 只檢查機率與起算時間，不檢查風險等級（交給 R6）；
         每一次計算各自計時，「重新計算」從按下的那一刻起算。
- D-078：r 為 NaN 或無限大時由 R5 擋下。
"""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from app.config import load_settings
from app.rules.probability import ProbabilityResult

UNAVAILABLE_MESSAGE = "目前無法計算"  # D-028


@dataclass(frozen=True)
class OutputCheck:
    ok: bool
    probability: Optional[float]
    window_start: Optional[datetime]
    window_end: Optional[datetime]
    notify_allowed: bool
    message: Optional[str]


_FAILED = OutputCheck(
    ok=False,
    probability=None,
    window_start=None,
    window_end=None,
    notify_allowed=False,
    message=UNAVAILABLE_MESSAGE,
)


def _timeout() -> timedelta:
    return timedelta(seconds=load_settings().get("risk.compute_timeout_seconds"))


def _is_finite_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def check_output(
    r: Optional[float],
    result: Optional[ProbabilityResult],
    started_at: datetime,
    finished_at: datetime,
) -> OutputCheck:
    """檢查模型輸出；不通過時一律回傳「目前無法計算」，不帶任何舊值。"""
    if not _is_finite_number(r):
        return _FAILED
    if result is None:
        return _FAILED
    p = result.probability
    if not _is_finite_number(p) or not (0.0 <= p <= 1.0):
        return _FAILED
    if result.window_start is None or result.window_end is None:
        return _FAILED
    if finished_at - started_at > _timeout():
        return _FAILED
    return OutputCheck(
        ok=True,
        probability=p,
        window_start=result.window_start,
        window_end=result.window_end,
        notify_allowed=True,
        message=None,
    )
