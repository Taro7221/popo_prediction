"""T-70：邊界規則 B1～B6（design 第 4.2 節）。

對應案例：test-cases.md 第 11.5e 節 TC-B1～TC-B6。
以檢查程式碼結構（import、函式定義、呼叫位置、網址、欄位）的方式確認邊界沒有被打破。
"""

import ast
import json
import re
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from app.config import load_settings

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"
TAIPEI = ZoneInfo("Asia/Taipei")


def py_files(*folders):
    for folder in folders:
        for path in sorted((ROOT / folder).rglob("*.py")):
            if "__pycache__" not in path.parts:
                yield path


def module_name(path: Path) -> str:
    return ".".join(path.relative_to(ROOT).with_suffix("").parts)


def imports(path: Path) -> set:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names.update(f"{node.module}.{a.name}" for a in node.names)
    return names


def calls(path: Path) -> set:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            found.add(f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", ""))
    return found


def defined_functions(path: Path) -> set:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def strip_comments_ts(code: str) -> str:
    return re.sub(r"(^|[^:])//.*$", r"\1", re.sub(r"/\*[\s\S]*?\*/", "", code), flags=re.M)


def frontend_sources(folder: str):
    return sorted((ROOT / "frontend" / folder).glob("*.ts"))


# ---------------------------------------------------------------- B1
class TestB1(unittest.TestCase):
    """資料只能從規則程式流向模型。"""

    def test_TC_B1_model_imports_nothing_from_rules_storage_or_server(self):
        forbidden = ("app.rules", "app.storage", "app.server", "app.risk_service", "app.app_service",
                     "app.admin_service", "sqlite3", "http", "urllib")
        for path in py_files("app/model"):
            for name in imports(path):
                with self.subTest(file=path.name, name=name):
                    self.assertFalse(name.startswith(forbidden), name)

    def test_TC_B1_only_the_wiring_and_server_use_the_model(self):
        users = {module_name(p) for p in py_files("app") if any(n.startswith("app.model") for n in imports(p))}
        self.assertEqual(users, {"app.risk_service", "app.server"})

    def test_TC_B1_predict_returns_one_number(self):
        import torch
        from app.model.deepsurv import N_FEATURES, DeepSurv, predict

        torch.manual_seed(0)
        self.assertIsInstance(predict(DeepSurv(), [0.0] * N_FEATURES), float)


# ---------------------------------------------------------------- B2
class TestB2(unittest.TestCase):
    """模型輸出不得改動規則程式的結果與原始輸入。"""

    def test_TC_B2_storage_is_append_only(self):
        from app.storage import TABLES, Storage

        names = [n for n in dir(Storage) if not n.startswith("_")]
        for prefix in ("update", "delete", "remove", "edit", "modify", "set_", "clear"):
            self.assertEqual([n for n in names if n.startswith(prefix)], [], prefix)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            path = Path(tmp) / "x.db"
            Storage(path)
            conn = sqlite3.connect(path)
            try:
                triggers = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
            finally:
                conn.close()
        for table in TABLES:
            with self.subTest(table=table):
                self.assertIn(f"{table}_no_update", triggers)
                self.assertIn(f"{table}_no_delete", triggers)

    def test_TC_B2_imputed_water_is_stored_separately(self):
        from app.storage import Storage

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            s = Storage(Path(tmp) / "x.db")
            now = datetime(2026, 11, 30, 12, 0, tzinfo=TAIPEI)
            s.add_elder("x", now - timedelta(days=1))
            s.add_diet_record({"meal_time": now, "fiber": "多", "fat": "少", "stimulant": "少", "water_ml": None,
                               "confirmed_over_limit": False}, 500, now)
            record = s.list_diet_records()[0]
        self.assertIsNone(record["water_ml"])
        self.assertEqual(record["water_imputed_ml"], 500)

    def test_TC_B2_raw_score_is_not_stored(self):
        from app.storage import Storage

        fields = set(Storage._COMPUTATION_FIELDS)
        self.assertFalse(fields & {"r", "score", "risk_score", "relative_risk"})

    def test_TC_B2_score_only_goes_to_R4_and_R5(self):
        """R10 中模型回傳的 r 只交給 convert（R4）與 check_output（R5）。"""
        tree = ast.parse((APP / "rules" / "risk_pipeline.py").read_text(encoding="utf-8"))
        uses = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                args = [a.id for a in node.args if isinstance(a, ast.Name)]
                if "r" in args:
                    f = node.func
                    uses.append(f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", ""))
        self.assertEqual(sorted(set(uses)), ["check_output", "convert"])


# ---------------------------------------------------------------- B3
class TestB3(unittest.TestCase):
    """模型輸出要先檢查才能顯示：一律經過 R5。"""

    def test_TC_B3_only_R10_converts_scores_and_R10_checks_them(self):
        converters = {
            module_name(p) for p in py_files("app")
            if {"convert", "event_probability"} & calls(p) and module_name(p) != "app.rules.probability"
        }
        self.assertEqual(converters, {"app.rules.risk_pipeline"})
        self.assertIn("check_output", calls(APP / "rules" / "risk_pipeline.py"))

    def test_TC_B3_server_side_never_predicts_outside_the_pipeline(self):
        """伺服器端只有 R10 接線呼叫 predict，而且是包在交給 R10 的函式裡。"""
        predictors = {module_name(p) for p in py_files("app") if "predict" in calls(p) and module_name(p) != "app.model.deepsurv"}
        self.assertEqual(predictors, {"app.risk_service"})


# ---------------------------------------------------------------- B4
class TestB4(unittest.TestCase):
    """必須一樣的部分只由規則程式產生。"""

    AI_OR_NETWORK = ("openai", "anthropic", "google.generativeai", "langchain", "requests", "httpx",
                     "urllib.request", "http.client", "aiohttp")

    def test_TC_B4_no_generative_ai_or_outbound_network(self):
        for path in py_files("app", "devtools"):
            for name in imports(path):
                with self.subTest(file=module_name(path), name=name):
                    self.assertFalse(name.startswith(self.AI_OR_NETWORK), name)

    def test_TC_B4_deciding_functions_live_only_in_rules(self):
        deciding = {"risk_level", "percent_text", "should_notify", "on_new_result", "scheduled_times", "shown_times",
                    "training_label", "is_incontinence", "daily_incontinence_count", "compute_precision",
                    "check_output", "event_probability", "baseline_cumulative_hazard", "water_feature",
                    "validate_diet_record", "validate_bowel_log", "validate_report"}
        for path in py_files("app", "devtools"):
            if path.is_relative_to(APP / "rules"):
                continue
            with self.subTest(file=module_name(path)):
                self.assertEqual(defined_functions(path) & deciding, set())


# ---------------------------------------------------------------- B5
class TestB5(unittest.TestCase):
    """前端不實作規則：只呼叫 R20 的 API，程式中沒有規則數值。"""

    def rule_values(self):
        s = load_settings()
        values = {
            s.get("risk.t_high"), s.get("risk.t_low_ratio"), s.get("risk.window_minutes"),
            s.get("risk.late_entry_limit_minutes"), s.get("risk.max_retries"), s.get("risk.compute_timeout_seconds"),
            s.get("water.upper_limit_ml"), s.get("water.average_days"), s.get("water.default_daily_ml"),
            s.get("bowel_log.page_size"), s.get("ui.min_font_px"), s.get("monitoring.window_notifications"),
            s.get("monitoring.alert_precision_below"), s.get("evaluation.target_recall"),
            s.get("evaluation.target_precision"), s.get("incontinence.target_reduction"),
            *s.get("notification.reminder_offsets_minutes"),
        }
        return {str(v) for v in values if v not in (0, 1)}

    def test_TC_B5_frontend_calls_only_the_api(self):
        for folder in ("app", "admin"):
            for path in frontend_sources(folder):
                code = strip_comments_ts(path.read_text(encoding="utf-8"))
                for url in re.findall(r"[\"'`](/[^\"'`]*)[\"'`]", code):
                    with self.subTest(file=f"{folder}/{path.name}", url=url):
                        self.assertTrue(url.startswith("/api/"), url)
                self.assertNotRegex(code, r"https?://")

    def test_TC_B5_no_rule_values_in_frontend(self):
        values = self.rule_values()
        for folder in ("app", "admin"):
            for path in frontend_sources(folder):
                code = strip_comments_ts(path.read_text(encoding="utf-8"))
                numbers = set(re.findall(r"(?<![\w.\-])\d+(?:\.\d+)?(?![\w.])", code))
                with self.subTest(file=f"{folder}/{path.name}"):
                    self.assertEqual(numbers & values, set())


# ---------------------------------------------------------------- B6
class TestB6(unittest.TestCase):
    """後台只看去識別化資料。"""

    def test_TC_B6_admin_frontend_calls_only_admin_api(self):
        for path in frontend_sources("admin"):
            code = strip_comments_ts(path.read_text(encoding="utf-8"))
            for url in re.findall(r"[\"'`](/api/[^\"'`]*)[\"'`]", code):
                with self.subTest(url=url):
                    self.assertTrue(url.startswith("/api/admin/"), url)

    def test_TC_B6_summary_has_no_identifying_fields(self):
        from app import admin_service
        from app.storage import Storage

        banned = {"id", "elder_id", "nickname", "name", "meal_id", "notification_id", "diet_record_id", "record_id"}

        def keys(value):
            if isinstance(value, dict):
                for k, v in value.items():
                    yield k
                    yield from keys(v)
            elif isinstance(value, list):
                for v in value:
                    yield from keys(v)

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            s = Storage(Path(tmp) / "x.db")
            now = datetime(2026, 11, 30, 12, 0, tzinfo=TAIPEI)
            s.add_elder("阿嬤", now - timedelta(days=40))
            s.add_bowel_log({"unrecorded": False, "bowel_time": now - timedelta(days=30), "bristol": 5, "incontinent": True}, now)
            n = s.add_notification(now - timedelta(hours=2), now - timedelta(hours=2))
            s.add_report(n, "沒去—有排便", now)
            rid = s.add_diet_record({"meal_time": now, "fiber": "多", "fat": "少", "stimulant": "少", "water_ml": 200,
                                     "confirmed_over_limit": False}, None, now)
            s.add_computation({"diet_record_id": rid, "started_at": now, "finished_at": now, "status": "ok",
                               "probability": 0.2, "level": "高", "window_start": now, "window_end": now,
                               "notification_id": n, "message": None})
            data = admin_service.summary(s, now, Path(tmp) / "model")
        self.assertEqual(set(keys(data)) & banned, set())
        self.assertNotIn("阿嬤", json.dumps(data, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
