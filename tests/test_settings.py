"""T-22：config/settings.json 與 app/config.py（D-073）。

每個值都對照 decisions.md 或規格書 REQ；檢查出處欄位與未決定值（null）的報錯行為。
"""

import json
import tempfile
import unittest
from pathlib import Path

from app.config import (
    SETTINGS_PATH,
    SettingsError,
    UndecidedValueError,
    load_settings,
)

PROJECT_DIR = Path(__file__).resolve().parent.parent

# 已決定的值：(鍵, 預期值, 出處)
DECIDED = [
    ("admin.pin_file", "config/secrets.json", "D-120"),
    ("server.allowed_origins", ["https://taro7221.github.io"], "D-120"),
    ("nowcast.landmark_step_minutes", 15, "D-121"),
    ("nowcast.lookback_minutes", 180, "D-121"),
    ("nowcast.max_meals", 3, "D-121"),
    ("evaluation.min_recall_when_not_met", 0.2, "D-122"),
    ("demo.dir", "data/demo", "D-125"),
    ("demo.seed", 2026, "D-125"),
    ("demo.days", 35, "D-125"),
    ("time.timezone", "Asia/Taipei", "D-040"),
    ("risk.window_minutes", 30, "D-010"),
    ("risk.compute_timeout_seconds", 120, "D-009"),
    ("risk.late_entry_limit_minutes", 30, "D-049"),
    ("risk.max_retries", 3, "D-053"),
    ("risk.t_low_ratio", 0.5, "D-043"),
    ("notification.reminder_offsets_minutes", [0, 5, 10], "D-016"),
    ("water.average_days", 7, "D-046"),
    ("water.default_daily_ml", 1500, "D-071"),
    ("bowel_log.page_size", 10, "D-054"),
    ("ui.min_font_px", 24, "D-013"),
    ("ui.notification_poll_seconds", 30, "D-108"),
    ("monitoring.window_notifications", 20, "D-068"),
    ("monitoring.alert_precision_below", 0.5, "REQ-5-12"),
    ("monitoring.recompute_time", "00:00", "D-068"),
    ("evaluation.target_recall", 0.8, "REQ-4-05"),
    ("evaluation.target_precision", 0.7, "REQ-4-06"),
    ("split.ratios", [0.7, 0.15, 0.15], "D-044"),
    ("incontinence.baseline_days", 14, "D-058"),
    ("incontinence.followup_days", 14, "D-058"),
    ("incontinence.target_reduction", 0.3, "REQ-1-07"),
    ("training.seed", 42, "D-073"),
    ("server.host", "127.0.0.1", "D-082"),
    ("server.port", 8000, "D-082"),
    ("storage.db_path", "data/popo.db", "D-087"),
    ("storage.simulated_dir", "data/simulated", "D-092"),
    ("storage.model_dir", "data/model", "D-092"),
    ("training.hidden_units", 16, "D-092"),
    ("training.learning_rate", 0.01, "D-092"),
    ("training.momentum", 0.9, "D-092"),
    ("training.max_epochs", 1000, "D-092"),
    ("training.early_stopping_patience", 20, "D-095"),
    ("risk.t_high", 0.20641882416798454, "D-122"),
    ("water.upper_limit_ml", 2000, "D-097"),
    ("water.default_meals_per_day", 3, "D-097"),
]

# 尚未決定的值：(鍵, 出處)
UNDECIDED = []


def _write_settings(data: dict) -> Path:
    tmp = tempfile.NamedTemporaryFile(
        "w", suffix=".json", delete=False, encoding="utf-8"
    )
    json.dump(data, tmp, ensure_ascii=False)
    tmp.close()
    return Path(tmp.name)


class TestSettingsFile(unittest.TestCase):
    def test_settings_file_location(self):
        self.assertEqual(SETTINGS_PATH, PROJECT_DIR / "config" / "settings.json")
        self.assertTrue(SETTINGS_PATH.is_file())

    def test_decided_values_match_decisions(self):
        settings = load_settings()
        for key, expected, source in DECIDED:
            with self.subTest(key=key):
                self.assertEqual(settings.get(key), expected)
                self.assertEqual(settings.source(key), source)

    def test_undecided_values_are_null_and_raise(self):
        settings = load_settings()
        for key, source in UNDECIDED:
            with self.subTest(key=key):
                self.assertEqual(settings.source(key), source)
                with self.assertRaises(UndecidedValueError) as ctx:
                    settings.get(key)
                # 錯誤訊息要指出是哪個參數、出處在哪
                self.assertIn(key, str(ctx.exception))
                self.assertIn(source, str(ctx.exception))

    def test_every_parameter_is_listed_in_this_test(self):
        """設定檔不得出現沒有對照決策的參數。"""
        settings = load_settings()
        expected_keys = {k for k, _, _ in DECIDED} | {k for k, _ in UNDECIDED}
        self.assertEqual(set(settings.keys()), expected_keys)

    def test_pin_is_not_in_settings(self):
        """D-120：PIN 不進版本庫，設定檔只記 secrets 檔的位置。"""
        with self.assertRaises(KeyError):
            load_settings().get("admin.pin")

    def test_split_ratios_sum_to_one(self):
        self.assertAlmostEqual(sum(load_settings().get("split.ratios")), 1.0)


class TestLoader(unittest.TestCase):
    def test_unknown_key_raises(self):
        with self.assertRaises(KeyError):
            load_settings().get("water.nonexistent")

    def test_entry_without_source_is_rejected(self):
        path = _write_settings({"water": {"average_days": {"value": 7}}})
        self.addCleanup(path.unlink)
        with self.assertRaises(SettingsError):
            load_settings(path)

    def test_entry_with_empty_source_is_rejected(self):
        path = _write_settings(
            {"water": {"average_days": {"value": 7, "source": ""}}}
        )
        self.addCleanup(path.unlink)
        with self.assertRaises(SettingsError):
            load_settings(path)

    def test_entry_without_value_field_is_rejected(self):
        """null 要明確寫出來；漏掉 value 欄位視為設定檔寫錯。"""
        path = _write_settings({"water": {"average_days": {"source": "D-046"}}})
        self.addCleanup(path.unlink)
        with self.assertRaises(SettingsError):
            load_settings(path)

    def test_null_value_raises_on_get_not_on_load(self):
        path = _write_settings(
            {"water": {"upper_limit_ml": {"value": None, "source": "D-062"}}}
        )
        self.addCleanup(path.unlink)
        settings = load_settings(path)  # 載入時不報錯
        with self.assertRaises(UndecidedValueError):
            settings.get("water.upper_limit_ml")

    def test_is_decided(self):
        settings = load_settings()
        self.assertTrue(settings.is_decided("water.average_days"))
        path = _write_settings({"water": {"upper_limit_ml": {"value": None, "source": "D-062"}}})
        self.addCleanup(path.unlink)
        self.assertFalse(load_settings(path).is_decided("water.upper_limit_ml"))


class TestSkeleton(unittest.TestCase):
    """design.md 第 8 節的目錄結構。"""

    def test_python_packages_exist(self):
        for pkg in ["app", "app/rules", "app/model", "devtools", "tests"]:
            with self.subTest(pkg=pkg):
                self.assertTrue((PROJECT_DIR / pkg / "__init__.py").is_file())


if __name__ == "__main__":
    unittest.main()
