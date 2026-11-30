"""T-36：R7 通知排程（app/rules/notification.py）。

對應案例：test-cases.md 第 8 節 TC-R7-01～TC-R7-10、TC-R7-16～TC-R7-21；第 1 節 TC-000 步驟 6～7。
TC-R7-11～TC-R7-14 屬前端，於 T-61 測試；TC-R7-15 為人工審查（D-015）。
依據：FR-06；D-016、D-027、D-051、D-077；REQ-3-15。

R7 的介面（本測試同時定義）：
- should_notify(level) -> bool；level 為 "高"／"中"／"低"，只有 "高" 發通知（REQ-3-15）。
- scheduled_times(first_notified_at, meal_time) -> list[datetime]
    第一次通知＋再提醒的排定時間。再提醒間隔讀自設定檔（第 0／5／10 分鐘，D-016）；
    再提醒須早於 meal_time＋30 分鐘，剛好等於或晚於就不排（D-077）。
- shown_times(first_notified_at, meal_time, acknowledged_at) -> list[datetime]
    實際會出現的通知。acknowledged_at 是第一次按下任何按鈕（含主動關閉，D-051）的時間，沒人按為 None；
    按鈕時間 ≤ 排定時間，就取消那一次與之後的提醒（D-051）。
- is_in_progress(first_notified_at, now) -> bool
    第 0 分鐘到第 10 分鐘（含）為進行中，不看有沒有人按、提醒有沒有被取消（D-077）。
- in_progress_until(first_notified_at) -> datetime
    進行中的最後一刻（第一次通知＋最後一次排定的再提醒間隔，含）；is_in_progress 用它判斷（D-077、D-108）。
- on_new_result(level, active_first_notified_at, now) -> "new_notification"／"reuse"／"no_notification"
    active_first_notified_at 是目前通知的第一次通知時間，沒有則 None（D-027、D-077）。

案例中的時間是測試用的範例資料（fixture），不是規格數值。
"""

import importlib
import unittest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

TAIPEI = ZoneInfo("Asia/Taipei")

try:
    notification = importlib.import_module("app.rules.notification")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    notification = None

MEAL = datetime(2026, 11, 30, 12, 0, 0, tzinfo=TAIPEI)
# 一般案例：進食後 1 分鐘發出第一次通知（同 TC-000），再提醒都在時窗內
FIRST = MEAL + timedelta(minutes=1)


def after(minutes=0, seconds=0, base=FIRST):
    return base + timedelta(minutes=minutes, seconds=seconds)


def clock(hh, mm):
    return MEAL.replace(hour=hh, minute=mm)


class NotificationTestCase(unittest.TestCase):
    def setUp(self):
        if notification is None:
            self.fail("app/rules/notification.py 尚未實作")

    def shown(self, acknowledged_at=None, first=FIRST, meal=MEAL):
        return notification.shown_times(first, meal, acknowledged_at)


class TestWhetherToNotify(NotificationTestCase):
    def test_TC_R7_01_high_risk_notifies(self):
        self.assertTrue(notification.should_notify("高"))

    def test_TC_R7_02_medium_risk_does_not_notify(self):
        self.assertFalse(notification.should_notify("中"))

    def test_TC_R7_03_low_risk_does_not_notify(self):
        self.assertFalse(notification.should_notify("低"))


class TestReminders(NotificationTestCase):
    def test_TC_R7_04_nobody_responds_three_times_then_stop(self):
        """第 0、5、10 分鐘出現，共 3 次；第 15 分鐘不再出現。"""
        shown = self.shown()
        self.assertEqual(shown, [after(0), after(5), after(10)])
        self.assertNotIn(after(15), shown)

    def test_TC_R7_05_ack_at_4m59s(self):
        self.assertEqual(self.shown(after(4, 59)), [after(0)])

    def test_TC_R7_06_ack_exactly_at_reminder_time_cancels_it(self):
        """第 5 分 0 秒按 → 取消第 5、10 分鐘；共 1 次（D-051：≤ 排定時間就取消）。"""
        self.assertEqual(self.shown(after(5, 0)), [after(0)])

    def test_TC_R7_07_ack_at_5m01s(self):
        self.assertEqual(self.shown(after(5, 1)), [after(0), after(5)])

    def test_TC_R7_08_active_close_counts_as_acknowledged(self):
        """主動關閉就是理會（D-051）；R7 只看第一次按下任何按鈕的時間。"""
        self.assertEqual(self.shown(after(2)), [after(0)])

    def test_TC_000_steps_6_7(self):
        """TC-000：12:01 第一次通知，12:07 按「知道了」→ 只出現 12:01、12:06。"""
        self.assertEqual(
            self.shown(clock(12, 7)),
            [clock(12, 1), clock(12, 6)],
        )


class TestWindowLimit(NotificationTestCase):
    """D-077：再提醒須早於「進食時間＋30 分鐘」。"""

    def test_TC_R7_19_reminder_exactly_at_window_end_is_not_sent(self):
        first = clock(12, 20)
        self.assertEqual(
            notification.scheduled_times(first, MEAL), [clock(12, 20), clock(12, 25)]
        )
        self.assertEqual(self.shown(first=first), [clock(12, 20), clock(12, 25)])

    def test_TC_R7_20_reminders_just_inside_window_are_sent(self):
        first = clock(12, 19)
        self.assertEqual(
            self.shown(first=first), [clock(12, 19), clock(12, 24), clock(12, 29)]
        )


class TestNewResultDuringNotification(NotificationTestCase):
    def test_TC_R7_09_new_high_during_notification_reuses_it(self):
        """第 3 分鐘又是高風險 → 沿用原通知；第 5、10 分鐘照原排程（D-027）。"""
        self.assertEqual(notification.on_new_result("高", FIRST, after(3)), "reuse")
        self.assertEqual(self.shown(), [after(0), after(5), after(10)])

    def test_TC_R7_10_new_low_during_notification_keeps_original(self):
        """第 3 分鐘降為低風險 → 不發通知；原通知繼續提醒到結束（D-027）。
        畫面顯示「低」屬於 R6／F1。"""
        self.assertEqual(notification.on_new_result("低", FIRST, after(3)), "no_notification")
        self.assertEqual(self.shown(), [after(0), after(5), after(10)])

    def test_TC_R7_16_still_in_progress_after_acknowledged(self):
        """第 1 分鐘按了「知道了」，第 2 分鐘又是高風險 → 沿用原通知（D-077）。"""
        self.assertEqual(self.shown(after(1)), [after(0)])
        self.assertTrue(notification.is_in_progress(FIRST, after(2)))
        self.assertEqual(notification.on_new_result("高", FIRST, after(2)), "reuse")

    def test_TC_R7_17_exactly_minute_10_is_in_progress(self):
        self.assertTrue(notification.is_in_progress(FIRST, after(10)))
        self.assertEqual(notification.on_new_result("高", FIRST, after(10)), "reuse")

    def test_TC_R7_18_minute_10_plus_1s_is_new_notification(self):
        self.assertFalse(notification.is_in_progress(FIRST, after(10, 1)))
        self.assertEqual(
            notification.on_new_result("高", FIRST, after(10, 1)), "new_notification"
        )

    def test_TC_R7_21_in_progress_even_when_reminders_were_cut(self):
        """12:25 第一次通知，兩次再提醒都超過時窗；12:34 仍在進行中（到 12:35）。"""
        first = clock(12, 25)
        self.assertEqual(self.shown(first=first), [clock(12, 25)])
        self.assertTrue(notification.is_in_progress(first, clock(12, 34)))
        self.assertEqual(notification.on_new_result("高", first, clock(12, 34)), "reuse")

    def test_in_progress_until_is_minute_10(self):
        """D-108：前端用這個時間判斷通知是否還要顯示。"""
        self.assertEqual(notification.in_progress_until(FIRST), after(10))

    def test_in_progress_until_ignores_cut_reminders(self):
        """再提醒都被取消時仍是第 10 分鐘（與 TC-R7-21 相同）。"""
        self.assertEqual(notification.in_progress_until(clock(12, 25)), clock(12, 35))

    def test_new_high_without_active_notification(self):
        self.assertEqual(notification.on_new_result("高", None, after(0)), "new_notification")

    def test_medium_or_low_without_active_notification(self):
        for level in ("中", "低"):
            with self.subTest(level=level):
                self.assertEqual(
                    notification.on_new_result(level, None, after(0)), "no_notification"
                )


if __name__ == "__main__":
    unittest.main()
