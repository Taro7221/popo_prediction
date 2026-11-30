"""T-77：理論上限分析（開發工具；D-118）。

以模擬器真正的每分鐘排便機率，算出每一餐「30 分鐘內排便」的機率，在測試集上執行 R15，
得到 Precision、Recall 的上限。只讀取 data/simulated，不改模擬參數、不改模型、不寫入任何檔案。

- 每分鐘機率：用 elders.csv、meals.csv、ground_truth.json（參數、實際飲水量）重建，呼叫模擬器原本的 _hazard。
- A（不看排便歷史）、B（含排便歷史：上次排便後的不應期內不算）。
- 標籤：模擬器的 meal_outcomes（與 T-73 相同）。

用法：python -m devtools.oracle_bound [資料夾，預設為設定檔 storage.simulated_dir]
"""

import argparse
import bisect
import csv
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional, Sequence
from zoneinfo import ZoneInfo

from app.config import load_settings
from devtools import simulate
from devtools.threshold_search import search_threshold

PROJECT_DIR = Path(__file__).resolve().parent.parent
ELDER_FLOATS = ("baseline_daily", "response_strength", "incontinence_rate", "bristol_mean", "water_daily_mean_ml")


@dataclass
class Dataset:
    params: dict
    sim: simulate.Simulation
    split: dict
    hazards: dict
    labels: dict
    origin: datetime


def oracle_probability(
    hazard: Sequence[float],
    meal_minute: int,
    next_meal_minute: int,
    window: int,
    last_event_minute: Optional[int] = None,
    refractory: int = 0,
) -> float:
    """第 meal_minute＋1 ～ min(meal_minute＋window, next_meal_minute−1, 結束) 分鐘內排便的機率。"""
    start = meal_minute + 1
    if last_event_minute is not None:
        start = max(start, last_event_minute + refractory)
    end = min(meal_minute + window, next_meal_minute - 1, len(hazard) - 1)
    survive = 1.0
    for i in range(start, end + 1):
        survive *= 1.0 - hazard[i]
    return 1.0 - survive


def _read_csv(path: Path) -> list:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _bool(text: str) -> bool:
    return text == "true"


def load(data_dir) -> Dataset:
    directory = Path(data_dir)
    truth = json.loads((directory / "ground_truth.json").read_text(encoding="utf-8"))
    params = truth["params"]
    water_true = truth["water_ml_true"]
    start = date.fromisoformat(params["scale.start_date"])
    origin = datetime(start.year, start.month, start.day, tzinfo=ZoneInfo("Asia/Taipei"))
    n_days = params["scale.days"]

    sim = simulate.Simulation(ground_truth=truth)
    for row in _read_csv(directory / "elders.csv"):
        sim.elders.append({"elder_id": row["elder_id"], **{k: float(row[k]) for k in ELDER_FLOATS}})
    for row in _read_csv(directory / "meals.csv"):
        sim.meals.append({
            "meal_id": row["meal_id"],
            "elder_id": row["elder_id"],
            "time": datetime.fromisoformat(row["time"]),
            "kind": row["kind"],
            "fiber": row["fiber"],
            "fat": row["fat"],
            "stimulant": row["stimulant"],
            "water_ml": int(row["water_ml"]) if row["water_ml"] else None,
            "water_ml_true": water_true[row["meal_id"]],
            "unreported": _bool(row["unreported"]),
        })
    for row in _read_csv(directory / "bowel_events.csv"):
        sim.events.append({
            "elder_id": row["elder_id"],
            "time": datetime.fromisoformat(row["time"]),
            "bristol": int(row["bristol"]),
            "incontinent": _bool(row["incontinent"]),
            "unrecorded": _bool(row["unrecorded"]),
        })
    split = {row["meal_id"]: row["set"] for row in _read_csv(directory / "split.csv")}

    # 每分鐘機率：交給模擬器原本的 _hazard（需要它內部用的 _minute、_day）
    hazards = {}
    for elder in sim.elders:
        meals = []
        for m in sim.meals:
            if m["elder_id"] == elder["elder_id"]:
                minute = _minutes(m["time"], origin)
                meals.append({**m, "_minute": minute, "_day": minute // simulate.MINUTES_PER_DAY})
        meals.sort(key=lambda m: m["_minute"])
        hazards[elder["elder_id"]] = list(simulate._hazard(params, elder, meals, n_days)[0])

    window = params["observation.positive_window_minutes"]
    labels = {o["meal_id"]: o["event"] == 1 and o["duration"] <= window
              for o in simulate.meal_outcomes(sim, params)}
    return Dataset(params=params, sim=sim, split=split, hazards=hazards, labels=labels, origin=origin)


def _minutes(moment: datetime, origin: datetime) -> int:
    return int((moment - origin) / timedelta(minutes=1))


def meal_probabilities(data: Dataset, use_history: bool) -> dict:
    p = data.params
    window = p["observation.positive_window_minutes"]
    refractory = p["response.refractory_minutes"]
    total = p["scale.days"] * simulate.MINUTES_PER_DAY

    events_by_elder = {}
    for e in data.sim.events:
        events_by_elder.setdefault(e["elder_id"], []).append(_minutes(e["time"], data.origin))
    meals_by_elder = {}
    for m in data.sim.meals:
        meals_by_elder.setdefault(m["elder_id"], []).append((_minutes(m["time"], data.origin), m["meal_id"]))

    result = {}
    for elder_id, meals in meals_by_elder.items():
        meals.sort()
        events = sorted(events_by_elder.get(elder_id, []))
        hazard = data.hazards[elder_id]
        for i, (minute, meal_id) in enumerate(meals):
            next_minute = meals[i + 1][0] if i + 1 < len(meals) else total
            last = None
            if use_history:
                j = bisect.bisect_right(events, minute)  # 進食當下（同一分鐘）的排便也算歷史
                last = events[j - 1] if j > 0 else None
            result[meal_id] = oracle_probability(hazard, minute, next_minute, window, last, refractory)
    return result


def run(data_dir) -> dict:
    data = load(data_dir)
    test_ids = [m["meal_id"] for m in data.sim.meals if data.split[m["meal_id"]] == "test"]
    actual = [data.labels[k] for k in test_ids]
    summary = {"test_meals": len(test_ids), "test_positives": sum(actual)}
    for key, use_history in (("without_history", False), ("with_history", True)):
        probs = meal_probabilities(data, use_history)
        chosen = [probs[k] for k in test_ids]
        summary[key] = search_threshold(chosen, actual)
        summary[key + "_mean_probability"] = sum(chosen) / len(chosen)
    return summary


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="理論上限分析（D-118）")
    parser.add_argument("data_dir", nargs="?", default=None)
    args = parser.parse_args(argv)
    data_dir = args.data_dir or PROJECT_DIR / load_settings().get("storage.simulated_dir")
    s = run(data_dir)
    print(f"測試集 {s['test_meals']} 餐；陽性 {s['test_positives']}（{s['test_positives'] / s['test_meals']:.4f}）")
    for key, name in (("without_history", "A 不看排便歷史"), ("with_history", "B 含排便歷史")):
        r = s[key]
        e = r.evaluation
        print(f"{name}：平均機率 {s[key + '_mean_probability']:.4f}；T_high＝{r.t_high!r}；情況＝{r.case}")
        print(f"  TP {e.tp}、FP {e.fp}、FN {e.fn}、TN {e.tn}；Precision {e.precision!r}；Recall {e.recall!r}")


if __name__ == "__main__":
    main()
