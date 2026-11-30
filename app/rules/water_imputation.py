"""R2 飲水量補值（FR-01）。

規則來源：
- D-004：飲水量留空時，用這位長者最近一段期間的飲水量平均補上；沒有紀錄時用預設值 W0。
- D-046：期間＝設定檔 water.average_days（7 天），包含剛好 7 天前；只用照顧者實際填寫的值，補過的值不納入。
- D-092：以進食時間為準往前算，不含進食時間當下；平均不四捨五入。
- D-071：W0 ＝ water.default_daily_ml ÷ water.default_meals_per_day（每日餐次待確認；null 時報錯，D-073）。
- design B2：補值另存，不修改原始紀錄。
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Iterable, Mapping, Optional

from app.config import load_settings


@dataclass(frozen=True)
class WaterValue:
    value: float
    imputed: bool


def _require_aware(moment: datetime) -> None:
    if moment.tzinfo is None:
        raise ValueError("時間必須帶有時區")


def _default_w0() -> float:
    settings = load_settings()
    return settings.get("water.default_daily_ml") / settings.get("water.default_meals_per_day")


def water_feature(
    meal_time: datetime,
    recorded_ml: Optional[float],
    history: Iterable[Mapping[str, Any]],
) -> WaterValue:
    """這一餐用來計算的飲水量。"""
    _require_aware(meal_time)
    if recorded_ml is not None:
        return WaterValue(value=recorded_ml, imputed=False)

    earliest = meal_time - timedelta(days=load_settings().get("water.average_days"))
    values = []
    for record in history:
        _require_aware(record["time"])
        if record["water_ml"] is not None and earliest <= record["time"] < meal_time:
            values.append(record["water_ml"])
    if values:
        return WaterValue(value=sum(values) / len(values), imputed=True)
    return WaterValue(value=_default_w0(), imputed=True)
