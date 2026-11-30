"""T-39：R6 風險等級與顯示（app/rules/risk_level.py）。

對應案例：test-cases.md 第 7 節 TC-R6-01～TC-R6-08。
依據：FR-05；D-030、D-037、D-038、D-039、D-043、D-090。

R6 的介面（本測試同時定義）：
- risk_level(probability, t_high=None) -> "高"／"中"／"低"
    以實際值比較（D-038）：≥ t_high 為高，≥ t_low 為中（D-037）；t_low ＝ t_high × risk.t_low_ratio（D-043）。
    t_high 省略時讀自設定檔 risk.t_high（目前為 null，由 T-55 產出；未決定時報 UndecidedValueError）。
- percent_text(probability) -> str：整數百分比，例如「72%」（D-030）；
    以最短十進位表示轉成 Decimal 後一般四捨五入（0.5 進位，D-039、D-090）。
- display(probability, t_high=None) -> 結果，具有 .level 與 .percent_text（TC-R6-08，兩者一起回傳）。

案例中的門檻 0.3 是測試用的範例資料（fixture），不是 T_high 的數值。
"""

import importlib
import unittest

from app.config import UndecidedValueError, load_settings

T_HIGH = 0.3  # 測試用門檻；T_low ＝ 0.15

try:
    risk = importlib.import_module("app.rules.risk_level")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    risk = None


class RiskLevelTestCase(unittest.TestCase):
    def setUp(self):
        if risk is None:
            self.fail("app/rules/risk_level.py 尚未實作")


class TestLevel(RiskLevelTestCase):
    def test_TC_R6_01_far_above_t_high_is_high(self):
        self.assertEqual(risk.risk_level(0.9, T_HIGH), "高")

    def test_TC_R6_02_exactly_t_high_is_high(self):
        self.assertEqual(risk.risk_level(0.3, T_HIGH), "高")

    def test_TC_R6_03_just_below_t_high_is_medium(self):
        self.assertEqual(risk.risk_level(0.2999999, T_HIGH), "中")

    def test_TC_R6_04_exactly_t_low_is_medium(self):
        self.assertEqual(risk.risk_level(0.15, T_HIGH), "中")

    def test_just_below_t_low_is_low(self):
        self.assertEqual(risk.risk_level(0.1499999, T_HIGH), "低")

    def test_zero_and_one(self):
        self.assertEqual(risk.risk_level(0.0, T_HIGH), "低")
        self.assertEqual(risk.risk_level(1.0, T_HIGH), "高")

    def test_t_low_ratio_comes_from_settings(self):
        self.assertEqual(load_settings().get("risk.t_low_ratio"), 0.5)

    def test_t_high_from_settings(self):
        """t_high 省略時讀設定檔；尚未決定（T-55 前）時報錯，不得用暫定值（D-073）。"""
        settings = load_settings()
        if settings.is_decided("risk.t_high"):
            t_high = settings.get("risk.t_high")
            self.assertEqual(risk.risk_level(t_high), "高")
        else:
            with self.assertRaises(UndecidedValueError):
                risk.risk_level(0.5)


class TestPercent(RiskLevelTestCase):
    def test_TC_R6_05_0_724_is_72(self):
        self.assertEqual(risk.percent_text(0.724), "72%")

    def test_TC_R6_06_0_695_is_70(self):
        """0.695 實際存成略小於 0.695 的浮點數；以最短十進位表示轉成 Decimal 後 .5 進位 → 70%（D-090）。"""
        self.assertEqual(risk.percent_text(0.695), "70%")

    def test_half_rounds_up_not_to_even(self):
        """一般四捨五入，不是銀行家捨入（D-039）：72.5 → 73、70.5 → 71。"""
        self.assertEqual(risk.percent_text(0.725), "73%")
        self.assertEqual(risk.percent_text(0.705), "71%")
        self.assertEqual(risk.percent_text(0.005), "1%")

    def test_bounds(self):
        self.assertEqual(risk.percent_text(0.0), "0%")
        self.assertEqual(risk.percent_text(1.0), "100%")
        self.assertEqual(risk.percent_text(0.004), "0%")
        self.assertEqual(risk.percent_text(0.995), "100%")

    def test_computed_value_just_below_half_rounds_down(self):
        """經計算略小於 .5 的實際值會捨去（D-090 已知限制）。"""
        self.assertEqual(risk.percent_text(0.6949999999999), "69%")


class TestDisplay(RiskLevelTestCase):
    def test_TC_R6_07_level_uses_actual_value_not_displayed_integer(self):
        """0.2996 顯示「30%」（等於 T_high 的 30%），但實際值 < 0.3 → 中（D-038）。"""
        result = risk.display(0.2996, T_HIGH)
        self.assertEqual(result.percent_text, "30%")
        self.assertEqual(result.level, "中")

    def test_TC_R6_08_probability_and_level_together(self):
        """R6 一次回傳機率與等級；兩個畫面共用同一個結果（畫面排列屬 T-61）。"""
        for p, level, text in ((0.724, "高", "72%"), (0.2, "中", "20%"), (0.05, "低", "5%")):
            with self.subTest(p=p):
                result = risk.display(p, T_HIGH)
                self.assertEqual((result.level, result.percent_text), (level, text))


if __name__ == "__main__":
    unittest.main()
