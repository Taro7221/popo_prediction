"""T-75：理論上限分析（devtools/oracle_bound.py；D-113）。

本測試同時定義的介面：
- oracle_probability(hazard, meal_minute, next_meal_minute, window, last_event_minute=None, refractory=0) -> float
    看第 meal_minute＋1 ～ min(meal_minute＋window, next_meal_minute−1, len(hazard)−1) 分鐘，
    機率 ＝ 1 − ∏(1 − hazard[i])。last_event_minute 不是 None 時（B，含排便歷史），
    第 last_event_minute＋refractory 分鐘以前的分鐘不算。
- load(data_dir) -> 資料，具有：
    .params    ground_truth.json 的 "params"（不是 config/simulation.json）
    .sim       由檔案重建的模擬結果（elders、meals、events），可交給 simulate.meal_outcomes
    .split     {meal_id: "train"／"val"／"test"}（split.csv）
    .hazards   {elder_id: 每分鐘排便機率}，由模擬器原本的 _hazard 重建
    .labels    {meal_id: 是否 30 分鐘內排便}（與 T-73 相同的標籤）
- meal_probabilities(data, use_history) -> {meal_id: 機率}；use_history=False 為 A、True 為 B。
- run(data_dir) -> dict：
    "test_meals"、"test_positives"：測試集餐次與陽性數；
    "without_history"、"with_history"：在測試集上執行 R15（search_threshold）的結果。
  只讀取資料，不寫入任何檔案。

小型模擬資料與每分鐘機率都是測試用的範例資料（fixture）。
"""

import csv
import hashlib
import importlib
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from devtools import simulate
from devtools.split import split_meals
from devtools.threshold_search import ThresholdResult

try:
    oracle = importlib.import_module("devtools.oracle_bound")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    oracle = None


class OracleTestCase(unittest.TestCase):
    def setUp(self):
        if oracle is None:
            self.fail("devtools/oracle_bound.py 尚未實作")


# ---------------------------------------------------------------- 每餐的真正機率
class TestOracleProbability(OracleTestCase):
    def test_product_over_window(self):
        hazard = [0.1] * 200
        self.assertAlmostEqual(oracle.oracle_probability(hazard, 10, 100, 30), 1 - 0.9 ** 30, places=12)

    def test_meal_minute_itself_is_not_counted(self):
        hazard = [0.0] * 200
        hazard[10] = 1.0
        self.assertEqual(oracle.oracle_probability(hazard, 10, 100, 30), 0.0)

    def test_minute_30_included_31_excluded(self):
        hazard = [0.0] * 200
        hazard[40] = 1.0
        self.assertEqual(oracle.oracle_probability(hazard, 10, 100, 30), 1.0)
        hazard[40], hazard[41] = 0.0, 1.0
        self.assertEqual(oracle.oracle_probability(hazard, 10, 100, 30), 0.0)

    def test_stops_before_next_meal(self):
        hazard = [0.0] * 200
        hazard[20] = 1.0  # 下一餐那一分鐘不算
        self.assertEqual(oracle.oracle_probability(hazard, 10, 20, 30), 0.0)
        hazard[19] = 1.0
        self.assertEqual(oracle.oracle_probability(hazard, 10, 20, 30), 1.0)

    def test_stops_at_simulation_end(self):
        hazard = [0.5] * 15
        self.assertAlmostEqual(oracle.oracle_probability(hazard, 10, 100, 30), 1 - 0.5 ** 4, places=12)

    def test_refractory_removes_early_minutes(self):
        hazard = [0.0] * 400
        hazard[218] = 1.0  # 上次排便 100、不應期 120 → 第 220 分鐘起才算
        self.assertEqual(oracle.oracle_probability(hazard, 200, 300, 30, last_event_minute=100, refractory=120), 0.0)
        hazard[220] = 1.0
        self.assertEqual(oracle.oracle_probability(hazard, 200, 300, 30, last_event_minute=100, refractory=120), 1.0)

    def test_event_at_meal_minute_is_history(self):
        hazard = [0.3] * 400
        self.assertEqual(oracle.oracle_probability(hazard, 200, 300, 30, last_event_minute=200, refractory=120), 0.0)

    def test_without_history_ignores_refractory(self):
        hazard = [0.2] * 400
        self.assertAlmostEqual(oracle.oracle_probability(hazard, 200, 300, 30), 1 - 0.8 ** 30, places=12)


# ---------------------------------------------------------------- 由檔案重建
def small_params(**changes):
    p = simulate.load_params()
    p.update({"scale.n_elders": 4, "scale.days": 6})
    p.update(changes)
    return p


def write_dataset(directory: Path, params):
    """產生小型模擬資料並寫成與 data/simulated 相同的檔案；回傳模擬結果與每位長者的每分鐘機率。"""
    captured = {}
    original = simulate._hazard

    def spy(p, elder, meals, n_days):
        result = original(p, elder, meals, n_days)
        captured[elder["elder_id"]] = list(result[0])
        return result

    with mock.patch.object(simulate, "_hazard", side_effect=spy):
        sim = simulate.generate(params)
    simulate.write_outputs(sim, directory)
    assignment = split_meals(sim.meals)
    with open(directory / "split.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["meal_id", "set"])
        for m in sim.meals:
            writer.writerow([m["meal_id"], assignment[m["meal_id"]]])
    return sim, captured, assignment


class DatasetTestCase(OracleTestCase):
    params = None

    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.dir = Path(self.tmp.name)
        self.p = self.params or small_params()
        self.sim, self.true_hazards, self.assignment = write_dataset(self.dir, self.p)

    def tearDown(self):
        self.tmp.cleanup()


class TestLoad(DatasetTestCase):
    def test_hazards_are_exactly_the_simulators(self):
        data = oracle.load(self.dir)
        self.assertEqual(set(data.hazards), set(self.true_hazards))
        for elder_id, hazard in self.true_hazards.items():
            with self.subTest(elder=elder_id):
                self.assertEqual(data.hazards[elder_id], hazard)

    def test_labels_match_meal_outcomes(self):
        window = self.p["observation.positive_window_minutes"]
        expected = {o["meal_id"]: o["event"] == 1 and o["duration"] <= window
                    for o in simulate.meal_outcomes(self.sim, self.p)}
        self.assertEqual(oracle.load(self.dir).labels, expected)

    def test_split_is_read_from_file(self):
        self.assertEqual(oracle.load(self.dir).split, self.assignment)


class TestParamsFromGroundTruth(DatasetTestCase):
    params = small_params(**{"response.refractory_minutes": 90})

    def test_uses_ground_truth_params(self):
        self.assertEqual(oracle.load(self.dir).params["response.refractory_minutes"], 90)


class TestMealProbabilities(DatasetTestCase):
    def test_every_meal_has_a_probability(self):
        data = oracle.load(self.dir)
        for use_history in (False, True):
            probs = oracle.meal_probabilities(data, use_history)
            self.assertEqual(set(probs), {m["meal_id"] for m in self.sim.meals})
            self.assertTrue(all(0.0 <= v <= 1.0 for v in probs.values()))

    def test_history_never_increases_probability(self):
        data = oracle.load(self.dir)
        a = oracle.meal_probabilities(data, False)
        b = oracle.meal_probabilities(data, True)
        self.assertTrue(all(b[k] <= a[k] for k in a))
        self.assertTrue(any(b[k] < a[k] for k in a))  # 至少有一餐在不應期內

    def test_positive_meals_never_have_zero_probability_with_history(self):
        """B 是模擬器真正的機率：實際陽性的餐次，B 不可能是 0。"""
        data = oracle.load(self.dir)
        b = oracle.meal_probabilities(data, True)
        for meal_id, positive in data.labels.items():
            if positive:
                self.assertGreater(b[meal_id], 0.0, meal_id)


class TestRun(DatasetTestCase):
    def test_threshold_search_on_test_set_only(self):
        data = oracle.load(self.dir)
        test_ids = [k for k, v in self.assignment.items() if v == "test"]
        result = oracle.run(self.dir)
        self.assertEqual(result["test_meals"], len(test_ids))
        self.assertEqual(result["test_positives"], sum(data.labels[k] for k in test_ids))
        for key in ("without_history", "with_history"):
            with self.subTest(variant=key):
                r = result[key]
                self.assertIsInstance(r, ThresholdResult)
                e = r.evaluation
                self.assertEqual(e.tp + e.fp + e.fn + e.tn, len(test_ids))
                self.assertEqual(e.tp + e.fn, result["test_positives"])

    def test_uses_r15(self):
        with mock.patch.object(oracle, "search_threshold", wraps=oracle.search_threshold) as spy:
            oracle.run(self.dir)
        self.assertEqual(spy.call_count, 2)

    def test_does_not_write_files(self):
        def snapshot():
            return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(self.dir.iterdir())}

        before = snapshot()
        oracle.run(self.dir)
        self.assertEqual(snapshot(), before)


if __name__ == "__main__":
    unittest.main()
