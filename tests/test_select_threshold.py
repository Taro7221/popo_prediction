"""T-55：以訓練好的模型在驗證集執行 R15（devtools/select_threshold.py）。

依據：D-012、D-021、D-078、D-088、D-092、D-093。

介面（本測試同時定義）：
- collect(rows, assignment, model, h0, set_name, window) -> (probabilities, actual_positive)
    只取 assignment 為 set_name 的列；機率＝R4 event_probability(h0, M2 predict(model, features))；
    actual＝event＝1 且 duration ≤ window（30 分鐘，D-021）。順序與 rows 相同。
- run() -> R15 的結果：重新產生正式模擬資料（同參數、同種子），用 data/model 的模型與 H0，
    在驗證集執行 R15（測試集不參與），並把結果寫到 storage.model_dir/threshold.json。

測試用的模型與資料是範例資料（fixture）。
"""

import importlib
import unittest

import torch

try:
    select = importlib.import_module("devtools.select_threshold")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    select = None

deepsurv = importlib.import_module("app.model.deepsurv")
probability = importlib.import_module("app.rules.probability")


def rows_fixture():
    features = [[1.0, 0, 0, 0, 1, 0, 0, 0, 1, 0.3, 0.0, 1.0], [0, 0, 1.0, 1, 0, 0, 1, 0, 0, 0.5, 1.0, 0.0]]
    return [
        {"meal_id": "a", "features": features[0], "duration": 30.0, "event": 1},
        {"meal_id": "b", "features": features[1], "duration": 31.0, "event": 1},
        {"meal_id": "c", "features": features[0], "duration": 10.0, "event": 0},
        {"meal_id": "d", "features": features[1], "duration": 5.0, "event": 1},
    ]


class TestCollect(unittest.TestCase):
    def setUp(self):
        if select is None:
            self.fail("devtools/select_threshold.py 尚未實作")
        torch.manual_seed(0)
        self.model = deepsurv.DeepSurv()

    def test_only_the_requested_set(self):
        assignment = {"a": "val", "b": "test", "c": "val", "d": "train"}
        probs, actual = select.collect(rows_fixture(), assignment, self.model, 0.1, "val", 30)
        self.assertEqual(len(probs), 2)
        self.assertEqual(actual, [True, False])

    def test_probabilities_use_R4_and_M2(self):
        rows = rows_fixture()
        assignment = {r["meal_id"]: "val" for r in rows}
        probs, _ = select.collect(rows, assignment, self.model, 0.1, "val", 30)
        expected = [probability.event_probability(0.1, deepsurv.predict(self.model, r["features"])) for r in rows]
        self.assertEqual(probs, expected)

    def test_positive_means_event_within_window(self):
        rows = rows_fixture()
        assignment = {r["meal_id"]: "val" for r in rows}
        _, actual = select.collect(rows, assignment, self.model, 0.1, "val", 30)
        self.assertEqual(actual, [True, False, False, True])  # 30 分算；31 分不算；沒排便不算


if __name__ == "__main__":
    unittest.main()
