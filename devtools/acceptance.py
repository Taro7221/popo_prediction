"""T-73：模型效能驗收（NFR-04；D-021、D-037、D-042、D-056、D-096）。

- 正式模擬資料（同參數、同種子）的**測試集**；模型與 H0 讀 storage.model_dir（T-56）；
  T_high 讀設定檔 risk.t_high（T-55，D-096）。
- 機率 ≥ T_high 為高風險；陽性＝30 分鐘內（含）排便；以 R16 計算 Recall、Precision。
- 結果寫到 storage.model_dir/acceptance.json。

用法：python -m devtools.acceptance --model-dir <其他資料夾> --t-high <門檻>（D-124）
"""

import json
from dataclasses import asdict
from pathlib import Path

from app.config import load_settings
from app.model.deepsurv import load_model
from devtools import simulate
from devtools.evaluate import evaluate
from devtools.select_threshold import collect
from devtools.split import split_meals
from devtools.train import build_rows, legacy_model_dir

PROJECT_DIR = Path(__file__).resolve().parent.parent


def evaluate_set(rows, assignment, model, h0, t_high, set_name, window):
    probabilities, actual = collect(rows, assignment, model, h0, set_name, window)
    return evaluate([p >= t_high for p in probabilities], actual)


def run(model_dir=None, t_high=None):
    """D-124：必須指定其他資料夾與門檻（設定檔 risk.t_high 已是新模型的門檻）。"""
    model_dir = legacy_model_dir(model_dir)
    if t_high is None:
        raise ValueError("舊的「每一餐」驗收必須指定 t_high（D-124）")
    params = simulate.load_params()
    sim = simulate.generate(params)
    rows, _ = build_rows(sim, params)
    assignment = split_meals(sim.meals)
    model, h0 = load_model(model_dir)

    result = evaluate_set(rows, assignment, model, h0, t_high, "test", params["observation.positive_window_minutes"])
    summary = {"t_high": t_high, "h0": h0, "meals": result.tp + result.fp + result.fn + result.tn, **asdict(result)}
    (model_dir / "acceptance.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="舊的「每一餐」模型驗收（D-124：必須指定其他資料夾與門檻）")
    parser.add_argument("--model-dir", required=True)
    parser.add_argument("--t-high", required=True, type=float)
    args = parser.parse_args()
    r = run(model_dir=args.model_dir, t_high=args.t_high)
    print(f"測試集：TP {r.tp}、FP {r.fp}、FN {r.fn}、TN {r.tn}")
    print(f"Precision {r.precision}（達標 {r.precision_met}）；Recall {r.recall}（達標 {r.recall_met}）；通過 {r.passed}")
