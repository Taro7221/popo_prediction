"""後台四項內容的資料（GET /api/admin/summary；D-105）。

- R19 的彙整規則（D-094）＋顯示用的文字；百分比用 R6 的 percent_text（D-090），
  每日平均一般四捨五入到小數 1 位、花費時間換成整數毫秒（D-106；與 D-039 同一種進位方式），前端不計算（design B5）。
- 模型效能讀 model_dir/acceptance.json（T-73）；沒有檔案 → null。
- 「不計算」的計算紀錄不算一次計算。
- 只輸出去識別化的資料（design B6、REQ-6-06）。
"""

import json
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Optional

from app.admin_data import computation_status, incontinence_trend, monitoring_status
from app.config import load_settings
from app.rules.risk_level import percent_text
from app.rules.risk_pipeline import NOT_COMPUTED
from app.storage import Storage

PERFORMANCE_FIELDS = ("precision", "recall", "precision_met", "recall_met", "passed")


def one_decimal(value: Optional[float]) -> Optional[str]:
    """一般四捨五入到小數 1 位；先取最短十進位表示再轉 Decimal（與 D-090 相同）。"""
    if value is None:
        return None
    return str(Decimal(repr(float(value))).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def whole_milliseconds(seconds: Optional[float]) -> Optional[str]:
    """秒 → 整數毫秒，一般四捨五入（D-106）。"""
    if seconds is None:
        return None
    return str((Decimal(repr(float(seconds))) * 1000).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _percent(value: Optional[float]) -> Optional[str]:
    return None if value is None else percent_text(value)


def _model_performance(model_dir: Path) -> Optional[dict]:
    path = Path(model_dir) / "acceptance.json"
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    settings = load_settings()
    result = {k: data[k] for k in PERFORMANCE_FIELDS}
    result.update(
        precision_text=_percent(data["precision"]),
        recall_text=_percent(data["recall"]),
        target_precision_text=percent_text(settings.get("evaluation.target_precision")),
        target_recall_text=percent_text(settings.get("evaluation.target_recall")),
    )
    return result


def summary(storage: Storage, now: datetime, model_dir: Path) -> dict:
    settings = load_settings()
    notes = storage.list_notifications()
    reports = {n["id"]: storage.get_report(n["id"]) for n in notes}

    trend = None
    elder = storage.get_elder()
    if elder is not None:
        incontinence_reports = [
            {"option": r["option"], "notified_at": n["first_notified_at"]}
            for n in notes if (r := reports[n["id"]]) is not None
        ]
        trend = incontinence_trend(elder["created_at"], now, incontinence_reports, storage.list_bowel_logs())
        trend.update(
            baseline_mean_text=one_decimal(trend["baseline_mean"]),
            followup_mean_text=one_decimal(trend["followup_mean"]),
            reduction_text=_percent(trend["reduction"]),
            target_text=percent_text(settings.get("incontinence.target_reduction")),
        )

    records = [c for c in storage.list_computations() if c["status"] != NOT_COMPUTED]
    computation = computation_status(records)
    durations = computation["durations_seconds"]
    computation.update(
        max_ms_text=whole_milliseconds(max(durations)) if durations else None,
        mean_ms_text=whole_milliseconds(sum(durations) / len(durations)) if durations else None,
    )

    monitoring = monitoring_status(
        [{"notified_at": n["first_notified_at"], "report": None if reports[n["id"]] is None else reports[n["id"]]["option"]}
         for n in notes]
    )
    monitoring.update(
        precision_text=_percent(monitoring["precision"]),
        threshold_text=percent_text(settings.get("monitoring.alert_precision_below")),
        window=settings.get("monitoring.window_notifications"),
    )

    return {
        "model_performance": _model_performance(model_dir),
        "incontinence_trend": trend,
        "computation": computation,
        "monitoring": monitoring,
    }
