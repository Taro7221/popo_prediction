"""後台四項內容的資料（GET /api/admin/summary；D-105）。

- R19 的彙整規則（D-094）＋顯示用的文字；百分比用 R6 的 percent_text（D-090），
  每日平均一般四捨五入到小數 1 位、花費時間換成整數毫秒（D-106；與 D-039 同一種進位方式），前端不計算（design B5）。
- 模型效能讀 model_dir/acceptance.json（T-73）；沒有檔案 → null。
- 「不計算」的計算紀錄不算一次計算。
- 只輸出去識別化的資料（design B6、REQ-6-06）。
- D-125：回傳多出 demo、cases、selected；示範模式（demo_summary）可看整體或個案 1～5，模型效能改讀 config/demo.json。
"""

import json
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path
from typing import Optional

from app.admin_data import combine_trends, computation_status, incontinence_trend, monitoring_status
from app.config import load_settings
from app.rules.risk_level import percent_text
from app.rules.risk_pipeline import NOT_COMPUTED
from app.storage import Storage

PROJECT_DIR = Path(__file__).resolve().parent.parent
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


def _parts(storage: Storage, now: datetime) -> tuple:
    """一位長者的趨勢（未加文字）、計算紀錄、通知與回報。"""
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
    records = [c for c in storage.list_computations() if c["status"] != NOT_COMPUTED]
    notifications = [
        {"notified_at": n["first_notified_at"], "report": None if reports[n["id"]] is None else reports[n["id"]]["option"]}
        for n in notes
    ]
    return trend, records, notifications


def _build(trend: Optional[dict], records: list, notifications: list, performance: Optional[dict]) -> dict:
    settings = load_settings()
    if trend is not None:
        trend = dict(trend)
        trend.update(
            baseline_mean_text=one_decimal(trend["baseline_mean"]),
            followup_mean_text=one_decimal(trend["followup_mean"]),
            reduction_text=_percent(trend["reduction"]),
            target_text=percent_text(settings.get("incontinence.target_reduction")),
        )

    computation = computation_status(records)
    durations = computation["durations_seconds"]
    computation.update(
        max_ms_text=whole_milliseconds(max(durations)) if durations else None,
        mean_ms_text=whole_milliseconds(sum(durations) / len(durations)) if durations else None,
    )

    monitoring = monitoring_status(notifications)
    monitoring.update(
        precision_text=_percent(monitoring["precision"]),
        threshold_text=percent_text(settings.get("monitoring.alert_precision_below")),
        window=settings.get("monitoring.window_notifications"),
    )

    return {
        "model_performance": performance,
        "incontinence_trend": trend,
        "computation": computation,
        "monitoring": monitoring,
    }


def summary(storage: Storage, now: datetime, model_dir: Path) -> dict:
    trend, records, notifications = _parts(storage, now)
    data = _build(trend, records, notifications, _model_performance(model_dir))
    data.update(demo=False, cases=[], selected=None)  # D-125：非示範模式
    return data


# ---------------------------------------------------------------- 示範模式（D-125）
DEMO_FILE = PROJECT_DIR / "config" / "demo.json"
ALL_CASES = "all"


def demo_performance() -> dict:
    """示範用的模型效能（config/demo.json），只在示範模式且有「示範資料」標示時出現；不讀 acceptance.json。"""
    data = json.loads(Path(DEMO_FILE).read_text(encoding="utf-8"))["model_performance"]
    settings = load_settings()
    target_p = settings.get("evaluation.target_precision")
    target_r = settings.get("evaluation.target_recall")
    precision_met = Fraction(str(data["precision"])) >= Fraction(str(target_p))
    recall_met = Fraction(str(data["recall"])) >= Fraction(str(target_r))
    return {
        "precision": data["precision"], "recall": data["recall"],
        "precision_met": precision_met, "recall_met": recall_met, "passed": precision_met and recall_met,
        "precision_text": percent_text(data["precision"]), "recall_text": percent_text(data["recall"]),
        "target_precision_text": percent_text(target_p), "target_recall_text": percent_text(target_r),
    }


def demo_summary(storages: list, now: datetime, case: Optional[str]) -> dict:
    cases = [str(i) for i in range(1, len(storages) + 1)]
    if case != ALL_CASES and case not in cases:
        raise ValueError(f"case 必須是 all 或 1～{len(storages)}")
    parts = [_parts(s, now) for s in storages]
    if case == ALL_CASES:
        trend = combine_trends(p[0] for p in parts)
        records = [r for p in parts for r in p[1]]
        notifications = [n for p in parts for n in p[2]]
    else:
        trend, records, notifications = parts[int(case) - 1]
    data = _build(trend, records, notifications, demo_performance())
    data.update(demo=True, cases=cases, selected=case)
    return data
