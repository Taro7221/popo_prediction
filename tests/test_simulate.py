"""T-50：R13 模擬資料產生器（devtools/simulate.py）。

對應檢查：simulation-plan.md 第 6 節 S-1～S-6、S-5b、S-5c（S-7、S-8 屬 T-52～T-54）；NFR-03。
依據：simulation-plan.md；D-011、D-034、D-057、D-069～D-071、D-083、D-084。

R13 的介面（本測試同時定義）：
- load_params(path=None) -> dict
    讀 config/simulation.json，回傳 {"分類.名稱": 值}；有任何值是 null 就報 UndecidedValueError（D-073）。
- generate(params) -> 模擬結果，具有：
    .elders  每位一筆 dict：elder_id（"E001" 形式）、baseline_daily、response_strength、
             incontinence_rate、bristol_mean、water_daily_mean_ml
    .meals   每餐一筆 dict：meal_id、elder_id、time（帶 Asia/Taipei 時區，分鐘為單位）、
             kind（"正餐"／"點心"）、fiber、fat、stimulant（"少"／"適中"／"多"）、
             water_ml（記錄的飲水量，留空為 None）、water_ml_true（實際飲水量，只供檢查）、unreported（bool）
    .events  每次排便一筆 dict：elder_id、time、bristol（1～7 的整數）、incontinent（bool）、unrecorded（bool）
    .ground_truth  dict，至少含 "params"（產生時用的參數）
- meal_outcomes(sim, params) -> list[dict]：每餐 meal_id、duration（分鐘）、event（1／0），
    事件＝進食之後、下一餐之前、observation.max_minutes 之內的第一次排便；否則截斷。
- positive_rate(outcomes, params) -> float：event＝1 且 duration ≤ observation.positive_window_minutes 的比例 p。
- required_positive_meals() -> int；required_total_meals(p) -> int（simulation-plan.md 5.1、5.2）。
- write_outputs(sim, out_dir)：寫出 elders.csv、meals.csv、bowel_events.csv、ground_truth.json；
    meals.csv 不含 water_ml_true。

本檔的 FIXTURE 是測試用的範例參數，不是 config/simulation.json 的數值；
檢查的容許誤差依抽樣誤差設定，隨機種子固定，所以每次結果相同。
"""

import csv
import importlib
import json
import statistics
import tempfile
import unittest
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from app.config import UndecidedValueError, load_settings

ROOT = Path(__file__).resolve().parent.parent
SIMULATION_JSON = ROOT / "config" / "simulation.json"
TAIPEI = ZoneInfo("Asia/Taipei")

try:
    simulate = importlib.import_module("devtools.simulate")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    simulate = None

THIRDS = {"少": 1 / 3, "適中": 1 / 3, "多": 1 / 3}

FIXTURE = {
    "scale.n_elders": 20,
    "scale.days": 14,
    "scale.start_date": "2026-01-01",
    "scale.seed": 7,
    "meals.main_meal_times": ["07:30", "12:00", "18:00"],
    "meals.main_meal_jitter_minutes": 30,
    "meals.snacks_per_day_min": 0,
    "meals.snacks_per_day_max": 2,
    "meals.snack_time_windows": [["09:30", "10:30"], ["15:00", "16:00"]],
    "levels.fiber_probs": THIRDS,
    "levels.fat_probs": THIRDS,
    "levels.stimulant_probs": THIRDS,
    "fiber.reference_daily_g": 24.5,
    "fiber.level_multipliers": {"少": 0.5, "適中": 1.0, "多": 1.5},
    "fiber.snack_ratio": 0.3,
    "fiber.freq_per_week_per_g": 0.053,
    "fiber.bristol_per_g": 0.013,
    "fiber.average_days": 7,
    "baseline.daily_mean": 1.0,
    "baseline.elder_spread": 0.2,
    "response.onset_minutes": 15,
    "response.peak_minutes": 40,
    "response.end_minutes": 120,
    "response.peak_hazard_per_minute": 0.01,
    "response.elder_strength_range": [0.8, 1.2],
    "response.fiber_multipliers": {"少": 0.7, "適中": 1.0, "多": 1.3},
    "response.stimulant_multipliers": {"少": 0.7, "適中": 1.0, "多": 1.3},
    "response.fat_high_delay_minutes": 20,
    "response.fat_high_extra_minutes": 40,
    "response.refractory_minutes": 120,
    "water.elder_daily_mean_range_ml": [1000, 2000],
    "water.occasion_noise": 0.3,
    "water.morning_window": ["05:00", "10:00"],
    "water.morning_gain_per_100ml": 0.1,
    "water.deficit_average_days": 7,
    "water.deficit_threshold_ml": 1500,
    "water.deficit_delay_minutes": 20,
    "bristol.elder_mean_range": [3.5, 4.5],
    "bristol.noise_sd": 0.8,
    "bristol.morning_shift": -0.8,
    "incontinence.elder_rate_range": [0.1, 0.4],
    "recording.water_blank_rate": 0.2,
    "recording.unrecorded_rate": 0.1,
    "recording.unreported_rate": 0.3,
    "observation.max_minutes": 240,
    "observation.positive_window_minutes": 30,
    "sample_size.z": 1.96,
    "sample_size.margin": 0.05,
}

# 只看餐後反應：沒有平日基準、沒有 Balk 長期效應、沒有點心、三餐準時（反應不會重疊）
ISOLATED = {
    "baseline.daily_mean": 0.0,
    "baseline.elder_spread": 0.0,
    "fiber.freq_per_week_per_g": 0.0,
    "meals.snacks_per_day_max": 0,
    "meals.main_meal_jitter_minutes": 0,
    "response.elder_strength_range": [1.0, 1.0],
}

# 只看平日基準：沒有餐後反應、沒有點心
BASELINE_ONLY = {
    "response.peak_hazard_per_minute": 0.0,
    "meals.snacks_per_day_max": 0,
}

LEVELS = ("少", "適中", "多")
ELDER_COLUMNS = ["elder_id", "baseline_daily", "response_strength", "incontinence_rate", "bristol_mean", "water_daily_mean_ml"]
MEAL_COLUMNS = ["meal_id", "elder_id", "time", "kind", "fiber", "fat", "stimulant", "water_ml", "unreported"]
EVENT_COLUMNS = ["elder_id", "time", "bristol", "incontinent", "unrecorded"]


def only(level):
    return {lv: (1.0 if lv == level else 0.0) for lv in LEVELS}


def params(*overrides, **extra):
    merged = dict(FIXTURE)
    for o in overrides:
        merged.update(o)
    merged.update({k.replace("__", "."): v for k, v in extra.items()})
    return merged


@lru_cache(maxsize=None)
def _run(key):
    return simulate.generate(json.loads(key))


def run(p):
    """同一組參數只產生一次（測試加速）；generate 本身必須是確定性的（S-1 另外檢查）。"""
    return _run(json.dumps(p, sort_keys=True, ensure_ascii=False))


def minutes_between(a, b):
    return (b - a).total_seconds() / 60


def attribute_to_meals(sim):
    """每次排便對到同一位長者在它之前（不含同一分鐘）最近的一餐，回傳 [(meal, 餐後分鐘數, event)]。"""
    meals_by_elder = defaultdict(list)
    for m in sim.meals:
        meals_by_elder[m["elder_id"]].append(m)
    for ms in meals_by_elder.values():
        ms.sort(key=lambda m: m["time"])
    pairs = []
    for e in sim.events:
        before = [m for m in meals_by_elder[e["elder_id"]] if m["time"] < e["time"]]
        if before:
            meal = before[-1]
            pairs.append((meal, minutes_between(meal["time"], e["time"]), e))
    return pairs


class SimulateTestCase(unittest.TestCase):
    def setUp(self):
        if simulate is None:
            self.fail("devtools/simulate.py 尚未實作")


# ---------------------------------------------------------------- S-1
class TestS1Reproducible(SimulateTestCase):
    def test_S1_same_seed_same_data(self):
        p = params({"scale.n_elders": 5, "scale.days": 7})
        a = simulate.generate(p)
        b = simulate.generate(p)
        self.assertEqual(a.elders, b.elders)
        self.assertEqual(a.meals, b.meals)
        self.assertEqual(a.events, b.events)

    def test_S1_same_seed_same_files(self):
        p = params({"scale.n_elders": 5, "scale.days": 7})
        with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
            simulate.write_outputs(simulate.generate(p), d1)
            simulate.write_outputs(simulate.generate(p), d2)
            for name in ("elders.csv", "meals.csv", "bowel_events.csv", "ground_truth.json"):
                with self.subTest(file=name):
                    self.assertEqual((Path(d1) / name).read_bytes(), (Path(d2) / name).read_bytes())

    def test_S1_different_seed_different_data(self):
        a = simulate.generate(params({"scale.n_elders": 5, "scale.days": 7}))
        b = simulate.generate(params({"scale.n_elders": 5, "scale.days": 7, "scale.seed": 8}))
        self.assertNotEqual(a.events, b.events)


# ---------------------------------------------------------------- S-2
class TestS2Baseline(SimulateTestCase):
    def test_S2_daily_count_close_to_baseline(self):
        """沒有餐後反應、纖維都「適中」（每日纖維＝24.5 g，Balk 效應為 0）→ 每人每天平均 ≈ 1 次。"""
        p = params(BASELINE_ONLY, {"scale.n_elders": 60, "scale.days": 30, "levels.fiber_probs": only("適中")})
        sim = run(p)
        per_day = len(sim.events) / (60 * 30)
        self.assertAlmostEqual(per_day, 1.0, delta=0.1)

    def test_meal_structure(self):
        """每人每天 3 正餐＋0～2 點心（simulation-plan.md 步驟 2）。"""
        sim = run(params())
        start = date.fromisoformat(FIXTURE["scale.start_date"])
        per_day = Counter()
        for m in sim.meals:
            per_day[(m["elder_id"], m["time"].date(), m["kind"])] += 1
        days = FIXTURE["scale.days"]
        for e in sim.elders:
            for i in range(days):
                day = start + timedelta(days=i)
                self.assertEqual(per_day[(e["elder_id"], day, "正餐")], 3)
                self.assertIn(per_day[(e["elder_id"], day, "點心")], (0, 1, 2))
        self.assertEqual(len(sim.elders), FIXTURE["scale.n_elders"])


# ---------------------------------------------------------------- S-3
class TestS3Fiber(SimulateTestCase):
    def weekly_rate(self, level):
        """第 8～35 天（前 7 天不算，避開長期平均的暖身期），每人每週排便次數。"""
        n, days = 60, 35
        p = params(BASELINE_ONLY, {
            "scale.n_elders": n, "scale.days": days,
            "baseline.elder_spread": 0.0, "levels.fiber_probs": only(level),
        })
        sim = run(p)
        start = date.fromisoformat(p["scale.start_date"])
        counted = [e for e in sim.events if (e["time"].date() - start).days >= 7]
        return len(counted) / (n * (days - 7) / 7)

    def test_S3_high_fiber_weeks_have_more_bowel_movements(self):
        """多 vs 少：每日纖維差 24.5 × (1.5 − 0.5) ＝ 24.5 g → 每週差 0.053 × 24.5 ≈ 1.30 次（Balk et al.）。"""
        diff = self.weekly_rate("多") - self.weekly_rate("少")
        expected = 0.053 * 24.5 * (1.5 - 0.5)
        self.assertGreater(diff, 0)
        self.assertAlmostEqual(diff, expected, delta=0.6)


# ---------------------------------------------------------------- S-4
class TestS4PostMealTiming(SimulateTestCase):
    def pairs(self):
        p = params(ISOLATED, {
            "scale.n_elders": 30, "scale.days": 20,
            "water.elder_daily_mean_range_ml": [1600, 2000],  # 不觸發飲水不足
        })
        return attribute_to_meals(run(p))

    def test_S4_almost_nothing_before_onset(self):
        pairs = self.pairs()
        self.assertGreater(len(pairs), 200)
        early = sum(1 for _, d, _ in pairs if d < FIXTURE["response.onset_minutes"])
        self.assertLessEqual(early / len(pairs), 0.01)

    def test_S4_peak_at_configured_minute(self):
        delays = [d for m, d, _ in self.pairs() if m["fat"] != "多"]
        bins = Counter(int(d // 5) * 5 for d in delays)
        mode_start = max(bins, key=lambda b: (bins[b], -b))
        self.assertLessEqual(abs(mode_start + 2.5 - FIXTURE["response.peak_minutes"]), 10)

    def test_S4_high_fat_peaks_later(self):
        pairs = self.pairs()
        high = [d for m, d, _ in pairs if m["fat"] == "多"]
        other = [d for m, d, _ in pairs if m["fat"] != "多"]
        self.assertGreater(statistics.mean(high), statistics.mean(other) + FIXTURE["response.fat_high_delay_minutes"] / 2)

    def test_events_never_closer_than_refractory(self):
        sim = run(params())
        by_elder = defaultdict(list)
        for e in sim.events:
            by_elder[e["elder_id"]].append(e["time"])
        for times in by_elder.values():
            times.sort()
            for a, b in zip(times, times[1:]):
                self.assertGreaterEqual(minutes_between(a, b), FIXTURE["response.refractory_minutes"])


# ---------------------------------------------------------------- S-5
class TestS5RecordingRates(SimulateTestCase):
    def sim(self):
        return run(params({"scale.n_elders": 30, "scale.days": 20}))

    def test_S5_water_blank_rate(self):
        meals = self.sim().meals
        blank = sum(1 for m in meals if m["water_ml"] is None)
        self.assertAlmostEqual(blank / len(meals), FIXTURE["recording.water_blank_rate"], delta=0.03)

    def test_S5_unrecorded_rate(self):
        events = self.sim().events
        self.assertGreater(len(events), 500)
        rate = sum(1 for e in events if e["unrecorded"]) / len(events)
        self.assertAlmostEqual(rate, FIXTURE["recording.unrecorded_rate"], delta=0.03)

    def test_S5_unreported_rate(self):
        meals = self.sim().meals
        rate = sum(1 for m in meals if m["unreported"]) / len(meals)
        self.assertAlmostEqual(rate, FIXTURE["recording.unreported_rate"], delta=0.03)

    def test_recorded_water_equals_true_water_when_not_blank(self):
        for m in self.sim().meals:
            self.assertIsInstance(m["water_ml_true"], int)
            self.assertGreater(m["water_ml_true"], 0)
            if m["water_ml"] is not None:
                self.assertEqual(m["water_ml"], m["water_ml_true"])


# ---------------------------------------------------------------- S-5b
class TestS5bWaterDeficit(SimulateTestCase):
    def test_S5b_low_water_periods_have_later_bowel_movements(self):
        """每日平均明顯 < 1,500 的長者 vs 明顯 ≥ 1,500 的長者：前者餐後排便較晚（D-070、D-071）。"""
        p = params(ISOLATED, {
            "scale.n_elders": 40, "scale.days": 21,
            "water.elder_daily_mean_range_ml": [800, 2200],
            "water.occasion_noise": 0.1,
            "levels.fat_probs": only("適中"),
        })
        sim = run(p)
        mean_by_elder = {e["elder_id"]: e["water_daily_mean_ml"] for e in sim.elders}
        start = date.fromisoformat(p["scale.start_date"])
        low, high = [], []
        for meal, d, _ in attribute_to_meals(sim):
            if (meal["time"].date() - start).days < 7:
                continue  # 前 7 天不算（暖身期）
            w = mean_by_elder[meal["elder_id"]]
            if w < 1300:
                low.append(d)
            elif w > 1700:
                high.append(d)
        self.assertGreater(len(low), 50)
        self.assertGreater(len(high), 50)
        self.assertGreater(statistics.mean(low), statistics.mean(high) + p["water.deficit_delay_minutes"] / 2)


# ---------------------------------------------------------------- S-5c
class TestS5cMorningBristol(SimulateTestCase):
    def test_S5c_morning_bristol_is_lower(self):
        sim = run(params({"scale.n_elders": 30, "scale.days": 20}))
        start_h, end_h = FIXTURE["water.morning_window"]

        def is_morning(t):
            return start_h <= t.strftime("%H:%M") < end_h

        morning = [e["bristol"] for e in sim.events if is_morning(e["time"])]
        other = [e["bristol"] for e in sim.events if not is_morning(e["time"])]
        self.assertGreater(len(morning), 50)
        self.assertLess(statistics.mean(morning), statistics.mean(other) - 0.4)

    def test_bristol_is_integer_1_to_7(self):
        for e in run(params()).events:
            self.assertIs(type(e["bristol"]), int)
            self.assertIn(e["bristol"], range(1, 8))
            self.assertIs(type(e["incontinent"]), bool)


# ---------------------------------------------------------------- S-6
class TestS6NoPersonalData(SimulateTestCase):
    def test_S6_output_columns_are_only_codes_and_simulated_values(self):
        sim = simulate.generate(params({"scale.n_elders": 3, "scale.days": 3}))
        with tempfile.TemporaryDirectory() as d:
            simulate.write_outputs(sim, d)
            for name, columns in (
                ("elders.csv", ELDER_COLUMNS),
                ("meals.csv", MEAL_COLUMNS),
                ("bowel_events.csv", EVENT_COLUMNS),
            ):
                with self.subTest(file=name):
                    with open(Path(d) / name, encoding="utf-8", newline="") as f:
                        self.assertEqual(next(csv.reader(f)), columns)
            truth = json.loads((Path(d) / "ground_truth.json").read_text(encoding="utf-8"))
            self.assertIn("params", truth)

    def test_S6_elder_ids_are_codes(self):
        sim = run(params())
        for e in sim.elders:
            self.assertRegex(e["elder_id"], r"^E\d{3}$")

    def test_S6_record_fields_are_exactly_the_defined_ones(self):
        sim = run(params())
        for e in sim.elders:
            self.assertEqual(set(e), set(ELDER_COLUMNS))
        for m in sim.meals:
            self.assertEqual(set(m), set(MEAL_COLUMNS) | {"water_ml_true"})
        for e in sim.events:
            self.assertEqual(set(e), set(EVENT_COLUMNS))


# ---------------------------------------------------------------- 餐次結果與資料量
class TestOutcomes(SimulateTestCase):
    def test_meal_outcomes_follow_first_event_and_censoring(self):
        """事件＝進食之後、下一餐之前、max_minutes 之內的第一次排便；否則在下一餐、上限或模擬結束時截斷。"""
        p = params()
        sim = run(p)
        outcomes = {o["meal_id"]: o for o in simulate.meal_outcomes(sim, p)}
        self.assertEqual(len(outcomes), len(sim.meals))
        start = date.fromisoformat(p["scale.start_date"])
        meals_by_elder = defaultdict(list)
        events_by_elder = defaultdict(list)
        for m in sim.meals:
            meals_by_elder[m["elder_id"]].append(m)
        for e in sim.events:
            events_by_elder[e["elder_id"]].append(e["time"])
        cap = p["observation.max_minutes"]
        for elder, ms in meals_by_elder.items():
            ms.sort(key=lambda m: m["time"])
            sim_end = datetime.combine(start + timedelta(days=p["scale.days"]), time(0, 0), tzinfo=TAIPEI)
            for i, m in enumerate(ms):
                limit_time = ms[i + 1]["time"] if i + 1 < len(ms) else sim_end
                limit = min(cap, minutes_between(m["time"], limit_time))
                later = [t for t in events_by_elder[elder] if t > m["time"] and minutes_between(m["time"], t) <= limit and t < limit_time]
                o = outcomes[m["meal_id"]]
                with self.subTest(meal=m["meal_id"]):
                    if later:
                        self.assertEqual(o["event"], 1)
                        self.assertEqual(o["duration"], minutes_between(m["time"], min(later)))
                    else:
                        self.assertEqual(o["event"], 0)
                        self.assertEqual(o["duration"], limit)

    def test_positive_rate_counts_events_within_30_minutes(self):
        outcomes = [
            {"meal_id": 1, "duration": 30, "event": 1},
            {"meal_id": 2, "duration": 31, "event": 1},
            {"meal_id": 3, "duration": 10, "event": 0},
            {"meal_id": 4, "duration": 5, "event": 1},
        ]
        self.assertEqual(simulate.positive_rate(outcomes, FIXTURE), 0.5)

    def test_required_positive_meals_is_283(self):
        """simulation-plan.md 5.1：Precision 需 ⌈1.96²×0.7×0.3÷0.05²⌉＝323 個高風險判定，
        剛好達標時對應 323 × 0.7 ÷ 0.8 ≈ 283 個陽性餐次。"""
        self.assertEqual(simulate.required_positive_meals(), 283)

    def test_required_total_meals(self):
        """simulation-plan.md 5.2：總餐次＝283 ÷ 0.15 ÷ p（無條件進位）。"""
        for p, expected in ((0.05, 37734), (0.10, 18867), (0.15, 12578)):
            with self.subTest(p=p):
                self.assertEqual(simulate.required_total_meals(p), expected)


# ---------------------------------------------------------------- 設定檔
class TestSimulationConfig(unittest.TestCase):
    """config/simulation.json：每個參數都有值（或 null）、來源類別與出處。"""

    DECIDED = {
        "scale.n_elders": 100,  # D-084
        "scale.days": 80,  # D-084
        "meals.snacks_per_day_min": 0,
        "meals.snacks_per_day_max": 2,
        "fiber.reference_daily_g": 24.5,
        "fiber.level_multipliers": {"少": 0.5, "適中": 1.0, "多": 1.5},
        "fiber.freq_per_week_per_g": 0.053,
        "fiber.bristol_per_g": 0.013,
        "baseline.daily_mean": 1.0,
        "response.onset_minutes": 15,
        "water.deficit_average_days": 7,
        "water.deficit_threshold_ml": 1500,
        "observation.positive_window_minutes": 30,
        "sample_size.z": 1.96,
        "sample_size.margin": 0.05,
        # D-083
        "scale.start_date": "2026-01-01",
        "scale.seed": 42,
        "meals.main_meal_times": ["07:30", "12:00", "18:00"],
        "meals.main_meal_jitter_minutes": 30,
        "meals.snack_time_windows": [["09:30", "10:30"], ["15:00", "16:00"]],
        "levels.fiber_probs": THIRDS,
        "levels.fat_probs": THIRDS,
        "levels.stimulant_probs": THIRDS,
        "fiber.snack_ratio": 0.3,
        "fiber.average_days": 7,
        "baseline.elder_spread": 0.3,
        "response.peak_minutes": 30,
        "response.end_minutes": 60,
        "response.peak_hazard_per_minute": 0.015,
        "response.elder_strength_range": [0.7, 1.3],
        "response.fiber_multipliers": {"少": 0.7, "適中": 1.0, "多": 1.3},
        "response.stimulant_multipliers": {"少": 0.7, "適中": 1.0, "多": 1.3},
        "response.fat_high_delay_minutes": 15,
        "response.fat_high_extra_minutes": 30,
        "response.refractory_minutes": 120,
        "water.elder_daily_mean_range_ml": [1000, 2000],
        "water.occasion_noise": 0.3,
        "water.morning_window": ["05:00", "10:00"],
        "water.morning_gain_per_100ml": 0.05,
        "water.deficit_delay_minutes": 10,
        "bristol.elder_mean_range": [3.5, 5.0],
        "bristol.noise_sd": 1.0,
        "bristol.morning_shift": -0.5,
        "incontinence.elder_rate_range": [0.1, 0.4],
        "recording.water_blank_rate": 0.1,
        "recording.unrecorded_rate": 0.1,
        "recording.unreported_rate": 0.2,
        "observation.max_minutes": 180,
    }

    def raw(self):
        return json.loads(SIMULATION_JSON.read_text(encoding="utf-8"))

    def test_every_parameter_has_basis_and_source(self):
        for group, items in self.raw().items():
            for name, entry in items.items():
                with self.subTest(key=f"{group}.{name}"):
                    self.assertIn("value", entry)
                    self.assertIn(entry.get("basis"), ("文獻", "專家意見", "自訂"))
                    self.assertTrue(entry.get("source", "").strip())

    def test_literature_and_expert_entries_cite_a_source(self):
        for group, items in self.raw().items():
            for name, entry in items.items():
                if entry["basis"] in ("文獻", "專家意見"):
                    with self.subTest(key=f"{group}.{name}"):
                        self.assertRegex(entry["source"], r"\d{4}|D-\d{3}")

    def test_decided_values(self):
        settings = load_settings(SIMULATION_JSON)
        for key, value in self.DECIDED.items():
            with self.subTest(key=key):
                self.assertEqual(settings.get(key), value)

    def test_every_parameter_is_decided(self):
        """D-083 之後所有參數都有值，且都列在 DECIDED。"""
        settings = load_settings(SIMULATION_JSON)
        self.assertEqual(set(settings.keys()), set(self.DECIDED))

    def test_fixture_covers_every_parameter(self):
        """測試用的 FIXTURE 與設定檔的參數名稱完全一致。"""
        self.assertEqual(set(load_settings(SIMULATION_JSON).keys()), set(FIXTURE))

    def test_load_params_refuses_undecided_values(self):
        if simulate is None:
            self.fail("devtools/simulate.py 尚未實作")
        settings = load_settings(SIMULATION_JSON)
        if all(settings.is_decided(k) for k in settings.keys()):
            self.assertEqual(set(simulate.load_params()), set(FIXTURE))
        else:
            with self.assertRaises(UndecidedValueError):
                simulate.load_params()


if __name__ == "__main__":
    unittest.main()
