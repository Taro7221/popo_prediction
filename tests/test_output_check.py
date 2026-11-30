"""T-38：R5 模型輸出檢查（app/rules/output_check.py）。

對應案例：test-cases.md 第 5.2 節 TC-R5-01～TC-R5-13。
依據：FR-04；design 第 5 節；D-009、D-028、D-079。

R5 的介面（本測試同時定義）：
- check_output(r, result, started_at, finished_at) -> 檢查結果，具有：
    .ok               通過為 True
    .probability      通過時為機率；不通過時為 None（不得顯示任何機率，也不得沿用舊結果，D-028）
    .window_start     通過時為起算時間（進食時間）；不通過時為 None
    .window_end       通過時為時窗結束時間；不通過時為 None
    .notify_allowed   不通過時為 False（不發通知，D-028）
    .message          不通過時為「目前無法計算」（D-028）；通過時為 None
  r 是 DeepSurv 的相對風險評分（可能是 None、NaN、無限大）；
  result 是 R4 的 ProbabilityResult（可能是 None）；
  started_at 是這一次計算開始的時間（送出飲食紀錄，或按下「重新計算」，D-079）；
  finished_at 是算完的時間。最長時間讀自設定檔 risk.compute_timeout_seconds（120 秒，D-009）。
- R5 不檢查風險等級（D-079）。

案例中的時間、機率是測試用的範例資料（fixture），不是規格數值。
"""

import importlib
import math
import unittest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.rules.probability import ProbabilityResult

TAIPEI = ZoneInfo("Asia/Taipei")
MEAL = datetime(2026, 11, 30, 12, 0, tzinfo=TAIPEI)
STARTED = datetime(2026, 11, 30, 12, 0, 30, tzinfo=TAIPEI)
UNAVAILABLE = "目前無法計算"

try:
    output_check = importlib.import_module("app.rules.output_check")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    output_check = None


def result(probability, window_start=MEAL):
    end = None if window_start is None else window_start + timedelta(minutes=30)
    return ProbabilityResult(probability=probability, window_start=window_start, window_end=end)


class OutputCheckTestCase(unittest.TestCase):
    def setUp(self):
        if output_check is None:
            self.fail("app/rules/output_check.py 尚未實作")

    def check(self, r=0.3, res=None, elapsed=timedelta(seconds=10), started=STARTED):
        if res is None:
            res = result(0.25)
        return output_check.check_output(r, res, started, started + elapsed)

    def assertPassed(self, check, probability):
        self.assertTrue(check.ok)
        self.assertEqual(check.probability, probability)
        self.assertEqual(check.window_start, MEAL)
        self.assertEqual(check.window_end, MEAL + timedelta(minutes=30))
        self.assertTrue(check.notify_allowed)
        self.assertIsNone(check.message)

    def assertFailed(self, check):
        """不通過：「目前無法計算」，不顯示機率，不發通知（D-028）。"""
        self.assertFalse(check.ok)
        self.assertIsNone(check.probability)
        self.assertIsNone(check.window_start)
        self.assertIsNone(check.window_end)
        self.assertFalse(check.notify_allowed)
        self.assertEqual(check.message, UNAVAILABLE)


class TestProbabilityRange(OutputCheckTestCase):
    def test_TC_R5_01_normal_passes(self):
        self.assertPassed(self.check(r=0.3, res=result(0.25)), 0.25)

    def test_TC_R5_02_probability_exactly_0_passes(self):
        self.assertPassed(self.check(res=result(0.0)), 0.0)

    def test_TC_R5_03_probability_exactly_1_passes(self):
        self.assertPassed(self.check(res=result(1.0)), 1.0)

    def test_TC_R5_04_probability_above_1_fails(self):
        self.assertFailed(self.check(res=result(1.0000001)))

    def test_TC_R5_05_probability_below_0_fails(self):
        self.assertFailed(self.check(res=result(-0.0000001)))

    def test_probability_nan_fails(self):
        self.assertFailed(self.check(res=result(math.nan)))


class TestModelOutput(OutputCheckTestCase):
    def test_TC_R5_06_score_nan_fails(self):
        self.assertFailed(self.check(r=math.nan))

    def test_TC_R5_07_score_infinite_fails(self):
        self.assertFailed(self.check(r=math.inf))
        self.assertFailed(self.check(r=-math.inf))

    def test_TC_R5_08_model_returns_nothing_fails(self):
        self.assertFailed(self.check(r=None))
        self.assertFailed(output_check.check_output(0.3, None, STARTED, STARTED))


class TestMustInclude(OutputCheckTestCase):
    def test_TC_R5_09_missing_start_time_fails(self):
        self.assertFailed(self.check(res=result(0.25, window_start=None)))


class TestTimeout(OutputCheckTestCase):
    def test_TC_R5_10_exactly_2_minutes_passes(self):
        self.assertPassed(self.check(elapsed=timedelta(minutes=2)), 0.25)

    def test_TC_R5_11_2_minutes_1_second_fails(self):
        self.assertFailed(self.check(elapsed=timedelta(minutes=2, seconds=1)))

    def test_TC_R5_13_retry_is_timed_from_its_own_start(self):
        """送出後第 3 分鐘按「重新計算」，重算花 1 分鐘 → 通過（D-079）。"""
        submitted = STARTED
        first = output_check.check_output(0.3, result(0.25), submitted, submitted + timedelta(minutes=2, seconds=30))
        self.assertFailed(first)
        retry_pressed = submitted + timedelta(minutes=3)
        retry = output_check.check_output(0.3, result(0.25), retry_pressed, retry_pressed + timedelta(minutes=1))
        self.assertPassed(retry, 0.25)


class TestNoStaleResult(OutputCheckTestCase):
    def test_TC_R5_12_failure_never_shows_previous_result(self):
        """上一次成功、這一次失敗 → 不得帶出上一次的結果（D-028）。"""
        previous = self.check(r=0.3, res=result(0.25))
        self.assertPassed(previous, 0.25)
        current = self.check(r=math.nan, res=result(0.25))
        self.assertFailed(current)


if __name__ == "__main__":
    unittest.main()
