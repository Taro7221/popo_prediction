"""R19 後台資料彙整（FR-12），彙整規則部分。

規則來源：
- D-067：後台四項內容——模型效能、每日失禁趨勢、計算狀況、模型監控；不顯示通知回報分布與資料品質。
- D-094：
  - 第 1 天＝長者建立日（Asia/Taipei）；基準期第 1～N 天、追蹤期接著 M 天（incontinence.baseline_days、followup_days，D-058）。
  - 每日次數用 R9（D-018、D-076）；列到今天為止；沒有失禁的日子為 0。
  - 減少比例＝（基準期每日平均 − 追蹤期每日平均）÷ 基準期每日平均；今天晚於追蹤期最後一天才計算；
    基準期平均為 0 時無法計算；≥ incontinence.target_reduction（以分數比較）為達標。
  - 計算狀況依 R10 的結果統計；輸入由 T-45 提供。
- REQ-6-06、design B6：輸出不含稱呼與任何編號。
"""

from datetime import date, datetime, timedelta
from fractions import Fraction
from typing import Any, Iterable, Mapping, Optional
from zoneinfo import ZoneInfo

from app.config import load_settings
from app.rules.incontinence_stats import daily_incontinence_count
from app.rules.monitoring import compute_precision

PERIOD_INCOMPLETE, BASELINE_ZERO, COMPLETE = "period_incomplete", "baseline_zero", "complete"
FAILED_STATUSES = ("failed", "gave_up")
MODEL_PERFORMANCE_FIELDS = ("precision", "recall", "precision_met", "recall_met", "passed")


def _local_date(moment: datetime) -> date:
    if moment.tzinfo is None:
        raise ValueError("時間必須帶有時區")
    return moment.astimezone(ZoneInfo(load_settings().get("time.timezone"))).date()


def incontinence_trend(
    elder_created_at: datetime,
    now: datetime,
    reports: Iterable[Mapping[str, Any]],
    bowel_logs: Iterable[Mapping[str, Any]],
) -> dict:
    settings = load_settings()
    baseline_days = settings.get("incontinence.baseline_days")
    followup_days = settings.get("incontinence.followup_days")
    target = Fraction(str(settings.get("incontinence.target_reduction")))
    reports, bowel_logs = list(reports), list(bowel_logs)

    first = _local_date(elder_created_at)
    today = _local_date(now)

    def period(offset: int, length: int) -> list:
        days = []
        for i in range(length):
            d = first + timedelta(days=offset + i)
            if d > today:
                break
            days.append({"date": d.isoformat(), "count": daily_incontinence_count(d, reports, bowel_logs)})
        return days

    baseline = period(0, baseline_days)
    followup = period(baseline_days, followup_days)
    result = {
        "baseline": baseline,
        "followup": followup,
        "baseline_mean": None,
        "followup_mean": None,
        "reduction": None,
        "target_met": False,
        "status": PERIOD_INCOMPLETE,
    }
    last_day = first + timedelta(days=baseline_days + followup_days - 1)
    if today <= last_day:
        return result

    baseline_mean = Fraction(sum(d["count"] for d in baseline), baseline_days)
    followup_mean = Fraction(sum(d["count"] for d in followup), followup_days)
    result["baseline_mean"] = float(baseline_mean)
    result["followup_mean"] = float(followup_mean)
    if baseline_mean == 0:
        result["status"] = BASELINE_ZERO
        return result
    reduction = (baseline_mean - followup_mean) / baseline_mean
    result.update(reduction=float(reduction), target_met=reduction >= target, status=COMPLETE)
    return result


def computation_status(records: Iterable[Mapping[str, Any]]) -> dict:
    records = list(records)
    return {
        "attempts": len(records),
        "failures": sum(1 for r in records if r["status"] in FAILED_STATUSES),
        "durations_seconds": [(r["finished_at"] - r["started_at"]).total_seconds() for r in records],
    }


def monitoring_status(notifications: Iterable[Mapping[str, Any]]) -> dict:
    m = compute_precision(notifications)
    return {"sufficient": m.sufficient, "hits": m.hits, "total": m.total, "precision": m.precision, "flagged": m.flagged}


def admin_summary(
    elder: Mapping[str, Any],
    now: datetime,
    reports: Iterable[Mapping[str, Any]],
    bowel_logs: Iterable[Mapping[str, Any]],
    computation_records: Iterable[Mapping[str, Any]],
    notifications: Iterable[Mapping[str, Any]],
    model_performance: Optional[Mapping[str, Any]] = None,
) -> dict:
    """後台四項內容；只取長者的建立時間，不輸出稱呼與任何編號（REQ-6-06）。"""
    performance = None
    if model_performance is not None:
        performance = {k: model_performance[k] for k in MODEL_PERFORMANCE_FIELDS}
    return {
        "model_performance": performance,
        "incontinence_trend": incontinence_trend(elder["created_at"], now, reports, bowel_logs),
        "computation": computation_status(computation_records),
        "monitoring": monitoring_status(notifications),
    }


def combine_trends(trends: Iterable[Optional[Mapping[str, Any]]]) -> Optional[dict]:
    """D-125（示範模式的「整體」）：依「第幾天」對齊，每天取各位的平均；日期用第一位的日期。

    任一位期間未滿 → 期間未滿；平均與減少比例由合併後的每日平均計算（規則同 D-094）。
    """
    trends = [t for t in trends if t is not None]
    if not trends:
        return None

    def merge(key: str) -> list:
        days = []
        for i in range(max(len(t[key]) for t in trends)):
            present = [t[key][i] for t in trends if i < len(t[key])]
            days.append({"date": present[0]["date"], "count": Fraction(sum(d["count"] for d in present), len(present))})
        return days

    baseline, followup = merge("baseline"), merge("followup")
    result = {
        "baseline": [{"date": d["date"], "count": float(d["count"])} for d in baseline],
        "followup": [{"date": d["date"], "count": float(d["count"])} for d in followup],
        "baseline_mean": None,
        "followup_mean": None,
        "reduction": None,
        "target_met": False,
        "status": PERIOD_INCOMPLETE,
    }
    if any(t["status"] == PERIOD_INCOMPLETE for t in trends):
        return result

    settings = load_settings()
    target = Fraction(str(settings.get("incontinence.target_reduction")))
    baseline_mean = sum((d["count"] for d in baseline), Fraction(0)) / settings.get("incontinence.baseline_days")
    followup_mean = sum((d["count"] for d in followup), Fraction(0)) / settings.get("incontinence.followup_days")
    result["baseline_mean"] = float(baseline_mean)
    result["followup_mean"] = float(followup_mean)
    if baseline_mean == 0:
        result["status"] = BASELINE_ZERO
        return result
    reduction = (baseline_mean - followup_mean) / baseline_mean
    result.update(reduction=float(reduction), target_met=reduction >= target, status=COMPLETE)
    return result
