"""M2 DeepSurv 推論（FR-04；D-032、D-033、D-057、D-092）。

- 特徵（每餐 12 個數字，D-092）：纖維、油脂、刺激性各以「少／適中／多」one-hot（9 個）；
  飲水量 ÷ 1000（1 個）；進食時間在一天中的位置 sin、cos（2 個，時區讀自設定檔 time.timezone）。
- D-121：「從現在起 30 分鐘」的特徵（38 個）：最近 3 餐各 12 個（有這一餐、三類 one-hot、飲水量 ÷ 1000、
  吃完多久 ÷ nowcast.lookback_minutes；不足補 0）＋現在時刻的 sin、cos。挑哪幾餐由 R21 決定。
- 網路：1 層隱藏層（training.hidden_units）、ReLU；輸出 1 個數字（相對風險評分 r），不加偏差項。
- 推論以 eval 模式、不計算梯度（D-057）。
- 只接受呼叫端傳入的特徵，回傳一個數字；不連資料庫、不呼叫任何 R 模組（design B1）。
"""

import json
import math
from datetime import datetime
from pathlib import Path
from typing import Optional, Sequence
from zoneinfo import ZoneInfo

import torch
from torch import nn

from app.config import load_settings

LEVELS = ("少", "適中", "多")
N_FEATURES = 12
WEIGHTS_FILE = "deepsurv.pt"
META_FILE = "model.json"


def _one_hot(level: str) -> list:
    if level not in LEVELS:
        raise ValueError(f"不是有效的等級：{level!r}")
    return [1.0 if level == lv else 0.0 for lv in LEVELS]


def encode_features(meal_time: datetime, fiber: str, fat: str, stimulant: str, water_ml: float) -> list:
    if meal_time.tzinfo is None:
        raise ValueError("時間必須帶有時區")
    local = meal_time.astimezone(ZoneInfo(load_settings().get("time.timezone")))
    minutes = local.hour * 60 + local.minute + local.second / 60
    angle = 2 * math.pi * minutes / 1440
    return [
        *_one_hot(fiber),
        *_one_hot(fat),
        *_one_hot(stimulant),
        water_ml / 1000,
        math.sin(angle),
        math.cos(angle),
    ]


N_NOW_FEATURES = 38  # D-121：最近 3 餐 × 12 ＋ 現在時刻 sin、cos
_PER_MEAL = 12


def encode_now_features(now: datetime, recent: Sequence[dict]) -> list:
    """D-121：「從現在起 30 分鐘」的特徵。recent 是最近幾餐（最近的排第一），飲水量已補值。"""
    if now.tzinfo is None:
        raise ValueError("時間必須帶有時區")
    settings = load_settings()
    slots = settings.get("nowcast.max_meals")
    lookback = settings.get("nowcast.lookback_minutes")
    if len(recent) > slots:
        raise ValueError(f"最多 {slots} 餐")
    features = []
    for meal in recent:
        if meal["time"].tzinfo is None:
            raise ValueError("時間必須帶有時區")
        minutes = (now - meal["time"]).total_seconds() / 60
        features += [
            1.0,
            *_one_hot(meal["fiber"]),
            *_one_hot(meal["fat"]),
            *_one_hot(meal["stimulant"]),
            meal["water_ml"] / 1000,
            minutes / lookback,
        ]
    features += [0.0] * (_PER_MEAL * (slots - len(recent)))
    local = now.astimezone(ZoneInfo(settings.get("time.timezone")))
    angle = 2 * math.pi * (local.hour * 60 + local.minute + local.second / 60) / 1440
    return [*features, math.sin(angle), math.cos(angle)]


class DeepSurv(nn.Module):
    def __init__(self, n_features: int = N_FEATURES, hidden_units: Optional[int] = None):
        super().__init__()
        if hidden_units is None:
            hidden_units = load_settings().get("training.hidden_units")
        self.hidden_units = hidden_units
        self.net = nn.Sequential(
            nn.Linear(n_features, hidden_units),
            nn.ReLU(),
            nn.Linear(hidden_units, 1, bias=False),  # Cox 模型沒有截距
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


def predict(model: DeepSurv, features: Sequence[float]) -> float:
    """相對風險評分 r。"""
    model.eval()
    with torch.no_grad():
        return float(model(torch.tensor([list(features)], dtype=torch.float32))[0, 0])


def save_model(directory, model: DeepSurv, h0: float) -> None:
    path = Path(directory)
    path.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), path / WEIGHTS_FILE)
    meta = {"h0": h0, "hidden_units": model.hidden_units, "n_features": model.net[0].in_features}  # D-121：12 或 38
    (path / META_FILE).write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def load_model(directory):
    path = Path(directory)
    meta = json.loads((path / META_FILE).read_text(encoding="utf-8"))
    model = DeepSurv(meta["n_features"], meta["hidden_units"])
    model.load_state_dict(torch.load(path / WEIGHTS_FILE, weights_only=True))
    model.eval()
    return model, meta["h0"]
