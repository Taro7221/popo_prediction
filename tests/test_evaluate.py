"""T-53：R16 評估（devtools/evaluate.py）。

對應案例：test-cases.md 第 11.1 節 TC-R16-01～TC-R16-07。
依據：NFR-04；REQ-4-05、REQ-4-06；D-021、D-056、D-086。

R16 的介面（本測試同時定義）：
- evaluate(predicted_high, actual_positive) -> 評估結果，具有：
    .tp .fp .fn .tn          以餐次計（D-021）
    .precision               TP ÷ (TP＋FP)；分母為 0 時為 None（D-056）
    .recall                  TP ÷ (TP＋FN)；分母為 0 時為 None（D-086）
    .precision_met           Precision ≥ 設定檔 evaluation.target_precision（0.7）；None 時為 False
    .recall_met              Recall ≥ 設定檔 evaluation.target_recall（0.8）；None 時為 False
    .passed                  兩項都達標
  predicted_high：每一餐是否被判為高風險；actual_positive：每一餐是否 30 分鐘內真的排便。兩者長度須相同。
  R16 只回傳數值，不產生百分比文字（D-086）。

案例中的次數是測試用的範例資料（fixture）。
"""

import importlib
import unittest

from app.config import load_settings

try:
    evaluate = importlib.import_module("devtools.evaluate")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    evaluate = None


def meals(tp=0, fp=0, fn=0, tn=0):
    """依 TP、FP、FN、TN 的次數產生 (predicted_high, actual_positive) 兩個清單，順序交錯。"""
    pairs = [(True, True)] * tp + [(True, False)] * fp + [(False, True)] * fn + [(False, False)] * tn
    pairs = pairs[::2] + pairs[1::2]
    return [p for p, _ in pairs], [a for _, a in pairs]


class EvaluateTestCase(unittest.TestCase):
    def setUp(self):
        if evaluate is None:
            self.fail("devtools/evaluate.py 尚未實作")

    def run_counts(self, tp=0, fp=0, fn=0, tn=0):
        result = evaluate.evaluate(*meals(tp, fp, fn, tn))
        self.assertEqual((result.tp, result.fp, result.fn, result.tn), (tp, fp, fn, tn))
        return result


class TestTargets(EvaluateTestCase):
    def test_TC_R16_01_both_met(self):
        r = self.run_counts(tp=9, fp=1, fn=1, tn=5)
        self.assertAlmostEqual(r.precision, 0.9, places=12)
        self.assertAlmostEqual(r.recall, 0.9, places=12)
        self.assertTrue(r.precision_met)
        self.assertTrue(r.recall_met)
        self.assertTrue(r.passed)

    def test_TC_R16_02_recall_exactly_80_percent_is_met(self):
        r = self.run_counts(tp=8, fp=2, fn=2, tn=5)
        self.assertAlmostEqual(r.recall, 0.8, places=12)
        self.assertAlmostEqual(r.precision, 0.8, places=12)
        self.assertTrue(r.recall_met)
        self.assertTrue(r.passed)

    def test_TC_R16_03_precision_exactly_70_percent_is_met(self):
        r = self.run_counts(tp=7, fp=3, fn=1, tn=5)
        self.assertAlmostEqual(r.precision, 0.7, places=12)
        self.assertAlmostEqual(r.recall, 7 / 8, places=12)
        self.assertTrue(r.precision_met)
        self.assertTrue(r.passed)

    def test_TC_R16_04_precision_69_percent_not_met(self):
        r = self.run_counts(tp=69, fp=31, fn=10, tn=50)
        self.assertAlmostEqual(r.precision, 0.69, places=12)
        self.assertAlmostEqual(r.recall, 69 / 79, places=12)
        self.assertFalse(r.precision_met)
        self.assertTrue(r.recall_met)
        self.assertFalse(r.passed)

    def test_TC_R16_05_recall_79_percent_not_met(self):
        r = self.run_counts(tp=79, fp=10, fn=21, tn=50)
        self.assertAlmostEqual(r.precision, 79 / 89, places=12)
        self.assertAlmostEqual(r.recall, 0.79, places=12)
        self.assertTrue(r.precision_met)
        self.assertFalse(r.recall_met)
        self.assertFalse(r.passed)

    def test_boundaries_hold_for_other_exact_fractions(self):
        """56/80 ＝ 70%、64/80 ＝ 80%：剛好等於目標也算達標，不受浮點誤差影響。"""
        r = self.run_counts(tp=56, fp=24, fn=14, tn=10)
        self.assertTrue(r.precision_met)  # 56/80
        self.assertTrue(r.recall_met)  # 56/70
        r = self.run_counts(tp=64, fp=16, fn=16, tn=10)
        self.assertTrue(r.recall_met)  # 64/80


class TestEmptyDenominators(EvaluateTestCase):
    def test_TC_R16_06_no_high_risk_is_not_met(self):
        r = self.run_counts(tp=0, fp=0, fn=10, tn=40)
        self.assertIsNone(r.precision)
        self.assertEqual(r.recall, 0.0)
        self.assertFalse(r.precision_met)
        self.assertFalse(r.passed)

    def test_TC_R16_07_no_actual_positive_is_not_met(self):
        r = self.run_counts(tp=0, fp=5, fn=0, tn=40)
        self.assertIsNone(r.recall)
        self.assertEqual(r.precision, 0.0)
        self.assertFalse(r.recall_met)
        self.assertFalse(r.passed)

    def test_no_meals_at_all_is_not_met(self):
        r = self.run_counts()
        self.assertIsNone(r.precision)
        self.assertIsNone(r.recall)
        self.assertFalse(r.passed)


class TestInput(EvaluateTestCase):
    def test_targets_come_from_settings(self):
        settings = load_settings()
        self.assertEqual(settings.get("evaluation.target_recall"), 0.8)
        self.assertEqual(settings.get("evaluation.target_precision"), 0.7)

    def test_length_mismatch_is_rejected(self):
        with self.assertRaises(ValueError):
            evaluate.evaluate([True, False], [True])

    def test_order_of_meals_does_not_matter(self):
        predicted, actual = meals(tp=7, fp=3, fn=1, tn=5)
        a = evaluate.evaluate(predicted, actual)
        b = evaluate.evaluate(list(reversed(predicted)), list(reversed(actual)))
        self.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main()
