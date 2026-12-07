"""T-81：挑選「現在」要看的最近幾餐（app/rules/recent_meals.py；D-121）。

介面（本測試同時定義）：
- select_recent_meals(now, meals, lookback_minutes=None, max_meals=None) -> list
    meals 的每一筆至少有 "time"（帶時區）。回傳 now − lookback < time ≤ now 的餐，
    最近的排第一，最多 max_meals 筆；同一時間的照輸入順序。
    lookback_minutes、max_meals 省略時讀設定檔 nowcast.lookback_minutes、nowcast.max_meals。
    now 或餐的時間沒有時區時 ValueError。不修改輸入。

時間都是測試用的範例資料（fixture）。
"""

import importlib
import unittest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.config import load_settings

TAIPEI = ZoneInfo("Asia/Taipei")
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=TAIPEI)

try:
    rm = importlib.import_module("app.rules.recent_meals")
except ModuleNotFoundError:  # 尚未實作時，讓每個案例各自顯示失敗
    rm = None


def meal(minutes_ago, name=None):
    return {"time": NOW - timedelta(minutes=minutes_ago), "name": name or str(minutes_ago)}


class RecentMealsTestCase(unittest.TestCase):
    def setUp(self):
        if rm is None:
            self.fail("app/rules/recent_meals.py 尚未實作")

    def names(self, result):
        return [m["name"] for m in result]


class TestSelect(RecentMealsTestCase):
    def test_most_recent_first_and_at_most_max(self):
        meals = [meal(170), meal(10), meal(90), meal(40)]
        self.assertEqual(self.names(rm.select_recent_meals(NOW, meals, 180, 3)), ["10", "40", "90"])

    def test_lookback_boundary(self):
        """剛好 180 分鐘前不算；179 分鐘前算（now − lookback < time）。"""
        self.assertEqual(self.names(rm.select_recent_meals(NOW, [meal(180), meal(179)], 180, 3)), ["179"])

    def test_meal_at_now_counts_future_does_not(self):
        self.assertEqual(self.names(rm.select_recent_meals(NOW, [meal(0), meal(-1)], 180, 3)), ["0"])

    def test_no_meals(self):
        self.assertEqual(rm.select_recent_meals(NOW, [meal(200)], 180, 3), [])
        self.assertEqual(rm.select_recent_meals(NOW, [], 180, 3), [])

    def test_same_time_keeps_input_order(self):
        meals = [meal(30, "a"), meal(30, "b"), meal(5, "c")]
        self.assertEqual(self.names(rm.select_recent_meals(NOW, meals, 180, 3)), ["c", "a", "b"])

    def test_defaults_from_settings(self):
        s = load_settings()
        lookback, k = s.get("nowcast.lookback_minutes"), s.get("nowcast.max_meals")
        meals = [meal(i) for i in range(0, lookback + 30, 10)]
        result = rm.select_recent_meals(NOW, meals)
        self.assertEqual(len(result), k)
        self.assertEqual(self.names(result), [str(i) for i in range(0, k * 10, 10)])

    def test_naive_time_rejected(self):
        with self.assertRaises(ValueError):
            rm.select_recent_meals(NOW.replace(tzinfo=None), [meal(10)], 180, 3)
        with self.assertRaises(ValueError):
            rm.select_recent_meals(NOW, [{"time": datetime(2026, 12, 10, 11, 0)}], 180, 3)

    def test_input_not_modified(self):
        meals = [meal(170), meal(10)]
        before = list(meals)
        rm.select_recent_meals(NOW, meals, 180, 3)
        self.assertEqual(meals, before)


if __name__ == "__main__":
    unittest.main()
