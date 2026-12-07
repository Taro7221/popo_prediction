"""T-85：舊的「每一餐」訓練工具不得覆寫現用模型（D-124）。

介面（本測試同時定義）：
- devtools.train.run(patience=None, model_dir=None)
- devtools.select_threshold.run(model_dir=None)
- devtools.acceptance.run(model_dir=None, t_high=None)
  model_dir 沒有指定、或就是設定檔 storage.model_dir 時 ValueError（訊息含 D-124），不寫入任何檔案；
  acceptance 的 t_high 沒有指定時也 ValueError。
"""

import hashlib
import unittest
from pathlib import Path

from app.config import load_settings
from devtools import acceptance, select_threshold, train

ROOT = Path(__file__).resolve().parent.parent
MODEL_DIR = ROOT / load_settings().get("storage.model_dir")


def snapshot():
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(MODEL_DIR.iterdir()) if p.is_file()}


class TestGuard(unittest.TestCase):
    def setUp(self):
        self.before = snapshot()

    def tearDown(self):
        self.assertEqual(snapshot(), self.before)  # 現用模型沒有被動到

    def assertRefused(self, call):
        with self.assertRaises(ValueError) as ctx:
            call()
        self.assertIn("D-124", str(ctx.exception))

    def test_train_requires_another_folder(self):
        self.assertRefused(lambda: train.run())
        self.assertRefused(lambda: train.run(model_dir=MODEL_DIR))
        self.assertRefused(lambda: train.run(model_dir=load_settings().get("storage.model_dir")))

    def test_select_threshold_requires_another_folder(self):
        self.assertRefused(lambda: select_threshold.run())
        self.assertRefused(lambda: select_threshold.run(model_dir=MODEL_DIR))

    def test_acceptance_requires_another_folder_and_threshold(self):
        self.assertRefused(lambda: acceptance.run())
        self.assertRefused(lambda: acceptance.run(model_dir=MODEL_DIR, t_high=0.15))
        self.assertRefused(lambda: acceptance.run(model_dir=ROOT / "nowhere", t_high=None))


if __name__ == "__main__":
    unittest.main()
