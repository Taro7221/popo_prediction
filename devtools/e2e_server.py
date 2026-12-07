"""T-71：端到端測試用的伺服器（開發工具；NFR-01、D-082）。

- 在指定的工作資料夾建立全新的資料庫，以及固定種子、H0 很大的未訓練模型（38 個特徵，D-121；機率接近 1 → 一律高風險，
  與 TC-000 的測試替身相同）。只用於測試，不是正式模型。
- 聽 127.0.0.1 的隨機埠，用真的時鐘（設定檔 time.timezone）；啟動後印一行 {"port": 埠號}。

用法：python -m devtools.e2e_server <工作資料夾>
"""

import json
import sys
from pathlib import Path

import torch

from app.model.deepsurv import N_NOW_FEATURES, DeepSurv, save_model
from app.server import create_server
from app.storage import Storage

HIGH_RISK_H0 = 5.0  # 測試替身：讓機率接近 1（與 tests/test_risk_api.py 相同）


def main(argv=None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        raise SystemExit("用法：python -m devtools.e2e_server <工作資料夾>")
    workdir = Path(args[0])
    workdir.mkdir(parents=True, exist_ok=True)
    model_dir = workdir / "model"
    torch.manual_seed(0)
    save_model(model_dir, DeepSurv(N_NOW_FEATURES), HIGH_RISK_H0)  # D-121：38 個特徵

    httpd = create_server("127.0.0.1", 0, storage=Storage(workdir / "e2e.db"), model_dir=model_dir)
    print(json.dumps({"port": httpd.server_address[1]}), flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
