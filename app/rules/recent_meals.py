"""R21 挑選「現在」要看的最近幾餐（D-121）。

- 取 now − lookback < 進食時間 ≤ now 的餐（含剛好在 now 進食的），最近的排第一，最多 max_meals 筆。
- lookback、max_meals 讀自設定檔 nowcast.lookback_minutes、nowcast.max_meals。
- 訓練資料（devtools/nowcast.py）與執行時（app/risk_service.py）共用這一條規則。
"""

from datetime import datetime, timedelta
from typing import Any, Mapping, Optional, Sequence

from app.config import load_settings


def select_recent_meals(
    now: datetime,
    meals: Sequence[Mapping[str, Any]],
    lookback_minutes: Optional[int] = None,
    max_meals: Optional[int] = None,
) -> list:
    if now.tzinfo is None:
        raise ValueError("時間必須帶有時區")
    settings = load_settings()
    if lookback_minutes is None:
        lookback_minutes = settings.get("nowcast.lookback_minutes")
    if max_meals is None:
        max_meals = settings.get("nowcast.max_meals")
    earliest = now - timedelta(minutes=lookback_minutes)
    chosen = []
    for index, meal in enumerate(meals):
        if meal["time"].tzinfo is None:
            raise ValueError("時間必須帶有時區")
        if earliest < meal["time"] <= now:
            chosen.append((index, meal))
    chosen.sort(key=lambda pair: (-pair[1]["time"].timestamp(), pair[0]))  # 最近的排第一；同一時間照輸入順序
    return [meal for _, meal in chosen[:max_meals]]
