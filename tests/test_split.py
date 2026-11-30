"""T-51：R14 資料切分（devtools/split.py）。

對應案例：test-cases.md 第 11.3 節 TC-R14-01～TC-R14-06。
依據：D-021、D-044、D-056、D-084、D-085；simulation-plan.md 5.1。

R14 的介面（本測試同時定義）：
- split_meals(meals) -> dict：{meal_id: "train"／"val"／"test"}
    meals 每筆至少有 meal_id、elder_id、time（帶時區）；輸入順序不拘。
    每位長者各自依時間排序，切點＝⌊n × 0.70⌋、⌊n × 0.85⌋（比例讀自設定檔 split.ratios），
    餘數給測試集；同一時間點跨過切點時整組放到較早的集合（D-085）。

案例中的時間是測試用的範例資料（fixture），不是規格數值。
"""

import importlib
import random
import unittest
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.config import load_settings

TAIPEI = ZoneInfo("Asia/Taipei")
START = datetime(2026, 1, 1, 7, 30, tzinfo=TAIPEI)

try:
    split = importlib.import_module("devtools.split")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    split = None


def meals_for(elder_id, n, same_time_pairs=()):
    """n 餐、每餐間隔 3 小時；same_time_pairs 中的 (i, j)（從 1 起算）設成同一時間。"""
    times = [START + timedelta(hours=3 * i) for i in range(n)]
    for i, j in same_time_pairs:
        times[j - 1] = times[i - 1]
    return [{"meal_id": f"{elder_id}-{k + 1:04d}", "elder_id": elder_id, "time": t} for k, t in enumerate(times)]


def counts(assignment, elder_id=None):
    c = Counter(v for k, v in assignment.items() if elder_id is None or k.startswith(elder_id + "-"))
    return c["train"], c["val"], c["test"]


class SplitTestCase(unittest.TestCase):
    def setUp(self):
        if split is None:
            self.fail("devtools/split.py 尚未實作")


class TestTimeOrder(SplitTestCase):
    def test_TC_R14_01_train_before_val_before_test_for_each_elder(self):
        meals = meals_for("E001", 100) + meals_for("E002", 37) + meals_for("E003", 64, [(10, 11), (44, 45)])
        random.Random(1).shuffle(meals)
        assignment = split.split_meals(meals)
        by_elder = defaultdict(lambda: defaultdict(list))
        for m in meals:
            by_elder[m["elder_id"]][assignment[m["meal_id"]]].append(m["time"])
        for elder, sets in by_elder.items():
            with self.subTest(elder=elder):
                self.assertLess(max(sets["train"]), min(sets["val"]))
                self.assertLess(max(sets["val"]), min(sets["test"]))

    def test_every_meal_assigned_exactly_once(self):
        meals = meals_for("E001", 100) + meals_for("E002", 20)
        assignment = split.split_meals(meals)
        self.assertEqual(set(assignment), {m["meal_id"] for m in meals})
        self.assertTrue(set(assignment.values()) <= {"train", "val", "test"})

    def test_input_order_does_not_matter(self):
        meals = meals_for("E001", 100) + meals_for("E002", 37)
        shuffled = list(meals)
        random.Random(2).shuffle(shuffled)
        self.assertEqual(split.split_meals(meals), split.split_meals(shuffled))


class TestRatios(SplitTestCase):
    def test_ratios_come_from_settings(self):
        self.assertEqual(load_settings().get("split.ratios"), [0.7, 0.15, 0.15])

    def test_TC_R14_03_100_meals(self):
        self.assertEqual(counts(split.split_meals(meals_for("E001", 100))), (70, 15, 15))

    def test_TC_R14_04_457_meals_remainder_goes_to_test(self):
        self.assertEqual(counts(split.split_meals(meals_for("E001", 457))), (319, 68, 70))

    def test_each_elder_is_split_separately(self):
        assignment = split.split_meals(meals_for("E001", 100) + meals_for("E002", 20))
        self.assertEqual(counts(assignment, "E001"), (70, 15, 15))
        self.assertEqual(counts(assignment, "E002"), (14, 3, 3))


class TestSameTime(SplitTestCase):
    def test_TC_R14_02_same_time_records_in_same_set(self):
        meals = meals_for("E001", 100, [(70, 71)])
        assignment = split.split_meals(meals)
        self.assertEqual(assignment["E001-0070"], assignment["E001-0071"])

    def test_TC_R14_05_group_crossing_a_cut_goes_to_earlier_set(self):
        meals = meals_for("E001", 100, [(70, 71), (85, 86)])
        assignment = split.split_meals(meals)
        self.assertEqual(assignment["E001-0070"], "train")
        self.assertEqual(assignment["E001-0071"], "train")
        self.assertEqual(assignment["E001-0085"], "val")
        self.assertEqual(assignment["E001-0086"], "val")
        self.assertEqual(counts(assignment), (71, 15, 14))

    def test_group_not_crossing_a_cut_is_unaffected(self):
        meals = meals_for("E001", 100, [(30, 31)])
        self.assertEqual(counts(split.split_meals(meals)), (70, 15, 15))


class TestRealSimulation(SplitTestCase):
    def test_TC_R14_06_test_set_has_enough_positive_meals(self):
        """以 config/simulation.json 產生的資料切分後，測試集的陽性餐次 ≥ 283（simulation-plan.md 5.1）。"""
        simulate = importlib.import_module("devtools.simulate")
        params = simulate.load_params()
        sim = simulate.generate(params)
        assignment = split.split_meals(sim.meals)
        window = params["observation.positive_window_minutes"]
        positives = sum(
            1
            for o in simulate.meal_outcomes(sim, params)
            if assignment[o["meal_id"]] == "test" and o["event"] == 1 and o["duration"] <= window
        )
        self.assertGreaterEqual(positives, simulate.required_positive_meals())


if __name__ == "__main__":
    unittest.main()
