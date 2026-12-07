"""T-54：R15 門檻搜尋（devtools/threshold_search.py）。

對應案例：test-cases.md 第 11.2 節 TC-R15-01～TC-R15-07。
依據：D-012、D-037、D-041、D-042、D-043、D-088、D-122；R16（devtools/evaluate.py）。
D-122：都沒達 Precision 目標時，只在 Recall ≥ evaluation.min_recall_when_not_met 的門檻中選 Precision 最高者；
       沒有這樣的門檻時（例如沒有陽性），照原本選 Precision 最高者。

R15 的介面（本測試同時定義）：
- search_threshold(probabilities, actual_positive) -> 搜尋結果，具有：
    .t_high       選出的門檻（驗證集中出現過的某個機率值，D-088）
    .t_low        t_high × 設定檔 risk.t_low_ratio（D-043）
    .case         "both"（同時達標）／"precision_only"（只達 Precision）／"neither"（都沒達 Precision）
    .model_not_met  case 為 "neither" 時為 True，DEVLOG 要標示「模型未達標」（D-042）
    .evaluation   R16 在 t_high 下的評估結果（機率 ≥ 門檻為高風險，D-037）
  兩個清單長度須相同且不得為空，否則 ValueError。

案例中的機率是測試用的範例資料（fixture）；各門檻的 Precision／Recall 已逐一人工推算，寫在各案例的說明中。
"""

import importlib
import random
import unittest

from app.config import load_settings

T, F = True, False

try:
    search = importlib.import_module("devtools.threshold_search")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    search = None


def run(data):
    return search.search_threshold([p for p, _ in data], [a for _, a in data])


class ThresholdTestCase(unittest.TestCase):
    def setUp(self):
        if search is None:
            self.fail("devtools/threshold_search.py 尚未實作")


class TestSelection(ThresholdTestCase):
    def test_TC_R15_01_only_one_threshold_meets_both(self):
        """0.5：P＝4/5＝0.8、R＝4/4＝1，唯一同時達標；0.6：P 0.75、R 0.75；0.4：P 0.667。"""
        data = [(.9, T), (.8, T), (.7, T), (.6, F), (.5, T), (.4, F), (.3, F)]
        r = run(data)
        self.assertEqual(r.t_high, .5)
        self.assertEqual(r.case, "both")
        self.assertFalse(r.model_not_met)
        self.assertTrue(r.evaluation.passed)

    def test_TC_R15_02_none_meets_both_pick_precision_with_highest_recall(self):
        """只達 Precision：0.9（R 0.2）、0.8（R 0.4）、0.6（P 0.75、R 0.6）→ 選 0.6；
        R ≥ 0.8 的 0.3（P 0.571）、0.2（P 0.625）都不到 Precision。"""
        data = [(.9, T), (.8, T), (.7, F), (.6, T), (.5, F), (.4, F), (.3, T), (.2, T)]
        r = run(data)
        self.assertEqual(r.t_high, .6)
        self.assertEqual(r.case, "precision_only")
        self.assertFalse(r.model_not_met)
        self.assertTrue(r.evaluation.precision_met)
        self.assertFalse(r.evaluation.recall_met)

    def test_TC_R15_03_several_meet_both_pick_highest_recall(self):
        """同時達標：0.6（R 0.8）、0.5（R 0.8）、0.4（P 0.833、R 1）、0.3（P 0.714、R 1）
        → Recall 最高的是 0.4 與 0.3，平手再比 Precision → 0.4。"""
        data = [(.9, T), (.8, T), (.7, T), (.6, T), (.5, F), (.4, T), (.3, F), (.2, F)]
        r = run(data)
        self.assertEqual(r.t_high, .4)
        self.assertEqual(r.case, "both")
        self.assertAlmostEqual(r.evaluation.recall, 1.0, places=12)
        self.assertAlmostEqual(r.evaluation.precision, 5 / 6, places=12)

    def test_TC_R15_04_none_reaches_precision_pick_highest_precision(self):
        """0.9 P 0；0.8 P 0.5；0.7 P 0.333；0.6 P 0.25 → 選 0.8，標示模型未達標（D-042）。"""
        data = [(.9, F), (.8, T), (.7, F), (.6, F)]
        r = run(data)
        self.assertEqual(r.t_high, .8)
        self.assertEqual(r.case, "neither")
        self.assertTrue(r.model_not_met)
        self.assertFalse(r.evaluation.passed)


    def test_D122_neither_excludes_thresholds_below_min_recall(self):
        """20 個陽性。0.95：TP 2、FP 1，P 0.667、R 0.1（< 20%，排除）；
        Recall ≥ 20% 的門檻中 Precision 最高的是 0.84（TP 6、FP 4，P 0.6、R 0.3）→ 選 0.84。
        （照 D-088 原本的第 3 項會選 0.95。）"""
        self.assertEqual(load_settings().get("evaluation.min_recall_when_not_met"), 0.2)
        data = [(.97, F), (.96, T), (.95, T), (.90, F), (.89, F), (.88, T), (.87, T), (.86, F), (.85, T), (.84, T)]
        data += [(.6, F)] * 30 + [(.5, T)] * 14
        r = run(data)
        self.assertEqual(r.t_high, .84)
        self.assertEqual(r.case, "neither")
        self.assertTrue(r.model_not_met)
        self.assertAlmostEqual(r.evaluation.precision, 0.6, places=12)
        self.assertAlmostEqual(r.evaluation.recall, 0.3, places=12)

    def test_D122_recall_exactly_at_minimum_is_allowed(self):
        """10 個陽性。0.98：TP 1、FP 1，P 0.5、R 0.1（排除）；0.95：TP 2、FP 3，P 0.4、R 0.2（剛好 20%，可以選）；
        0.4：TP 10、FP 23，P 0.303 → 選 0.95。（照 D-088 原本的第 3 項會選 0.98。）"""
        data = [(.99, F), (.98, T), (.97, F), (.96, F), (.95, T)] + [(.5, F)] * 20 + [(.4, T)] * 8
        r = run(data)
        self.assertEqual(r.t_high, .95)
        self.assertEqual(r.case, "neither")


class TestTies(ThresholdTestCase):
    def test_TC_R15_05_precision_only_recall_tie_picks_higher_precision(self):
        """只達 Precision 中 Recall 最高 0.6 的有 0.7（P 1）與 0.6（P 0.75）→ 選 0.7。"""
        data = [(.9, T), (.8, T), (.7, T), (.6, F), (.5, F), (.4, F), (.3, T), (.2, T)]
        r = run(data)
        self.assertEqual(r.t_high, .7)
        self.assertEqual(r.case, "precision_only")

    def test_TC_R15_06_neither_precision_tie_picks_higher_recall(self):
        """Precision 最高 0.5 的有 0.8（R 0.5）與 0.6（R 1）→ 選 0.6。"""
        data = [(.9, F), (.8, T), (.7, F), (.6, T), (.5, F)]
        r = run(data)
        self.assertEqual(r.t_high, .6)
        self.assertEqual(r.case, "neither")
        self.assertTrue(r.model_not_met)

    def test_TC_R15_07_complete_tie_picks_highest_threshold(self):
        """沒有任何陽性：每個門檻 P＝0、Recall 無法計算 → 選數值最高的 0.9。"""
        data = [(.2, F), (.9, F), (.5, F)]
        r = run(data)
        self.assertEqual(r.t_high, .9)
        self.assertEqual(r.case, "neither")
        self.assertIsNone(r.evaluation.recall)


class TestRules(ThresholdTestCase):
    def test_threshold_is_an_observed_probability(self):
        rng = random.Random(3)
        probs = [round(rng.random(), 4) for _ in range(200)]
        actual = [rng.random() < p for p in probs]
        r = search.search_threshold(probs, actual)
        self.assertIn(r.t_high, set(probs))

    def test_probability_equal_to_threshold_counts_as_high(self):
        """D-037：機率 ≥ 門檻為高風險。兩餐同為 0.5 時，都算進 t_high＝0.5 的高風險。"""
        data = [(.9, T), (.5, T), (.5, T), (.1, F)]
        r = run(data)
        self.assertEqual(r.t_high, .5)
        self.assertEqual((r.evaluation.tp, r.evaluation.fp, r.evaluation.fn), (3, 0, 0))

    def test_t_low_is_half_of_t_high(self):
        self.assertEqual(load_settings().get("risk.t_low_ratio"), 0.5)
        r = run([(.9, T), (.8, T), (.7, T), (.6, F), (.5, T), (.4, F), (.3, F)])
        self.assertAlmostEqual(r.t_low, r.t_high * 0.5, places=12)

    def test_evaluation_matches_R16(self):
        evaluate = importlib.import_module("devtools.evaluate")
        data = [(.9, T), (.8, T), (.7, F), (.6, T), (.5, F), (.4, F), (.3, T), (.2, T)]
        r = run(data)
        expected = evaluate.evaluate([p >= r.t_high for p, _ in data], [a for _, a in data])
        self.assertEqual(r.evaluation, expected)

    def test_input_order_does_not_matter(self):
        data = [(.9, T), (.8, T), (.7, T), (.6, F), (.5, T), (.4, F), (.3, F)]
        shuffled = list(data)
        random.Random(4).shuffle(shuffled)
        self.assertEqual(run(data), run(shuffled))

    def test_length_mismatch_or_empty_is_rejected(self):
        with self.assertRaises(ValueError):
            search.search_threshold([.5, .6], [True])
        with self.assertRaises(ValueError):
            search.search_threshold([], [])


if __name__ == "__main__":
    unittest.main()
