"""T-55：以訓練好的模型在驗證集執行 R15，產出 T_high（D-012、D-088）。

- 重新產生正式模擬資料（同參數、同種子，結果與 T-56 相同），用 R14 切分。
- 讀 storage.model_dir 的模型與 H0（T-56）。
- 機率＝R4 event_probability(H0, r)；陽性＝30 分鐘內（含）排便（D-021）。
- 只用驗證集；測試集留給 T-73。
- 結果寫到 storage.model_dir/threshold.json。

用法：python -m devtools.select_threshold --model-dir <其他資料夾>（D-124）
"""

import json
from pathlib import Path

from app.config import load_settings
from app.model.deepsurv import load_model, predict
from app.rules.probability import event_probability
from devtools import simulate
from devtools.split import split_meals
from devtools.threshold_search import search_threshold
from devtools.train import build_rows, legacy_model_dir

PROJECT_DIR = Path(__file__).resolve().parent.parent


def collect(rows, assignment, model, h0, set_name, window):
    chosen = [r for r in rows if assignment[r["meal_id"]] == set_name]
    probabilities = [event_probability(h0, predict(model, r["features"])) for r in chosen]
    actual = [r["event"] == 1 and r["duration"] <= window for r in chosen]
    return probabilities, actual


def run(model_dir=None):
    model_dir = legacy_model_dir(model_dir)  # D-124
    params = simulate.load_params()
    sim = simulate.generate(params)
    rows, _ = build_rows(sim, params)
    assignment = split_meals(sim.meals)
    model, h0 = load_model(model_dir)

    probabilities, actual = collect(rows, assignment, model, h0, "val", params["observation.positive_window_minutes"])
    result = search_threshold(probabilities, actual)
    ev = result.evaluation
    summary = {
        "t_high": result.t_high,
        "t_low": result.t_low,
        "case": result.case,
        "model_not_met": result.model_not_met,
        "validation": {
            "meals": len(probabilities),
            "tp": ev.tp, "fp": ev.fp, "fn": ev.fn, "tn": ev.tn,
            "precision": ev.precision, "recall": ev.recall,
            "precision_met": ev.precision_met, "recall_met": ev.recall_met, "passed": ev.passed,
        },
    }
    (model_dir / "threshold.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="舊的「每一餐」模型找門檻（D-124：必須指定其他資料夾）")
    parser.add_argument("--model-dir", required=True)
    r = run(model_dir=parser.parse_args().model_dir)
    e = r.evaluation
    print(f"T_high＝{r.t_high!r}；T_low＝{r.t_low!r}；情況＝{r.case}")
    print(f"驗證集：TP {e.tp}、FP {e.fp}、FN {e.fn}、TN {e.tn}；Precision {e.precision}；Recall {e.recall}")
