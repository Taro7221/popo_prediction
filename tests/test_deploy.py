"""T-79、T-80：版本庫規則與 GitHub Pages 部署（D-120）。

- PIN 的 secrets 檔不進版本庫；模型檔進版本庫；模擬資料與資料庫仍不進（D-120）。
- .github/workflows/pages.yml：push 到 main 時編譯前台、後台並部署到 GitHub Pages。
    編譯時 VITE_BASE＝/<repo 名稱>/、VITE_API_BASE＝http://<server.host>:<server.port>（設定檔）；
    Pages 首頁用前台的 index.html；上傳 app/static。
- vite.config.ts 的網址前綴讀 VITE_BASE（沒有時為 /）。
- server.allowed_origins 是 Pages 的網址（https://<帳號>.github.io）。
"""

import re
import subprocess
import unittest
from pathlib import Path

from app.config import load_settings

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "pages.yml"
REPO_NAME = ROOT.name  # popo_prediction


def ignored(relative: str) -> bool:
    result = subprocess.run(["git", "check-ignore", "-q", relative], cwd=ROOT)
    return result.returncode == 0


class TestRepositoryRules(unittest.TestCase):
    def test_secrets_file_is_ignored(self):
        self.assertTrue(ignored(load_settings().get("admin.pin_file")))

    def test_model_files_are_tracked(self):
        model_dir = ROOT / load_settings().get("storage.model_dir")
        for name in ("deepsurv.pt", "model.json", "threshold.json", "acceptance.json"):
            with self.subTest(file=name):
                self.assertTrue((model_dir / name).is_file(), name)
                self.assertFalse(ignored(f"{load_settings().get('storage.model_dir')}/{name}"), name)

    def test_simulated_data_and_database_stay_ignored(self):
        s = load_settings()
        self.assertTrue(ignored(f"{s.get('storage.simulated_dir')}/meals.csv"))
        self.assertTrue(ignored(s.get("storage.db_path")))

    def test_settings_has_no_pin(self):
        self.assertNotIn('"pin"', (ROOT / "config" / "settings.json").read_text(encoding="utf-8"))


class TestPagesWorkflow(unittest.TestCase):
    def setUp(self):
        self.assertTrue(WORKFLOW.is_file(), "沒有 .github/workflows/pages.yml")
        self.text = WORKFLOW.read_text(encoding="utf-8")

    def test_runs_on_push_to_main(self):
        self.assertRegex(self.text, r"push:\s*\n\s*branches:\s*\[\s*main\s*\]")

    def test_build_settings(self):
        s = load_settings()
        self.assertIn(f"VITE_BASE: /{REPO_NAME}/", self.text)
        self.assertIn(f"VITE_API_BASE: http://{s.get('server.host')}:{s.get('server.port')}", self.text)
        self.assertIn("working-directory: frontend", self.text)
        self.assertIn("npm ci", self.text)
        self.assertIn("npm run build", self.text)

    def test_front_page_and_upload(self):
        self.assertIn("cp app/static/app/index.html app/static/index.html", self.text)
        self.assertRegex(self.text, r"actions/upload-pages-artifact@v\d+")
        self.assertRegex(self.text, r"path:\s*app/static")
        self.assertRegex(self.text, r"actions/deploy-pages@v\d+")

    def test_permissions(self):
        self.assertRegex(self.text, r"pages:\s*write")
        self.assertRegex(self.text, r"id-token:\s*write")

    def test_no_pin_in_workflow(self):
        self.assertNotIn("PIN", self.text.upper().replace("PAGES", ""))


class TestViteBase(unittest.TestCase):
    def test_base_comes_from_environment(self):
        text = (ROOT / "frontend" / "vite.config.ts").read_text(encoding="utf-8")
        self.assertRegex(text, r"base:\s*process\.env\.VITE_BASE\s*\?\?\s*\"/\"")


class TestAllowedOrigin(unittest.TestCase):
    def test_origin_is_the_pages_site(self):
        remote = subprocess.run(["git", "remote", "get-url", "origin"], cwd=ROOT, capture_output=True, text=True).stdout
        owner = re.search(r"github\.com[/:]([^/]+)/", remote).group(1).lower()
        self.assertEqual(load_settings().get("server.allowed_origins"), [f"https://{owner}.github.io"])


if __name__ == "__main__":
    unittest.main()
