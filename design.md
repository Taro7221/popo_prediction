# design.md — 系統設計（v2）

- 依據：`requirements.md`（FR／NFR／AC）、`decisions.md`（D-001～D-068）、`AI-specification.md`（REQ）。
- 本文件中的數值一律引用 `decisions.md`，不另外寫數字；尚未決定的值標示「**待確認**」並註明出處。
- v2 變更：依 D-031～D-068 更新技術選擇（D-032、D-033、D-059、D-066）、新增模型監控與後台模組（D-065、D-067、D-068），DQ-01～DQ-08 全部已決定（第 9 節）。

---

## 1. 這個系統沒有「生成式 AI」模組

依規格書與決策，**執行中的系統沒有任何部分交給生成式 AI**：

| 依據 | 內容 |
|---|---|
| REQ-6-01 | 「本系統核心模型（DeepSurv）不使用提示詞」 |
| REQ-4-01 | 唯一的 AI 是 DeepSurv，屬於存活分析的神經網路，**不是生成式 AI** |
| D-014、D-015、D-061 | 通知文字是固定的中性文字，由組員人工審查，不是由 AI 產生 |
| D-011、D-012、D-018、D-020、D-021、D-068 | 模擬資料、門檻搜尋、失禁統計、標籤推導、評估、監控，都規定由規則程式執行 |

模組分成三類：

| 類別 | 定義 | 每次結果是否必須一樣 |
|---|---|---|
| **R：規則程式** | 依 `decisions.md` 寫死的規則，沒有任何學習或隨機成分 | **必須一樣**（`CLAUDE.md` 規則 4） |
| **M：機器學習模型** | DeepSurv（訓練與推論） | 推論時關閉隨機成分、訓練時固定隨機種子（D-057）；不另外設驗收條件（D-026） |
| **G：生成式 AI** | 由提示詞驅動的模型 | **本系統沒有**；生成式 AI 只用在開發過程（規格書 6.1） |

---

## 2. 技術選擇

| 項目 | 做法 | 依據 |
|---|---|---|
| 後端語言 | Python | D-059 |
| 網頁伺服器 | Python 標準函式庫 `http.server`；同時提供 API 與編譯後的前端檔案 | D-059、D-066 |
| 資料儲存 | SQLite（`sqlite3`），本機一個 `.db` 檔 | D-022、D-059 |
| DeepSurv | PyTorch（CPU 版）；Cox partial log-likelihood 損失函數自行撰寫 | D-032 |
| DeepSurv 計算位置 | 本機 Python 伺服器 | D-033 |
| 前端與後台畫面 | TypeScript ＋ Tailwind CSS，以 Node.js／npm 編譯成靜態檔案 | D-064、D-066 |
| 後端測試 | Python `unittest` | `CLAUDE.md` 規則 3 |
| 前端測試 | TypeScript 型別檢查（`tsc --noEmit`）與前端單元測試（Vitest） | NFR-07；D-072 |
| 前端編譯 | Vite；前端與後台兩個入口，輸出到 `app/static/` | D-072 |
| 設定值 | `config/settings.json`：集中存放 PIN 與 `decisions.md` 中的參數，程式不寫死數值；每個參數註明出處；未決定的值為 null，讀到即報錯；由 `app/config.py` 讀取 | D-065 限制；D-073；`CLAUDE.md` 規則 2 |

架構：

```
瀏覽器 ── 前端（照顧者／長者）  ─┐
瀏覽器 ── 後台（開發團隊，PIN）─┤── 本機 Python 伺服器 ── SQLite
                                 │      ├─ 規則程式 R1～R19
                                 │      └─ DeepSurv 推論 M2
```

---

## 3. 模組清單

### 3.1 規則程式（R）— 執行中

| 模組 | 檔案 | 職責 | 依據 |
|---|---|---|---|
| R1 飲食紀錄驗證 | `app/rules/diet_record.py` | 一次進食一筆；必填欄位與缺欄標示；等級三選一；飲水量只收整數，≤ 0 擋下、> U（2,000）需確認後才儲存；未來時間擋下；不提供修改刪除 | FR-01；D-001、D-002、D-003、D-035、D-045、D-047、D-048、D-029、D-097、D-099 |
| R2 飲水量補值 | `app/rules/water_imputation.py` | 進食時間往前 N 天（含剛好 N 天前、不含進食時間當下）實際填寫值的平均，不四捨五入；沒有則用 W0；補值另存 | D-004、D-046、D-092、D-097（W0＝500） |
| R3 排便日誌驗證 | `app/rules/bowel_log.py` | 一般紀錄三欄必填、缺欄標示；「未記錄」其他欄位不檢查、照存；Bristol 1～7；未來時間擋下 | FR-02；D-006、D-036、D-048、D-029、D-074 |
| R4 機率換算 | `app/rules/probability.py` | Breslow 估計 H0(30)（訓練集＋驗證集、含第 30 分鐘、截斷算在觀察中）；H0 與 r → 進食時間起 30 分鐘內的機率；exp(r) 溢位時機率＝1 | FR-04；D-010、D-024、D-078 |
| R5 模型輸出檢查 | `app/rules/output_check.py` | 格式、必須包含、不得出現（第 5 節） | FR-04、FR-05；D-009、D-028 |
| R6 風險等級與顯示 | `app/rules/risk_level.py` | ≥ 門檻算較高一級；依實際值判定；T_low ＝ T_high ÷ 2；顯示時一般四捨五入成整數 | FR-05；D-012、D-037、D-038、D-039、D-043 |
| R7 通知排程 | `app/rules/notification.py` | 只有高風險才發；第 0／5／10 分鐘；再提醒須早於「進食時間＋30 分鐘」；按任何按鈕（含主動關閉）就停止；按鈕時間 ≤ 排定時間即取消；第 0～10 分鐘（含）為進行中，期間沿用原通知 | FR-06；D-016、D-027、D-051、D-077 |
| R8 回報與標籤 | `app/rules/report_label.py` | 六選一；推導標籤；一則通知只能回報一次、沒有期限；未回報的不用於訓練評估；沿用通知的餐次採同一回報 | FR-07；D-020、D-052、D-075 |
| R9 每日失禁統計 | `app/rules/incontinence_stats.py` | 回報「沒去—有排便」（依第一次通知時間）＋日誌「失禁＝是」（依排便時間；「未記錄」且時間留空依送出時間）；一天依 Asia/Taipei（`tzdata`）；期間比較留給 T-43 | FR-10；D-017、D-018、D-040、D-050、D-058、D-076 |
| R10 風險計算流程 | `app/rules/risk_pipeline.py` | **D-121／D-123 起：`assess_now` 每次查詢以「現在」為時窗起點重算（R21 挑最近 3 餐），失敗可隨時重算；以下為原本的每餐流程（保留但伺服器不再使用）：**新增飲食紀錄後計算一次；補登時已達進食後 30 分鐘（含剛好 30 分鐘）不計算不通知；失敗可重算，最多 3 次，時窗結束後不再重算；重算時窗仍從進食時間起算；模型、H0、T_high、時鐘由呼叫端傳入 | FR-04；D-008、D-009、D-028、D-049、D-053、D-091 |
| R11 資料存取 | `app/storage.py` | SQLite（`data/popo.db`，不進版本庫）；只能新增與查詢（程式與觸發器兩層）；只允許一位長者；一則通知只能回報一次；長者只存編號、稱呼、建立時間；飲食紀錄（補值另存）與每次計算的紀錄 | D-022、D-029、D-055、D-059、D-075、D-087、D-101 |
| R17 模型監控 | `app/rules/monitoring.py` | 以第一次通知時間排序，取最近 20 次有回報的通知計算 Precision；不足顯示「資料不足」；低於 50% 標註；只回傳數值，百分比文字由後台產生；上次計算後跨過 00:00 就重新計算（含開機補算） | FR-11；D-067、D-068、D-080、REQ-5-12 |
| R18 後台登入 | `app/admin_auth.py` | 比對 `config/settings.json` 中的 PIN（完全一致）；正確時發隨機憑證，存在記憶體、不設期限；輸錯不鎖定；前端不需登入 | FR-12；D-065、D-081 |
| R19 後台資料彙整 | `app/admin_data.py` | 產生後台四項內容（去識別化）；每日失禁趨勢以長者建立日為第 1 天，基準期 1～14 天、追蹤期 15～28 天，兩期都滿才算減少比例（≥ 30% 達標）；計算狀況依 R10 結果統計；不輸出 D-067 排除的項目 | FR-12；D-065、D-067、D-094、REQ-6-06 |
| R20 API 伺服器（飲食與風險 API 見 D-101） | `app/server.py` | 只聽 127.0.0.1:8000（設定檔）；提供前端（`/`）、後台（`/admin/`）與編譯後的靜態檔案，不得讀取 `app/static/` 以外的檔案；API 在 `/api/`、後台 API 在 `/api/admin/` 需通過 R18（HttpOnly Cookie）；回應一律 JSON | FR-01～FR-12；D-059、D-082 |

### 3.2 規則程式（R）— 只在開發階段執行

| 模組 | 檔案 | 職責 | 依據 |
|---|---|---|---|
| R13 模擬資料產生器 | `devtools/simulate.py` | 直接產生「進食時間→排便時間」配對；長期趨勢依 Balk et al.；餐後時間分布自訂；包含飲水量留空的資料；參數讀自設定檔 | NFR-03；D-011、D-034、D-062（參數待確認） |
| R14 資料切分 | `devtools/split.py` | 每位長者的餐次依時間切分 70／15／15，訓練、驗證各自無條件捨去、餘數給測試；同一時間點整組放到較早的集合 | D-021、D-044、D-056、D-085 |
| R15 門檻搜尋 | `devtools/threshold_search.py` | 候選門檻＝驗證集每個不同的機率值；同時符合選 Recall 最高；只達 Precision 選 Recall 最高；都不到 Precision 70% 選 Precision 最高並記 DEVLOG；平手依 D-088；T_low＝T_high × 0.5 | D-012、D-041、D-042、D-043、D-088 |
| R16 評估 | `devtools/evaluate.py` | 以餐次計算 Recall、Precision；沒有高風險判定、或沒有真的排便的餐次，都視為未達標；只回傳數值 | NFR-04；D-021、D-056、D-086 |

### 3.3 機器學習模型（M）

| 模組 | 檔案 | 職責 | 依據 |
|---|---|---|---|
| M1 DeepSurv 訓練 | `devtools/train.py` | PyTorch CPU；Cox partial log-likelihood（Breslow 處理同時間點）；SGD（lr 0.01、momentum 0.9、整批）；固定隨機種子；最多 1000 epoch，驗證 loss 連續 K 個 epoch 沒下降就停止並還原最佳權重（K 待確認）；訓練時觀察時間在 30 分鐘截斷（D-093）；H0 用訓練＋驗證集；需要 W0 的餐次先排除；資料存 `data/simulated/`、模型存 `data/model/` | REQ-4-01；D-032、D-057、D-062、D-078、D-092、D-093 |
| M2 DeepSurv 推論 | `app/model/deepsurv.py` | 12 個特徵（三類等級 one-hot、飲水量 ÷ 1000、進食時間 sin／cos）；1 層 16 個神經元、ReLU；輸出相對風險評分；`model.eval()` | FR-04；D-033、D-057、D-092 |

### 3.4 前端與後台畫面（TypeScript ＋ Tailwind）

| 模組 | 目錄 | 職責 | 依據 |
|---|---|---|---|
| F1 前端（照顧者／長者） | `frontend/app/` | 新增飲食紀錄、新增排便日誌、查看排便日誌（最新在上、每頁 10 筆）與每日失禁次數、風險顯示、通知與回報；0／5／10 分鐘計時；所有文字 ≥ 24px；繁體中文；不提供通往後台的入口 | FR-01～FR-07、FR-10、AC-FR-12.3；D-007、D-013、D-025、D-054 |
| F2 後台（開發團隊） | `frontend/admin/` | PIN 登入（前端不檢查、不保存 PIN）；顯示模型效能、每日失禁趨勢、計算狀況、模型監控（資料顯示於 T-63）；不適用 D-013 的 24px | FR-11、FR-12；D-065、D-067、D-089 |

前端只負責顯示與收集輸入；**所有規則判斷都在後端 R 模組**，前端不重複實作規則，以免兩邊不一致。唯一例外是再提醒的計時，前端依後端給的排定時間顯示。

### 3.5 生成式 AI（G）

無。

---

## 4. 資料流與邊界

### 4.1 執行中的資料流（單向）

```
照顧者輸入（F1）
   │
   ▼
R1 驗證 ──► R11 儲存（原始輸入，不得修改）
   │
   ▼
R2 補值（另存一欄，不覆蓋原始輸入）
   │
   ▼
R10 觸發計算 ──► M2 DeepSurv ──► 相對風險評分（單一數字）
                                       │
                                       ▼
                               R4 機率換算（Breslow）
                                       │
                                       ▼
                               R5 輸出檢查 ──不通過──►「目前無法計算」＋重新計算（最多 3 次）
                                       │通過
                                       ▼
                               R6 等級 ──► R7 通知 ──► F1 畫面
回報（F1）──► R8 標籤 ──► R9 統計、R17 監控 ──► R19 去識別化 ──► F2 後台
```

### 4.2 邊界規則

| # | 規則 | 怎麼落實 |
|---|---|---|
| B1 | 資料只能從規則程式流向模型 | M2 只接受 R10 傳入的特徵，回傳一個數字；M2 沒有資料庫連線，也不呼叫任何 R 模組 |
| B2 | 模型輸出不得改動規則程式的結果與原始輸入 | R11 只能新增（D-029）；R2 補值另存；M2 的輸出只送進 R4 |
| B3 | 模型輸出要先檢查才能顯示 | 一律經過 R5 |
| B4 | 必須一樣的部分只由規則程式產生 | 門檻、通知時間、標籤、統計、監控都在 R 模組 |
| B5 | 前端不實作規則 | F1、F2 只呼叫 R20 的 API |
| B6 | 後台只看去識別化資料 | F2 只能取得 R19 的輸出；R19 不輸出任何可辨識個人的欄位 |

### 4.3 未來如果要加入生成式 AI（目前不實作）

1. 放在獨立的 `app/genai/`，只能讀取 R 模組的輸出，不能寫入資料庫或改動 R 模組的結果。
2. 輸出要經過格式、必須包含、不得出現三項檢查才能顯示。
3. 提示詞取自規格書原文，存成 `prompts/` 底下的獨立檔案。
4. 加入前先更新規格書與 `decisions.md`。

---

## 5. 模型輸出檢查（R5）

| 檢查 | 內容 | 依據 |
|---|---|---|
| 格式 | 相對風險評分是有限的數字；機率介於 0 與 1 之間 | FR-04 |
| 必須包含 | 機率、起算時間（進食時間）；風險等級由 R6 產生，「機率與等級同時顯示」由 R6 負責 | REQ-3-14；D-024；D-079 |
| 不得出現 | 超過最長等待時間的結果（每次計算各自計時，重算從按下時算起）；失敗後沿用的舊結果 | D-009、D-028；D-079 |

不通過時：顯示「目前無法計算」，不顯示機率、不發通知，提供「重新計算」按鈕；3 次都失敗就顯示「請改用原本的照顧方式」（D-053）。

顯示規則（R6）：等級依實際值判定（D-038）；顯示的整數用一般四捨五入，不使用 Python 內建 `round()`（D-039）；顯示前以最短十進位表示轉成 `decimal.Decimal` 再進位（D-090）。

---

## 6. 提示詞檔案

| 檔案 | 內容 | 用途 |
|---|---|---|
| `prompts/spec-interview.prompt.txt` | 規格書附錄 A 原文（逐字） | 開發過程中的規格書訪談 |

之後每次用 AI 協助開發，提示詞都存進 `prompts/`（D-062，C-12）。執行中的系統不讀取任何提示詞。

---

## 7. 模型失敗時，使用者怎麼完成工作

| 失敗情況 | 系統行為 | 使用者還能做什麼 | 依據 |
|---|---|---|---|
| 還沒有飲食紀錄 | 顯示說明文字（內容待確認） | 記錄飲食 | D-028、D-062 |
| 計算失敗或逾時 | 「目前無法計算」，不發通知 | 按「重新計算」（最多 3 次）；記錄、查看、統計照常運作 | D-028、D-053 |
| 重算 3 次都失敗 | 「請改用原本的照顧方式」 | 依原本方式照顧；記錄功能照常 | D-053、REQ-5-11 |
| 補登超過 30 分鐘 | 儲存，不計算、不通知 | 紀錄仍保留 | D-049 |
| 模型漏報 | 不會有通知 | 長者有便意時自行如廁；失禁記在日誌 | REQ-5-10、D-018 |
| 整個網頁無法使用 | — | 回到原本的照顧方式 | REQ-5-11 |
| 後台無法使用 | 不影響前端 | 照顧者與長者照常使用 | D-065（前後台分開） |

---

## 8. 目錄結構

```
.
├── AI-specification.md                      # 原始規格（唯讀）
├── requirements.md / decisions.md / design.md / test-cases.md / tasks.md / DEVLOG.md
├── config/settings.json                     # PIN 與 decisions.md 中的參數（D-073）
├── prompts/spec-interview.prompt.txt
├── app/
│   ├── config.py                            # 讀取 config/settings.json（D-073）
│   ├── server.py                            # R20
│   ├── storage.py                           # R11
│   ├── admin_auth.py、admin_data.py         # R18、R19
│   ├── rules/                               # R1～R10、R17
│   ├── model/deepsurv.py                    # M2
│   └── static/                              # 前端編譯結果（由 npm 產生，不手動修改）
├── frontend/
│   ├── app/                                 # F1（TypeScript）
│   ├── admin/                               # F2（TypeScript）
│   └── package.json、tsconfig.json、tailwind 設定
├── devtools/                                # R13～R16、M1
└── tests/                                   # Python unittest
```

---

## 9. 設計待確認事項

### 9.1 已決定
| # | 問題 | 決策 |
|---|---|---|
| DQ-01 | 網頁伺服器 | D-059 |
| DQ-02 | 本機儲存 | D-059 |
| DQ-03 | DeepSurv 函式庫 | D-032 |
| DQ-04 | DeepSurv 計算位置 | D-033 |
| DQ-05 | 訓練資料的時間來源 | D-034 |
| DQ-06 | 沿用通知餐次的標籤 | D-052 |
| DQ-07 | 推論可重現性 | D-057 |
| DQ-08 | 飲水量填 0 | D-035 |
| DQ-09 | 前端單元測試工具 | D-072（Vitest） |
| DQ-11 | PIN 與參數的存放位置 | D-073 |
| DQ-10 | 機率計算與四捨五入的數值型別 | D-090（以最短十進位表示轉成 `Decimal`） |

### 9.2 新增（設計提案，需使用者確認）
目前沒有待確認的設計提案。

---

## 10. 需求 → 模組 → 測試檔對照表

| 需求 | 模組 | 測試檔 |
|---|---|---|
| FR-01 新增飲食紀錄 | R1、R11、R20、F1 | `tests/test_diet_record.py` |
| FR-01（飲水量補值） | R2 | `tests/test_water_imputation.py` |
| FR-02 新增排便日誌 | R3、R11、R20、F1 | `tests/test_bowel_log.py` |
| FR-03 查看排便日誌 | R11、R20、F1 | `tests/test_bowel_log_view.py` |
| FR-04 排便機率計算 | R10、M2、R4、R5 | `tests/test_risk_pipeline.py`、`tests/test_probability.py`、`tests/test_output_check.py` |
| FR-05 風險顯示 | R6、F1 | `tests/test_risk_level.py`、`frontend/tests/risk_display.test.ts` |
| FR-06 高風險通知與再提醒 | R7、F1 | `tests/test_notification.py`、`frontend/tests/reminder.test.ts` |
| FR-07 通知結果回報 | R8、R11 | `tests/test_report_label.py` |
| FR-08 個人化微調 | MVP 外 | — |
| FR-09 前端登入與權限 | MVP 外（後台 PIN 為例外，見 FR-12） | — |
| FR-10 每日失禁次數統計 | R9、F1 | `tests/test_incontinence_stats.py` |
| FR-11 模型監控 | R17、F2 | `tests/test_monitoring.py` |
| FR-12 後台監測畫面 | R18、R19、R20、F2 | `tests/test_admin_auth.py`、`tests/test_admin_data.py` |
| NFR-01 網頁平台 | R20、F1、F2 | `tests/test_server.py` |
| NFR-02 一對一照護 | R11 | `tests/test_storage.py` |
| NFR-03 只使用模擬資料 | R13、M1 | `tests/test_simulate.py` |
| NFR-04 模型效能 | R14、R15、R16、M1 | `tests/test_split.py`、`tests/test_threshold_search.py`、`tests/test_evaluate.py` |
| NFR-05 最終由人決定 | F1 | `frontend/tests/no_blocking.test.ts` |
| NFR-06 資料存放位置 | R11 | `tests/test_storage.py` |
| NFR-07 前端技術 | F1、F2 | `npm run typecheck`、`npm test` |
| 介面語言（D-025）、字體（D-013） | F1、F2 | `frontend/tests/ui_rules.test.ts` |
| 邊界規則 B1～B6 | 全部 | `tests/test_boundaries.py` |
| 提示詞檔案 | `prompts/` | `tests/test_prompts.py` |
