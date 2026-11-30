"""T-52：M1 DeepSurv 訓練（devtools/train.py）與 M2 推論（app/model/deepsurv.py）。

對應：simulation-plan.md 第 6 節 S-7（已知答案）、S-8（無效果對照）；D-092 的設定。
依據：REQ-4-01；D-032、D-034、D-057、D-062（C-13）、D-078、D-092；design B1。

M2 的介面（app/model/deepsurv.py，本測試同時定義）：
- N_FEATURES ＝ 12
- encode_features(meal_time, fiber, fat, stimulant, water_ml) -> list[float]
    順序：纖維 少／適中／多、油脂 少／適中／多、刺激性 少／適中／多（各 one-hot）、
    飲水量 ÷ 1000、sin(2π × 分鐘 ÷ 1440)、cos(2π × 分鐘 ÷ 1440)（分鐘＝Asia/Taipei 當天 00:00 起算）。
- DeepSurv()：1 層隱藏層（設定檔 training.hidden_units）、ReLU；輸出層 1 個數字、沒有偏差項。
- predict(model, features) -> float：相對風險評分 r；以 eval 模式、不計算梯度。
- save_model(directory, model, h0)；load_model(directory) -> (model, h0)

M1 的介面（devtools/train.py，本測試同時定義）：
- cox_loss(risk, durations, events) -> 純量張量：負的 Cox partial log-likelihood，
    同時間點用 Breslow 近似，除以事件數；沒有事件時為 0。
- EarlyStopping(patience)：.step(val_loss) -> 是否該停止；.best_epoch（從 0 起算）。
    比最低值更低才算下降，相等也算沒下降（D-092）。
- build_rows(sim, params) -> (rows, excluded)
    rows 每筆 {"meal_id", "features", "duration", "event"}；飲水量用 R2（T-32）；
    需要 W0 的餐次放進 excluded（meal_id 清單），不放進 rows（D-092）。「未回報」的餐次不排除。
- train_model(train_rows, val_rows, patience) -> 結果，具有 .model、.history（每個 epoch 的
    (訓練 loss, 驗證 loss)）、.best_epoch；種子讀自 training.seed；停止後還原到驗證 loss 最低的權重。
- fit(sim, params, patience) -> 結果，具有 .model、.h0、.assignment（R14）、.rows、.excluded、.best_epoch
    H0 以訓練集＋驗證集的餐次呼叫 R4 估計，測試集不參與（D-078）。
- run(patience=None)：完整流程，資料寫到 storage.simulated_dir、模型寫到 storage.model_dir；
    patience 省略時讀設定檔 training.early_stopping_patience（K，目前 null → UndecidedValueError，D-073）。

測試用的 K、模擬規模是範例資料（fixture），不是 K 的數值。
"""

import importlib
import math
import tempfile
import unittest
from datetime import datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

import torch

from app.config import UndecidedValueError, load_settings

TAIPEI = ZoneInfo("Asia/Taipei")
K_FIXTURE = 20

try:
    deepsurv = importlib.import_module("app.model.deepsurv")
    train = importlib.import_module("devtools.train")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    deepsurv = None
    train = None

simulate = importlib.import_module("devtools.simulate")


def small_params(**overrides):
    params = simulate.load_params()
    params.update({"scale.n_elders": 8, "scale.days": 10})
    params.update(overrides)
    return params


@lru_cache(maxsize=None)
def small_sim():
    return simulate.generate(small_params())


@lru_cache(maxsize=None)
def fitted(no_effect=False):
    """S-7、S-8 用的訓練結果（40 位 × 30 天；K＝20）。"""
    overrides = {"scale.n_elders": 40, "scale.days": 30}
    if no_effect:
        overrides["response.peak_hazard_per_minute"] = 0.0
    params = small_params(**overrides)
    sim = simulate.generate(params)
    return params, sim, train.fit(sim, params, K_FIXTURE)


class TrainTestCase(unittest.TestCase):
    def setUp(self):
        if deepsurv is None or train is None:
            self.fail("app/model/deepsurv.py、devtools/train.py 尚未實作")


# ---------------------------------------------------------------- M2 特徵與網路
class TestFeatures(TrainTestCase):
    def test_encoding_order_and_values(self):
        t = datetime(2026, 11, 30, 7, 30, tzinfo=TAIPEI)
        angle = 2 * math.pi * (7 * 60 + 30) / 1440
        expected = [0, 0, 1, 1, 0, 0, 0, 1, 0, 0.25, math.sin(angle), math.cos(angle)]
        got = deepsurv.encode_features(t, "多", "少", "適中", 250)
        self.assertEqual(len(got), deepsurv.N_FEATURES)
        for g, e in zip(got, expected):
            self.assertAlmostEqual(g, e, places=12)

    def test_time_uses_taipei_clock(self):
        utc = datetime(2026, 11, 30, 4, 0, tzinfo=ZoneInfo("UTC"))  # 台北 12:00
        got = deepsurv.encode_features(utc, "少", "少", "少", 100)
        self.assertAlmostEqual(got[10], 0.0, places=12)
        self.assertAlmostEqual(got[11], -1.0, places=12)

    def test_midnight_neighbours_are_close(self):
        a = deepsurv.encode_features(datetime(2026, 11, 30, 23, 59, tzinfo=TAIPEI), "少", "少", "少", 100)
        b = deepsurv.encode_features(datetime(2026, 12, 1, 0, 0, tzinfo=TAIPEI), "少", "少", "少", 100)
        self.assertLess(abs(a[10] - b[10]) + abs(a[11] - b[11]), 0.01)

    def test_unknown_level_is_rejected(self):
        with self.assertRaises(ValueError):
            deepsurv.encode_features(datetime(2026, 11, 30, 12, 0, tzinfo=TAIPEI), "很多", "少", "少", 100)


class TestNetwork(TrainTestCase):
    def test_architecture_from_settings(self):
        settings = load_settings()
        model = deepsurv.DeepSurv()
        linears = [m for m in model.modules() if isinstance(m, torch.nn.Linear)]
        self.assertEqual(len(linears), 2)
        self.assertEqual(linears[0].in_features, deepsurv.N_FEATURES)
        self.assertEqual(linears[0].out_features, settings.get("training.hidden_units"))
        self.assertEqual(linears[1].out_features, 1)
        self.assertIsNone(linears[1].bias)  # Cox 模型沒有截距
        self.assertTrue(any(isinstance(m, torch.nn.ReLU) for m in model.modules()))
        self.assertFalse(any(isinstance(m, torch.nn.Dropout) for m in model.modules()))

    def test_predict_is_a_float_and_repeatable(self):
        torch.manual_seed(0)
        model = deepsurv.DeepSurv()
        model.train()
        x = deepsurv.encode_features(datetime(2026, 11, 30, 12, 0, tzinfo=TAIPEI), "多", "適中", "少", 300)
        a = deepsurv.predict(model, x)
        b = deepsurv.predict(model, x)
        self.assertIsInstance(a, float)
        self.assertEqual(a, b)
        self.assertFalse(model.training)  # eval 模式（D-057）

    def test_save_and_load(self):
        torch.manual_seed(0)
        model = deepsurv.DeepSurv()
        x = deepsurv.encode_features(datetime(2026, 11, 30, 12, 0, tzinfo=TAIPEI), "多", "適中", "少", 300)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            deepsurv.save_model(d, model, 0.123)
            loaded, h0 = deepsurv.load_model(d)
        self.assertEqual(h0, 0.123)
        self.assertEqual(deepsurv.predict(loaded, x), deepsurv.predict(model, x))


# ---------------------------------------------------------------- M1 損失與早停
class TestCoxLoss(TrainTestCase):
    def test_hand_computed(self):
        r = torch.tensor([0.5, 0.0, -0.5])
        loss = train.cox_loss(r, torch.tensor([1.0, 2.0, 3.0]), torch.tensor([1.0, 0.0, 1.0]))
        first = 0.5 - math.log(math.exp(0.5) + 1 + math.exp(-0.5))
        last = 0.0  # 第 3 筆的風險集合只有自己
        self.assertAlmostEqual(loss.item(), -(first + last) / 2, places=6)

    def test_ties_use_breslow(self):
        a, b, c = 0.3, -0.2, 0.1
        loss = train.cox_loss(torch.tensor([a, b, c]), torch.tensor([2.0, 2.0, 3.0]), torch.tensor([1.0, 1.0, 0.0]))
        log_sum = math.log(math.exp(a) + math.exp(b) + math.exp(c))
        self.assertAlmostEqual(loss.item(), -((a - log_sum) + (b - log_sum)) / 2, places=6)

    def test_order_does_not_matter(self):
        r = torch.tensor([0.5, 0.0, -0.5, 0.2])
        d = torch.tensor([1.0, 2.0, 3.0, 2.0])
        e = torch.tensor([1.0, 0.0, 1.0, 1.0])
        p = torch.tensor([3, 1, 0, 2])
        self.assertAlmostEqual(train.cox_loss(r, d, e).item(), train.cox_loss(r[p], d[p], e[p]).item(), places=6)

    def test_no_events_is_zero(self):
        loss = train.cox_loss(torch.tensor([0.1, 0.2]), torch.tensor([1.0, 2.0]), torch.tensor([0.0, 0.0]))
        self.assertEqual(loss.item(), 0.0)


class TestEarlyStopping(TrainTestCase):
    def test_stops_after_k_epochs_without_decrease(self):
        stopper = train.EarlyStopping(3)
        decisions = [stopper.step(v) for v in (5.0, 4.0, 4.5, 4.2, 4.1)]
        self.assertEqual(decisions, [False, False, False, False, True])
        self.assertEqual(stopper.best_epoch, 1)

    def test_equal_loss_is_not_a_decrease(self):
        stopper = train.EarlyStopping(2)
        self.assertEqual([stopper.step(v) for v in (3.0, 3.0, 3.0)], [False, False, True])
        self.assertEqual(stopper.best_epoch, 0)

    def test_k_comes_from_settings_and_is_undecided(self):
        """K 由團隊提供（C-13）；設定檔為 null 時不能訓練（D-073）。"""
        settings = load_settings()
        if not settings.is_decided("training.early_stopping_patience"):
            with self.assertRaises(UndecidedValueError):
                train.run()

    def test_training_settings(self):
        settings = load_settings()
        self.assertEqual(settings.get("training.learning_rate"), 0.01)
        self.assertEqual(settings.get("training.momentum"), 0.9)
        self.assertEqual(settings.get("training.max_epochs"), 1000)
        self.assertEqual(settings.get("storage.simulated_dir"), "data/simulated")
        self.assertEqual(settings.get("storage.model_dir"), "data/model")


# ---------------------------------------------------------------- 訓練資料
class TestRows(TrainTestCase):
    def test_rows_cover_every_meal_once(self):
        sim = small_sim()
        rows, excluded = train.build_rows(sim, small_params())
        ids = [r["meal_id"] for r in rows]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(ids) | set(excluded), {m["meal_id"] for m in sim.meals})
        self.assertFalse(set(ids) & set(excluded))

    def test_features_use_only_meal_fields_and_R2(self):
        water = importlib.import_module("app.rules.water_imputation")
        sim = small_sim()
        rows, _ = train.build_rows(sim, small_params())
        by_id = {m["meal_id"]: m for m in sim.meals}
        history = {}
        for m in sim.meals:
            history.setdefault(m["elder_id"], []).append({"time": m["time"], "water_ml": m["water_ml"]})
        for row in rows[:200]:
            m = by_id[row["meal_id"]]
            w = water.water_feature(m["time"], m["water_ml"], history[m["elder_id"]]).value
            expected = deepsurv.encode_features(m["time"], m["fiber"], m["fat"], m["stimulant"], w)
            self.assertEqual(row["features"], expected)

    def test_excluded_meals_are_exactly_those_needing_W0(self):
        """W0 未決定時排除需要 W0 的餐次（D-092）；W0 決定後（D-097）不排除任何餐次。"""
        sim = small_sim()
        _, excluded = train.build_rows(sim, small_params())
        if load_settings().is_decided("water.default_meals_per_day"):
            self.assertEqual(excluded, [])
            return
        history = {}
        for m in sim.meals:
            history.setdefault(m["elder_id"], []).append(m)
        expected = []
        for m in sim.meals:
            if m["water_ml"] is not None:
                continue
            recent = [
                h for h in history[m["elder_id"]]
                if h["water_ml"] is not None and m["time"] - timedelta(days=7) <= h["time"] < m["time"]
            ]
            if not recent:
                expected.append(m["meal_id"])
        self.assertEqual(sorted(excluded), sorted(expected))

    def test_duration_and_event_match_R13_outcomes(self):
        sim = small_sim()
        params = small_params()
        rows, _ = train.build_rows(sim, params)
        outcomes = {o["meal_id"]: o for o in simulate.meal_outcomes(sim, params)}
        for row in rows:
            o = outcomes[row["meal_id"]]
            self.assertEqual((row["duration"], row["event"]), (o["duration"], o["event"]))

    def test_unreported_meals_are_kept(self):
        """「未回報」的餐次不排除（D-092）。"""
        sim = small_sim()
        rows, _ = train.build_rows(sim, small_params())
        kept = {r["meal_id"] for r in rows}
        unreported = [m["meal_id"] for m in sim.meals if m["unreported"] and m["meal_id"] in kept]
        self.assertGreater(len(unreported), 0)


# ---------------------------------------------------------------- 訓練流程
class TestTraining(TrainTestCase):
    def rows(self):
        sim = small_sim()
        params = small_params()
        rows, _ = train.build_rows(sim, params)
        split = importlib.import_module("devtools.split").split_meals(sim.meals)
        train_rows = [r for r in rows if split[r["meal_id"]] == "train"]
        val_rows = [r for r in rows if split[r["meal_id"]] == "val"]
        return train_rows, val_rows

    def test_same_seed_same_weights(self):
        train_rows, val_rows = self.rows()
        a = train.train_model(train_rows, val_rows, 5)
        b = train.train_model(train_rows, val_rows, 5)
        for (ka, va), (kb, vb) in zip(a.model.state_dict().items(), b.model.state_dict().items()):
            self.assertEqual(ka, kb)
            self.assertTrue(torch.equal(va, vb), ka)

    def test_restores_best_validation_weights(self):
        train_rows, val_rows = self.rows()
        result = train.train_model(train_rows, val_rows, 5)
        val_losses = [v for _, v in result.history]
        self.assertEqual(result.best_epoch, val_losses.index(min(val_losses)))
        self.assertLessEqual(len(result.history), load_settings().get("training.max_epochs"))
        result.model.eval()
        with torch.no_grad():
            x = torch.tensor([r["features"] for r in val_rows], dtype=torch.float32)
            risk = result.model(x).squeeze(-1)
            loss = train.cox_loss(
                risk,
                torch.tensor([r["duration"] for r in val_rows], dtype=torch.float32),
                torch.tensor([r["event"] for r in val_rows], dtype=torch.float32),
            ).item()
        self.assertAlmostEqual(loss, min(val_losses), places=5)

    def test_h0_uses_train_and_validation_only(self):
        """D-078：H0 以訓練集＋驗證集估計，測試集不參與。"""
        probability = importlib.import_module("app.rules.probability")
        params, _, result = fitted()
        used = [r for r in result.rows if result.assignment[r["meal_id"]] in ("train", "val")]
        scores = [deepsurv.predict(result.model, r["features"]) for r in used]
        expected = probability.baseline_cumulative_hazard(
            [r["duration"] for r in used], [r["event"] for r in used], scores
        )
        self.assertAlmostEqual(result.h0, expected, places=9)


# ---------------------------------------------------------------- S-7、S-8
class TestKnownAnswer(TrainTestCase):
    """S-7：模型學回放進去的規則方向（simulation-plan.md 第 6 節）。"""

    def score(self, hour, minute, fiber="適中", fat="適中", stimulant="適中", water_ml=375):
        _, _, result = fitted()
        t = datetime(2026, 1, 20, hour, minute, tzinfo=TAIPEI)
        return deepsurv.predict(result.model, deepsurv.encode_features(t, fiber, fat, stimulant, water_ml))

    def test_S7_high_fiber_raises_risk(self):
        self.assertGreater(self.score(12, 0, fiber="多"), self.score(12, 0, fiber="少"))

    def test_S7_high_stimulant_raises_risk(self):
        self.assertGreater(self.score(12, 0, stimulant="多"), self.score(12, 0, stimulant="少"))

    def test_S7_high_fat_lowers_30_minute_risk(self):
        """油脂「多」反應延後 15 分鐘，30 分鐘內的風險較低。"""
        self.assertLess(self.score(12, 0, fat="多"), self.score(12, 0, fat="少"))

    def test_S7_more_morning_water_raises_risk(self):
        self.assertGreater(self.score(7, 30, water_ml=600), self.score(7, 30, water_ml=200))


class TestNoEffectControl(TrainTestCase):
    def test_S8_no_post_meal_response_does_not_reach_targets(self):
        """S-8：餐後反應全部設為 0 再訓練 → 模型應該達不到門檻；達標代表資料外洩。"""
        probability = importlib.import_module("app.rules.probability")
        search = importlib.import_module("devtools.threshold_search")
        evaluate = importlib.import_module("devtools.evaluate")
        params, _, result = fitted(no_effect=True)
        window = params["observation.positive_window_minutes"]

        def collect(name):
            rows = [r for r in result.rows if result.assignment[r["meal_id"]] == name]
            probs = [probability.event_probability(result.h0, deepsurv.predict(result.model, r["features"])) for r in rows]
            actual = [r["event"] == 1 and r["duration"] <= window for r in rows]
            return probs, actual

        val_probs, val_actual = collect("val")
        chosen = search.search_threshold(val_probs, val_actual)
        test_probs, test_actual = collect("test")
        outcome = evaluate.evaluate([p >= chosen.t_high for p in test_probs], test_actual)
        self.assertFalse(outcome.passed)


if __name__ == "__main__":
    unittest.main()
