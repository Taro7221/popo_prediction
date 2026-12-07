# tasks.md — 任務清單

- 規則（`CLAUDE.md`）：先改文件再改程式；**先寫測試再寫程式**；每完成一個任務：在本檔打勾 → `DEVLOG.md` 記一筆 → `git commit`。
- 「阻塞」欄列出開始前必須先決定的事項（`decisions.md` 待確認）。依 `CLAUDE.md` 規則 2，阻塞未解除前不得自行假設數值。
- 每個開發任務的完成條件：對應的測試檔全部通過（測試案例見 `test-cases.md`）。

---

## 階段一～七：文件（已完成）

- [x] T-01 規格書訪談，產出 `spec-draft.md`
- [x] T-02 定稿 `AI-specification.md`
- [x] T-03 建立 `CLAUDE.md`
- [x] T-04 產出 `AI-specification.req.md`（68 條 REQ、2 條 US）
- [x] T-05 產出 `requirements.md`
- [x] T-06 待釐清事項決策 D-001～D-030
- [x] T-07 產出 `design.md` v1、`prompts/spec-interview.prompt.txt`
- [x] T-08 產出 `test-cases.md` v1
- [x] T-09 彙整待確認事項 `pending-items.md`
- [x] T-10 採用建議方案 D-031～D-068；更新 `requirements.md`
- [x] T-11 更新 `design.md` v2、`test-cases.md` v2；建立 `tasks.md`
- [x] T-12 模擬資料產生方案建議稿 `simulation-plan.md`（待使用者確認 SP-1～SP-7）
- [x] T-13 前端文字、通知圖案候選、食物舉例草稿 `content/`（D-100，待團隊審查）
- [x] T-14 待確認事項的建議方案寫入決策（D-113～D-117）

---

## 階段八：開發環境

| | 任務 | 產出 | 阻塞 |
|---|---|---|---|
| [x] | T-20 建立 Python 環境，安裝 PyTorch CPU；版本記入 DEVLOG | `requirements.txt` | — |
| [x] | T-21 安裝 Node.js／npm，建立 TypeScript ＋ Tailwind 專案與前端測試工具 | `frontend/package.json` 等 | —（DQ-09 已決定，D-072） |
| [x] | T-22 建立專案骨架與 `config/settings.json`（PIN 與 `decisions.md` 中已決定的參數） | 目錄結構（design 第 8 節）；`tests/test_settings.py` | —（DQ-11 已決定，D-073） |
| [x] | T-23 提示詞檔案測試 | `tests/test_prompts.py` | — |

---

## 階段九：後端規則程式（每項：先寫測試 → 實作）

| | 任務 | 測試檔 | 對應案例 | 阻塞 |
|---|---|---|---|---|
| [x] | T-30 R11 資料存取 | `test_storage.py` | TC-R11-01～07、TC-R1-24 | —（D-087；TC-R1-23 為前端畫面，屬 T-60） |
| [x] | T-31 R1 飲食紀錄驗證 | `test_diet_record.py` | TC-R1-01～22、25～26（TC-R1-23 屬 T-60；TC-R1-24 已於 T-30 測試） | —（U＝2,000，D-097；D-099） |
| [x] | T-32 R2 飲水量補值 | `test_water_imputation.py` | TC-R2-01～09 | —（W0＝500，D-097） |
| [x] | T-33 R3 排便日誌驗證 | `test_bowel_log.py` | TC-R3-01～16 | —（D-074） |
| [x] | T-34 R8 回報與標籤 | `test_report_label.py` | TC-R8-01～10、13 | —（D-075） |
| [x] | T-35 R9 每日失禁統計 | `test_incontinence_stats.py` | TC-R9-01～09、TC-000 步驟 10 | —（D-076；期間比較移到 T-43） |
| [x] | T-36 R7 通知排程 | `test_notification.py` | TC-R7-01～10、16～21 | —（D-077；TC-R7-11 移到 T-61） |
| [x] | T-37 R4 機率換算（Breslow） | `test_probability.py` | TC-R4-01～12 | —（D-078） |
| [x] | T-38 R5 模型輸出檢查 | `test_output_check.py` | TC-R5-01～13 | —（D-079） |
| [x] | T-39 R6 風險等級與顯示 | `test_risk_level.py` | TC-R6-01～08 | —（D-090） |
| [x] | T-40 R10 風險計算流程（流程邏輯） | `test_risk_pipeline.py` | TC-R10-01～07、09～10、TC-R1-20～21 | —（D-091；TC-R10-08 移到 T-71） |
| [x] | T-41 R17 模型監控 | `test_monitoring.py` | TC-R17-01～11 | —（D-080） |
| [x] | T-42 R18 後台登入 | `test_admin_auth.py` | TC-R18-01～07、09～13 | —（D-081；TC-R18-08 屬 T-62；TC-R18-06 的 HTTP 層另於 T-44 測試） |
| [x] | T-43 R19 後台資料彙整（彙整規則） | `test_admin_data.py` | TC-R19-03～11（01、02 已於 T-62 測試） | —（D-094；後台 API 在 T-63 接上） |
| [x] | T-44 R20 API 伺服器（骨架） | `test_server.py` | TC-R20-01～14、TC-R18-06（HTTP 層） | —（D-082；各功能的 API 在對應任務加入；NFR-01 整體驗收移到 T-71） |
| [x] | T-45 R10 接線：飲食紀錄與計算紀錄資料表、飲食與風險 API、接上真正的模型 | `test_risk_api.py` | TC-API-01～16 | —（D-091、D-101） |
| [x] | T-46 其他前端 API：建立長者、排便日誌（新增、分頁查看）、按鈕紀錄、通知回報、每日失禁 | `test_app_api.py` | TC-APP-01～13 | —（D-101～D-103） |

---

## 階段十：模型與開發工具（每項：先寫測試 → 實作）

| | 任務 | 測試檔 | 對應案例 | 阻塞 |
|---|---|---|---|---|
| [x] | T-50 R13 模擬資料產生器 | `test_simulate.py` | NFR-03；`simulation-plan.md` S-1～S-6、S-5b、S-5c | —（D-071、D-083、D-084） |
| [x] | T-51 R14 資料切分 | `test_split.py` | TC-R14-01～06 | —（D-085） |
| [x] | T-52 M1 DeepSurv 訓練程式、M2 推論；以訓練集＋驗證集呼叫 R4 估計 H0(30)，測試集不參與（D-078） | `test_train.py` | `simulation-plan.md` S-7、S-8；D-092、D-093 | — |
| [x] | T-56 以正式參數執行 `python -m devtools.train`，產生 `data/simulated/` 與 `data/model/` | — | — | —（D-095；W0 決定後須重訓，D-092） |
| [x] | T-53 R16 評估 | `test_evaluate.py` | TC-R16-01～07 | —（D-086） |
| [x] | T-54 R15 門檻搜尋程式 | `test_threshold_search.py` | TC-R15-01～07 | —（D-088） |
| [x] | T-55 以 T-56 的模型在驗證集執行 R15，產出 `T_high`，寫入 `decisions.md` 與設定檔 `risk.t_high` | `test_select_threshold.py` | — | —（D-096：模型未達標） |

---

## 階段十一：前端與後台畫面（TypeScript ＋ Tailwind）

| | 任務 | 測試 | 對應案例 | 阻塞 |
|---|---|---|---|---|
| [x] | T-60 F1 前端：建立長者、飲食紀錄、排便日誌、查看日誌（分頁）、每日失禁 | `npm test` | TC-R12-01～08、TC-F-01～03、TC-R1-23（TC-R12-09 移到 T-72；TC-F-02 人工確認，D-102） | —（D-100 草稿；審查後只改 `content/`；D-104） |
| [x] | T-61 F1 前端：風險顯示、通知與回報、0／5／10 分鐘計時 | `npm test` | TC-F-04、TC-R7-11～14 | —（D-107 通知定案；D-108 前端規則） |
| [x] | T-62 F2 後台：PIN 登入、四區塊骨架 | `npm test` | TC-R18-08、TC-R19-01～02、TC-F2-01～06 | —（D-089） |
| [x] | T-63 F2 後台：四項內容的資料顯示 | `test_admin_api.py`、`npm test` | D-105 | —（D-105） |

---

## 階段十二：整合與驗收

| | 任務 | 內容 | 阻塞 |
|---|---|---|---|
| [x] | T-70 邊界規則測試 B1～B6 | `tests/test_boundaries.py`（TC-B1～B6） | — |
| [x] | T-71 範例情境整合測試 | TC-000 全流程；NFR-01（瀏覽器可使用 FR-01～FR-07，D-082）；TC-R10-08 | T-31～T-36、T-60、T-61 |
| [x] | T-72 通知文字人工審查 | 兩位組員同意；請不知情的人測試（D-061） | 審查對象（D-061 待確認） |
| [x] | T-73 模型效能驗收（`devtools/acceptance.py`、`test_acceptance.py`） | NFR-04；未達標依 D-042 記錄 | —（**未達標**：測試集 Precision 19.8%、Recall 6.1%） |
| [x] | T-74 計算中斷與伺服器非預期錯誤（`tests/test_interrupted.py`） | D-109；T-71 發現的問題 | — |
| [ ] | T-75 依 D-115 補做 T-72 的不知情受測並留下紀錄（5 位、任何 1 位猜到即不通過） | D-061、D-115 | 找到 5 位符合條件的受測者 |
| [ ] | T-76 文獻查證：Breslow、參考文獻 2～4、補充文獻、《常春月刊》（期末報告前） | D-116、D-117 | 組員以瀏覽器核對原文 |
| [x] | T-77 理論上限分析（`devtools/oracle_bound.py`、`tests/test_oracle_bound.py`） | D-118：真正機率在測試集上的 Precision、Recall 上限；只分析，不改模擬參數與模型 | — |
| [x] | T-78 F1 前端畫面樣式（`frontend/tests/app_style.test.ts`） | D-119：按鈕外觀、目前分頁標示、卡片、顏色對比；只改 F1 | — |
| [x] | T-79 後端：CORS、Authorization 憑證、PIN 不進版本庫、模型檔進版本庫 | D-120；`tests/test_admin_auth.py`、`tests/test_server.py`、`tests/test_deploy.py` 等 | — |
| [x] | T-80 前台、後台部署到 GitHub Pages（`.github/workflows/pages.yml`） | D-120；`npm test`、`tests/test_deploy.py` | T-79 |
| [x] | T-81 「從現在起 30 分鐘」：訓練資料、挑選最近幾餐、模型訓練與驗收 | D-121；`tests/test_recent_meals.py`、`tests/test_nowcast.py` | — |
| [x] | T-82 「從現在起 30 分鐘」：伺服器與規則（每次查詢重算、通知、計算紀錄） | D-121、D-123 | T-81 |
| [x] | T-83 「從現在起 30 分鐘」：畫面與整合測試 | D-121、D-123 | T-82 |
| [x] | T-85 舊的「每一餐」訓練工具加防護（`tests/test_legacy_guard.py`） | D-124 | — |
| [x] | T-84 期末展示的示範模式（`devtools/demo_data.py`、`tests/test_demo.py`、`frontend/tests/admin_demo.test.ts`） | D-125 | T-82、T-83 |

---

## 目前的阻塞清單

| 阻塞 | 影響的任務 | 需要誰 |
|---|---|---|
| ~~審查 `content/` 草稿：食物舉例由另一位組員檢查；通知候選依 D-061 選出一個（D-100）~~ 已完成（D-107、D-111） | T-72 | 團隊 |
| ~~審查用的「不知情的人」（D-061）~~ 審查已完成，人選與人數未提供（D-111） | T-72 | 團隊 |

不受阻塞、可以先開始的任務：T-20、T-23、T-30、T-33～T-38、T-41～T-44、T-50、T-51、T-53、T-62。
