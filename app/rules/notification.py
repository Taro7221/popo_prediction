"""R7 通知排程（FR-06）。

規則來源：
- REQ-3-15：只有「高風險」才發通知。
- D-016：第 0 分鐘發出第一次通知，第 5、10 分鐘再提醒（間隔讀自設定檔）。
- D-051：按下任何按鈕（含主動關閉）就算理會；按鈕時間 ≤ 排定時間，就取消那一次與之後的提醒。
- D-077：再提醒的排定時間須早於「進食時間＋時窗」，剛好等於或晚於就不排；
         第 0 分鐘到最後一次排定的再提醒（含）為「進行中」，不看有沒有人按、提醒有沒有被取消。
- D-027：進行中又算出高風險 → 沿用原通知；算出中、低風險 → 不發通知，原通知照樣繼續。
"""

from datetime import datetime, timedelta
from typing import Optional

from app.config import load_settings

HIGH = "高"

NEW_NOTIFICATION = "new_notification"
REUSE = "reuse"
NO_NOTIFICATION = "no_notification"


def _offsets() -> list[timedelta]:
    return [timedelta(minutes=m) for m in load_settings().get("notification.reminder_offsets_minutes")]


def _window() -> timedelta:
    return timedelta(minutes=load_settings().get("risk.window_minutes"))


def should_notify(level: str) -> bool:
    """REQ-3-15：只有高風險才發通知。"""
    return level == HIGH


def scheduled_times(first_notified_at: datetime, meal_time: datetime) -> list[datetime]:
    """第一次通知與再提醒的排定時間。"""
    window_end = meal_time + _window()
    times = []
    for offset in _offsets():
        moment = first_notified_at + offset
        if offset > timedelta(0) and moment >= window_end:
            continue  # D-077：再提醒剛好等於或晚於時窗結束就不排
        times.append(moment)
    return times


def shown_times(
    first_notified_at: datetime,
    meal_time: datetime,
    acknowledged_at: Optional[datetime],
) -> list[datetime]:
    """實際會出現的通知；acknowledged_at 為第一次按下任何按鈕的時間。"""
    times = scheduled_times(first_notified_at, meal_time)
    if acknowledged_at is None:
        return times
    # 第一次通知一定出現；之後的再提醒，按鈕時間 ≤ 排定時間就取消（D-051）
    return [t for i, t in enumerate(times) if i == 0 or t < acknowledged_at]


def in_progress_until(first_notified_at: datetime) -> datetime:
    """D-077、D-108：進行中的最後一刻（含），不看提醒有沒有被取消。"""
    return first_notified_at + max(_offsets())


def is_in_progress(first_notified_at: datetime, now: datetime) -> bool:
    """D-077：第 0 分鐘到最後一次排定的再提醒（含）為進行中。"""
    return first_notified_at <= now <= in_progress_until(first_notified_at)


def on_new_result(
    level: str,
    active_first_notified_at: Optional[datetime],
    now: datetime,
) -> str:
    """新的計算結果出來時，要發新通知、沿用原通知，還是不發通知。"""
    if not should_notify(level):
        return NO_NOTIFICATION  # D-027：原通知（若有）照樣繼續
    if active_first_notified_at is not None and is_in_progress(active_first_notified_at, now):
        return REUSE  # D-027
    return NEW_NOTIFICATION
