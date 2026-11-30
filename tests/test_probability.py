"""T-37：R4 機率換算與 Breslow 估計（app/rules/probability.py）。

對應案例：test-cases.md 第 5.1 節 TC-R4-01～TC-R4-04、TC-R4-12；第 5.1b 節 TC-R4-05～TC-R4-11。
依據：FR-04（AC-FR-04.2）；D-010、D-024、D-078。

R4 的介面（本測試同時定義）：
- baseline_cumulative_hazard(durations, events, risk_scores, horizon_minutes=None) -> float
    Breslow 估計 H0(horizon)。每一餐：觀察時間（分鐘）、是否排便（1／0）、相對風險評分 r。
    horizon_minutes 省略時讀自設定檔 risk.window_minutes（30）。
    H0(t) ＝ Σ（tᵢ ≤ t）dᵢ ÷ Σ（觀察時間 ≥ tᵢ）exp(r)（D-078）
- event_probability(h0, r) -> float
    機率 ＝ 1 − exp(−H0 × exp(r))；exp(r) 溢位時為 1（D-078）。
- convert(h0, r, meal_time) -> 結果，具有 .probability、.window_start、.window_end
    時窗從進食時間起算（D-024），長度讀自設定檔。

顯示成整數百分比（例如 18%）屬於 R6（T-39）。
H0 用訓練集＋驗證集估計（D-078），由 T-52 的訓練流程傳入正確的資料。
"""

import importlib
import math
import unittest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

TAIPEI = ZoneInfo("Asia/Taipei")

try:
    probability = importlib.import_module("app.rules.probability")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    probability = None


def rows(*meals):
    """把 (時間, 是否排便, r) 的清單拆成三個清單。"""
    durations = [m[0] for m in meals]
    events = [m[1] for m in meals]
    scores = [m[2] for m in meals]
    return durations, events, scores


class ProbabilityTestCase(unittest.TestCase):
    def setUp(self):
        if probability is None:
            self.fail("app/rules/probability.py 尚未實作")

    def h0(self, *meals, horizon=None):
        d, e, r = rows(*meals)
        if horizon is None:
            return probability.baseline_cumulative_hazard(d, e, r)
        return probability.baseline_cumulative_hazard(d, e, r, horizon)


class TestConversion(ProbabilityTestCase):
    """機率 ＝ 1 − exp(−H0(30) × exp(r))（D-010）。"""

    def test_TC_R4_01_normal(self):
        p = probability.event_probability(0.2, 0.0)
        self.assertAlmostEqual(p, 1 - math.exp(-0.2), places=12)
        self.assertAlmostEqual(p, 0.1813, places=4)

    def test_TC_R4_02_zero_baseline_is_zero(self):
        self.assertEqual(probability.event_probability(0.0, 0.0), 0.0)

    def test_TC_R4_03_large_score_stays_within_0_and_1(self):
        p = probability.event_probability(0.2, 50.0)
        self.assertGreaterEqual(p, 0.0)
        self.assertLessEqual(p, 1.0)
        self.assertAlmostEqual(p, 1.0, places=12)

    def test_TC_R4_12_overflowing_score_is_one(self):
        """exp(1000) 超出可表示範圍 → 機率視為 1（D-078）。"""
        self.assertEqual(probability.event_probability(0.2, 1000.0), 1.0)

    def test_very_negative_score_is_zero(self):
        self.assertEqual(probability.event_probability(0.2, -1000.0), 0.0)


class TestWindow(ProbabilityTestCase):
    def test_TC_R4_04_window_starts_at_meal_time(self):
        """起點＝進食時間，不是送出時間（D-024）；長度 30 分鐘（設定檔）。"""
        meal = datetime(2026, 11, 30, 12, 20, tzinfo=TAIPEI)
        result = probability.convert(0.2, 0.0, meal)
        self.assertEqual(result.window_start, meal)
        self.assertEqual(result.window_end, meal + timedelta(minutes=30))
        self.assertAlmostEqual(result.probability, 1 - math.exp(-0.2), places=12)


class TestBreslow(ProbabilityTestCase):
    """D-078：Breslow 估計 H0(30)。"""

    def test_TC_R4_05_normal(self):
        h = self.h0((5, 1, 0.0), (10, 1, 0.0), (20, 0, 0.0), (40, 1, 0.0))
        self.assertAlmostEqual(h, 1 / 4 + 1 / 3, places=12)

    def test_TC_R4_06_event_exactly_at_30_is_included(self):
        self.assertAlmostEqual(self.h0((30, 1, 0.0), (35, 1, 0.0)), 0.5, places=12)

    def test_TC_R4_07_event_at_31_is_excluded(self):
        self.assertEqual(self.h0((31, 1, 0.0), (35, 1, 0.0)), 0.0)

    def test_TC_R4_08_censored_at_same_time_stays_in_risk_set(self):
        h = self.h0((10, 1, 0.0), (10, 0, 0.0), (20, 1, 0.0))
        self.assertAlmostEqual(h, 1 / 3 + 1, places=12)

    def test_TC_R4_09_tied_events(self):
        h = self.h0((10, 1, 0.0), (10, 1, 0.0), (20, 0, 0.0))
        self.assertAlmostEqual(h, 2 / 3, places=12)

    def test_TC_R4_10_risk_scores_weight_the_risk_set(self):
        h = self.h0((5, 1, math.log(2)), (10, 1, 0.0))
        self.assertAlmostEqual(h, 1 / 3 + 1, places=12)

    def test_TC_R4_11_no_events_is_zero(self):
        self.assertEqual(self.h0((10, 0, 0.0), (20, 0, 0.0)), 0.0)

    def test_default_horizon_is_window_minutes_from_settings(self):
        meals = ((5, 1, 0.0), (10, 1, 0.0), (20, 0, 0.0), (40, 1, 0.0))
        self.assertEqual(self.h0(*meals), self.h0(*meals, horizon=30))

    def test_order_of_meals_does_not_matter(self):
        a = self.h0((5, 1, 0.0), (10, 1, 0.0), (20, 0, 0.0), (40, 1, 0.0))
        b = self.h0((40, 1, 0.0), (20, 0, 0.0), (10, 1, 0.0), (5, 1, 0.0))
        self.assertAlmostEqual(a, b, places=12)


if __name__ == "__main__":
    unittest.main()
