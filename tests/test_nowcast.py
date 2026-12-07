"""T-81：「從現在起 30 分鐘」的特徵、訓練資料、訓練與驗收（D-121）。

介面（本測試同時定義）：
- app/model/deepsurv.py
    N_NOW_FEATURES ＝ 38
    encode_now_features(now, recent) -> list[float]
        recent：最近幾餐（最近的排第一，最多 nowcast.max_meals 筆），每筆 {time, fiber, fat, stimulant, water_ml}
        （water_ml 已補值）。每餐 12 個數字：1、纖維／油脂／刺激性 one-hot（9）、water_ml ÷ 1000、
        吃完多久（分鐘）÷ nowcast.lookback_minutes；不足的位置補 0；最後是 now 在一天中位置的 sin、cos。
        餐數超過上限、等級不對、時間沒有時區時 ValueError。
- devtools/nowcast.py
    landmark_rows(sim, params) -> list[dict]：每筆 elder_id、time（τ）、anchor_meal_id（最近一餐）、
        features、duration、event。τ 從模擬開始起每 nowcast.landmark_step_minutes 分鐘一個，
        只取 τ 前 lookback 分鐘內有進食的；duration／event：τ 之後第一次排便距 τ ≤ 30 分鐘為事件，
        否則在 30 分鐘或模擬結束時截斷。飲水量留空時用 R2 補值。
    run(params=None, model_dir=None, patience=None) -> dict：產生模擬資料 → landmark → 依最近一餐切分 →
        訓練（DeepSurv 38 個特徵）→ H0（訓練＋驗證）→ 驗證集 R15 → 測試集 R16；
        寫出 model_dir 的模型、threshold.json、acceptance.json（含 "unit": "landmark"）、training_summary.json。

小型模擬資料都是測試用的範例資料（fixture）。
"""

import importlib
import json
import math
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from app.config import load_settings
from app.model import deepsurv
from app.rules.recent_meals import select_recent_meals
from devtools import simulate
from devtools.split import split_meals

TAIPEI = ZoneInfo("Asia/Taipei")
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=TAIPEI)

try:
    nowcast = importlib.import_module("devtools.nowcast")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    nowcast = None


def small_params(**changes):
    p = simulate.load_params()
    p.update({"scale.n_elders": 4, "scale.days": 6})
    p.update(changes)
    return p


def item(minutes_ago, fiber="多", fat="少", stimulant="適中", water=300):
    return {"time": NOW - timedelta(minutes=minutes_ago), "fiber": fiber, "fat": fat, "stimulant": stimulant,
            "water_ml": water}


# ---------------------------------------------------------------- 特徵
class TestEncodeNowFeatures(unittest.TestCase):
    def setUp(self):
        if not hasattr(deepsurv, "encode_now_features"):
            self.fail("encode_now_features 尚未實作")
        self.lookback = load_settings().get("nowcast.lookback_minutes")

    def test_length_and_layout(self):
        self.assertEqual(deepsurv.N_NOW_FEATURES, 38)
        x = deepsurv.encode_now_features(NOW, [item(45, "多", "少", "適中", 300), item(120, "少", "多", "多", 1500)])
        self.assertEqual(len(x), 38)
        first = [1.0, 0, 0, 1, 1, 0, 0, 0, 1, 0, 0.3, 45 / self.lookback]
        second = [1.0, 1, 0, 0, 0, 0, 1, 0, 0, 1, 1.5, 120 / self.lookback]
        for got, want in zip(x[:24], first + second):
            self.assertAlmostEqual(got, want, places=12)
        self.assertEqual(x[24:36], [0.0] * 12)
        self.assertAlmostEqual(x[36], math.sin(2 * math.pi * 720 / 1440), places=12)
        self.assertAlmostEqual(x[37], math.cos(2 * math.pi * 720 / 1440), places=12)

    def test_no_meals_is_all_zero_but_time(self):
        x = deepsurv.encode_now_features(NOW, [])
        self.assertEqual(x[:36], [0.0] * 36)

    def test_level_order_follows_D001(self):
        """少、適中、多 的 one-hot 與 M2 的 encode_features 相同。"""
        x = deepsurv.encode_now_features(NOW, [item(0, "適中", "適中", "適中")])
        self.assertEqual(x[1:10], [0, 1, 0, 0, 1, 0, 0, 1, 0])

    def test_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            deepsurv.encode_now_features(NOW, [item(1), item(2), item(3), item(4)])
        with self.assertRaises(ValueError):
            deepsurv.encode_now_features(NOW, [item(1, fiber="很多")])
        with self.assertRaises(ValueError):
            deepsurv.encode_now_features(NOW.replace(tzinfo=None), [])

    def test_model_takes_38_features(self):
        model = deepsurv.DeepSurv(deepsurv.N_NOW_FEATURES)
        self.assertIsInstance(deepsurv.predict(model, [0.0] * 38), float)


# ---------------------------------------------------------------- 訓練資料
class NowcastTestCase(unittest.TestCase):
    def setUp(self):
        if nowcast is None:
            self.fail("devtools/nowcast.py 尚未實作")


class TestLandmarkRows(NowcastTestCase):
    @classmethod
    def setUpClass(cls):
        if nowcast is None:
            return
        cls.p = small_params()
        cls.sim = simulate.generate(cls.p)
        cls.rows = nowcast.landmark_rows(cls.sim, cls.p)

    def test_grid_and_lookback(self):
        s = load_settings()
        step, lookback = s.get("nowcast.landmark_step_minutes"), s.get("nowcast.lookback_minutes")
        start = self.sim.meals[0]["time"].replace(hour=0, minute=0)
        meals = {}
        for m in self.sim.meals:
            meals.setdefault(m["elder_id"], []).append(m)
        self.assertTrue(self.rows)
        for r in self.rows:
            offset = (r["time"] - start) / timedelta(minutes=1)
            self.assertEqual(offset % step, 0)
            recent = select_recent_meals(r["time"], meals[r["elder_id"]], lookback, s.get("nowcast.max_meals"))
            self.assertTrue(recent)
            self.assertEqual(r["anchor_meal_id"], recent[0]["meal_id"])
            self.assertEqual(len(r["features"]), deepsurv.N_NOW_FEATURES)

    def test_every_eligible_time_point_is_present(self):
        s = load_settings()
        step, lookback = s.get("nowcast.landmark_step_minutes"), s.get("nowcast.lookback_minutes")
        start = self.sim.meals[0]["time"].replace(hour=0, minute=0)
        total = self.p["scale.days"] * 1440
        expected = 0
        for elder in self.sim.elders:
            times = [m["time"] for m in self.sim.meals if m["elder_id"] == elder["elder_id"]]
            for k in range(0, total, step):
                tau = start + timedelta(minutes=k)
                if any(tau - timedelta(minutes=lookback) < t <= tau for t in times):
                    expected += 1
        self.assertEqual(len(self.rows), expected)

    def test_labels(self):
        window = self.p["observation.positive_window_minutes"]
        events = {}
        for e in self.sim.events:
            events.setdefault(e["elder_id"], []).append(e["time"])
        end = self.sim.meals[0]["time"].replace(hour=0, minute=0) + timedelta(days=self.p["scale.days"])
        for r in self.rows:
            later = sorted(t for t in events.get(r["elder_id"], []) if t > r["time"])
            limit = min(window, (end - r["time"]) / timedelta(minutes=1))
            if later and (later[0] - r["time"]) / timedelta(minutes=1) <= limit:
                self.assertEqual((r["event"], r["duration"]), (1, (later[0] - r["time"]) / timedelta(minutes=1)))
            else:
                self.assertEqual((r["event"], r["duration"]), (0, limit))

    def test_blank_water_is_imputed(self):
        blank = [m for m in self.sim.meals if m["water_ml"] is None]
        self.assertTrue(blank)
        anchored = {r["anchor_meal_id"]: r for r in self.rows}
        hit = [anchored[m["meal_id"]] for m in blank if m["meal_id"] in anchored]
        self.assertTrue(hit)
        for r in hit:
            self.assertGreater(r["features"][10], 0.0)  # 第一餐的飲水量欄位不是 0


class TestRun(NowcastTestCase):
    @classmethod
    def setUpClass(cls):
        if nowcast is None:
            return
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.dir = Path(cls.tmp.name)
        cls.p = small_params()
        cls.summary = nowcast.run(params=cls.p, model_dir=cls.dir)

    @classmethod
    def tearDownClass(cls):
        if nowcast is not None:
            cls.tmp.cleanup()

    def test_files_written(self):
        for name in ("deepsurv.pt", "model.json", "threshold.json", "acceptance.json", "training_summary.json"):
            self.assertTrue((self.dir / name).is_file(), name)
        meta = json.loads((self.dir / "model.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["n_features"], deepsurv.N_NOW_FEATURES)

    def test_acceptance_on_test_landmarks(self):
        acc = json.loads((self.dir / "acceptance.json").read_text(encoding="utf-8"))
        self.assertEqual(acc["unit"], "landmark")
        rows = nowcast.landmark_rows(simulate.generate(self.p), self.p)
        assignment = split_meals(simulate.generate(self.p).meals)
        test = [r for r in rows if assignment[r["anchor_meal_id"]] == "test"]
        self.assertEqual(acc["tp"] + acc["fp"] + acc["fn"] + acc["tn"], len(test))
        self.assertEqual(acc["tp"] + acc["fn"], sum(1 for r in test if r["event"] == 1))
        for key in ("t_high", "h0", "precision", "recall", "precision_met", "recall_met", "passed"):
            self.assertIn(key, acc)

    def test_threshold_from_validation(self):
        th = json.loads((self.dir / "threshold.json").read_text(encoding="utf-8"))
        acc = json.loads((self.dir / "acceptance.json").read_text(encoding="utf-8"))
        self.assertEqual(th["t_high"], acc["t_high"])
        self.assertIn(th["case"], ("both", "precision_only", "neither"))

    def test_model_can_be_loaded_and_used(self):
        model, h0 = deepsurv.load_model(self.dir)
        x = deepsurv.encode_now_features(NOW, [item(40)])
        self.assertIsInstance(deepsurv.predict(model, x), float)
        self.assertGreater(h0, 0)

    def test_reproducible(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as other:
            nowcast.run(params=self.p, model_dir=Path(other))
            a = json.loads((self.dir / "acceptance.json").read_text(encoding="utf-8"))
            b = json.loads((Path(other) / "acceptance.json").read_text(encoding="utf-8"))
        self.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main()
