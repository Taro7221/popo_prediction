"""T-84：期末展示的示範模式（D-125）。

介面（本測試同時定義）：
- devtools/demo_data.py
    NAMES ＝ ("劉大爺", "王翠花", "張阿姨", "李叔叔", "陳奶奶")（＝個案 1～5）
    generate(out_dir, now, seed=None, days=None) -> list[Path]：先刪除 out_dir 內的 case*.db，
        再寫出 case1.db～case5.db；seed、days 省略時讀設定檔 demo.seed、demo.days。
- app/admin_data.py
    combine_trends(trends) -> dict 或 None：五位的每日失禁依「第幾天」取平均（D-125）。
- app/admin_service.py
    summary(storage, now, model_dir)：多出 "demo": False、"cases": []、"selected": None。
    demo_summary(storages, now, case)：case 為 "all" 或 "1"～"5"（其他 ValueError）；
        "demo": True、"cases": ["1".."5"]、"selected": case；模型效能讀 config/demo.json。
- app/server.py
    create_server(..., demo_storages=None)：給了就是示範模式；GET /api/admin/summary?case=…；
    非示範模式帶 case 參數回 400；示範模式 case 不對回 400。
    demo_setup(name, demo_dir) -> (storage, storages)：依稱呼找資料庫；找不到 ValueError（訊息列出全部稱呼）。

所有資料都在暫存資料夾產生；不寫入 data/model/、data/popo.db、data/demo/。
"""

import hashlib
import http.client
import json
import os
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from fractions import Fraction
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

from app.config import load_settings
from app.storage import Storage

TAIPEI = ZoneInfo("Asia/Taipei")
NOW = datetime(2026, 12, 20, 15, 0, tzinfo=TAIPEI)
NAMES = ("劉大爺", "王翠花", "張阿姨", "李叔叔", "陳奶奶")
TARGETS = [(2.0, 0.8), (1.6, 0.9), (1.2, 0.8), (1.5, 1.2), (1.0, 1.0)]
HIT_RATES = [0.8, 0.75, 0.7, 0.6, 0.55]


def period_mean(target, period="baseline"):
    """每天的次數是整數，期間總數＝目標 × 期間天數四捨五入（D-125，經使用者同意修正）。"""
    days = load_settings().get(f"incontinence.{period}_days")
    return int(target * days + 0.5) / days

try:
    from devtools import demo_data
except ImportError:  # 尚未實作時，讓每個案例各自顯示失敗
    demo_data = None
from app import admin_data, admin_service, server


class DemoTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.dir = Path(cls.tmp.name)
        cls.demo_dir = cls.dir / "demo"
        cls.model_dir = cls.dir / "model"
        cls.model_dir.mkdir()
        (cls.model_dir / "acceptance.json").write_text(json.dumps({
            "precision": 0.243, "recall": 0.179, "precision_met": False, "recall_met": False, "passed": False,
        }), encoding="utf-8")
        cls.paths = demo_data.generate(cls.demo_dir, NOW) if demo_data is not None else []

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        if demo_data is None:
            self.fail("devtools/demo_data.py 尚未實作")

    def storages(self):
        return [Storage(p) for p in self.paths]


# ---------------------------------------------------------------- 展示資料
class TestDemoData(DemoTestCase):
    def test_five_case_files_in_order(self):
        self.assertEqual(demo_data.NAMES, NAMES)
        self.assertEqual([p.name for p in self.paths], [f"case{i}.db" for i in range(1, 6)])
        for name, s in zip(NAMES, self.storages()):
            elder = s.get_elder()
            self.assertEqual(elder["nickname"], name)
            self.assertEqual(elder["created_at"], NOW - timedelta(days=load_settings().get("demo.days")))

    def test_meals_and_computations(self):
        days = load_settings().get("demo.days")
        for s in self.storages():
            records = s.list_diet_records()
            self.assertEqual(len(records), 3 * days)
            times = {r["meal_time"].astimezone(TAIPEI).strftime("%H:%M") for r in records}
            self.assertEqual(times, {"07:30", "12:00", "18:00"})
            self.assertTrue(all(r["meal_time"] < NOW for r in records))
            computations = s.list_computations()
            self.assertEqual(len(computations), 3 * days)
            self.assertTrue(all(c["status"] == "ok" for c in computations))

    def test_trends_match_targets_and_differ(self):
        reductions = []
        for (base, follow), s in zip(TARGETS, self.storages()):
            trend = admin_service.summary(s, NOW, self.model_dir)["incontinence_trend"]
            self.assertIn(trend["status"], ("complete",))
            self.assertAlmostEqual(trend["baseline_mean"], period_mean(base, "baseline"), places=12)
            self.assertAlmostEqual(trend["followup_mean"], period_mean(follow, "followup"), places=12)
            reductions.append(trend["reduction"])
        self.assertEqual(len(set(reductions)), 5)
        for s in self.storages():
            self.assertTrue(all(log["bowel_time"] is None or log["bowel_time"] < NOW for log in s.list_bowel_logs()))

    def test_notifications_and_monitoring(self):
        days = load_settings().get("demo.days")
        for rate, s in zip(HIT_RATES, self.storages()):
            notes = s.list_notifications()
            self.assertEqual(len(notes), 2 * (days - 14))
            self.assertTrue(all(s.get_report(n["id"]) is not None for n in notes))
            self.assertTrue(all(s.get_report(n["id"])["option"] != "沒去—有排便" for n in notes))
            monitoring = admin_service.summary(s, NOW, self.model_dir)["monitoring"]
            self.assertTrue(monitoring["sufficient"])
            self.assertAlmostEqual(monitoring["precision"], rate, places=12)

    def test_reproducible(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as other:
            paths = demo_data.generate(Path(other), NOW)
            for a, b in zip(self.paths, paths):
                sa = admin_service.summary(Storage(a), NOW, self.model_dir)
                sb = admin_service.summary(Storage(b), NOW, self.model_dir)
                self.assertEqual(sa, sb)
                levels_a = [(r["fiber"], r["fat"], r["stimulant"], r["water_ml"]) for r in Storage(a).list_diet_records()]
                levels_b = [(r["fiber"], r["fat"], r["stimulant"], r["water_ml"]) for r in Storage(b).list_diet_records()]
                self.assertEqual(levels_a, levels_b)

    def test_regenerate_replaces_old_files_only(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as other:
            out = Path(other)
            (out / "keep.txt").write_text("x", encoding="utf-8")
            demo_data.generate(out, NOW)
            paths = demo_data.generate(out, NOW)  # 第二次不會因為已有長者而失敗
            self.assertEqual(len(Storage(paths[0]).list_diet_records()), 3 * load_settings().get("demo.days"))
            self.assertTrue((out / "keep.txt").is_file())


# ---------------------------------------------------------------- 合併規則
def trend(days_counts, status="complete"):
    baseline = [{"date": f"2026-11-{i + 1:02d}", "count": c} for i, c in enumerate(days_counts[:2])]
    followup = [{"date": f"2026-11-{i + 3:02d}", "count": c} for i, c in enumerate(days_counts[2:])]
    return {"baseline": baseline, "followup": followup, "status": status}


class TestCombineTrends(unittest.TestCase):
    def setUp(self):
        if not hasattr(admin_data, "combine_trends"):
            self.fail("combine_trends 尚未實作")

    def test_daily_average_and_reduction(self):
        settings = {"incontinence.baseline_days": 2, "incontinence.followup_days": 2, "incontinence.target_reduction": 0.3}
        with mock.patch.object(admin_data, "load_settings") as ls:
            ls.return_value.get.side_effect = settings.get
            combined = admin_data.combine_trends([trend([2, 4, 1, 1]), trend([0, 2, 1, 0])])
        self.assertEqual([d["count"] for d in combined["baseline"]], [1.0, 3.0])
        self.assertEqual([d["count"] for d in combined["followup"]], [1.0, 0.5])
        self.assertEqual(combined["baseline"][0]["date"], "2026-11-01")
        self.assertAlmostEqual(combined["baseline_mean"], 2.0)
        self.assertAlmostEqual(combined["followup_mean"], 0.75)
        self.assertAlmostEqual(combined["reduction"], float(Fraction(5, 8)))
        self.assertTrue(combined["target_met"])
        self.assertEqual(combined["status"], "complete")

    def test_any_incomplete_makes_incomplete(self):
        combined = admin_data.combine_trends([trend([1, 1, 1, 1]), trend([1, 1], status="period_incomplete")])
        self.assertEqual(combined["status"], "period_incomplete")
        self.assertIsNone(combined["reduction"])

    def test_zero_baseline(self):
        settings = {"incontinence.baseline_days": 2, "incontinence.followup_days": 2, "incontinence.target_reduction": 0.3}
        with mock.patch.object(admin_data, "load_settings") as ls:
            ls.return_value.get.side_effect = settings.get
            combined = admin_data.combine_trends([trend([0, 0, 1, 0]), trend([0, 0, 0, 0])])
        self.assertEqual(combined["status"], "baseline_zero")

    def test_empty(self):
        self.assertIsNone(admin_data.combine_trends([]))


# ---------------------------------------------------------------- 後台資料
BANNED_KEYS = {"id", "elder_id", "nickname", "name", "meal_id", "notification_id", "diet_record_id", "record_id"}


def keys(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from keys(v)
    elif isinstance(value, list):
        for v in value:
            yield from keys(v)


class TestDemoSummary(DemoTestCase):
    def test_non_demo_summary_flags(self):
        data = admin_service.summary(self.storages()[0], NOW, self.model_dir)
        self.assertEqual((data["demo"], data["cases"], data["selected"]), (False, [], None))
        self.assertFalse(data["model_performance"]["passed"])  # 照實：讀 acceptance.json

    def test_case_view_matches_single_summary(self):
        storages = self.storages()
        for i in range(5):
            demo = admin_service.demo_summary(storages, NOW, str(i + 1))
            single = admin_service.summary(storages[i], NOW, self.model_dir)
            self.assertEqual(demo["incontinence_trend"], single["incontinence_trend"])
            self.assertEqual(demo["computation"], single["computation"])
            self.assertEqual(demo["monitoring"], single["monitoring"])
            self.assertEqual((demo["demo"], demo["selected"]), (True, str(i + 1)))
            self.assertEqual(demo["cases"], ["1", "2", "3", "4", "5"])

    def test_overall_view(self):
        storages = self.storages()
        demo = admin_service.demo_summary(storages, NOW, "all")
        singles = [admin_service.summary(s, NOW, self.model_dir) for s in storages]
        self.assertEqual(demo["selected"], "all")
        self.assertEqual(demo["computation"]["attempts"], sum(s["computation"]["attempts"] for s in singles))
        self.assertEqual(demo["incontinence_trend"]["baseline"][0]["count"],
                         sum(s["incontinence_trend"]["baseline"][0]["count"] for s in singles) / 5)
        self.assertAlmostEqual(demo["incontinence_trend"]["baseline_mean"],
                               sum(period_mean(b, "baseline") for b, _ in TARGETS) / 5, places=12)
        self.assertIsNotNone(demo["incontinence_trend"]["baseline_mean_text"])
        notes = [{"notified_at": n["first_notified_at"],
                  "report": None if s.get_report(n["id"]) is None else s.get_report(n["id"])["option"]}
                 for s in storages for n in s.list_notifications()]
        expected = admin_data.monitoring_status(notes)
        for k, v in expected.items():
            self.assertEqual(demo["monitoring"][k], v)

    def test_demo_performance_from_demo_file(self):
        demo = admin_service.demo_summary(self.storages(), NOW, "all")
        perf = demo["model_performance"]
        self.assertEqual((perf["precision"], perf["recall"]), (0.78, 0.83))
        self.assertTrue(perf["passed"])
        self.assertEqual((perf["precision_text"], perf["recall_text"]), ("78%", "83%"))

    def test_bad_case(self):
        for case in ("0", "6", "x", "", None):
            with self.subTest(case=case):
                with self.assertRaises(ValueError):
                    admin_service.demo_summary(self.storages(), NOW, case)

    def test_no_identifying_data(self):
        for case in ("all", "1", "5"):
            data = admin_service.demo_summary(self.storages(), NOW, case)
            text = json.dumps(data, ensure_ascii=False)
            self.assertEqual(set(keys(data)) & BANNED_KEYS, set())
            for name in NAMES:
                self.assertNotIn(name, text)


# ---------------------------------------------------------------- 伺服器
class ServerCase(DemoTestCase):
    demo = True

    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, {"POPO_ADMIN_PIN": "0000"})  # 測試用的 PIN
        env.start()
        self.addCleanup(env.stop)
        storages = self.storages()
        self.acceptance_hash = hashlib.sha256((self.model_dir / "acceptance.json").read_bytes()).hexdigest()
        self.httpd = server.create_server("127.0.0.1", 0, static_dir=self.dir, storage=storages[0],
                                          model_dir=self.model_dir, clock=lambda: NOW,
                                          demo_storages=storages if self.demo else None)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)
        self.assertEqual(hashlib.sha256((self.model_dir / "acceptance.json").read_bytes()).hexdigest(),
                         self.acceptance_hash)

    def call(self, path, token=None, method="GET", body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=30)
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        conn.request(method, path, body=None if body is None else json.dumps(body), headers=headers)
        resp = conn.getresponse()
        data = json.loads(resp.read().decode("utf-8"))
        conn.close()
        return resp.status, data

    def token(self):
        return self.call("/api/admin/login", method="POST", body={"pin": "0000"})[1]["token"]


class TestDemoServer(ServerCase):
    def test_overall_and_case(self):
        token = self.token()
        status, data = self.call("/api/admin/summary", token)
        self.assertEqual(status, 200)
        self.assertEqual((data["demo"], data["selected"]), (True, "all"))
        status, data = self.call("/api/admin/summary?case=2", token)
        self.assertEqual((status, data["selected"]), (200, "2"))
        self.assertTrue(data["model_performance"]["passed"])

    def test_bad_case_is_400(self):
        self.assertEqual(self.call("/api/admin/summary?case=9", self.token()), (400, {"error": "bad_request"}))

    def test_front_uses_chosen_case(self):
        status, data = self.call("/api/elder")
        self.assertEqual((status, data["nickname"]), (200, NAMES[0]))


class TestNormalServer(ServerCase):
    demo = False

    def test_not_demo(self):
        status, data = self.call("/api/admin/summary", self.token())
        self.assertEqual(status, 200)
        self.assertEqual((data["demo"], data["cases"]), (False, []))
        self.assertFalse(data["model_performance"]["passed"])

    def test_case_parameter_is_400(self):
        self.assertEqual(self.call("/api/admin/summary?case=1", self.token()), (400, {"error": "bad_request"}))


class TestDemoSetup(DemoTestCase):
    def test_find_by_name(self):
        storage, storages = server.demo_setup("張阿姨", self.demo_dir)
        self.assertEqual(storage.get_elder()["nickname"], "張阿姨")
        self.assertEqual([s.get_elder()["nickname"] for s in storages], list(NAMES))

    def test_unknown_name_lists_all(self):
        with self.assertRaises(ValueError) as ctx:
            server.demo_setup("林伯伯", self.demo_dir)
        for name in NAMES:
            self.assertIn(name, str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
