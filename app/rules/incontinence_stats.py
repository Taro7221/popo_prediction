"""R9 每日失禁統計（FR-10）。

規則來源：
- D-018：每日失禁次數＝回報「沒去—有排便」的次數＋排便日誌「失禁＝是」的筆數。
- D-050：「未記錄」且失禁＝是也計入。
- D-076：回報依第一次通知時間（notified_at）判斷是哪一天；日誌依排便時間，
  「未記錄」且排便時間留空時依送出時間（submitted_at）。
- D-040：一天＝Asia/Taipei 的 00:00:00～23:59:59；時區讀自 config/settings.json。
- 是否算失禁的回報選項，沿用 R8 的 is_incontinence（AC-FR-07.3）。
"""

from datetime import date, datetime
from functools import lru_cache
from typing import Any, Iterable, Mapping
from zoneinfo import ZoneInfo

from app.config import load_settings
from app.rules.report_label import is_incontinence


@lru_cache(maxsize=1)
def _local_zone() -> ZoneInfo:
    return ZoneInfo(load_settings().get("time.timezone"))


def _local_date(moment: datetime) -> date:
    if moment.tzinfo is None:
        raise ValueError("時間必須帶有時區")
    return moment.astimezone(_local_zone()).date()


def _log_moment(entry: Mapping[str, Any]) -> datetime:
    if entry.get("bowel_time") is not None:
        return entry["bowel_time"]
    return entry["submitted_at"]  # D-076：「未記錄」且排便時間留空


def daily_incontinence_count(
    day: date,
    reports: Iterable[Mapping[str, Any]],
    bowel_logs: Iterable[Mapping[str, Any]],
) -> int:
    """回傳某一天（Asia/Taipei）的失禁次數。"""
    from_reports = sum(
        1
        for r in reports
        if is_incontinence(r.get("option")) and _local_date(r["notified_at"]) == day
    )
    from_logs = sum(
        1
        for e in bowel_logs
        if e.get("incontinent") is True and _local_date(_log_moment(e)) == day
    )
    return from_reports + from_logs
