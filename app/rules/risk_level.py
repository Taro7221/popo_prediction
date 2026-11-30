"""R6 風險等級與顯示（FR-05）。

規則來源：
- D-037：機率 ≥ 門檻就算較高的那一級（T_high、T_low 皆同）。
- D-038：等級依實際計算值判定，不依畫面上的整數。
- D-043：T_low ＝ T_high × 設定檔 risk.t_low_ratio。
- D-030：機率以整數百分比顯示。
- D-039、D-090：一般四捨五入（0.5 進位，不用 round()）；先取浮點數的最短十進位表示（repr）
  再轉成 Decimal，避免 0.695 被存成 0.69499999… 而顯示成 69%。
- T_high 讀自設定檔 risk.t_high（由 T-55 產出；未決定時報 UndecidedValueError）。
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from app.config import load_settings

HIGH, MEDIUM, LOW = "高", "中", "低"


@dataclass(frozen=True)
class RiskDisplay:
    level: str
    percent_text: str


def _thresholds(t_high: Optional[float]) -> tuple[float, float]:
    settings = load_settings()
    if t_high is None:
        t_high = settings.get("risk.t_high")
    return t_high, t_high * settings.get("risk.t_low_ratio")


def risk_level(probability: float, t_high: Optional[float] = None) -> str:
    high, low = _thresholds(t_high)
    if probability >= high:
        return HIGH
    if probability >= low:
        return MEDIUM
    return LOW


def percent_text(probability: float) -> str:
    percent = (Decimal(repr(probability)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    return f"{int(percent)}%"


def display(probability: float, t_high: Optional[float] = None) -> RiskDisplay:
    return RiskDisplay(level=risk_level(probability, t_high), percent_text=percent_text(probability))
