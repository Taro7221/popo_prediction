"""R4 Breslow 估計與機率換算（FR-04）。

規則來源：
- D-010：以 Breslow 估計法估計基準風險函數，再把 DeepSurv 的相對風險換算成 30 分鐘內的機率。
- D-078：H0(t) ＝ Σ（tᵢ ≤ t）dᵢ ÷ Σ（觀察時間 ≥ tᵢ）exp(r)；
         第 30 分鐘的排便算進去；同一時間點被截斷的餐次算在觀察中；
         exp(r) 溢位時機率視為 1；r 為 NaN 或無限大時不在這裡擋，交給 R5。
- D-024：時窗從進食時間起算；長度讀自設定檔 risk.window_minutes。

H0 用哪一份資料估計（訓練集＋驗證集，D-078）由呼叫端（T-52 訓練流程）負責。
"""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional, Sequence

from app.config import load_settings


def _window_minutes() -> float:
    return load_settings().get("risk.window_minutes")


@dataclass(frozen=True)
class ProbabilityResult:
    probability: float
    window_start: datetime
    window_end: datetime


def baseline_cumulative_hazard(
    durations: Sequence[float],
    events: Sequence[int],
    risk_scores: Sequence[float],
    horizon_minutes: Optional[float] = None,
) -> float:
    """Breslow 估計的基準累積風險 H0(horizon)。"""
    if not (len(durations) == len(events) == len(risk_scores)):
        raise ValueError("durations、events、risk_scores 的長度必須相同")
    if horizon_minutes is None:
        horizon_minutes = _window_minutes()

    weights = [math.exp(r) for r in risk_scores]
    event_times = sorted({t for t, e in zip(durations, events) if e == 1 and t <= horizon_minutes})

    terms = []
    for t in event_times:
        d = sum(1 for tj, e in zip(durations, events) if e == 1 and tj == t)
        # 觀察時間 ≥ t 的餐次都在觀察中（含同一時間點被截斷的餐次）
        at_risk = math.fsum(w for tj, w in zip(durations, weights) if tj >= t)
        terms.append(d / at_risk)
    return math.fsum(terms)


def event_probability(h0: float, r: float) -> float:
    """機率 ＝ 1 − exp(−H0 × exp(r))。"""
    if h0 == 0:
        return 0.0
    try:
        relative = math.exp(r)
    except OverflowError:
        return 1.0  # D-078：exp(r) 溢位時機率視為 1
    return -math.expm1(-h0 * relative)


def convert(h0: float, r: float, meal_time: datetime) -> ProbabilityResult:
    """換算機率，並附上從進食時間起算的時窗。"""
    return ProbabilityResult(
        probability=event_probability(h0, r),
        window_start=meal_time,
        window_end=meal_time + timedelta(minutes=_window_minutes()),
    )
