"""R14 資料切分（開發工具；D-021、D-044、D-056、D-085）。

規則：
- 以每位長者的餐次為單位，依進食時間排序後切分（D-021）。
- 訓練＝⌊n × 訓練比例⌋、驗證＝⌊n × 驗證比例⌋，比例讀自設定檔 split.ratios（D-044）；
  各自無條件捨去，餘數給測試集（D-085）。
- 同一時間點的紀錄分在同一集合（D-056）；跨過切點時整組放到較早的集合（D-085）。
"""

from collections import defaultdict
from fractions import Fraction
from typing import Any, Iterable, Mapping

from app.config import load_settings

TRAIN, VAL, TEST = "train", "val", "test"


def _ratios() -> tuple[Fraction, Fraction]:
    train, val, _ = (Fraction(str(r)) for r in load_settings().get("split.ratios"))
    return train, val  # 用分數計算，避免浮點誤差（例如 100 × 0.7 不是剛好 70）


def _push_past_ties(times: list, cut: int) -> int:
    """切點落在同一時間點的一組中間時，把整組留在較早的集合。"""
    while 0 < cut < len(times) and times[cut] == times[cut - 1]:
        cut += 1
    return cut


def split_meals(meals: Iterable[Mapping[str, Any]]) -> dict:
    """回傳 {meal_id: "train"／"val"／"test"}。"""
    train_ratio, val_ratio = _ratios()
    by_elder = defaultdict(list)
    for meal in meals:
        by_elder[meal["elder_id"]].append(meal)

    assignment = {}
    for elder_id in sorted(by_elder):
        ordered = sorted(by_elder[elder_id], key=lambda m: (m["time"], m["meal_id"]))
        times = [m["time"] for m in ordered]
        n = len(ordered)
        n_train, n_val = int(n * train_ratio), int(n * val_ratio)
        cut1 = _push_past_ties(times, n_train)
        cut2 = _push_past_ties(times, max(cut1, n_train + n_val))
        for i, meal in enumerate(ordered):
            assignment[meal["meal_id"]] = TRAIN if i < cut1 else VAL if i < cut2 else TEST
    return assignment
