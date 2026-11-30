"""T-73：模型效能驗收（devtools/acceptance.py）。

依據：NFR-04；D-021、D-037、D-042、D-056、D-078、D-096。

介面（本測試同時定義）：
- evaluate_set(rows, assignment, model, h0, t_high, set_name, window) -> R16 的評估結果
    機率＝R4 event_probability(h0, M2 predict)；機率 ≥ t_high 為高風險（D-037）；
    陽性＝30 分鐘內（含）排便（D-021）；只用 assignment 為 set_name 的列。
- run() -> R16 的評估結果：正式模擬資料的**測試集**，模型與 H0 讀 storage.model_dir，
    T_high 讀設定檔 risk.t_high（D-096）；結果寫到 storage.model_dir/acceptance.json。

測試用的模型與資料是範例資料（fixture）。
"""

import importlib
import unittest

import torch

try:
    acceptance = importlib.import_module("devtools.acceptance")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    acceptance = None

deepsurv = importlib.import_module("app.model.deepsurv")
probability = importlib.import_module("app.rules.probability")
evaluate = importlib.import_module("devtools.evaluate")


def rows_fixture():
    f1 = [1.0, 0, 0, 0, 1, 0, 0, 0, 1, 0.3, 0.0, 1.0]
    f2 = [0, 0, 1.0, 1, 0, 0, 1, 0, 0, 0.5, 1.0, 0.0]
    return [
        {"meal_id": "a", "features": f1, "duration": 30.0, "event": 1},
        {"meal_id": "b", "features": f2, "duration": 31.0, "event": 1},
        {"meal_id": "c", "features": f1, "duration": 10.0, "event": 0},
        {"meal_id": "d", "features": f2, "duration": 5.0, "event": 1},
        {"meal_id": "e", "features": f2, "duration": 3.0, "event": 1},
    ]


class TestEvaluateSet(unittest.TestCase):
    def setUp(self):
        if acceptance is None:
            self.fail("devtools/acceptance.py 尚未實作")
        torch.manual_seed(0)
        self.model = deepsurv.DeepSurv()

    def test_matches_R4_M2_R16_on_the_requested_set(self):
        rows = rows_fixture()
        assignment = {"a": "test", "b": "test", "c": "test", "d": "test", "e": "val"}
        p = [probability.event_probability(0.1, deepsurv.predict(self.model, r["features"])) for r in rows[:4]]
        t_high = sorted(p)[1]  # 讓一部分的餐次 ≥ 門檻
        expected = evaluate.evaluate([x >= t_high for x in p], [True, False, False, True])
        got = acceptance.evaluate_set(rows, assignment, self.model, 0.1, t_high, "test", 30)
        self.assertEqual(got, expected)

    def test_probability_equal_to_threshold_is_high(self):
        rows = rows_fixture()[:1]
        p = probability.event_probability(0.1, deepsurv.predict(self.model, rows[0]["features"]))
        got = acceptance.evaluate_set(rows, {"a": "test"}, self.model, 0.1, p, "test", 30)
        self.assertEqual((got.tp, got.fp, got.fn), (1, 0, 0))


if __name__ == "__main__":
    unittest.main()
