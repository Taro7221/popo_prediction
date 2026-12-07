"""M1 DeepSurv 訓練（開發工具；REQ-4-01；D-032、D-057、D-062、D-078、D-092）。

- 損失：負的 Cox partial log-likelihood，同時間點用 Breslow 近似，除以事件數。
- SGD（training.learning_rate、training.momentum），每個 epoch 用全部訓練資料一次；種子 training.seed。
- 最多 training.max_epochs 個 epoch；驗證 loss 連續 K（training.early_stopping_patience）個 epoch
  沒有比最低值更低就停止，並還原到驗證 loss 最低的權重（D-092）。K 為 null 時不能訓練（D-073）。
- 特徵用 M2 的 encode_features；飲水量用 R2；需要 W0 的餐次先排除（D-092）。
- 標籤直接來自 R13（D-034）；「未回報」的餐次不排除（D-092）。
- H0 以訓練集＋驗證集估計，測試集不參與（D-078）。
- 訓練時每餐的觀察時間在 30 分鐘（observation.positive_window_minutes）截斷（D-093）。
- 資料寫到 storage.simulated_dir，模型寫到 storage.model_dir（D-092）。

用法：python -m devtools.train --model-dir <其他資料夾>（D-124：不得覆寫現用模型）
"""

import bisect
import copy
import csv
import json
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Optional

import torch

from app.config import UndecidedValueError, load_settings
from app.model.deepsurv import DeepSurv, encode_features, predict, save_model
from app.rules.probability import baseline_cumulative_hazard
from app.rules.water_imputation import water_feature
from devtools import simulate
from devtools.split import split_meals

PROJECT_DIR = Path(__file__).resolve().parent.parent


def legacy_model_dir(model_dir) -> Path:
    """D-124：舊的「每一餐」工具必須指定另一個資料夾，不得覆寫現用模型（storage.model_dir）。"""
    current = (PROJECT_DIR / load_settings().get("storage.model_dir")).resolve()
    if model_dir is None:
        raise ValueError("舊的「每一餐」工具必須指定 model_dir（D-124）")
    target = Path(model_dir)
    if not target.is_absolute():
        target = PROJECT_DIR / target
    if target.resolve() == current:
        raise ValueError("不得覆寫現用的「從現在起 30 分鐘」模型；請指定其他資料夾（D-124）")
    return target


# ---------------------------------------------------------------- 損失與早停
def cox_loss(risk: torch.Tensor, durations: torch.Tensor, events: torch.Tensor) -> torch.Tensor:
    n_events = events.sum()
    if n_events.item() == 0:
        return risk.sum() * 0.0
    order = torch.argsort(durations, descending=True, stable=True)
    r, t, e = risk[order], durations[order], events[order]
    log_cumulative = torch.logcumsumexp(r, dim=0)
    # Breslow：同時間點的每一筆都以「觀察時間 ≥ t」的全部餐次為風險集合
    _, counts = torch.unique_consecutive(t, return_counts=True)
    group_end = torch.repeat_interleave(torch.cumsum(counts, dim=0) - 1, counts)
    return -((r - log_cumulative[group_end]) * e).sum() / n_events


class EarlyStopping:
    def __init__(self, patience: int):
        self.patience = patience
        self.best_loss: Optional[float] = None
        self.best_epoch: Optional[int] = None
        self._epoch = 0
        self._waited = 0

    def step(self, val_loss: float) -> bool:
        """記錄這個 epoch 的驗證 loss；回傳是否該停止。"""
        if self.best_loss is None or val_loss < self.best_loss:
            self.best_loss = val_loss
            self.best_epoch = self._epoch
            self._waited = 0
        else:
            self._waited += 1
        self._epoch += 1
        return self._waited >= self.patience


# ---------------------------------------------------------------- 訓練資料
def build_rows(sim, params):
    """每餐一列；需要 W0 的餐次放進 excluded。"""
    outcomes = {o["meal_id"]: o for o in simulate.meal_outcomes(sim, params)}
    days = load_settings().get("water.average_days")
    history, times = {}, {}
    for m in sim.meals:
        history.setdefault(m["elder_id"], []).append(m)
    for elder_id, meals in history.items():
        meals.sort(key=lambda m: m["time"])
        times[elder_id] = [m["time"] for m in meals]

    rows, excluded = [], []
    for m in sim.meals:
        elder_times = times[m["elder_id"]]
        lo = bisect.bisect_left(elder_times, m["time"] - timedelta(days=days))
        hi = bisect.bisect_left(elder_times, m["time"])
        recent = [{"time": h["time"], "water_ml": h["water_ml"]} for h in history[m["elder_id"]][lo:hi]]
        try:
            water = water_feature(m["time"], m["water_ml"], recent).value
        except UndecidedValueError:
            excluded.append(m["meal_id"])  # 需要 W0（D-092）
            continue
        o = outcomes[m["meal_id"]]
        rows.append({
            "meal_id": m["meal_id"],
            "features": encode_features(m["time"], m["fiber"], m["fat"], m["stimulant"], water),
            "duration": o["duration"],
            "event": o["event"],
        })
    return rows, excluded


def _tensors(rows):
    x = torch.tensor([r["features"] for r in rows], dtype=torch.float32)
    d = torch.tensor([r["duration"] for r in rows], dtype=torch.float32)
    e = torch.tensor([r["event"] for r in rows], dtype=torch.float32)
    return x, d, e


# ---------------------------------------------------------------- 訓練
@dataclass
class TrainResult:
    model: DeepSurv
    history: list
    best_epoch: int


def train_model(train_rows, val_rows, patience: int) -> TrainResult:
    settings = load_settings()
    torch.manual_seed(settings.get("training.seed"))
    model = DeepSurv(n_features=len(train_rows[0]["features"]))  # D-121：特徵數依資料而定
    optimizer = torch.optim.SGD(
        model.parameters(), lr=settings.get("training.learning_rate"), momentum=settings.get("training.momentum")
    )
    x, d, e = _tensors(train_rows)
    xv, dv, ev = _tensors(val_rows)
    stopper = EarlyStopping(patience)
    history, best_state = [], copy.deepcopy(model.state_dict())

    for epoch in range(settings.get("training.max_epochs")):
        model.train()
        optimizer.zero_grad()
        loss = cox_loss(model(x).squeeze(-1), d, e)
        loss.backward()
        optimizer.step()
        model.eval()
        with torch.no_grad():
            val_loss = cox_loss(model(xv).squeeze(-1), dv, ev).item()
        history.append((loss.item(), val_loss))
        stop = stopper.step(val_loss)
        if stopper.best_epoch == epoch:
            best_state = copy.deepcopy(model.state_dict())
        if stop:
            break

    model.load_state_dict(best_state)
    model.eval()
    return TrainResult(model=model, history=history, best_epoch=stopper.best_epoch)


@dataclass
class FitResult:
    model: DeepSurv
    h0: float
    assignment: dict
    rows: list
    excluded: list
    best_epoch: int
    history: list


def truncate(rows, window: float):
    """D-093：觀察時間最多 window 分鐘；之後才排便視為在 window 時截斷。"""
    return [
        {**r, "duration": min(r["duration"], window), "event": 1 if r["event"] == 1 and r["duration"] <= window else 0}
        for r in rows
    ]


def fit(sim, params, patience: int) -> FitResult:
    rows, excluded = build_rows(sim, params)
    assignment = split_meals(sim.meals)
    window = params["observation.positive_window_minutes"]
    train_rows = truncate([r for r in rows if assignment[r["meal_id"]] == "train"], window)
    val_rows = truncate([r for r in rows if assignment[r["meal_id"]] == "val"], window)
    result = train_model(train_rows, val_rows, patience)

    used = train_rows + val_rows  # D-078：測試集不參與
    scores = [predict(result.model, r["features"]) for r in used]
    h0 = baseline_cumulative_hazard([r["duration"] for r in used], [r["event"] for r in used], scores)
    return FitResult(
        model=result.model,
        h0=h0,
        assignment=assignment,
        rows=rows,
        excluded=excluded,
        best_epoch=result.best_epoch,
        history=result.history,
    )


def run(patience: Optional[int] = None, model_dir=None) -> FitResult:
    """完整流程：產生模擬資料 → 切分 → 訓練 → H0 → 存檔（model_dir 必須另外指定，D-124）。"""
    settings = load_settings()
    model_dir = legacy_model_dir(model_dir)
    if patience is None:
        patience = settings.get("training.early_stopping_patience")  # K；null → UndecidedValueError
    data_dir = PROJECT_DIR / settings.get("storage.simulated_dir")

    params = simulate.load_params()
    sim = simulate.generate(params)
    simulate.write_outputs(sim, data_dir)
    result = fit(sim, params, patience)

    with open(data_dir / "split.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["meal_id", "set"])
        for meal_id, name in result.assignment.items():
            writer.writerow([meal_id, name])
    save_model(model_dir, result.model, result.h0)
    summary = {
        "patience": patience,
        "epochs_run": len(result.history),
        "best_epoch": result.best_epoch,
        "best_val_loss": result.history[result.best_epoch][1],
        "h0": result.h0,
        "rows": len(result.rows),
        "excluded_meals": result.excluded,
    }
    (model_dir / "training_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="舊的「每一餐」模型訓練（D-124：必須指定其他資料夾）")
    parser.add_argument("--model-dir", required=True)
    fitted = run(model_dir=parser.parse_args().model_dir)
    print(f"H0＝{fitted.h0:.6f}；最佳 epoch {fitted.best_epoch}；排除 {len(fitted.excluded)} 餐")
