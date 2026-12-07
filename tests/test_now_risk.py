"""T-82：R10 的「從現在起 30 分鐘」計算（app/rules/risk_pipeline.py 的 assess_now；D-121、D-123）。

介面（本測試同時定義）：
- assess_now(model, h0, clock, t_high, active_first_notified_at=None) -> Outcome
    model 是沒有參數、回傳 r 的函式；clock 回傳現在時間。
    開始時間＝第一次 clock()（時窗起點）、結束時間＝模型算完後第二次 clock()；
    模型 → R4 convert(h0, r, 開始時間) → R5 check_output（含逾時）→ R6 → R7 on_new_result（以結束時間判斷）。
    成功：status "ok"，probability、percent_text、level、window_start＝開始時間、window_end＝＋30 分鐘、notification。
    失敗（模型出錯、r 不是有限數字、逾時）：status "failed"、message「目前無法計算」、retry_available True、
    沒有機率與時窗、notification "no_notification"。沒有「放棄計算」。

時間與模型輸出都是測試用的範例資料（fixture）。
"""

import math
import unittest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.config import load_settings
from app.rules import risk_pipeline as pipeline
from app.rules.notification import NEW_NOTIFICATION, NO_NOTIFICATION, REUSE
from app.rules.probability import event_probability
from app.rules.risk_level import percent_text, risk_level

TAIPEI = ZoneInfo("Asia/Taipei")
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=TAIPEI)


class Clock:
    """每呼叫一次往後走 step 秒，模擬計算花的時間。"""

    def __init__(self, start, step=0.0):
        self.now, self.step = start, step

    def __call__(self):
        value = self.now
        self.now = self.now + timedelta(seconds=self.step)
        return value


class NowTestCase(unittest.TestCase):
    def setUp(self):
        if not hasattr(pipeline, "assess_now"):
            self.fail("assess_now 尚未實作")

    def assess(self, r=0.0, h0=0.3, t_high=0.2, active=None, clock=None, raises=False):
        def model():
            if raises:
                raise RuntimeError("模型失敗")
            return r
        return pipeline.assess_now(model, h0, clock or Clock(NOW), t_high, active)


class TestOk(NowTestCase):
    def test_window_starts_now(self):
        o = self.assess(r=0.5)
        p = event_probability(0.3, 0.5)
        self.assertEqual(o.status, "ok")
        self.assertAlmostEqual(o.probability, p, places=12)
        self.assertEqual(o.percent_text, percent_text(p))
        self.assertEqual(o.level, risk_level(p, 0.2))
        window = load_settings().get("risk.window_minutes")
        self.assertEqual((o.window_start, o.window_end), (NOW, NOW + timedelta(minutes=window)))
        self.assertIsNone(o.message)
        self.assertFalse(o.retry_available)

    def test_high_creates_or_reuses_notification(self):
        high = self.assess(r=5.0)
        self.assertEqual(high.level, "高")
        self.assertEqual(high.notification, NEW_NOTIFICATION)
        reuse = self.assess(r=5.0, active=NOW - timedelta(minutes=3))
        self.assertEqual(reuse.notification, REUSE)
        again = self.assess(r=5.0, active=NOW - timedelta(minutes=10, seconds=1))
        self.assertEqual(again.notification, NEW_NOTIFICATION)

    def test_low_has_no_notification(self):
        low = self.assess(r=-10.0)
        self.assertEqual(low.level, "低")
        self.assertEqual(low.notification, NO_NOTIFICATION)


class TestFailed(NowTestCase):
    def check_failed(self, o):
        self.assertEqual(o.status, "failed")
        self.assertEqual(o.message, "目前無法計算")
        self.assertTrue(o.retry_available)
        self.assertIsNone(o.probability)
        self.assertIsNone(o.level)
        self.assertIsNone(o.window_start)
        self.assertEqual(o.notification, NO_NOTIFICATION)

    def test_model_error(self):
        self.check_failed(self.assess(raises=True))

    def test_not_a_finite_number(self):
        for r in (math.nan, math.inf, None):
            with self.subTest(r=r):
                self.check_failed(self.assess(r=r))

    def test_timeout(self):
        limit = load_settings().get("risk.compute_timeout_seconds")
        self.check_failed(self.assess(r=0.5, clock=Clock(NOW, step=limit + 1)))

    def test_exactly_at_timeout_is_ok(self):
        limit = load_settings().get("risk.compute_timeout_seconds")
        self.assertEqual(self.assess(r=0.5, clock=Clock(NOW, step=limit)).status, "ok")

    def test_no_gave_up_however_many_times(self):
        for _ in range(10):
            self.check_failed(self.assess(raises=True))


if __name__ == "__main__":
    unittest.main()
