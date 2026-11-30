"""R13 模擬資料產生器（開發工具，NFR-03）。

依 simulation-plan.md、D-011、D-034、D-057、D-069～D-071、D-083 產生模擬長者的進食與排便資料。
參數讀自 config/simulation.json；全部由固定規則加固定隨機種子產生，每次結果相同（CLAUDE.md 規則 4、D-057）。

模型：每位長者、每一分鐘的排便機率 ＝ min(1, 平日基準 ÷ 1440 ＋ Σ 各餐的餐後反應)（D-083 規則 7）。
排便機率只取決於進食與飲水（事先算好），排便本身只透過不應期影響之後的排便，
所以先算出每分鐘的機率，再用累積風險一次找出下一次排便的分鐘（與逐分鐘抽樣的機率分布相同）。

用法：python -m devtools.simulate --out <資料夾>
"""

import argparse
import bisect
import csv
import itertools
import json
import math
import random
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence
from zoneinfo import ZoneInfo

from app.config import load_settings

SIMULATION_JSON = Path(__file__).resolve().parent.parent / "config" / "simulation.json"
LEVELS = ("少", "適中", "多")
MINUTES_PER_DAY = 1440
MAIN, SNACK = "正餐", "點心"

ELDER_COLUMNS = ["elder_id", "baseline_daily", "response_strength", "incontinence_rate", "bristol_mean", "water_daily_mean_ml"]
MEAL_COLUMNS = ["meal_id", "elder_id", "time", "kind", "fiber", "fat", "stimulant", "water_ml", "unreported"]
EVENT_COLUMNS = ["elder_id", "time", "bristol", "incontinent", "unrecorded"]

_CERTAIN = 50.0  # 機率為 1 的那一分鐘：−log(1 − h) 以一個夠大的有限值代替


@dataclass
class Simulation:
    elders: list = field(default_factory=list)
    meals: list = field(default_factory=list)
    events: list = field(default_factory=list)
    ground_truth: dict = field(default_factory=dict)


# ---------------------------------------------------------------- 參數
def load_params(path: Optional[Path] = None) -> dict:
    """讀 config/simulation.json；任何值是 null 就報 UndecidedValueError。"""
    settings = load_settings(SIMULATION_JSON if path is None else path)
    return {key: settings.get(key) for key in settings.keys()}


def _hhmm(text: str) -> int:
    hh, mm = text.split(":")
    return int(hh) * 60 + int(mm)


def _round_half_up(x: float) -> int:
    return math.floor(x + 0.5)


def _uniform(rng: random.Random, bounds: Sequence[float]) -> float:
    low, high = bounds
    return rng.uniform(low, high)


def _level(rng: random.Random, probs: Mapping[str, float]) -> str:
    return rng.choices(LEVELS, weights=[probs[lv] for lv in LEVELS])[0]


def _trailing_mean(values: Sequence[float], day: int, n_days: int) -> Optional[float]:
    """第 day 天之前 n_days 天的平均；不足時用已有的天數；第一天為 None（D-083 規則 2、5）。"""
    window = values[max(0, day - n_days):day]
    return sum(window) / len(window) if window else None


# ---------------------------------------------------------------- 產生
def generate(params: Mapping[str, Any]) -> Simulation:
    p = dict(params)
    rng = random.Random(p["scale.seed"])
    zone = ZoneInfo("Asia/Taipei")
    start = date.fromisoformat(p["scale.start_date"])
    origin = datetime(start.year, start.month, start.day, tzinfo=zone)
    n_days = p["scale.days"]
    total_minutes = n_days * MINUTES_PER_DAY

    sim = Simulation()
    true_water = {}
    for index in range(1, p["scale.n_elders"] + 1):
        elder = _make_elder(rng, p, index)
        meals = _make_meals(rng, p, elder, n_days)
        hazard, fiber_avg = _hazard(p, elder, meals, n_days)
        event_minutes = _sample_events(rng, hazard, p["response.refractory_minutes"], total_minutes)
        sim.elders.append(elder)
        for m in meals:
            true_water[m["meal_id"]] = m["water_ml_true"]
            m["time"] = origin + timedelta(minutes=m.pop("_minute"))
            m.pop("_day")
            sim.meals.append(m)
        sim.events.extend(_make_events(rng, p, elder, event_minutes, fiber_avg, origin))

    sim.ground_truth = {"params": p, "water_ml_true": true_water}
    return sim


def _make_elder(rng: random.Random, p: Mapping[str, Any], index: int) -> dict:
    spread = p["baseline.elder_spread"]
    return {
        "elder_id": f"E{index:03d}",
        "baseline_daily": p["baseline.daily_mean"] * rng.uniform(1 - spread, 1 + spread),
        "response_strength": _uniform(rng, p["response.elder_strength_range"]),
        "incontinence_rate": _uniform(rng, p["incontinence.elder_rate_range"]),
        "bristol_mean": _uniform(rng, p["bristol.elder_mean_range"]),
        "water_daily_mean_ml": _uniform(rng, p["water.elder_daily_mean_range_ml"]),
    }


def _make_meals(rng: random.Random, p: Mapping[str, Any], elder: dict, n_days: int) -> list:
    """每天 3 正餐＋若干點心（D-083 規則 8）。"""
    main_times = [_hhmm(t) for t in p["meals.main_meal_times"]]
    jitter = p["meals.main_meal_jitter_minutes"]
    windows = [(_hhmm(a), _hhmm(b)) for a, b in p["meals.snack_time_windows"]]
    snack_min, snack_max = p["meals.snacks_per_day_min"], p["meals.snacks_per_day_max"]
    occasions = len(main_times) + (snack_min + snack_max) / 2
    per_occasion = elder["water_daily_mean_ml"] / occasions
    noise = p["water.occasion_noise"]

    meals = []
    for day in range(n_days):
        slots = [(MAIN, t + rng.randint(-jitter, jitter)) for t in main_times]
        n_snacks = rng.randint(snack_min, snack_max)
        for a, b in sorted(rng.sample(windows, n_snacks)):
            slots.append((SNACK, rng.randint(a, b - 1)))
        for kind, minute_of_day in sorted(slots, key=lambda s: s[1]):
            water_true = max(1, _round_half_up(per_occasion * rng.uniform(1 - noise, 1 + noise)))
            meals.append({
                "_day": day,
                "_minute": day * MINUTES_PER_DAY + minute_of_day,
                "elder_id": elder["elder_id"],
                "kind": kind,
                "fiber": _level(rng, p["levels.fiber_probs"]),
                "fat": _level(rng, p["levels.fat_probs"]),
                "stimulant": _level(rng, p["levels.stimulant_probs"]),
                "water_ml_true": water_true,
                "water_ml": None if rng.random() < p["recording.water_blank_rate"] else water_true,
                "unreported": rng.random() < p["recording.unreported_rate"],
            })
    meals.sort(key=lambda m: m["_minute"])
    for n, m in enumerate(meals, start=1):
        m["meal_id"] = f"{elder['elder_id']}-M{n:05d}"
    return meals


def _hazard(p: Mapping[str, Any], elder: dict, meals: list, n_days: int):
    """每分鐘的排便機率（不含不應期），以及每天的纖維長期平均（Bristol 也要用）。"""
    reference = p["fiber.reference_daily_g"]
    per_main = reference / len(p["meals.main_meal_times"])
    multipliers = p["fiber.level_multipliers"]

    daily_fiber = [0.0] * n_days
    daily_water = [0.0] * n_days
    for m in meals:
        grams = per_main * multipliers[m["fiber"]]
        if m["kind"] == SNACK:
            grams *= p["fiber.snack_ratio"]
        daily_fiber[m["_day"]] += grams
        daily_water[m["_day"]] += m["water_ml_true"]

    fiber_avg = [_trailing_mean(daily_fiber, d, p["fiber.average_days"]) for d in range(n_days)]
    water_avg = [_trailing_mean(daily_water, d, p["water.deficit_average_days"]) for d in range(n_days)]

    total = n_days * MINUTES_PER_DAY
    hazard = [0.0] * total

    # 平日基準＋Balk 長期效應（規則 2、3）
    per_week = p["fiber.freq_per_week_per_g"]
    for d in range(n_days):
        daily = elder["baseline_daily"]
        if fiber_avg[d] is not None:
            daily += per_week / 7 * (fiber_avg[d] - reference)
        base = max(0.0, daily) / MINUTES_PER_DAY
        if base:
            for minute in range(d * MINUTES_PER_DAY, (d + 1) * MINUTES_PER_DAY):
                hazard[minute] = base

    # 餐後反應（規則 1、4、5）
    morning_start, morning_end = (_hhmm(t) for t in p["water.morning_window"])
    morning_multiplier = {}
    for m in meals:  # 已依時間排序：當天早晨時段內第一次進食
        minute_of_day = m["_minute"] - m["_day"] * MINUTES_PER_DAY
        if m["_day"] not in morning_multiplier and morning_start <= minute_of_day < morning_end:
            morning_multiplier[m["_day"]] = (m["_minute"], 1 + p["water.morning_gain_per_100ml"] * m["water_ml_true"] / 100)

    peak_h = p["response.peak_hazard_per_minute"]
    for m in meals:
        strength = (
            elder["response_strength"]
            * p["response.fiber_multipliers"][m["fiber"]]
            * p["response.stimulant_multipliers"][m["stimulant"]]
        )
        first = morning_multiplier.get(m["_day"])
        if first is not None and m["_minute"] >= first[0]:
            strength *= first[1]
        height = peak_h * strength
        if height <= 0:
            continue

        shift = 0
        if water_avg[m["_day"]] is not None and water_avg[m["_day"]] < p["water.deficit_threshold_ml"]:
            shift += p["water.deficit_delay_minutes"]
        extra = 0
        if m["fat"] == "多":
            shift += p["response.fat_high_delay_minutes"]
            extra = p["response.fat_high_extra_minutes"]
        onset = p["response.onset_minutes"] + shift
        peak = p["response.peak_minutes"] + shift
        end = p["response.end_minutes"] + shift + extra

        for k in range(onset + 1, end):
            if k <= peak:
                value = height * (k - onset) / (peak - onset)
            else:
                value = height * (end - k) / (end - peak)
            minute = m["_minute"] + k
            if minute < total:
                hazard[minute] += value

    return [min(1.0, h) for h in hazard], fiber_avg


def _sample_events(rng: random.Random, hazard: list, refractory: int, total: int) -> list:
    """依每分鐘機率抽出排便的分鐘；排便後 refractory 分鐘內不再排便（規則 7）。"""
    risk = [(-math.log1p(-h) if h < 1 else _CERTAIN) for h in hazard]
    cumulative = [0.0, *itertools.accumulate(risk)]  # cumulative[i]＝第 0～i−1 分鐘的累積風險
    events = []
    minute = 0
    while minute < total:
        target = cumulative[minute] - math.log(1.0 - rng.random())
        index = bisect.bisect_left(cumulative, target, lo=minute + 1)
        if index > total:
            break
        events.append(index - 1)
        minute = index - 1 + refractory
    return events


def _make_events(rng, p, elder, event_minutes, fiber_avg, origin) -> list:
    """每次排便的 Bristol、是否失禁、是否未記錄（規則 9）。"""
    morning_start, morning_end = (_hhmm(t) for t in p["water.morning_window"])
    events = []
    for minute in event_minutes:
        day, minute_of_day = divmod(minute, MINUTES_PER_DAY)
        score = elder["bristol_mean"]
        if fiber_avg[day] is not None:
            score += p["fiber.bristol_per_g"] * (fiber_avg[day] - p["fiber.reference_daily_g"])
        if morning_start <= minute_of_day < morning_end:
            score += p["bristol.morning_shift"]
        score += rng.gauss(0.0, p["bristol.noise_sd"])
        events.append({
            "elder_id": elder["elder_id"],
            "time": origin + timedelta(minutes=minute),
            "bristol": min(7, max(1, _round_half_up(score))),
            "incontinent": rng.random() < elder["incontinence_rate"],
            "unrecorded": rng.random() < p["recording.unrecorded_rate"],
        })
    return events


# ---------------------------------------------------------------- 每餐結果與資料量
def meal_outcomes(sim: Simulation, params: Mapping[str, Any]) -> list:
    """每餐的觀察時間（分鐘）與是否排便（規則 10）。"""
    zone = ZoneInfo("Asia/Taipei")
    start = date.fromisoformat(params["scale.start_date"])
    sim_end = datetime(start.year, start.month, start.day, tzinfo=zone) + timedelta(days=params["scale.days"])
    cap = params["observation.max_minutes"]

    meals_by_elder, events_by_elder = {}, {}
    for m in sim.meals:
        meals_by_elder.setdefault(m["elder_id"], []).append(m)
    for e in sim.events:
        events_by_elder.setdefault(e["elder_id"], []).append(e["time"])

    outcomes = []
    for elder_id, meals in meals_by_elder.items():
        meals = sorted(meals, key=lambda m: m["time"])
        times = sorted(events_by_elder.get(elder_id, []))
        for i, m in enumerate(meals):
            limit_time = meals[i + 1]["time"] if i + 1 < len(meals) else sim_end
            limit = min(cap, (limit_time - m["time"]).total_seconds() / 60)
            j = bisect.bisect_right(times, m["time"])
            outcome = {"meal_id": m["meal_id"], "duration": limit, "event": 0}
            if j < len(times):
                delay = (times[j] - m["time"]).total_seconds() / 60
                if times[j] < limit_time and delay <= limit:
                    outcome = {"meal_id": m["meal_id"], "duration": delay, "event": 1}
            outcomes.append(outcome)
    return outcomes


def positive_rate(outcomes: Sequence[Mapping[str, Any]], params: Mapping[str, Any]) -> float:
    """p：餐後 30 分鐘內（含）排便的餐次比例。"""
    window = params["observation.positive_window_minutes"]
    positives = sum(1 for o in outcomes if o["event"] == 1 and o["duration"] <= window)
    return positives / len(outcomes)


def _sample_size_inputs():
    sim = load_settings(SIMULATION_JSON)
    settings = load_settings()
    return (
        sim.get("sample_size.z"),
        sim.get("sample_size.margin"),
        settings.get("evaluation.target_recall"),
        settings.get("evaluation.target_precision"),
        settings.get("split.ratios")[2],
    )


def required_positive_meals() -> int:
    """simulation-plan.md 5.1：測試集需要的陽性餐次數。"""
    z, margin, recall, precision, _ = _sample_size_inputs()
    for_recall = math.ceil(z ** 2 * recall * (1 - recall) / margin ** 2)
    high_risk = math.ceil(z ** 2 * precision * (1 - precision) / margin ** 2)
    for_precision = math.ceil(high_risk * precision / recall)
    return max(for_recall, for_precision)


def required_total_meals(p: float) -> int:
    """simulation-plan.md 5.2：總餐次 ＝ 陽性餐次 ÷ 測試集比例 ÷ p（無條件進位）。"""
    *_, test_ratio = _sample_size_inputs()
    return math.ceil(required_positive_meals() / test_ratio / p)


# ---------------------------------------------------------------- 輸出
def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _write_csv(path: Path, columns: Sequence[str], rows: Sequence[Mapping[str, Any]]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(columns)
        for row in rows:
            writer.writerow([_cell(row[c]) for c in columns])


def write_outputs(sim: Simulation, out_dir) -> None:
    """寫出 elders.csv、meals.csv（不含實際飲水量）、bowel_events.csv、ground_truth.json。"""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    _write_csv(out / "elders.csv", ELDER_COLUMNS, sim.elders)
    _write_csv(out / "meals.csv", MEAL_COLUMNS, sim.meals)
    _write_csv(out / "bowel_events.csv", EVENT_COLUMNS, sim.events)
    (out / "ground_truth.json").write_text(
        json.dumps(sim.ground_truth, ensure_ascii=False, sort_keys=True, indent=1) + "\n", encoding="utf-8"
    )


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="產生模擬資料（R13）")
    parser.add_argument("--out", required=True, help="輸出資料夾")
    args = parser.parse_args(argv)
    params = load_params()
    sim = generate(params)
    write_outputs(sim, args.out)
    outcomes = meal_outcomes(sim, params)
    p = positive_rate(outcomes, params)
    print(f"長者 {len(sim.elders)} 位；餐次 {len(sim.meals)}；排便 {len(sim.events)} 次")
    print(f"p＝{p:.4f}；需要總餐次 {required_total_meals(p)}（目前 {len(sim.meals)}）")


if __name__ == "__main__":
    main()
