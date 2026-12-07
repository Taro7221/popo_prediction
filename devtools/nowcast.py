"""T-81：「從現在起 30 分鐘」的訓練資料、訓練、門檻與驗收（開發工具；D-121）。

- 時間點（landmark）：每位長者從模擬開始起每 nowcast.landmark_step_minutes 分鐘一個 τ；
  只取 τ 前 nowcast.lookback_minutes 分鐘內有進食的（R21 挑最近幾餐）。
- 特徵：M2 的 encode_now_features（38 個）；飲水量留空時用 R2 補值（與 devtools/train.py 相同）。
- 標籤：τ 之後第一次排便距 τ ≤ 30 分鐘為事件，否則在 30 分鐘或模擬結束時截斷（D-093 的截斷）。
- 切分：跟著最近一餐（R14 的餐次切分）。
- 訓練：devtools/train.py 的 train_model（Cox 損失、早停，D-092、D-095）；H0(30) 以訓練＋驗證估計（D-078）。
- 門檻：驗證集執行 R15（D-088）；驗收：測試集以 R16 計算（評估單位為時間點，D-121）。
- 寫出 model_dir：模型、threshold.json、acceptance.json（"unit": "landmark"）、training_summary.json。
  不改模擬參數（SP-7）；結果照實記錄（D-042）。

用法：python -m devtools.nowcast
"""

import bisect
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

import torch

from app.config import load_settings
from app.model.deepsurv import encode_now_features, save_model
from app.rules.probability import baseline_cumulative_hazard, event_probability
from app.rules.recent_meals import select_recent_meals
from app.rules.water_imputation import water_feature
from devtools import simulate
from devtools.evaluate import evaluate
from devtools.split import split_meals
from devtools.threshold_search import search_threshold
from devtools.train import train_model

PROJECT_DIR = Path(__file__).resolve().parent.parent


def _imputed_water(meals: list, days: int) -> dict:
    """每餐的飲水量；留空時用 R2，以進食時間往前 days 天的實際填寫值補。meals 已依時間排序。"""
    times = [m["time"] for m in meals]
    result = {}
    for i, m in enumerate(meals):
        lo = bisect.bisect_left(times, m["time"] - timedelta(days=days))
        recent = [{"time": h["time"], "water_ml": h["water_ml"]} for h in meals[lo:i]]
        result[m["meal_id"]] = water_feature(m["time"], m["water_ml"], recent).value
    return result


def landmark_rows(sim, params) -> list:
    settings = load_settings()
    step = settings.get("nowcast.landmark_step_minutes")
    lookback = settings.get("nowcast.lookback_minutes")
    max_meals = settings.get("nowcast.max_meals")
    window = params["observation.positive_window_minutes"]
    days = settings.get("water.average_days")
    start_day = date.fromisoformat(params["scale.start_date"])
    start = datetime(start_day.year, start_day.month, start_day.day, tzinfo=ZoneInfo("Asia/Taipei"))
    total = params["scale.days"] * simulate.MINUTES_PER_DAY
    end = start + timedelta(minutes=total)

    meals_by, events_by = {}, {}
    for m in sim.meals:
        meals_by.setdefault(m["elder_id"], []).append(m)
    for e in sim.events:
        events_by.setdefault(e["elder_id"], []).append(e["time"])

    rows = []
    for elder in sim.elders:
        elder_id = elder["elder_id"]
        meals = sorted(meals_by.get(elder_id, []), key=lambda m: m["time"])
        times = [m["time"] for m in meals]
        events = sorted(events_by.get(elder_id, []))
        water = _imputed_water(meals, days)
        for k in range(0, total, step):
            tau = start + timedelta(minutes=k)
            hi = bisect.bisect_right(times, tau)
            lo = bisect.bisect_right(times, tau - timedelta(minutes=lookback))
            if hi == lo:
                continue  # 最近 lookback 分鐘內沒有進食
            recent = select_recent_meals(tau, meals[lo:hi], lookback, max_meals)
            encoded = [{**m, "water_ml": water[m["meal_id"]]} for m in recent]
            j = bisect.bisect_right(events, tau)
            limit = min(window, (end - tau) / timedelta(minutes=1))
            delay = (events[j] - tau) / timedelta(minutes=1) if j < len(events) else None
            if delay is not None and delay <= limit:
                duration, event = delay, 1
            else:
                duration, event = limit, 0
            rows.append({
                "elder_id": elder_id,
                "time": tau,
                "anchor_meal_id": recent[0]["meal_id"],
                "features": encode_now_features(tau, encoded),
                "duration": duration,
                "event": event,
            })
    return rows


def _scores(model, rows) -> list:
    if not rows:
        return []
    model.eval()
    with torch.no_grad():
        x = torch.tensor([r["features"] for r in rows], dtype=torch.float32)
        return model(x).squeeze(-1).tolist()


def run(params=None, model_dir=None, patience: Optional[int] = None) -> dict:
    settings = load_settings()
    if params is None:
        params = simulate.load_params()
    if model_dir is None:
        model_dir = PROJECT_DIR / settings.get("storage.model_dir")
    if patience is None:
        patience = settings.get("training.early_stopping_patience")
    model_dir = Path(model_dir)

    sim = simulate.generate(params)
    rows = landmark_rows(sim, params)
    assignment = split_meals(sim.meals)
    parts = {name: [r for r in rows if assignment[r["anchor_meal_id"]] == name] for name in ("train", "val", "test")}

    trained = train_model(parts["train"], parts["val"], patience)
    model = trained.model
    used = parts["train"] + parts["val"]  # D-078：測試集不參與
    h0 = baseline_cumulative_hazard([r["duration"] for r in used], [r["event"] for r in used], _scores(model, used))

    def probabilities(name):
        return [event_probability(h0, r) for r in _scores(model, parts[name])], [r["event"] == 1 for r in parts[name]]

    val_p, val_a = probabilities("val")
    threshold = search_threshold(val_p, val_a)
    test_p, test_a = probabilities("test")
    acceptance = evaluate([p >= threshold.t_high for p in test_p], test_a)

    model_dir.mkdir(parents=True, exist_ok=True)
    save_model(model_dir, model, h0)
    ve = threshold.evaluation
    write = lambda name, data: (model_dir / name).write_text(  # noqa: E731
        json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    write("threshold.json", {
        "t_high": threshold.t_high, "t_low": threshold.t_low, "case": threshold.case,
        "model_not_met": threshold.model_not_met, "unit": "landmark",
        "validation": {"landmarks": len(val_p), "tp": ve.tp, "fp": ve.fp, "fn": ve.fn, "tn": ve.tn,
                       "precision": ve.precision, "recall": ve.recall, "precision_met": ve.precision_met,
                       "recall_met": ve.recall_met, "passed": ve.passed},
    })
    summary = {
        "t_high": threshold.t_high, "h0": h0, "unit": "landmark", "landmarks": len(test_p),
        "tp": acceptance.tp, "fp": acceptance.fp, "fn": acceptance.fn, "tn": acceptance.tn,
        "precision": acceptance.precision, "recall": acceptance.recall,
        "precision_met": acceptance.precision_met, "recall_met": acceptance.recall_met, "passed": acceptance.passed,
    }
    write("acceptance.json", summary)
    write("training_summary.json", {
        "unit": "landmark", "patience": patience, "epochs_run": len(trained.history), "best_epoch": trained.best_epoch,
        "best_val_loss": trained.history[trained.best_epoch][1], "h0": h0,
        "landmarks": {name: len(part) for name, part in parts.items()},
    })
    return summary


if __name__ == "__main__":
    s = run()
    print(f"T_high＝{s['t_high']!r}；H0＝{s['h0']!r}")
    print(f"測試集 {s['landmarks']} 個時間點：TP {s['tp']}、FP {s['fp']}、FN {s['fn']}、TN {s['tn']}；"
          f"Precision {s['precision']!r}；Recall {s['recall']!r}；{'達標' if s['passed'] else '未達標'}")
