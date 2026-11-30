"""T-40：R10 風險計算流程（app/rules/risk_pipeline.py），流程邏輯部分。

對應案例：test-cases.md TC-R10-01～TC-R10-07、TC-R10-09～TC-R10-10；TC-R1-20～TC-R1-21。
TC-R10-08 屬整合測試（T-71）；資料表、API、真正的模型屬 T-45（D-091）。
依據：FR-04；D-008、D-009、D-027、D-028、D-049、D-053、D-079、D-091。

R10 的介面（本測試同時定義）：
- MealComputation(meal_time, submitted_at, model, h0, clock, t_high=None)
    model：不帶參數的函式，回傳相對風險評分 r，可能拋出錯誤（特徵由呼叫端準備，design B1）。
    h0：R4 的 H0(30)；clock：不帶參數、回傳現在時間（帶時區）的函式；t_high 省略時 R6 讀設定檔。
    .start(active_first_notified_at=None) -> 結果；每筆飲食紀錄只能 start 一次（D-008），第二次 → RuntimeError
    .can_retry(now) -> bool：上一次失敗、重算未滿 risk.max_retries 次、now < 進食時間＋30 分鐘（D-053、D-091）
    .retry(active_first_notified_at=None) -> 結果；不能重算時 → RetryNotAllowed
  結果具有：
    .status         "ok"／"failed"／"gave_up"（重算 3 次都失敗）／"not_computed"（補登已達 30 分鐘）
    .probability .percent_text .level .window_start .window_end   只有 ok 時有值，其餘為 None
    .notification   R7 的結果（"new_notification"／"reuse"／"no_notification"）；非 ok 一律 "no_notification"
    .message        failed：「目前無法計算」；gave_up：「請改用原本的照顧方式」；其他 None
    .retry_available  failed 且還能重算時為 True
  每次計算：clock() 記開始時間 → 呼叫 model → clock() 記結束時間 → R4 → R5 → R6 → R7。
- display_state(computation) -> str：沒有任何飲食紀錄（None）時為 "no_diet_record"（TC-R10-04；文字待 D-062）。

案例中的時間、H0、r、門檻是測試用的範例資料（fixture）。
"""

import importlib
import math
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from app.config import load_settings

TAIPEI = ZoneInfo("Asia/Taipei")
MEAL = datetime(2026, 11, 30, 12, 0, tzinfo=TAIPEI)
H0 = 0.2
T_HIGH = 0.3  # 測試用門檻；T_low ＝ 0.15
R_HIGH = 1.0  # 機率 1 − exp(−0.2 × e) ≈ 0.4194 → 高
R_MEDIUM = 0.0  # 機率 1 − exp(−0.2) ≈ 0.1813 → 中
R_LOW = -3.0  # 機率 ≈ 0.0099 → 低

try:
    pipeline = importlib.import_module("app.rules.risk_pipeline")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    pipeline = None


def at(minutes=0, seconds=0):
    return MEAL + timedelta(minutes=minutes, seconds=seconds)


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


class FakeModel:
    """依序回傳 r 或拋出錯誤；每次呼叫讓時鐘前進 takes。
    結果可寫成 (r, 這次花的時間)，個別指定花費時間。"""

    def __init__(self, clock, *results, takes=timedelta(seconds=5)):
        self.clock = clock
        self.results = list(results)
        self.takes = takes
        self.calls = 0

    def __call__(self):
        self.calls += 1
        result = self.results.pop(0)
        takes = self.takes
        if isinstance(result, tuple):
            result, takes = result
        self.clock.now += takes
        if isinstance(result, Exception):
            raise result
        return result


class PipelineTestCase(unittest.TestCase):
    def setUp(self):
        if pipeline is None:
            self.fail("app/rules/risk_pipeline.py 尚未實作")

    def make(self, *results, submitted=at(1), takes=timedelta(seconds=5)):
        clock = Clock(submitted)
        model = FakeModel(clock, *results, takes=takes)
        comp = pipeline.MealComputation(MEAL, submitted, model, H0, clock, t_high=T_HIGH)
        return comp, model, clock

    def assertNoResult(self, outcome):
        for field in ("probability", "percent_text", "level", "window_start", "window_end"):
            self.assertIsNone(getattr(outcome, field), field)
        self.assertEqual(outcome.notification, "no_notification")

    def assertFailed(self, outcome, retry_available=True):
        self.assertEqual(outcome.status, "failed")
        self.assertEqual(outcome.message, "目前無法計算")
        self.assertEqual(outcome.retry_available, retry_available)
        self.assertNoResult(outcome)


class TestTrigger(PipelineTestCase):
    def test_TC_R10_01_new_diet_record_computes_once(self):
        comp, model, _ = self.make(R_HIGH)
        outcome = comp.start()
        self.assertEqual(outcome.status, "ok")
        self.assertEqual(model.calls, 1)
        with self.assertRaises(RuntimeError):
            comp.start()
        self.assertEqual(model.calls, 1)

    def test_TC_R10_02_03_no_other_triggers(self):
        """只有新增飲食紀錄會觸發；沒有排便日誌觸發、沒有定時重算（D-008）。"""
        source = Path(pipeline.__file__).read_text(encoding="utf-8")
        for word in ("threading", "sched", "Timer", "sleep", "bowel"):
            self.assertNotIn(word, source)

    def test_TC_R10_04_no_diet_record_yet(self):
        self.assertEqual(pipeline.display_state(None), "no_diet_record")

    def test_settings(self):
        settings = load_settings()
        self.assertEqual(settings.get("risk.late_entry_limit_minutes"), 30)
        self.assertEqual(settings.get("risk.max_retries"), 3)


class TestLateEntry(PipelineTestCase):
    def test_TC_R1_20_exactly_30_minutes_is_not_computed(self):
        """TQ-16：送出時間＝進食時間＋30 分鐘 → 不計算、不通知（D-091）。"""
        comp, model, _ = self.make(R_HIGH, submitted=at(30))
        outcome = comp.start()
        self.assertEqual(outcome.status, "not_computed")
        self.assertEqual(model.calls, 0)
        self.assertNoResult(outcome)
        self.assertIsNone(outcome.message)
        self.assertFalse(outcome.retry_available)
        self.assertEqual(pipeline.display_state(comp), "not_computed")

    def test_29m59s_is_computed(self):
        comp, model, _ = self.make(R_HIGH, submitted=at(29, 59))
        self.assertEqual(comp.start().status, "ok")
        self.assertEqual(model.calls, 1)

    def test_TC_R1_21_31_minutes_is_not_computed(self):
        comp, model, _ = self.make(R_HIGH, submitted=at(31))
        self.assertEqual(comp.start().status, "not_computed")
        self.assertEqual(model.calls, 0)


class TestSuccess(PipelineTestCase):
    def test_successful_result_fields(self):
        comp, _, _ = self.make(R_HIGH, submitted=at(20))
        outcome = comp.start()
        expected = -math.expm1(-H0 * math.exp(R_HIGH))
        self.assertAlmostEqual(outcome.probability, expected, places=12)
        self.assertEqual(outcome.percent_text, "42%")
        self.assertEqual(outcome.level, "高")
        self.assertEqual(outcome.window_start, MEAL)  # 從進食時間起算（D-024）
        self.assertEqual(outcome.window_end, at(30))
        self.assertIsNone(outcome.message)
        self.assertFalse(outcome.retry_available)
        self.assertEqual(pipeline.display_state(comp), "ok")

    def test_TC_R10_10_high_risk_new_notification(self):
        comp, _, _ = self.make(R_HIGH)
        self.assertEqual(comp.start().notification, "new_notification")

    def test_TC_R10_10_high_risk_during_notification_reuses_it(self):
        """另一則通知在 12:00 發出、仍在進行中（D-027、D-077）。"""
        comp, _, _ = self.make(R_HIGH, submitted=at(3))
        self.assertEqual(comp.start(active_first_notified_at=at(0)).notification, "reuse")

    def test_TC_R10_10_medium_and_low_do_not_notify(self):
        for r, level in ((R_MEDIUM, "中"), (R_LOW, "低")):
            with self.subTest(level=level):
                comp, _, _ = self.make(r)
                outcome = comp.start()
                self.assertEqual(outcome.level, level)
                self.assertEqual(outcome.notification, "no_notification")


class TestFailure(PipelineTestCase):
    def test_TC_R10_05_model_error(self):
        comp, _, _ = self.make(RuntimeError("模型錯誤"))
        self.assertFailed(comp.start())
        self.assertEqual(pipeline.display_state(comp), "failed")

    def test_invalid_score_fails_via_R5(self):
        for r in (math.nan, math.inf, None):
            with self.subTest(r=r):
                comp, _, _ = self.make(r)
                self.assertFailed(comp.start())

    def test_timeout_fails_via_R5(self):
        """這一次計算花了 2 分 1 秒 → 不通過（D-009、D-079）。"""
        comp, _, _ = self.make(R_HIGH, takes=timedelta(minutes=2, seconds=1))
        self.assertFailed(comp.start())

    def test_TC_R10_06_retry_succeeds_window_still_from_meal_time(self):
        comp, model, clock = self.make(RuntimeError("x"), R_HIGH, submitted=at(1))
        self.assertFailed(comp.start())
        clock.now = at(10)
        outcome = comp.retry()
        self.assertEqual(outcome.status, "ok")
        self.assertEqual(outcome.window_start, MEAL)
        self.assertEqual(outcome.window_end, at(30))
        self.assertEqual(model.calls, 2)

    def test_retry_is_timed_from_when_it_is_pressed(self):
        """第一次花 2 分 30 秒逾時；第 5 分鐘按重算、花 1 分鐘 → 通過（D-079）。"""
        comp, _, clock = self.make(
            (R_HIGH, timedelta(minutes=2, seconds=30)),
            (R_HIGH, timedelta(minutes=1)),
            submitted=at(1),
        )
        self.assertFailed(comp.start())
        clock.now = at(5)
        self.assertEqual(comp.retry().status, "ok")

    def test_TC_R10_07_three_retries_all_fail(self):
        err = RuntimeError("x")
        comp, model, clock = self.make(err, err, err, err, submitted=at(1))
        self.assertFailed(comp.start())
        for minute, expected in ((5, "failed"), (8, "failed")):
            clock.now = at(minute)
            outcome = comp.retry()
            self.assertEqual(outcome.status, expected)
            self.assertTrue(outcome.retry_available)
        clock.now = at(11)
        outcome = comp.retry()
        self.assertEqual(outcome.status, "gave_up")
        self.assertEqual(outcome.message, "請改用原本的照顧方式")
        self.assertFalse(outcome.retry_available)
        self.assertNoResult(outcome)
        self.assertFalse(comp.can_retry(at(12)))
        with self.assertRaises(pipeline.RetryNotAllowed):
            comp.retry()
        self.assertEqual(model.calls, 4)
        self.assertEqual(pipeline.display_state(comp), "gave_up")

    def test_TC_R10_09_no_retry_once_window_is_over(self):
        comp, model, clock = self.make(RuntimeError("x"), R_HIGH, submitted=at(1))
        self.assertFailed(comp.start())
        self.assertTrue(comp.can_retry(at(29, 59)))
        self.assertFalse(comp.can_retry(at(30)))
        clock.now = at(30)
        with self.assertRaises(pipeline.RetryNotAllowed):
            comp.retry()
        self.assertEqual(model.calls, 1)
        self.assertEqual(pipeline.display_state(comp), "failed")

    def test_no_retry_after_success(self):
        comp, _, clock = self.make(R_HIGH)
        comp.start()
        self.assertFalse(comp.can_retry(at(5)))
        with self.assertRaises(pipeline.RetryNotAllowed):
            comp.retry()

    def test_no_retry_before_start_or_when_not_computed(self):
        comp, _, _ = self.make(R_HIGH)
        self.assertFalse(comp.can_retry(at(5)))
        late, _, _ = self.make(R_HIGH, submitted=at(30))
        late.start()
        self.assertFalse(late.can_retry(at(31)))


if __name__ == "__main__":
    unittest.main()
