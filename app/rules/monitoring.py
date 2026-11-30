"""R17 模型監控（FR-11）。

規則來源：
- D-068：Precision 以最近 20 次通知計算（設定檔 monitoring.window_notifications）；
         不足 20 次時不計算，顯示「資料不足」；每天 00:00（Asia/Taipei）重新計算。
- D-052：沒有回報的通知不計入。
- D-080：「最近」依第一次通知時間排序；「有排便」依 R8 的標籤（D-020）；
         R17 只回傳數值，百分比文字由後台畫面產生；
         上次計算之後跨過 00:00 就重新計算一次（含開機補算）。
- REQ-5-12：Precision 低於 50%（設定檔 monitoring.alert_precision_below）時標註。
"""

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Any, Iterable, Mapping, Optional
from zoneinfo import ZoneInfo

from app.config import load_settings
from app.rules.report_label import training_label

INSUFFICIENT_MESSAGE = "資料不足"  # D-068


@dataclass(frozen=True)
class MonitoringResult:
    sufficient: bool
    hits: Optional[int]
    total: Optional[int]
    precision: Optional[float]
    flagged: bool
    message: Optional[str]


_INSUFFICIENT = MonitoringResult(
    sufficient=False, hits=None, total=None, precision=None, flagged=False, message=INSUFFICIENT_MESSAGE
)


def _require_aware(moment: datetime) -> None:
    if moment.tzinfo is None:
        raise ValueError("時間必須帶有時區")


def compute_precision(notifications: Iterable[Mapping[str, Any]]) -> MonitoringResult:
    """以最近 N 次有回報的通知計算 Precision。"""
    settings = load_settings()
    window = settings.get("monitoring.window_notifications")
    alert_below = settings.get("monitoring.alert_precision_below")

    items = list(notifications)
    for item in items:
        _require_aware(item["notified_at"])

    reported = [item for item in items if item["report"] is not None]  # D-052
    if len(reported) < window:
        return _INSUFFICIENT

    recent = sorted(reported, key=lambda item: item["notified_at"], reverse=True)[:window]
    hits = sum(1 for item in recent if training_label(item["report"]))
    precision = hits / window
    return MonitoringResult(
        sufficient=True,
        hits=hits,
        total=window,
        precision=precision,
        flagged=precision < alert_below,
        message=None,
    )


def needs_recompute(last_computed_at: datetime, now: datetime) -> bool:
    """上次計算之後已經跨過某個重新計算時間（每天 00:00，當地時間）就為 True。"""
    _require_aware(last_computed_at)
    _require_aware(now)
    settings = load_settings()
    zone = ZoneInfo(settings.get("time.timezone"))
    hh, mm = (int(part) for part in settings.get("monitoring.recompute_time").split(":"))

    local_now = now.astimezone(zone)
    latest = datetime.combine(local_now.date(), time(hh, mm), tzinfo=zone)
    if latest > local_now:
        latest -= timedelta(days=1)
    return last_computed_at < latest
