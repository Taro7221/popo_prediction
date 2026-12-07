# DEVLOG.md — 開發日誌

## 2026-11-23｜階段一：規格書與需求文件

### 使用者請我做的事
1. 依團隊簡報（PDF）擔任訪談者，依八個章節一次問一題，整理成 `spec-draft.md`；不得代答或自行補上數字、門檻、文獻、臨床內容，答不出的記成「待確認」。
2. 將 `spec-draft.md` 定稿為 `AI-specification.md`，文末附「待確認事項」，不得更動已確認內容。
3. 建立 `CLAUDE.md`，寫入六條專案工作規則。
4. 將 `AI-specification.md` 加上 [REQ-章節-序號] 與 [US-xx] 編號，不得增刪或改寫內容，並回報 REQ 數量。
5. 列出所有 REQ 編號與第一句話。
6. 檢查 3.3、4.3、6.1 三節的完整性。
7. 依 `AI-specification.md` 產出 `requirements.md`（FR 標註出處、Given/When/Then 驗收條件、區分 MVP 內外、待釐清事項不得假設數值）。
8. 檢查 `requirements.md`：US 是否都有對應 FR、是否有無法檢查的字眼、是否偷偷出現門檻數字。
9. 記錄本階段開發日誌並存檔。

### 我產出的東西
| 檔案 | 內容 |
|---|---|
| `spec-draft.md` | 訪談後整理的規格草稿 |
| `AI-specification.md` | 定稿規格書 v1.0；待確認事項 22 項，移到檔案最後 |
| `CLAUDE.md` | 專案工作規則 6 條 |
| `AI-specification.req.md` | 加編號版本：68 條 REQ、2 條 US。因 `CLAUDE.md` 規則 1 禁止修改原檔，另存新檔 |
| `scripts/tag_req.py` | 產生 `AI-specification.req.md` 的規則程式；並以程式驗證去除編號後與原檔逐字相同 |
| `requirements.md` | MVP 內 FR-01～FR-07（31 條 AC）、MVP 外 FR-08～FR-11、NFR-01～NFR-06、待釐清事項 Q-01～Q-20、REQ 追溯表（68 條 REQ 全數對應） |
| `DEVLOG.md` | 本日誌 |

### 使用者做的修改與決定
- 訪談中的所有規格內容由使用者回答；我只整理，沒有代答。
- 決定 Balk et al. (2026) 與系統的四項落差「先列成限制，之後再補文獻」。
- 確認「全球 7%、台灣 2.2%」都出自台灣尿失禁防治協會。
- 指定加編號格式 [REQ-章節-序號]、[US-01]。
- 使用者沒有直接修改任何檔案。

### 檢查結果與發現的問題
- 使用者詢問的 3.3「資料品質規則 4 條」、4.3「任務限制 6 條」、6.1「System Prompt」，規格書中都不存在；實際內容分別是「通知結果回報」、「訓練資料（4 項）」、「開發過程中的 AI 使用」。已請使用者確認是否另有範本，尚未回覆。
- 使用者詢問「四個使用者故事」，但規格書只有 US-01、US-02，兩者都已對應到 FR。
- `requirements.md` 沒有「適當／合理」等字眼，所有數字都可追溯到 REQ；但發現三個問題：
  1. AC-FR-04.1「即時計算」沒有定義，無法驗收。
  2. AC-FR-06.3 只檢查「排便」一詞，但規格寫的是「排便**等**字眼」。
  3. AC-FR-04.3（同一輸入重算結果相同）是我自行加入的，規格書中沒有。

### 尚未處理
- 上述三個問題要不要修正，等使用者決定（建議做法：刪除 AC-FR-04.3，並新增兩項待釐清事項）。
- `decisions.md`、`tasks.md` 尚未建立。

## 2026-11-23｜階段二：待釐清事項決策

### 使用者請我做的事
- 依 `requirements.md` 的待釐清事項一題一題提問，每題說明為什麼需要決定、有哪些選項、各有什麼影響。
- 用六種常見缺口（名詞沒定義、數字沒寫、例外沒寫、依據沒寫、失敗沒寫、誰決定沒寫）檢查是否有漏掉的題目。
- 把決定寫進 `decisions.md`（D-001 起），註明理由與已知限制；不可以替使用者回答。

### 我產出的東西
- `requirements.md`：依六種缺口補上 Q-21～Q-29，待釐清事項共 29 題。
- `decisions.md`：D-001～D-030，共 30 筆決策；決策中仍待確認的項目 21 項；新發現的缺口 N-1～N-3。

### 使用者做的修改與決定
- 29 題全部由使用者選擇選項；具體數值只有一項由使用者提供：D-009「即時＝最長 2 分鐘」。
- 範圍變更：FR-10 每日失禁統計改為 MVP 內（D-017）；FR-11 模型監控維持在 MVP 外（D-019）。
- 刪除 AC-FR-04.3（D-026）。
- 規格例外：MVP 資料存在本機，和 REQ-6-04（雲端）不一致（D-022）。
- 使用者沒有另外說明每項決策的理由，所以 `decisions.md` 的理由欄是照實註明，並附上提問時所列的選項影響。

### 尚未處理
- `requirements.md` 還沒依決策更新，例如刪除 AC-FR-04.3、把 FR-10 移入 MVP、在 AC 中填入決定的值。
- 21 項決策內待確認事項，以及 N-1～N-3 三個新缺口。
- `tasks.md` 尚未建立。

## 2026-11-23｜階段三：系統設計

### 使用者請我做的事
- 依 `requirements.md` 與 `decisions.md` 產出 `design.md`：區分「每次結果都必須一樣」和「交給生成式 AI」的模組；資料只能從規則程式流向 AI；AI 輸出要先檢查；提示詞用規格書原文存成獨立檔案；說明 AI 失敗時的備援；技術越簡單越好（只有 Python）；附需求→模組→測試檔對照表。

### 我產出的東西
- `design.md`：規則程式 R1～R16、機器學習模型 M1～M2；邊界規則 B1～B4；輸出檢查；失敗備援；目錄結構；設計待確認事項 DQ-01～DQ-08；需求→模組→測試檔對照表。
- `prompts/spec-interview.prompt.txt`：用程式從規格書附錄 A 逐字擷取。

### 使用者做的修改與決定
- 本階段沒有新的決定。

### 重要發現
- 依 REQ-6-01、D-014、D-015，執行中的系統**沒有生成式 AI 模組**。唯一的 AI 是 DeepSurv（非生成式）。設計對 DeepSurv 套用單向資料流、輸出檢查與失敗備援；生成式 AI 只訂出未來加入時要遵守的邊界，不實作。
- 規格書唯一的提示詞原文是附錄 A，屬於開發用途。
- DeepSurv 一定要另外安裝神經網路函式庫，無法只靠 Python 標準函式庫完成（DQ-03）。
- D-005 對飲水量填 0 的處理前後矛盾（DQ-08）。

### 尚未處理
- DQ-01～DQ-08 待使用者確認。
- 上一階段詢問「決策要如何寫回 `requirements.md`」（A：不動／B：只改成引用 D 編號），使用者尚未回覆；`requirements.md` 目前仍寫「見 Q-xx」。
- `tasks.md` 尚未建立。

## 2026-11-23｜階段四：測試案例

### 使用者請我做的事
- 依 `requirements.md` 與 `decisions.md` 產出 `test-cases.md`：第一個案例用規格書範例情境並列出人工推算；每條規則都有一般、邊界、差一點三種案例（沒有數字的規則用沒填、只填一半、同時符合多項）；包含資料缺漏、資料異常、AI 失敗、使用者不採用 AI 內容；列出 AI 產生文字可以自動檢查的性質；每個案例都有編號與預期結果。

### 我產出的東西
- `test-cases.md`：TC-000（阿公午餐的範例情境，11 個人工推算步驟），以及各模組的測試案例；測試待確認事項 TQ-01～TQ-15。
- 用程式核對了人工推算的數值（1 − e^(−0.2)、Precision／Recall 的比例）。

### 使用者做的修改與決定
- 本階段沒有新的決定。

### 重要說明
- 規格書沒有附數值的範例情境，所以 TC-000 用 US-01／US-02 與規格書 5.1 的主要流程；時間與飲水量是測試用的範例資料，高風險結果以測試替身固定（因為 `T_high` 尚未決定）。
- 系統沒有生成式 AI，所以「AI 產生的文字」改為檢查 DeepSurv 輸出的顯示內容；通知文字的禁用字詞依 D-015 無法自動檢查。

### 尚未處理
- TQ-01～TQ-15、design DQ-01～DQ-08、decisions 內的待確認項目。
- `requirements.md` 寫回方式（A／B）仍待使用者回覆。
- `tasks.md` 尚未建立。

## 2026-11-30｜階段五：待確認事項彙整與建議方案

### 使用者請我做的事
- 列出所有待確認事項，並提供可行性較高的方案參考。

### 我產出的東西
- `pending-items.md`：合併 decisions、DQ、TQ、規格書待確認事項，共 53 項；分成 A 擋住開發（14 項）、B 功能細節（20 項）、C 需要團隊提供內容（13 項）、D 可延後到正式版（6 項）；A、B 每項都附建議方案、理由與其他選項。

### 使用者做的修改與決定
- 本階段沒有新的決定。建議方案尚未寫入 `decisions.md`。

### 尚未處理
- 使用者確認建議方案後，寫入 `decisions.md`（D-031 起）。

## 2026-11-30｜階段六：採用建議方案

### 使用者請我做的事
- `pending-items.md` 的建議方案「全部採用」。
- 新增指示：為了更好的 UI／UX，前端介面與後台監測畫面可使用 JavaScript、TypeScript、CSS、Tailwind 等前端技術。

### 我產出的東西
- `decisions.md`：新增 D-031～D-064（34 筆），更新「決策中仍待確認的項目」為 13 項。
- `requirements.md`：依 D-031 改為只引用 D 編號；刪除 AC-FR-04.3；FR-10 移入 MVP 並補上 AC-FR-10.1～10.3；AC-FR-06.3 改為人工審查；新增 NFR-07、Q-30；待釐清事項表加上「決策」欄。
- `scripts/add_decisions_031.py`、`scripts/apply_decisions_to_requirements.py`：產生上述修改的程式。

### 使用者做的修改與決定
- 採用 A-01～A-14、B-01～B-20、C 組做法、D 組延後項目、DQ-01／DQ-02。
- D-064：前端可使用 JS／TS／CSS／Tailwind（修正原本「只有 Python」的前提）。

### 尚未處理
- D-064 待確認：TypeScript／Tailwind 的編譯工具；後台監測畫面的內容、使用者、是否在 MVP 內（可能和 D-019、FR-09 衝突）。
- `design.md`、`test-cases.md` 尚未依 D-031～D-064 更新（DQ、TQ 的預期結果）。
- `tasks.md` 尚未建立。

## 2026-11-30｜階段七：後台監測畫面與前端工具

### 使用者請我做的事
- 決定後台與前端分開、PIN 0000 登入、給開發團隊、資料去識別化、放入 MVP；前端工具選 B（Node.js＋TypeScript＋Tailwind）。
- 選擇後台顯示內容第 1、3、5、6 項；採用模型監控參數建議。

### 我產出的東西
- `decisions.md`：D-065（後台）、D-066（前端工具）、D-067（後台內容；模型監控改為 MVP 內，修正 D-019）、D-068（監控參數：最近 20 次、每天 00:00、不足顯示「資料不足」）。
- `requirements.md`：FR-11 移入 MVP 並補 AC-FR-11.1～11.3；新增 FR-12 後台監測畫面 AC-FR-12.1～12.5；更新 NFR-07、Q-30。

### 使用者做的修改與決定
- 如上；D-068 採用 Claude 建議（自訂、無依據）。

### 尚未處理
- `design.md`、`test-cases.md` 依 D-031～D-068 更新。
- `decisions.md` 尚有 11 項待確認（多為團隊需提供的內容與正式版項目）。
- `tasks.md` 尚未建立。

## 2026-11-30｜階段七之二：更新設計與測試、建立任務清單（T-11）

### 使用者請我做的事
- 依 D-031～D-068 更新 `design.md`、`test-cases.md`，並建立 `tasks.md`。

### 我產出的東西
- `design.md` v2：技術選擇改為 Python 後端＋TypeScript／Tailwind 前端；新增 R17 模型監控、R18 後台登入、R19 後台資料、R20 API、F1 前端、F2 後台；新增邊界規則 B5（前端不實作規則）、B6（後台只看去識別化資料）；DQ-01～08 標示已決定；新增設計提案 DQ-09～DQ-11。
- `test-cases.md` v2：38 個案例的預期結果改為引用決策；新增模型監控、後台登入、後台內容、前端技術案例（共 159 個案例）；TQ-01～15 已決定，新增 TQ-16。
- `tasks.md`：T-01～T-11 已完成；開發任務 T-20～T-73，標示阻塞事項與可以先開始的任務。
- `scripts/update_test_cases_v2.py`：產生 test-cases v2 修改的程式。

### 使用者做的修改與決定
- 本階段沒有新的決定。

### 發現與修正
- TC-R6-06 原本寫「0.695×100＝69.49999…」，用 Python 實測其實是 69.5；已改為說明 0.695 實際存成略小於 0.695 的浮點數，所以要用 `decimal` 處理進位。
- 新缺口 TQ-16：補登時剛好在進食後 30 分鐘，D-049 只規定「超過」30 分鐘的情況。

### 尚未處理
- 設計提案 DQ-09～DQ-11、TQ-16 待使用者確認。
- 最大阻塞：模擬資料參數（C-04），影響整條模型路線。

## 2026-11-30｜T-12：模擬資料產生方案建議稿

### 使用者請我做的事
- 制定可行性較高的方案，說明如何產生模擬資料、資料量要多少。

### 我產出的東西
- `simulation-plan.md`：「平日基準＋餐後反應」的分鐘級模擬；產生流程 7 步；DeepSurv 訓練資料格式；參數表（區分〔文獻〕與〔自訂〕）；資料量估算（±5 個百分點精確度下測試集約需 283 個陽性餐次，建議 70 位 × 60 天 ≈ 21,000 餐）；檢查項目 S-1～S-8；待確認 SP-1～SP-7。
- 以網路搜尋查找餐後結腸反應的時間與油脂、咖啡的影響；三項文獻標示「原始文獻待查證」。
- 用 Python 計算樣本數公式。

### 使用者做的修改與決定
- 本階段沒有新的決定；方案為建議稿，尚未寫入 `decisions.md`。

### 尚未處理
- SP-1～SP-7 待使用者確認；確認後寫入 `decisions.md`，解除 C-04 阻塞。

## 2026-11-30｜T-12 補充：飲水效應與模擬方案定案

### 使用者請我做的事
- 提供兩段飲水與排便的說法（吳德強醫師的早晨飲水建議；長期飲水不足會延後排便、每日建議 1,500～2,000 c.c.）。
- 選擇早晨飲水效應選項 A；採用飲水效應細節 1～6 與 SP-1～SP-7；提供兩段說法的出處。

### 我產出的東西
- `decisions.md`：D-069（早晨飲水效應）、D-070（長期飲水不足效應）、D-071（模擬方案定案）。
- `simulation-plan.md`：改為定案版，加入三項專家意見參數、S-5b、S-5c，更新 S-7。
- `tasks.md`：T-50 阻塞解除。
- 用 WebFetch 查證第一段報導：郭庚儒（2014-10-21），〈起床大口飲水　擺脫便祕小訣竅〉，健康醫療網。

### 使用者做的修改與決定
- 如上。

### 尚未處理
- 《常春月刊》的篇名與日期；W0 換算用的「每日餐次」；各效應強度的實際數值（試跑後調整）。

## 2026-11-30｜T-20：建立 Python 環境

### 使用者請我做的事
- 建立 Python 虛擬環境，安裝 PyTorch CPU 版，產生 `requirements.txt`，把 Python 與 PyTorch 版本記進 DEVLOG。

### 我產出的東西
- 虛擬環境 `.venv/`（不放進版本庫，已加入 `.gitignore`，同時加入 `__pycache__/`）。
- `requirements.txt`：`pip freeze` 的固定版本，加上 PyTorch CPU 版的套件來源（`--extra-index-url https://download.pytorch.org/whl/cpu`）。

| 項目 | 版本 |
|---|---|
| Python | 3.13.5（64 位元，Windows） |
| PyTorch | 2.15.0+cpu（`torch.cuda.is_available()` ＝ False） |
| pip | 26.3 |

- 驗證：`import torch` 成功，簡單的張量運算結果正確；`pip install -r requirements.txt --dry-run` 可以解析全部套件。

### 使用者做的修改與決定
- 無。

### 尚未處理
- 匯入 PyTorch 時出現警告「Failed to initialize NumPy」：沒有安裝 NumPy。目前設計（D-032、D-059）沒有用到 NumPy，所以沒有安裝；之後如果需要，再另外決定。

## 2026-11-30｜T-21：建立前端專案（TypeScript ＋ Tailwind）

### 使用者請我做的事
- 安裝 Node.js／npm，建立 TypeScript ＋ Tailwind 專案與前端測試工具。

### 使用者做的修改與決定
- DQ-09：前端單元測試工具採用 **Vitest**；編譯工具採用 **Vite**。寫入 `decisions.md` D-072，並更新 `design.md`（第 2 節、第 9 節）。

### 我產出的東西
- Node.js v22.15.0、npm 10.9.2 原本已安裝，沒有重新安裝。
- `frontend/package.json`：三個指令 `npm run typecheck`（`tsc --noEmit`）、`npm test`（`vitest run`）、`npm run build`（`vite build`）。開發用套件都鎖定確切版本：

| 套件 | 版本 |
|---|---|
| typescript | 7.0.2 |
| vite | 8.4.0 |
| vitest | 5.1.2 |
| jsdom | 29.1.1 |
| tailwindcss、@tailwindcss/vite | 4.3.5 |
| @types/node | 22（配合 Node.js 22） |

- `frontend/vite.config.ts`：前端 `frontend/app/` 與後台 `frontend/admin/` 兩個入口（D-065），輸出到 `app/static/`；測試環境使用 jsdom。
- `frontend/tsconfig.json`：strict 模式。
- `frontend/app/`、`frontend/admin/`：空白頁面骨架（`index.html` 語言設為繁體中文，`style.css` 載入 Tailwind，`main.ts` 留空）。畫面內容留給 T-60～T-62。
- `frontend/tests/setup.test.ts`（先寫測試，確認失敗後才寫設定檔）：輸出位置、兩個入口、頁面語言、Tailwind 載入、jsdom 可用，共 7 項。
- `.gitignore`：加入 `frontend/node_modules/` 與 `app/static/`（編譯結果，由 npm 產生）。

### 驗證
- `npm run typecheck`：沒有型別錯誤（TC-F-01）。
- `npm test`：7 項全部通過。
- `npm run build`：產生 `app/static/app/index.html`、`app/static/admin/index.html` 與 `assets/`（TC-F-02 的前半；「Python 伺服器能直接提供」要等 T-44）。
- `npm install`：0 個安全性弱點。

### 尚未處理
- 頁面 `<title>` 與所有畫面文字留空：屬於畫面內容，於 T-60～T-62 依 D-062 處理。

## 2026-11-30｜T-22：專案骨架與 config/settings.json

### 使用者請我做的事
- 建立專案骨架與 `config/settings.json`（PIN 與 `decisions.md` 中已決定的參數）。

### 使用者做的修改與決定（寫入 `decisions.md` D-073，並更新 `design.md` 第 2、8、9 節）
- DQ-11：參數放在 `config/settings.json`；MVP 階段**放進 git**，正式版更換 PIN 時改為不放進版本庫。
- 尚未決定的數值寫 **null**，程式讀到就報錯，不以暫定值代替。
- 訓練用隨機種子（D-057）＝ **42**。

### 我產出的東西
- 目錄骨架（design 第 8 節）：`app/`、`app/rules/`、`app/model/`、`devtools/`、`tests/`，各有空的 `__init__.py`；`config/`。
- `config/settings.json`：每個參數寫成 `{"value": ..., "source": "出處"}`。
  - 已決定（21 項）：PIN、時區、時窗 30 分鐘、計算上限 120 秒、補登上限 30 分鐘、重算 3 次、T_low 比例 0.5、提醒時間 0／5／10、飲水平均 7 天、W0 每日總量 1,500、每頁 10 筆、字體 24px、監控 20 次／低於 50%／00:00、Recall 0.8、Precision 0.7、切分 70／15／15、基準期與追蹤期各 14 天、種子 42。
  - null（4 項）：`U`（D-062）、W0 的「每日餐次」（D-071）、`T_high`（D-012，由 T-54 產出）、K（D-062）。
- `app/config.py`：`load_settings()` 讀取設定檔；缺 `value` 或缺出處時報 `SettingsError`；讀到 null 時報 `UndecidedValueError`，訊息包含參數名稱與出處。
- `tests/test_settings.py`（先寫測試，確認失敗後才寫程式）：13 項。逐一對照每個值與出處；檢查設定檔沒有測試沒列到的參數；PIN 是字串（保留開頭的 0）。

### 驗證
- `.venv/Scripts/python -m unittest discover -s tests -t .`：13 項全部通過。

### 尚未處理
- 模擬資料的參數依 `simulation-plan.md` 另外放在 `config/simulation.json`，留給 T-50。
- SQLite 資料庫的檔名與位置沒有決策（D-022、D-059 只寫「本機一個 `.db` 檔」），留給 T-30 時再問。
- 時窗 30 分鐘的出處寫 D-010（「換算成未來 30 分鐘內的機率」）；同一個數字也出現在規格書，沒有另外加 REQ 編號。

## 2026-11-30｜T-23：提示詞檔案測試

### 使用者請我做的事
- 撰寫提示詞檔案測試（TC-P-01）。

### 我產出的東西
- `tests/test_prompts.py`，共 11 項：
  - **TC-P-01**：取出規格書「## 附錄 A：」之後第一個 ``` 區塊，與 `prompts/spec-interview.prompt.txt` 逐字比對。只把換行方式（CRLF／LF）統一，因為 Windows 上 git 會把檔案轉成 CRLF；檔案結尾允許多一個換行，其餘任何字元都必須相同。
  - **比對方式本身的測試**：改一個標點、多一個空白、少一行、結尾多空行都會判為不同，避免測試永遠通過。
  - **執行中的系統不讀取提示詞**（design 第 6 節）：`app/` 底下的 Python 檔不得提到 `prompts` 或 `.prompt`。

### 驗證
- `tests.test_prompts`：11 項全部通過；全部 Python 測試 24 項通過。
- 故意把提示詞檔案中的「一次只問一題」改成「一次問一題」，TC-P-01 會失敗；之後已還原，`git status` 確認檔案沒有變動。

### 使用者做的修改與決定
- 無。

### 尚未處理
- 無。之後新增的提示詞檔案（D-062，C-12）沒有規格書原文可以比對；要不要另外檢查，到時再決定。

## 2026-11-30｜T-33：R3 排便日誌驗證

### 使用者請我做的事
1. 讀 design、test-cases 與相關決策，只寫 `tests/test_bowel_log.py`，測試名稱標上案例編號；跑一次後停下來，先不實作；規格或決策沒寫的值要問。
2. 加上 TC-R3-16；實作到全部測試通過，不可以修改測試檔；跑全部測試，打勾、寫 DEVLOG、commit、push。

### 使用者做的修改與決定（寫入 `decisions.md` D-074）
- 選「未記錄」時，其他欄位**不檢查、照存**（包含 Bristol 9、未來時間）。
- 一般排便日誌被擋下時，**標示是哪一欄沒填**（D-045 同樣適用）。
- 新增 TC-R3-16：排便時間剛好等於送出時間 → 接受（D-048 只擋「晚於」）。

### 我產出的東西
- `test-cases.md`：TC-R3-08、09 補上缺欄標示；新增 TC-R3-14、15（未記錄照存）、TC-R3-16（等於送出時間）。`design.md` R3 說明同步更新。
- `tests/test_bowel_log.py`：17 項（TC-R3-01～16，另加一項欄位順序檢查）。同時定義 R3 的介面：一筆日誌是 `{"unrecorded", "bowel_time", "bristol", "incontinent"}`，失禁的「是／否」對應 True／False。
- `app/rules/bowel_log.py`：
  - `validate_bowel_log(entry, submitted_at)`：回傳 `ok`、`missing_fields`、`invalid_fields`。
  - Bristol 只接受 1～7 的整數（排除 3.5 與 True／False）；失禁只接受 True／False；排便時間晚於送出時間擋下。
  - `is_used_for_training(entry)`：「未記錄」回傳 False（D-006）。
  - 沒有任何修改或刪除的函式（D-029）。

### 驗證
- 實作前：17 項全部失敗（原因都是「尚未實作」）。
- 實作後：`tests.test_bowel_log` 17 項通過；全部 Python 測試 41 項通過；前端 `npm run typecheck` 沒有錯誤、`npm test` 7 項通過。
- 實作前後以 SHA-256 比對 `tests/test_bowel_log.py`，確認測試檔沒有被修改。

### 尚未處理
- TC-R3-13 的「伺服器拒絕修改或刪除」要到 T-30（R11）與 T-44（R20）才能測。
- TC-R3-10 的「計入每日失禁」屬於 R9，由 TC-R9-06 測試（T-35）。

## 2026-11-30｜T-34：R8 回報與標籤

### 使用者請我做的事
1. 先只寫 `tests/test_report_label.py`，跑一次後停下來；規格或決策沒寫的值要問。
2. 實作到全部測試通過；打勾、寫 DEVLOG、commit、push。

### 使用者做的修改與決定（寫入 `decisions.md` D-075）
- 同一則通知只能回報一次；第二次回報**擋下**。
- 回報**沒有期限**。
- 新增案例只選 TC-R8-13（重複回報）；沒有新增 TC-R8-11（沿用通知的餐次）與 TC-R8-12（不在六個選項裡的值）。

### 我產出的東西
- `test-cases.md`：新增 TC-R8-13；`design.md` R8 說明同步更新。
- `tests/test_report_label.py`：13 項（TC-R8-01～10、13，另加兩項：選項剛好是 AC-FR-07.1 的六個、只有「沒去—有排便」算失禁）。
- `app/rules/report_label.py`：
  - `REPORT_OPTIONS`：六個選項（用字依 D-020）。
  - `validate_report(selected, existing_report)`：已回報過 → `already_reported`；沒選 → `no_option`；選兩個以上 → `multiple_options`；不在六個選項裡 → `unknown_option`（依 AC-FR-07.1；沒有對應的測試，見下方）。
  - `training_label(report)`：True＝有排便、False＝沒有排便、None＝沒有回報（D-052）；傳入無效選項會報錯。
  - `is_incontinence(report)`：只有「沒去—有排便」為 True（D-018）。

### 驗證
- 實作前：13 項全部失敗（原因都是「尚未實作」）。
- 實作後：`tests.test_report_label` 13 項通過；全部 Python 測試 54 項通過；前端型別檢查沒有錯誤、`npm test` 7 項通過。
- 以 SHA-256 確認 `tests/test_report_label.py` 在實作前後沒有被修改。

### 尚未處理
- `unknown_option` 與 `training_label` 收到無效選項時報錯，這兩個行為沒有測試保證（使用者沒有選 TC-R8-12）。
- D-052「沿用原通知的餐次採同一回報」：R8 只負責從回報推出標籤；把同一個標籤套到沿用通知的那一餐，要等通知與餐次的關聯（T-36 R7、T-30 R11）完成後處理，目前沒有案例。
- TC-R8-10「日誌不連結任何通知」在資料庫結構上的落實，由 T-30（R11）測試。

## 2026-11-30｜T-35：R9 每日失禁統計

### 使用者請我做的事
1. 先只寫 `tests/test_incontinence_stats.py`，跑一次後停下來；規格或決策沒寫的值要問。
2. 實作到全部測試通過；打勾、寫 DEVLOG、commit、push。

### 使用者做的修改與決定（寫入 `decisions.md` D-076）
- 回報「沒去—有排便」算在**第一次通知發出的時間**那一天。
- 日誌「失禁＝是」算在排便時間那一天；「未記錄」且排便時間留空時，用**日誌送出的時間**。
- 安裝 **`tzdata`**，讓 Windows 上的 Python 可以使用 Asia/Taipei。
- 基準期與追蹤期的比較（AC-FR-10.3）**不在 T-35 做**，移到 T-43；「減少比例」的計算方式待確認。

### 我產出的東西
- `test-cases.md`：新增 TC-R9-08（跨午夜的回報）、TC-R9-09（「未記錄」且沒有時間）；`design.md` R9、`tasks.md` T-35／T-43 同步更新。
- `requirements.txt`：加入 `tzdata==2026.6`。
- `tests/test_incontinence_stats.py`：13 項（TC-R9-01～09、TC-R9-03 的 UTC 換算、TC-000 步驟 10，另加兩項：其他回報選項與沒有回報不計入、「未記錄」但失禁留空不計入）。
- `app/rules/incontinence_stats.py`：`daily_incontinence_count(day, reports, bowel_logs)`。
  - 是否算失禁的回報選項沿用 R8 的 `is_incontinence`，不重複寫規則。
  - 時區讀自 `config/settings.json` 的 `time.timezone`，程式中沒有寫死。
  - 時間沒有時區時會報錯。

### 驗證
- 實作前：13 項全部失敗（原因都是「尚未實作」）。
- 實作後：`tests.test_incontinence_stats` 13 項通過；全部 Python 測試 67 項通過；前端型別檢查沒有錯誤、`npm test` 7 項通過。
- 以 SHA-256 確認 `tests/test_incontinence_stats.py` 在實作前後沒有被修改。

### 尚未處理
- 「減少比例」的計算方式（D-076，T-43）。
- 「時間沒有時區時報錯」沒有對應的測試。
- TC-R9-01 與 TC-000 步驟 10 的資料相同，兩個測試都保留。

## 2026-11-30｜T-36：R7 通知排程

### 使用者請我做的事
1. 先只寫 `tests/test_notification.py`，跑一次後停下來；規格或決策沒寫的值要問。
2. 實作到全部測試通過；打勾、寫 DEVLOG、commit、push。

### 使用者做的修改與決定（寫入 `decisions.md` D-077）
- 「通知進行中」＝第 0 分鐘到第 10 分鐘（含），不看有沒有人按、提醒有沒有被取消；期間的新高風險沿用原通知，之後才發新通知。
- 再提醒的排定時間須**早於**「進食時間＋30 分鐘」；剛好等於或晚於就不提醒。第一次通知不受這條限制。
- TC-R7-11（網頁沒開著收不到通知）改到 T-61 前端測試。

### 我產出的東西
- `test-cases.md`：新增 TC-R7-16～21，TC-R7-11 註明改到 T-61；`design.md` R7、`tasks.md` T-36／T-61 同步更新。
- `tests/test_notification.py`：19 項（TC-R7-01～10、16～21、TC-000 步驟 6～7，另加兩項：沒有進行中的通知時的行為）。
- `app/rules/notification.py`：
  - `should_notify(level)`：只有「高」為 True。
  - `scheduled_times(first_notified_at, meal_time)`：排定時間；剛好等於或超過時窗的再提醒不排。
  - `shown_times(first_notified_at, meal_time, acknowledged_at)`：實際出現的通知；按鈕時間 ≤ 排定時間就取消。
  - `is_in_progress(first_notified_at, now)`、`on_new_result(level, active_first_notified_at, now)`。
  - 提醒間隔與時窗長度讀自 `config/settings.json`，程式中沒有寫死。

### 驗證
- 實作前：19 項全部失敗（原因都是「尚未實作」）。
- 實作後：`tests.test_notification` 19 項通過；全部 Python 測試 86 項通過；前端型別檢查沒有錯誤、`npm test` 7 項通過。
- 以 SHA-256 確認 `tests/test_notification.py` 在實作前後沒有被修改。

### 尚未處理
- TC-R7-10 畫面顯示「低」屬於 R6／F1（T-39、T-61）。
- TC-R7-11～14 於 T-61 測試；TC-R7-15 為人工審查（T-72）。
- 補登時第一次通知能不能發，依 D-049 與 TQ-16（T-40）。

## 2026-11-30｜T-37：R4 Breslow 估計與機率換算

### 使用者請我做的事
1. 先只寫 `tests/test_probability.py`，跑一次後停下來；規格或決策沒寫的值要問。
2. 實作到全部測試通過；打勾、寫 DEVLOG、commit、push。

### 使用者做的修改與決定（寫入 `decisions.md` D-078）
- T-37 **同時實作 Breslow 估計**與機率換算。
- 第 30 分鐘的排便**算進** H0(30)；同一時間點被截斷的餐次**算在**觀察中。
- H0 用**訓練集＋驗證集**估計。
- exp(r) 溢位時機率**視為 1**。

### 我產出的東西
- `test-cases.md`：新增 TC-R4-05～11（Breslow 估計，附人工推算）、TC-R4-12（r＝1000）；`design.md` R4、`tasks.md` T-37／T-52 同步更新。
- `tests/test_probability.py`：15 項（TC-R4-01～12，另加三項：r 極小時為 0、預設時窗讀自設定檔、餐次順序不影響結果）。
- `app/rules/probability.py`：
  - `baseline_cumulative_hazard(durations, events, risk_scores, horizon_minutes=None)`：Breslow 估計；加總用 `math.fsum`，結果不受加總順序影響。
  - `event_probability(h0, r)`：H0＝0 時直接回傳 0（避免 0 × ∞）；exp(r) 溢位時回傳 1；其他情況用 `-expm1(-H0·exp(r))`。
  - `convert(h0, r, meal_time)`：機率與時窗（從進食時間起算，長度讀自設定檔）。

### 驗證
- 實作前：15 項全部失敗（原因都是「尚未實作」）。
- 實作後：`tests.test_probability` 15 項通過；全部 Python 測試 101 項通過；前端型別檢查沒有錯誤、`npm test` 7 項通過。
- 以 SHA-256 確認 `tests/test_probability.py` 在實作前後沒有被修改。

### 尚未處理
- H0 只用訓練集＋驗證集估計，要由 T-52 落實（已寫進 `tasks.md` T-52）。
- Breslow 原始文獻待查證（D-010、D-062 C-08）。
- 顯示成整數百分比（TC-R4-01 的 18%）屬於 R6（T-39）。
- r 為 NaN 或無限大時 R4 不擋，由 R5 判為不通過（T-38）；三個清單長度不同時報錯，沒有對應的測試。

## 2026-11-30｜T-38：R5 模型輸出檢查

### 使用者請我做的事
1. 先只寫 `tests/test_output_check.py`，跑一次後停下來；規格或決策沒寫的值要問。
2. 實作到全部測試通過；打勾、寫 DEVLOG、commit、push。

### 使用者做的修改與決定（寫入 `decisions.md` D-079）
- R5 只檢查機率與起算時間，**不檢查風險等級**；「機率和風險等級要同時顯示」由 R6 負責（TC-R6-08）。資料流維持 R4 → R5 → R6。
- 每一次計算**各自計時** 2 分鐘；按「重新計算」時從按下的那一刻重新起算。

### 我產出的東西
- `decisions.md` D-079；`design.md` 第 5 節 R5 的描述修正；`test-cases.md` 新增 TC-R5-13；`tasks.md` T-38 改為 TC-R5-01～13。
- `tests/test_output_check.py`：14 項（TC-R5-01～13，另加一項：機率為 NaN 時不通過）。
- `app/rules/output_check.py`：
  - `check_output(r, result, started_at, finished_at)`：依序檢查 r 是有限數值、有 R4 結果、機率是 0～1 的有限數值、有起算與結束時間、花費時間 ≤ 設定檔 `risk.compute_timeout_seconds`。
  - 不通過時一律回傳同一個固定結果（「目前無法計算」、機率與時窗為空、不發通知），不會帶出上一次的值（D-028）。
  - 「目前無法計算」字句依 D-028 寫在程式中，沒有放進設定檔。

### 驗證
- 實作前：14 項全部失敗（原因都是「尚未實作」）。
- 實作後：`tests.test_output_check` 14 項通過；全部 Python 測試 115 項通過；`npm test` 7 項通過。
- 以 SHA-256 確認 `tests/test_output_check.py` 在實作前後沒有被修改。

### 尚未處理
- 風險等級與整數百分比的顯示屬於 R6（T-39），仍待 DQ-10（小數處理）。
- 計時的開始與結束時間由呼叫端（後端 API，T-40 之後）傳入。

## 2026-11-30｜T-41：R17 模型監控

### 使用者請我做的事
1. 先只寫 `tests/test_monitoring.py`，跑一次後停下來；規格或決策沒寫的值要問。
2. 實作到全部測試通過；打勾、寫 DEVLOG、commit、push。

### 使用者做的修改與決定（寫入 `decisions.md` D-080）
- 「最近 20 次」依**第一次通知時間**排序，不看回報時間；同一則通知被兩餐沿用時只算一次。
- R17 **只回傳數值**；「75%」這類文字由後台畫面（T-62）產生。
- 上次計算之後跨過 00:00（Asia/Taipei）就重新計算一次；伺服器 00:00 沒開時，開機後**補算**。

### 我產出的東西
- `decisions.md` D-080；`test-cases.md` 新增 TC-R17-10（開機補算）、TC-R17-11（每天只算一次）；`design.md` R17、`tasks.md` T-41 同步更新。
- `tests/test_monitoring.py`：18 項（TC-R17-01～11，另加 7 項：「沒去—有排便」也算有排便、沒有通知、清單順序打亂、最近幾次沒回報時往前補、台北時間 00:00、兩項沒有時區時報錯）。
- `app/rules/monitoring.py`：
  - `compute_precision(notifications)`：排除沒有回報的通知，依第一次通知時間取最近 20 次，用 R8 的 `training_label` 判斷有沒有排便；不足 20 次回傳「資料不足」；Precision 低於 0.5 時標註。次數、門檻都讀自設定檔。
  - `needs_recompute(last_computed_at, now)`：找出 `now` 之前（含）最近一次的當地 00:00，上次計算早於它就要重新計算。
  - 「資料不足」字句依 D-068 寫在程式中。

### 驗證
- 實作前：18 項全部失敗（原因都是「尚未實作」）。
- 實作後：`tests.test_monitoring` 18 項通過；全部 Python 測試 133 項通過；`npm test` 7 項通過。
- 以 SHA-256 確認 `tests/test_monitoring.py` 在實作前後沒有被修改。

### 尚未處理
- 從來沒有算過（沒有上次計算時間）時怎麼辦，R17 沒有規定，交給呼叫端（T-44 伺服器）。
- 百分比文字與「標註」的畫面呈現屬於後台（T-62）。

## 2026-11-30｜T-42：R18 後台登入

### 使用者請我做的事
1. 先只寫 `tests/test_admin_auth.py`，跑一次後停下來；規格或決策沒寫的值要問。
2. 實作到全部測試通過；打勾、寫 DEVLOG、commit、push。

### 使用者做的修改與決定（寫入 `decisions.md` D-081）
- PIN 正確時發**隨機憑證**，只存在伺服器記憶體，**不設期限**；伺服器重開後失效。
- PIN **完全一致**才算正確（不去空格、不轉全形）。
- 連續輸錯 **MVP 不鎖定**。

### 我產出的東西
- `decisions.md` D-081；`test-cases.md` 新增 TC-R18-09～13；`design.md` R18 同步更新。
- `tasks.md`：T-42 改為 TC-R18-01～07、09～13；TC-R18-08（前端沒有後台入口）原本就列在 T-62，從 T-42 移除；TC-R18-06 的 HTTP 層加到 T-44。
- `tests/test_admin_auth.py`：19 項（12 個案例，另加 7 項：數字不是文字、登入取得憑證、PIN 錯拿不到憑證、每次憑證不同、輸錯不鎖定、輸錯不影響已登入、設定檔的 PIN 與出處）。
- `app/admin_auth.py`：
  - `check_pin(pin)`：每次從設定檔讀 PIN，以 `hmac.compare_digest` 做完全一致的比對；不是字串時為 False。
  - `AdminSessions`：`login(pin)` 用 `secrets.token_urlsafe(32)` 產生憑證並存在記憶體；`is_authorized(token)` 檢查憑證是否存在。

### 驗證
- 實作前：19 項全部失敗（原因都是「尚未實作」）。
- 實作後：`tests.test_admin_auth` 19 項通過；全部 Python 測試 152 項通過；`npm test` 7 項通過。
- 以 SHA-256 確認 `tests/test_admin_auth.py` 在實作前後沒有被修改。

### 尚未處理
- 後台 API 實際用憑證擋下未登入的呼叫（TC-R18-06 HTTP 層），在 T-44 測試。
- 前端沒有後台入口（TC-R18-08）在 T-62 測試。
- 憑證不過期、輸錯不鎖定只適合本機原型；正式版須加鎖定並更換 PIN（D-065、D-081）。

## 2026-11-30｜T-44：R20 API 伺服器（骨架）

### 使用者請我做的事
1. 先只寫 `tests/test_server.py`，跑一次後停下來；規格或決策沒寫的值要問。
2. 實作到全部測試通過；打勾、寫 DEVLOG、commit、push。

### 使用者做的修改與決定（寫入 `decisions.md` D-082）
- T-44 **先做骨架**：啟動伺服器、提供前端與後台頁面、後台登入 API、後台 API 未登入就擋下；各功能的 API 在對應任務加入，NFR-01 整體驗收移到 T-71。
- 只聽 **127.0.0.1:8000**（設定檔 `server.host`、`server.port`）。
- 後台憑證放在 **HttpOnly Cookie**（`admin_token`；SameSite=Strict；Path=/api/admin；不設期限）。
- 路徑與錯誤回應照建議的規則：前端 `/`、後台 `/admin/`、API `/api/`、後台 API `/api/admin/`；回應一律 JSON；400／401／404；不得讀取 `app/static/` 以外的檔案。

### 我產出的東西
- `decisions.md` D-082；`test-cases.md` 新增 11.5b 節 TC-R20-01～14；`design.md` R20、`tasks.md` T-44／T-71 同步更新。
- `tests/test_settings.py`：加入 `server.host`、`server.port`（該測試要求設定檔每個參數都列出）。
- `config/settings.json`：新增 `server.host`＝127.0.0.1、`server.port`＝8000（D-082）。
- `tests/test_server.py`：17 項（TC-R20-01～14、TC-R18-06 HTTP 層；另加 PIN 比對沿用 R18、預設靜態資料夾）。測試在暫存資料夾放假的編譯產出，以埠號 0 啟動，不依賴 `npm run build`。
- `app/server.py`：
  - `server_address()`：讀設定檔。
  - `create_server(host, port, static_dir=None)`：`ThreadingHTTPServer`，每次建立都有新的 `AdminSessions`（重開即登出）。
  - 靜態檔案：先解開網址編碼，再擋下反斜線、`.`／`..` 片段，最後確認實際路徑仍在 `static_dir` 內；內容類型用自訂對照表（不依 Windows 登錄檔）。
  - 後台 API 先檢查 Cookie 再比對路徑；`POST /api/admin/login`、`GET /api/admin/session`。
  - 啟動方式：`python -m app.server`。

### 驗證
- 實作前：`test_server` 17 項全部失敗（尚未實作）；`test_settings` 因設定檔沒有 `server.*` 而失敗 1 項、錯誤 2 項。
- 實作後：`test_server` 17 項、`test_settings` 13 項通過；全部 Python 測試 169 項通過；`npm test` 7 項通過。
- 以 SHA-256 確認 `tests/test_server.py`、`tests/test_settings.py` 在實作前後沒有被修改。
- 另外用實際編譯產出（`npm run build` 後的 `app/static/`）手動確認 `/`、`/admin/` 都回 200。

### 尚未處理
- 各功能的 API（飲食紀錄、排便日誌、風險、通知回報、後台四項內容）在 T-30 之後的對應任務加入。
- 沒有登出 API（D-082 限制）。
- 測試時伺服器的存取紀錄會印在終端機上；每個伺服器測試關閉時約等 0.5 秒（`serve_forever` 的輪詢間隔）。

## 2026-11-30｜T-50：R13 模擬資料產生器

### 使用者請我做的事
1. 建立 `config/simulation.json`，每個參數註明來源類別（文獻／專家意見／自訂）與出處；沒有數值的自訂參數先留空，列清單給使用者決定。
2. 寫 `tests/test_simulate.py`（S-1～S-6、S-5b、S-5c），跑一次確認失敗後停下來。
3. 確認後實作 `devtools/simulate.py`。
4. 試跑，回報實際的 p，並用 `simulation-plan.md` 5.2 的公式檢查資料量。

### 使用者做的修改與決定
- D-083：十條產生規則（三角形餐後反應、Balk 效應作用在平日基準、早晨飲水倍數、飲水不足整條延後等）與 33 個自訂數值，全部採用 Claude 的建議。
- D-084：試跑後資料量不足，規模由 70 位 × 60 天改為 **100 位 × 80 天**，模擬參數不變。

### 我產出的東西
- `config/simulation.json`：48 個參數。文獻 3 個（Balk et al. 2026：24.5 g、0.053 次／週／g、Bristol 0.013／g）、專家意見 1 個（1,500 c.c.），其餘自訂。
- `tests/test_simulate.py`：30 項。S-1～S-6、S-5b、S-5c，另有不應期、餐次結構、截斷規則、p 的算法、資料量公式、設定檔的來源與數值。測試用自己的範例參數（FIXTURE），不受設定檔數值影響。
- `devtools/simulate.py`：
  - `load_params`、`generate`、`meal_outcomes`、`positive_rate`、`required_positive_meals`、`required_total_meals`、`write_outputs`；命令列 `python -m devtools.simulate --out <資料夾>`。
  - 排便機率只取決於進食與飲水，所以先算出每分鐘的機率，再以累積風險加二分搜尋找下一次排便（與逐分鐘抽樣的分布相同），全部測試約 2 秒。
  - 只用單一 `random.Random(42)`，依固定順序抽樣，輸出檔逐位元組相同。
- `decisions.md` D-083、D-084；`simulation-plan.md` 狀態、5.2 附註、5.3 規模；`tasks.md` T-50。

### 試跑結果
| 規模 | 餐次 | 排便 | 每人每天排便 | p | 需要總餐次 | 是否足夠 |
|---|---|---|---|---|---|---|
| 70 位 × 60 天 | 16,843 | 9,197 | 2.19 | 6.14% | 30,703 | 不足 |
| 100 位 × 80 天 | 31,974 | 17,058 | 2.13 | 6.07% | 31,079 | 足夠（餘裕約 3%） |
- 100 × 80 時，測試集的陽性餐次約 291 個（需要 283 個）；失禁比例 25.8%。
- 試跑資料寫在暫存資料夾，沒有放進版本庫；同樣的參數與種子隨時可以重新產生。

### 驗證
- 實作前：25 項失敗（尚未實作），設定檔檢查通過。
- 實作後：`tests.test_simulate` 30 項通過；全部 Python 測試 199 項通過；`npm test` 7 項通過。
- 以 SHA-256 確認測試檔在實作前後沒有被修改。中途因 D-084 修改設定檔數值的檢查，修改後重新記錄。

### 尚未處理
- 餘裕只有約 3%；T-51 依時間切分後，要確認測試集實際的陽性餐次 ≥ 283。
- S-7、S-8 屬於 T-52～T-54；給模型的「進食時段」特徵在 T-52 處理。
- p（6%）比粗估的 9% 低，因為約一半的長者飲水不足，反應延後到 30 分鐘外。
- 文獻待查證：4.1 的三項次級資料、《常春月刊》篇名。

## 2026-11-30｜T-51：R14 資料切分

### 使用者請我做的事
1. 先 push T-50；先只寫 `tests/test_split.py`，跑一次後停下來；規格或決策沒寫的值要問。
2. 實作到全部測試通過；打勾、寫 DEVLOG、commit、push。

### 使用者做的修改與決定（寫入 `decisions.md` D-085）
- 每位長者的餐次依時間切分；訓練＝⌊n×0.70⌋、驗證＝⌊n×0.15⌋，各自捨去，**餘數給測試集**（457 餐 → 319／68／70）。
- 同一時間點跨過切點時，**整組放到較早的集合**。

### 我產出的東西
- `decisions.md` D-085；`test-cases.md` 新增 TC-R14-04～06；`design.md` R14、`tasks.md` T-51 同步更新。
- `tests/test_split.py`：11 項（TC-R14-01～06，另加 5 項：每餐剛好一個集合、輸入順序不影響、每位長者各自切分、比例讀自設定檔、沒跨切點的同時間點不受影響）。
- `devtools/split.py`：`split_meals(meals)`；比例以 `Fraction` 計算避免浮點誤差（100 × 0.7 在浮點數不是剛好 70）；切點落在同時間點的一組中間時往後移到整組結束。

### 實作時發現的文件錯誤（已更正）
- 提問與 D-085 原本把切點寫成「⌊n×0.70⌋、⌊n×0.85⌋」，但 457 餐依這個公式是 319／69／69，與使用者選擇的「訓練、驗證各自捨去」和範例 319／68／70 不一致。TC-R14-04 因此失敗。
- 以使用者選擇的說法與已核准的測試為準，改正 D-085（附更正說明）、`design.md` 與程式；測試檔沒有修改。

### 驗證
- 實作前：11 項全部失敗（尚未實作）。
- 實作後：`tests.test_split` 11 項通過；全部 Python 測試 210 項通過；`npm test` 7 項通過。
- 以 SHA-256 確認 `tests/test_split.py` 在實作前後沒有被修改。
- 以正式參數（100 位 × 80 天）切分：訓練 22,336、驗證 4,747、測試 4,891 餐；陽性餐次 1,327／305／309。測試集 309 ≥ 需要的 283（TC-R14-06）。

### 尚未處理
- 模擬資料與切分結果的存放位置尚未決定（T-52 開始前要問）。

## 2026-11-30｜T-53：R16 評估

### 使用者請我做的事
1. 先只寫 `tests/test_evaluate.py`，跑一次後停下來；規格或決策沒寫的值要問。
2. 實作到全部測試通過；打勾、寫 DEVLOG、commit、push。

### 使用者做的修改與決定（寫入 `decisions.md` D-086）
- 測試集沒有任何 30 分鐘內真的排便的餐次（Recall 分母為 0）時，Recall 記為空，**視為未達標**。
- R16 只回傳數值，不產生百分比文字。

### 我產出的東西
- `decisions.md` D-086；`test-cases.md` 新增 TC-R16-07；`design.md` R16、`tasks.md` T-53 同步更新。
- `tests/test_evaluate.py`：12 項（TC-R16-01～07，另加 5 項：56/80、64/80 剛好等於目標、完全沒有餐次、目標讀自設定檔、長度不同報錯、順序不影響）。
- `devtools/evaluate.py`：`evaluate(predicted_high, actual_positive)` 回傳 TP、FP、FN、TN、Precision、Recall、各項是否達標與 `passed`。達標判斷以 `Fraction` 比較，剛好等於目標的比例不受浮點誤差影響；目標讀自設定檔。
- 「機率 ≥ 門檻就算高風險」不在 R16，留給 R15（T-54）。

### 驗證
- 實作前：12 項全部失敗（尚未實作）。
- 實作後：`tests.test_evaluate` 12 項通過；全部 Python 測試 222 項通過；`npm test` 7 項通過。
- 以 SHA-256 確認 `tests/test_evaluate.py` 在實作前後沒有被修改。

## 2026-11-30｜T-30：R11 資料存取

### 使用者請我做的事
1. 先只寫 `tests/test_storage.py`，跑一次後停下來；規格或決策沒寫的值要問。
2. 實作到全部測試通過；打勾、寫 DEVLOG、commit、push。

### 使用者做的修改與決定（寫入 `decisions.md` D-087）
- 資料庫為 `data/popo.db`（設定檔 `storage.db_path`），`data/` 不進版本庫。
- 先做骨架＋欄位已定的資料表（長者、排便日誌、通知、按鈕紀錄、回報）；飲食紀錄、風險結果在 T-31、T-40 加入。
- 伺服器收到 PUT、PATCH、DELETE 一律回 405 `method_not_allowed`。
- 長者存編號、**稱呼**（使用者選擇）、建立時間；後台不輸出稱呼。

### 我產出的東西
- `decisions.md` D-087；`test-cases.md` 新增 TC-R11-03～07、更新 TC-R11-01～02 與 TC-R1-24；`design.md` R11、`tasks.md` T-30／T-60 同步更新（TC-R1-23 移到 T-60）。
- `tests/test_settings.py` 加入 `storage.db_path`；`config/settings.json` 新增該參數；`.gitignore` 加入 `data/`。
- `tests/test_storage.py`：19 項（TC-R11-01～07、TC-R1-24，另加：自動建立資料夾與資料表、重開後資料仍在、最早的按鈕時間、時區保留、沒有時區報錯、沒有修改／刪除方法、找不到通知、錯誤共用基底類別）。
- `app/storage.py`：
  - 5 張資料表；每張都有 BEFORE UPDATE／DELETE 觸發器；長者表有「只能一位」的觸發器；回報表 `notification_id` 為 UNIQUE；開啟外鍵檢查。
  - 程式先檢查（第二位長者、沒有長者、重複回報、找不到通知），資料庫限制作為第二層。
  - 每次操作開一個連線、用完就關，供多執行緒伺服器使用。
- `app/server.py`：PUT、PATCH、DELETE 回 405；回應前先讀完請求內容。

### 實作時遇到的問題
- PUT 帶有內容時，伺服器沒讀完內容就回應並關閉連線，Windows 會中止連線（WinError 10053），測試端收不到回應。改為先讀完請求內容再回 405。

### 驗證
- 實作前：`test_storage` 19 項全部失敗（尚未實作）；`test_settings` 因設定檔沒有 `storage.db_path` 失敗。
- 實作後：`tests.test_storage` 19 項通過（連跑 3 次）；全部 Python 測試 241 項通過；`npm test` 7 項通過。
- 以 SHA-256 確認 `tests/test_storage.py`、`tests/test_settings.py`、`tests/test_server.py` 在實作前後沒有被修改。
- 測試只使用暫存資料夾，沒有建立 `data/popo.db`。

### 尚未處理
- 飲食紀錄、風險結果的資料表，以及既有資料庫加表時的升級方式（T-31、T-40）。
- 各功能的 API 接上 R11（T-31 之後）。

## 2026-11-30｜T-54：R15 門檻搜尋程式

### 使用者請我做的事
1. 先寫 `tests/test_threshold_search.py`，跑一次後停下來；規格或決策沒寫的值要問。
2. 實作到全部測試通過；打勾、寫 DEVLOG、commit、push。

### 使用者做的修改與決定（寫入 `decisions.md` D-088）
- 候選門檻＝驗證集中每個不同的機率值。
- 沒有同時達標、但有 Precision ≥ 70% 的門檻時，選其中 **Recall 最高者**。
- 平手：Recall 平手看 Precision、Precision 平手看 Recall，仍平手選數值較高的門檻。

### 我產出的東西
- `decisions.md` D-088；`test-cases.md` 新增 TC-R15-05～07（三種平手）；`design.md` R15 同步更新。
- `tasks.md`：原 T-54「門檻搜尋＋產出 T_high」拆成兩項——T-54（門檻搜尋程式，已完成）與新增的 **T-55**（用 T-52 的模型在驗證集執行、產出 `T_high` 寫入 `decisions.md` 與設定檔，等 T-52）；T-73 的前置改為 T-55。
- `tests/test_threshold_search.py`：13 項（TC-R15-01～07，另加 6 項：門檻是出現過的機率值、等於門檻算高風險、T_low＝T_high × 0.5、評估與 R16 一致、順序不影響、長度不同或空的報錯）。每個案例各門檻的 Precision／Recall 都先另外逐一推算確認。
- `devtools/threshold_search.py`：`search_threshold(probabilities, actual_positive)`。機率由高到低掃一次累計 TP、FP（驗證集約 4,700 餐也只要掃一次），以 `Fraction` 比較；選出後再呼叫 R16 產生評估結果。

### 驗證
- 實作前：13 項全部失敗（尚未實作）。
- 實作後：`tests.test_threshold_search` 13 項通過；全部 Python 測試 254 項通過；`npm test` 7 項通過。
- 以 SHA-256 確認 `tests/test_threshold_search.py` 在實作前後沒有被修改。

### 尚未處理
- T-55：實際的 `T_high` 要等 T-52 訓練出模型。

## 2026-11-30｜T-62：F2 後台畫面（PIN 登入、四區塊骨架）

### 使用者請我做的事
1. 先只寫測試，跑一次後停下來；規格或決策沒寫的值要問。
2. 實作到全部測試通過；打勾、寫 DEVLOG、commit、push。

### 使用者做的修改與決定（寫入 `decisions.md` D-089）
- T-62 **先做登入＋四區塊骨架**；四項內容的資料顯示另列 **T-63**（等 T-40、T-43、T-55）。
- 畫面文字照 Claude 的建議（「後台登入」「PIN 碼」「登入」「PIN 碼錯誤」「無法連線，請稍後再試」「尚無資料」、四個區塊標題、頁面標題「後台監測」）。
- **D-013 的 24px 不適用後台**（使用者選擇）。
- 前端不檢查、不保存 PIN。

### 我產出的東西
- `decisions.md` D-089；`test-cases.md` 新增 TC-F2-01～06、TC-R12-01 註明不含後台；`design.md` F2、`tasks.md` T-62／T-63 同步更新。
- `frontend/tests/admin.test.ts`：14 項（TC-F2-01～06、TC-R19-01～02、TC-R18-08，另加：PIN 輸入框不顯示明碼、畫面文字、頁面標題、main.ts）。用假的 fetch，不需要啟動伺服器。
- `frontend/admin/admin.ts`：`TEXT`、`startAdmin(root, fetch)`；全部用 `textContent` 建立畫面（不用 innerHTML）；送出後清空輸入框。
- `frontend/admin/main.ts`：只呼叫 `startAdmin`；`frontend/admin/index.html` 標題「後台監測」。

### 測試檔的修正（經使用者同意）
- 寫測試時：第一版直接 import `admin.ts`，檔案不存在時 Vite 無法編譯整個測試檔；改為執行時才載入，讓每個案例各自顯示失敗（使用者確認測試前已改）。
- 實作時：10 項失敗的原因是測試檔裡的假 fetch 工具對 Vitest 的唯讀屬性 `mock` 賦值，還沒執行到畫面程式就報錯。經使用者同意，只改了這一行：
  - 改前：`return Object.assign(mock as unknown as typeof fetch, { mock: mock.mock });`
  - 改後：`return mock as unknown as typeof fetch & { mock: typeof mock.mock };`
  - 所有案例的預期結果都沒有改動；修改後重新記錄 SHA-256，之後沒有再動。

### 驗證
- 實作前：13 項失敗（11 項尚未實作，另 2 項為標題與 main.ts 尚未寫）；TC-R18-08 通過。
- 實作後：`npm test` 21 項通過（後台 14 項＋原有 7 項）；`npm run typecheck` 沒有錯誤；`npm run build` 成功；全部 Python 測試 254 項通過。
- 用實際編譯產出啟動伺服器，`/admin/` 回 200，標題為「後台監測」。

### 尚未處理
- T-63：四個區塊的資料顯示（等 T-40、T-43、T-55）。
- 沒有登出按鈕（D-082 沒有登出 API）。

## 2026-11-30｜T-39：R6 風險等級與顯示

### 使用者請我做的事
1. DQ-10 照設計提案；先只寫 `tests/test_risk_level.py`，跑一次後停下來。
2. 實作到全部測試通過；打勾、寫 DEVLOG、commit、push。

### 使用者做的修改與決定（寫入 `decisions.md` D-090）
- DQ-10 採用設計提案：換算用浮點數，顯示前轉成 `Decimal` 再一般四捨五入。
- 我補充的實作細節：先取浮點數的最短十進位表示（`repr`）再轉 `Decimal`；直接 `Decimal(0.695)` 是 0.69499999…，會顯示 69%，不符合 TC-R6-06。

### 我產出的東西
- `decisions.md` D-090；`design.md` DQ-10 移到已決定、9.2 節清空；`tasks.md` T-39 解除阻塞、阻塞清單移除 DQ-10；`test-cases.md` TC-R6-06 改引 D-090。
- `tests/test_risk_level.py`：15 項（TC-R6-01～08，另加 7 項：略低於 T_low、0 與 1、T_low 比例讀自設定檔、T_high 讀設定檔（未決定時報錯）、一般四捨五入 72.5→73／70.5→71／0.5→1、邊界 0／100、經計算略小於 .5 的值捨去）。
- `app/rules/risk_level.py`：`risk_level`、`percent_text`、`display`。等級以浮點數實際值比較；百分比用 `Decimal(repr(p)) × 100` 以 `ROUND_HALF_UP` 取整數。

### 驗證
- 實作前：15 項全部失敗（尚未實作）。
- 實作後：`tests.test_risk_level` 15 項通過；全部 Python 測試 269 項通過；`npm test` 21 項通過。
- 以 SHA-256 確認 `tests/test_risk_level.py` 在實作前後沒有被修改。

### 尚未處理
- 實際的 T_high 由 T-55 產出；在那之前，不傳門檻呼叫 R6 會報錯（D-073）。
- 等級與百分比在畫面上的排列屬於 T-61。

## 2026-11-30｜T-40：R10 風險計算流程（流程邏輯）

### 使用者請我做的事
1. TQ-16 照建議；先只寫 `tests/test_risk_pipeline.py`，跑一次後停下來。
2. 實作到全部測試通過；打勾、寫 DEVLOG、commit、push。

### 發現
- 使用者說 TQ-16「照建議」，但文件中 TQ-16 一直只寫「待確認」，沒有建議方案；本次才提出建議並請使用者選擇。

### 使用者做的修改與決定（寫入 `decisions.md` D-091）
- TQ-16：送出時間 ≥ 進食時間＋30 分鐘（含剛好 30 分鐘）→ 儲存，不計算、不通知。
- 時窗結束後不再重算，也不再提供重算按鈕。
- T-40 先做流程邏輯；資料表、API、真正的模型另列 **T-45**；TC-R10-08 移到 T-71。

### 我產出的東西
- `decisions.md` D-091；`test-cases.md` TC-R1-20 填入預期結果、TQ-16 標為 D-091、新增 TC-R10-09～10；`design.md` R10；`tasks.md` T-40、新增 T-45、T-63 前置改為 T-45、T-71 加入 TC-R10-08、阻塞清單移除 TQ-16。
- `tests/test_risk_pipeline.py`：20 項。假模型可逐次指定回傳值與花費時間，假時鐘可手動前進。給使用者看之前，改寫過一次寫錯的「重算從按下時計時」案例。
- `app/rules/risk_pipeline.py`：`MealComputation`（`start`、`can_retry`、`retry`）、`Outcome`、`RetryNotAllowed`、`display_state`。每次計算：記開始時間 → 模型 → 記結束時間 → R4 → R5 → R6 → R7；模型出錯或 R4 換算出錯都交給 R5 判為失敗；重算 3 次後仍失敗為 `gave_up`。

### 驗證
- 實作前：20 項全部失敗（尚未實作）。
- 實作後：`tests.test_risk_pipeline` 20 項通過；全部 Python 測試 289 項通過；`npm test` 21 項通過。
- 以 SHA-256 確認 `tests/test_risk_pipeline.py` 在實作前後沒有被修改。

### 尚未處理
- T-45：飲食紀錄與風險結果資料表、API、接上真正的模型（等 T-31、T-32、T-52、T-55）。
- 「還沒有飲食紀錄」的說明文字（D-062）。

## 2026-11-30｜T-32：R2 飲水量補值；T-52：M1 DeepSurv 訓練程式、M2 推論

### 使用者請我做的事
1. 模擬資料存放在 `data/simulated`；做 T-52，先只寫測試。
2. 確認後（「ok」）實作；全部通過後打勾、寫 DEVLOG、commit、push。

### 使用者做的修改與決定
- D-092：資料存 `data/simulated/`、模型存 `data/model/`；網路與訓練設定照建議（1 層 16 個神經元、SGD lr 0.01／momentum 0.9、整批、最多 1000 epoch、早停後還原最佳權重、Breslow）；12 個特徵（三類 one-hot、飲水量 ÷ 1000、進食時間 sin／cos）；先做 T-32，需要 W0 的餐次先排除；「未回報」不排除。
- D-093（實作時發現後由使用者決定）：訓練時觀察時間在 30 分鐘截斷。

### 我產出的東西
- 文件：`decisions.md` D-092、D-093；`config/settings.json` 新增 `storage.simulated_dir`、`storage.model_dir`、`training.hidden_units／learning_rate／momentum／max_epochs`；`tests/test_settings.py` 同步；`test-cases.md` 新增 TC-R2-08～09；`design.md` R2、M1、M2；`tasks.md`。
- `tests/test_water_imputation.py`：14 項（TC-R2-01～09；TC-R2-04、05 在 W0 未決定時確認會報錯）。
- `app/rules/water_imputation.py`：`water_feature(meal_time, recorded_ml, history)`。
- `tests/test_train.py`：28 項（特徵、網路、存讀檔、Cox 損失手算、早停、訓練資料、可重現、還原最佳權重、H0 只用訓練＋驗證、S-7 四項、S-8）。
- `app/model/deepsurv.py`：`encode_features`、`DeepSurv`、`predict`、`save_model`、`load_model`。
- `devtools/train.py`：`cox_loss`（以 logcumsumexp 計算，同時間點取整組的風險集合）、`EarlyStopping`、`build_rows`、`train_model`、`truncate`、`fit`、`run`。

### 實作時遇到的問題
- 第一次實作後 S-7 有兩項不通過：
  - 油脂「多」：模型學到風險**較高**（＋0.30），但 30 分鐘內排便率只有 1.7%（少 7.7%）。原因：每餐追蹤到 180 分鐘時，油脂「多」的總排便率較高（49.8% vs 34.3%），Cox 比例風險模型表達不出「延後」。
  - 早晨飲水 600 vs 200 c.c.：差距 0.0000。把 K 從 20 改成 100 結果相同（最佳 epoch 都是 224），不是早停太早。
- 試跑「訓練時在 30 分鐘截斷」：油脂 −1.67、早晨飲水 ＋0.0065。經使用者同意採用（D-093），在 `fit` 中截斷；測試檔與模擬參數都沒改。
- 用 heredoc 寫 Python 檔時 shell 引號出錯，改用寫檔工具。

### 驗證
- 實作前：`test_water_imputation` 14 項、`test_train` 28 項全部失敗（尚未實作）；`test_settings` 因參數在決策時已一併加入而直接通過。
- 實作後：`test_water_imputation` 14 項、`test_train` 28 項通過（約 15 秒）；全部 Python 測試 331 項通過；`npm test` 21 項通過。
- 以 SHA-256 確認三個測試檔在實作前後沒有被修改。
- 測試沒有建立 `data/` 資料夾。

### 尚未處理
- `tasks.md`：原 T-52 的「實際訓練」另列 **T-56**（等 K 值，C-13）；T-55 改為依 T-56。
- W0 決定後，TC-R2-04、05 會自動改為檢查實際值，且需要重訓（排除的餐次會加回）。
- 早晨飲水效應學到的很小（D-093 已知限制）。
- PyTorch 載入時有「找不到 NumPy」的警告，不影響結果（T-20 已記錄）。

## 2026-11-30｜T-43：R19 後台資料彙整（彙整規則）

### 使用者請我做的事
1. 「減少比例」照建議；先只寫 `tests/test_admin_data.py`，跑一次後停下來。
2. 實作到全部測試通過；打勾、寫 DEVLOG、commit、push。

### 發現
- 與 TQ-16 相同：文件中「減少比例」只寫「到 T-43 再決定」，沒有建議方案；本次才提出建議並請使用者選擇。

### 使用者做的修改與決定（寫入 `decisions.md` D-094）
- 減少比例＝（基準期每日平均 − 追蹤期每日平均）÷ 基準期每日平均；≥ 30% 達標；基準期為 0 無法計算。
- 以長者建立日為第 1 天：基準期第 1～14 天、追蹤期第 15～28 天；兩期都滿才計算。
- T-43 先做彙整規則；後台 API 在 T-63 接上。

### 我產出的東西
- `decisions.md` D-094（並從待確認清單移除「減少比例」）；`config/settings.json` 新增 `incontinence.target_reduction`＝0.3（REQ-1-07）；`tests/test_settings.py` 同步；`test-cases.md` 新增 TC-R19-06～11；`design.md` R19；`tasks.md` T-43。
- `tests/test_admin_data.py`：18 項（TC-R19-03～11，另加：每日清單到今天為止、沒有失禁的日子為 0、台北日期、沒有計算紀錄、R17 包裝與資料不足、四項內容、模型效能只保留 5 個欄位、設定值）。
- `app/admin_data.py`：`incontinence_trend`（每日次數用 R9，平均與比例以 `Fraction` 計算）、`computation_status`、`monitoring_status`、`admin_summary`。

### 驗證
- 實作前：18 項全部失敗（尚未實作）。
- 實作後：`tests.test_admin_data` 18 項通過；全部 Python 測試 349 項通過；`npm test` 21 項通過。
- 這次我**忘了在實作前記錄測試檔的 SHA-256**，是實作後才記錄。寫完測試檔後沒有再編輯過它（之後只新增了 `app/admin_data.py`）。

### 尚未處理
- T-63：後台 API 與畫面接上四項內容。
- 計算紀錄的儲存（T-45）、模型效能的實際數字（T-55、T-73）。

## 2026-11-30｜T-56：以正式參數訓練 DeepSurv

### 使用者請我做的事
- K 值用 20，執行 T-56。

### 使用者做的決定（寫入 `decisions.md` D-095）
- K ＝ 20（C-13）；從待確認清單移除。

### 我做的事
- `config/settings.json`：`training.early_stopping_patience` 由 null 改為 20（D-095）；`tests/test_settings.py` 把它從「未決定」移到「已決定」。
- 執行 `python -m devtools.train`（約 25 秒）。

### 結果
| 項目 | 值 |
|---|---|
| 模擬資料 | 100 位 × 80 天，31,974 餐（`data/simulated/`：elders、meals、bowel_events、ground_truth、split） |
| 用於訓練與評估的餐次 | 31,953（需要 W0 而排除 21 餐，D-092） |
| 訓練 | 932 個 epoch 後早停；最佳 epoch 911；最佳驗證 loss 8.1796 |
| H0(30) | 0.062266（訓練集＋驗證集，D-078） |
| 模型檔 | `data/model/deepsurv.pt`、`model.json`、`training_summary.json` |

- 學到的方向（12:00、其他條件「適中」、375 c.c.，相對風險評分的差）：纖維 多−少 ＋0.494、刺激性 多−少 ＋0.457、油脂 多−少 −1.696、早晨 07:30 飲水 600−200 c.c. ＋1.1。方向都與模擬規則一致（S-7）。
- `data/` 不進版本庫（D-087），同樣的參數與種子可以重新產生。

### 驗證
- 全部 Python 測試通過（K 改為 20 後，`test_train` 中「K 未決定時報錯」的案例改為不檢查，其餘不變）。

### 注意
- 最佳 epoch（911）接近上限（1000），表示 lr 0.01 下訓練可能還沒完全收斂；是否調整留待 T-73 依效能結果再看（不得為了達標調整模擬參數，SP-7）。
- W0 決定後要重新訓練（排除的 21 餐會加回）。

### 下一步
- T-55：在驗證集執行 R15，產出 T_high。

## 2026-11-30｜T-55：產出 T_high（**模型未達標**）

### 使用者請我做的事
- push T-56；執行 T-55。

### 我產出的東西
- `tests/test_select_threshold.py`：3 項（只取指定集合、機率用 R4＋M2、陽性＝30 分鐘內排便）。實作前 3 項失敗（尚未實作），實作後通過；以 SHA-256 確認測試檔沒有被修改。
- `devtools/select_threshold.py`：`collect`、`run`；重新產生正式模擬資料（同參數與種子），讀 `data/model` 的模型與 H0，只在驗證集執行 R15，結果寫到 `data/model/threshold.json`。
- `decisions.md` D-096；`config/settings.json` `risk.t_high`＝0.1592715180550952；`tests/test_settings.py` 把 `risk.t_high` 從「未決定」移到「已決定」；`tasks.md` T-55。

### 結果：**模型未達標**（D-042）
| 項目 | 值 |
|---|---|
| 驗證集 | 4,747 餐，陽性 305 餐（6.4%） |
| 情況 | 沒有任何門檻能達到 Precision ≥ 70%（neither） |
| T_high（Precision 最高的門檻） | 0.1592715180550952 |
| T_low（× 0.5） | 0.0796357590275476 |
| 驗證集表現 | TP 19、FP 92、FN 286、TN 4,350；Precision 17.1%、Recall 6.2% |

- 依 D-042：系統仍以這個門檻運作，NFR-04 不通過，原型展示時要說明。
- 依 SP-7：不得為了達標回頭調整模擬參數。

### 驗證
- 全部 Python 測試 352 項通過；`npm test` 21 項通過。R6 的「T_high 讀設定檔」案例改為檢查實際的門檻（未修改測試檔）。

### 尚未處理
- T-73：在測試集上的正式驗收。
- T-56 時最佳 epoch（911）接近上限 1000，訓練可能還沒收斂；是否調整訓練設定（不是模擬參數）待使用者決定。

## 2026-11-30｜T-73：模型效能驗收（NFR-04）——**模型未達標**

### 使用者請我做的事
- push T-55；執行 T-73。

### 我產出的東西
- `tests/test_acceptance.py`：2 項（與 R4＋M2＋R16 的結果一致且只用指定集合、機率等於門檻算高風險）。實作前 2 項失敗（尚未實作），實作後通過；以 SHA-256 確認測試檔沒有被修改。
- `devtools/acceptance.py`：`evaluate_set`、`run`；正式模擬資料的測試集、`data/model` 的模型與 H0、設定檔的 T_high；結果寫到 `data/model/acceptance.json`。

### 結果：**模型未達標**（NFR-04 不通過，依 D-042 記錄）
| 項目 | 目標 | 測試集結果 |
|---|---|---|
| 餐次 | — | 4,891（陽性 309） |
| 判為高風險 | — | 101 餐（2.1%） |
| TP／FP／FN／TN | — | 20／81／289／4,501 |
| Precision | ≥ 70% | **19.8%** |
| Recall | ≥ 80% | **6.5%** |

- 測試集結果與驗證集（Precision 17.1%、Recall 6.2%）接近，沒有過度配合驗證集的跡象。
- 依 SP-7 沒有回頭調整模擬參數；也沒有用測試集結果去調整任何設定。

### 可能的原因（推測，未驗證）
- 模擬資料中，每餐 30 分鐘內是否排便的隨機性很大：平日基準、個人強度、早晨飲水、飲水不足等效應疊加，餐點特徵能解釋的部分有限。
- T-56 的最佳 epoch（911）接近上限 1000，訓練可能沒有收斂。
- DeepSurv 為比例風險模型，對「延後」型的效應只能部分表達（D-093）。

### 意義
- 依 simulation-plan 第 1 節：模擬資料能驗證「整條程式能不能學回放進去的規則」（S-7 方向都正確），不能證明真實效果。本結果表示**以目前的模擬規則與模型設定，餐後 30 分鐘排便無法被準確預測到 NFR-04 的程度**。
- 原型展示時必須說明 NFR-04 未達標（D-042 限制）。

## 2026-11-30｜U、W0 決定；重新訓練、重找門檻、重新驗收（**模型仍未達標**）

### 使用者提供的數值（寫入 `decisions.md` D-097）
- 飲水量上限 U ＝ 2,000 c.c.；W0 的每日餐次 ＝ 3 → W0 ＝ 500 c.c.。

### 我做的事
- `config/settings.json`：`water.upper_limit_ml`＝2000、`water.default_meals_per_day`＝3（D-097）；`risk.t_high`＝0.15376342145405156（D-098）。
- 測試配合決策更新（決策改變後、重跑之前）：
  - `tests/test_settings.py`：兩個參數移到「已決定」，「尚未決定」清單變成空的；`test_is_decided` 改用暫存設定檔示範 null（設定檔已沒有未決定的值）；T_high 預期值改為新值。
  - `tests/test_train.py`：「被排除的餐次」案例加上 W0 已決定時的預期——不排除任何餐次（D-092）。
  - `tests/test_water_imputation.py` 不用改：TC-R2-04、05 自動改為檢查補值＝500。
- 文件：D-097、D-098；待確認清單移除「每日餐次」；`test-cases.md` 的 U、TC-R2-04；`design.md` R2；`tasks.md` T-31（解除阻塞）、T-32、阻塞清單。
- 依 D-092 重跑：`python -m devtools.train` → `python -m devtools.select_threshold` → `python -m devtools.acceptance`。

### 結果
| 項目 | W0 決定前（D-096） | W0 決定後（D-098） |
|---|---|---|
| 使用的餐次 | 31,953（排除 21） | 31,974 |
| 最佳 epoch／停止 | 911／932 | 750／771 |
| H0(30) | 0.062266 | 0.064744 |
| T_high | 0.159272 | 0.153763 |
| 驗證集 Precision／Recall | 17.1%／6.2% | 17.6%／6.2% |
| 測試集 Precision／Recall | 19.8%／6.5% | 19.8%／6.1% |

- 依 D-042 記錄：**模型未達標**（NFR-04 不通過）。

### 下一步
- T-31（R1 飲食紀錄驗證）已解除阻塞。

## 2026-11-30｜T-31：R1 飲食紀錄驗證

### 使用者請我做的事
1. push；先只寫 `tests/test_diet_record.py`，跑一次後停下來。
2. 實作到全部測試通過；打勾、寫 DEVLOG、commit、push。

### 使用者做的修改與決定（寫入 `decisions.md` D-099）
- 飲水量**只收整數**。
- 我補充的介面規則：> U 時先回「需要確認」、確認後再送才儲存；進食時間等於送出時間可以送出（與 TC-R3-16 一致）。

### 我產出的東西
- `decisions.md` D-099；`test-cases.md` 新增 TC-R1-25（小數）、TC-R1-26（等於送出時間）；`design.md` R1；`tasks.md` T-31。
- `tests/test_diet_record.py`：32 項（TC-R1-01～22、25～26，另加：欄位沒送來當作沒填、錯誤欄位依固定順序、250.0 與 True 不算整數、晚 1 秒算未來、時間是文字、確認超量不能蓋過其他錯誤、上限讀自設定檔）。
- `app/rules/diet_record.py`：`validate_diet_record(entry, submitted_at, confirmed_over_limit=False)`，回傳 `ok`、`missing_fields`、`invalid_fields`、`needs_confirmation`；上限讀設定檔 `water.upper_limit_ml`（2,000）。

### 驗證
- 實作前：32 項全部失敗（尚未實作）。
- 實作後：`tests.test_diet_record` 32 項通過；全部 Python 測試 386 項通過；`npm test` 21 項通過。
- 實作前記錄 SHA-256，實作後確認 `tests/test_diet_record.py` 沒有被修改。

### 尚未處理
- T-45：飲食紀錄資料表、API，接上 R1、R2、R10 與模型（現在只剩這一項接線任務，前置任務都已完成）。

## 2026-11-30｜T-13：前端文字、通知圖案、食物舉例草稿

### 使用者請我做的事
- 生成前端的文字、圖案、食物舉例，放進 GitHub。

### 我產出的東西
- `content/ui-text.zh-TW.json`：前端（F1）所有畫面文字；決策固定的文字照原文；數字一律用代入值。
- `content/food-examples.json`：纖維、油脂、刺激性 × 多、適中、少，各 3 種食物與判斷提示。
- `content/icons/`：通知候選 A（時鐘）、B（鈴鐺）、C（走路）與三類成分圖示，均為原創 SVG；已轉圖檢查。
- `content/preview.html` 與 `scripts/build_content_preview.py`：給團隊審查用的預覽頁。
- `content/README.md`、`decisions.md` D-100、`tasks.md`（T-13；T-60、T-61 阻塞解除）。

### 補充
- 原本放在 `content-draft` 分支並編為 D-097，但 `main` 已有新的 D-097（飲水量上限 U），因此改編為 D-100，直接加在最新的 `main` 上；`content-draft` 分支已不再使用。

### 尚未處理
- 食物舉例由另一位組員檢查；通知候選依 D-061 審查並選出一個（T-72）。

## 2026-11-30｜文件：D-101（T-45 規格）、D-102（T-60、T-46 規格）；處理編號衝突

### 使用者請我做的事
- 先 commit 文件改動（T-45 的測試與實作、T-60 的測試尚未完成）。

### 發生的事
- 另一個工作階段做 T-13（`content/` 草稿，commit `39dc25d`）時，先 `git stash` 了我尚未 commit 的 T-45 文件，再還原，造成 `decisions.md` 衝突：兩邊各有一條 D-100。
- 處理：兩條都保留；T-13 的「前端文字、通知圖案、食物舉例的草稿」維持 **D-100**；T-45 的「飲食紀錄與風險 API」改編為 **D-101**，`tasks.md`、`test-cases.md`、`design.md`、`tests/test_risk_api.py` 的引用一起改。
- `stash@{0}` 仍保留作為備份；根目錄有一個 `tash` 檔（內容是 git 的輸出訊息，疑似打錯指令產生），都沒有刪除，等使用者決定。

### 這次 commit 的文件
- `decisions.md`：D-101（飲食與風險 API；T-46 另列）、D-102（前端文字與數值來源、`GET /api/ui`、建立長者畫面、T-46 的 API 規格、排便日誌的顯示規則、TC-R12-09 與 TC-F-02 改為人工或整合檢查）。
- `tasks.md`：T-45、新增 T-46、T-60 的範圍。
- `test-cases.md`：11.5c 節 TC-API-01～16。
- `design.md`：R11、R20。

### 尚未處理
- T-45：測試（`tests/test_risk_api.py`）已寫、尚未實作，這次沒有 commit。
- T-60：等使用者提供 `content/ui-text.zh-TW.json` 缺少的文字（欄位分隔符號、飲水量小數提示、日誌時間格式、建立長者畫面）。

## 2026-11-30｜T-45：飲食紀錄與風險 API（接上真正的模型）

### 使用者請我做的事
- 實作 T-45 到全部測試通過；打勾、寫 DEVLOG、commit、push。（測試與規格 D-101 已在先前寫好並確認。）

### 我產出的東西
- `app/storage.py`（R11）：新增 `diet_records`（照顧者填的飲水量與補值分開存）、`computations`（每一次計算一筆）兩張表，同樣有擋 UPDATE／DELETE 的觸發器；方法 `add_diet_record`、`list_diet_records`、`add_computation`、`list_computations`。既有資料庫第一次開啟時會自動補上新表（`CREATE TABLE IF NOT EXISTS`）。
- `app/rules/risk_pipeline.py`（R10）：新增 `MealComputation.resume`，依資料庫紀錄還原重算狀態。
- `app/risk_service.py`（新增）：串起 R1 → R11 → R2 → M2 → R10（R4～R7）→ R11；送出時間用伺服器時鐘；高風險時新增或沿用通知；沒有模型時計算一律失敗。
- `app/server.py`（R20）：`POST /api/diet-records`、`GET /api/risk/current`、`POST /api/risk/retry`；`create_server` 新增 `storage`、`model_dir`、`clock`（皆可省略）；資料庫第一次用到時才開啟；資料寫入的請求一次處理一個；啟動時找不到模型會在終端機提醒。

### 驗證
- 實作前：`tests/test_risk_api.py` 22 項中 21 項錯誤（尚未實作），1 項（設定檔 T_high）通過。
- 實作後：`tests.test_risk_api` 22 項通過；全部 Python 測試 408 項通過；`npm test` 21 項通過。
- 實作前記錄 SHA-256，確認 `test_risk_api.py`、`test_server.py`、`test_storage.py`、`test_risk_pipeline.py` 都沒有被修改。
- 用 T-56 訓練好的真正模型與暫存資料庫實際呼叫：07:30 早餐（纖維多、刺激性多、喝 600 c.c.）→ 22%、高風險、新增通知；07:35 一餐（纖維少、油脂多、飲水留空 → 補 500）→ 2%、低風險。

### 尚未處理
- T-46：建立長者、排便日誌、按鈕紀錄、通知回報、每日失禁、`GET /api/ui` 的 API。
- T-63：後台接上計算紀錄與模型效能。

## 2026-11-30｜T-46：其他前端 API（長者、排便日誌、每日失禁、通知、畫面內容）

### 使用者請我做的事
1. T-46：先寫測試，跑一次後停下來（照先前的流程）。
2. 使用者確認（「ok」）後實作；全部通過後打勾、寫 DEVLOG、commit、push。

### 使用者做的修改與決定（寫入 `decisions.md` D-103）
- 長者、按鈕紀錄、回報、目前通知、排便日誌查看、`/api/ui` 的規格照 Claude 的建議。
- 稱呼：去掉前後空白後不可為空。
- 排便日誌排序：依排便時間（沒有則送出時間）新的在上；同時間後送出的在上。
- 目前通知的查詢 API 也放進 T-46（供 T-61 使用）。

### 我產出的東西
- `decisions.md` D-103；`test-cases.md` 新增 11.5d 節 TC-APP-01～13；`tasks.md` T-46。
- `tests/test_app_api.py`：21 項（TC-APP-01～13，另加：格式錯誤 400、忽略裝置送出時間、日誌欄位格式、不合法頁碼、不合法日期）。
- `app/app_service.py`（新增）：長者、排便日誌（R3 → R11；排序與分頁）、每日失禁（R9）、按鈕紀錄、回報（R8）、目前通知（R7 的排定與實際出現時間）、畫面內容（`content/` 每次重新讀檔，不含 `_meta`；圖示以 `icons/檔名` 為鍵）。
- `app/server.py`：加上上述路徑；通知編號不是數字時回 404。

### 驗證
- 實作前：21 項全部失敗（API 不存在，回 404）。
- 實作後：`tests.test_app_api` 21 項通過；全部 Python 測試 429 項通過；`npm test` 21 項通過。
- 實作前記錄 SHA-256，確認 `test_app_api.py`、`test_risk_api.py`、`test_server.py` 沒有被修改。

### 尚未處理
- T-60：等使用者提供 `content/ui-text.zh-TW.json` 缺少的文字。
- T-61、T-63。

## 2026-11-30｜T-60：F1 前端（建立長者、飲食紀錄、排便日誌、查看日誌、每日失禁）

### 使用者請我做的事
1. 畫面文字一律讀 `content/ui-text.zh-TW.json`、食物舉例讀 `content/food-examples.json`，程式中不寫死任何文字或數字；先寫測試。
2. 使用者後來請 Claude 補齊 `content/` 缺少的文字，並開始實作。
3. 中途使用者打了「reset」；我列出可能的意思詢問，使用者回覆「繼續剛才的任務」，沒有捨棄任何改動。

### 決定（`decisions.md` D-104）
- `content/` 補上 `validation.field_separator`、`diary.time_format`、`setup.*`（Claude 起草，仍為待審查的草稿，D-100）；`validation.water_not_positive` 改為同時涵蓋「≤ 0」與「不是整數」，因為伺服器不區分兩者、前端不自行判斷（design B5）。`content/README.md` 記下這些變更。
- 伺服器收到的時間一律換算成台北時間再存、再回傳；前端直接取回傳文字中的月、日、時、分顯示。
- 「不寫死」的檢查：`frontend/app/` 的程式去掉註解後不得有中文字、不得有 0 和 1 以外的數字。

### 我產出的東西
- `tests/test_time_zone.py`（2 項）＋ `app/risk_service.py` 的 `_parse_time` 換算成台北時間（排便日誌也共用）。
- `frontend/tests/app.test.ts`：37 項（工具函式、建立長者、主畫面、飲食紀錄、排便日誌、查看日誌與每日失禁、程式碼檢查）；用 `content/` 的實際檔案當畫面內容、用假的伺服器回應。
- `frontend/app/app.ts`：`fill`、`formatTime`、`fontSizeViolations`、`startApp`；`frontend/app/main.ts` 只呼叫 `startApp`；`frontend/app/style.css`：表單元件沿用根元素字體（D-013）與基本版面；`frontend/tsconfig.json` 開啟 `resolveJsonModule`。
  - 完全連不到伺服器時拿不到 `/api/ui`，這一句「無法連線」改在編譯時從 `content/ui-text.zh-TW.json` 讀入（文字仍來自 content 檔）。
  - 判斷成功與否用 `response.ok` 與伺服器回傳的錯誤代碼，不寫狀態碼數字。

### 實作時遇到的問題
- 字體檢查：jsdom 給標題的字體是「2em」這種相對值，直接取數字會誤判成 2px；改為依父元素、根元素換算成像素。
- 日誌畫面：「今天失禁 N 次」原本在資料載入前就建好（內容空白），改成資料載入後才建立。
- 測試檔都沒有修改（實作前記錄 SHA-256，實作後確認）。

### 驗證
- 實作前：`app.test.ts` 31 項失敗（尚未實作）；`test_time_zone.py` 2 項失敗（時間沒有換算）。
- 實作後：`npm test` 58 項通過（新 37 項＋原有 21 項）；`npm run typecheck` 沒有錯誤；全部 Python 測試通過。
- TC-F-02（人工）：`npm run build` 成功；用伺服器開啟 `/`，頁面語言為 zh-Hant-TW、載入編譯後的程式；`/api/ui` 回傳文字、食物舉例、設定數值。
- 尚未在真正的瀏覽器中操作畫面；TC-R12-09 依 D-102 移到 T-72 人工審查。

### 尚未處理
- `content/` 草稿（含這次補的文字）待團隊審查。
- T-61：風險顯示、通知與回報（通知圖案與文字待 T-72 選定）；T-63：後台資料顯示。

## 2026-11-30｜T-63：後台四項內容的資料顯示

### 使用者請我做的事
- push T-60；做 T-63。

### 使用者做的決定（寫入 `decisions.md` D-105）
- `GET /api/admin/summary` 的規格與資料來源、後台四個區塊的顯示方式與文字，都照 Claude 的建議。

### 我產出的東西
- `tests/test_admin_api.py`：8 項（需登入、去識別化、空的系統、模型效能讀 acceptance.json、兩期完整的趨勢與文字、回報計入與基準期為 0、計算次數與秒數（「不計算」不算；0.25→0.3、0.15→0.2 一般四捨五入）、監控低於 50% 標註）。
- `frontend/tests/admin_dashboard.test.ts`：8 項（尚無資料／資料不足、模型效能、趨勢表格與平均與減少比例、期間未滿與基準期為 0、計算狀況、監控標註與不標註、不顯示排除項目）。
- `app/admin_service.py`（新增）：組合 R19 的內容並加上顯示文字（百分比用 R6 的 `percent_text`；平均與秒數用 `one_decimal`，與 D-090 同樣先取最短十進位表示再一般四捨五入）。
- `app/server.py`：`/api/admin/summary`（先檢查登入）；伺服器記住 `model_dir` 與時鐘。
- `frontend/admin/admin.ts`：登入後先畫出四個區塊（「尚無資料」），再呼叫 `/api/admin/summary` 填入；取不到資料時維持「尚無資料」；文字依 D-105 寫在 `TEXT`。

### 驗證
- 實作前：後端 7 項、前端 8 項失敗（API 與畫面尚未實作）。
- 實作後：全部 Python 測試 439 項通過；`npm test` 66 項通過；`npm run typecheck` 沒有錯誤；`npm run build` 成功。
- 實作前記錄 SHA-256，確認 `test_admin_api.py`、`admin_dashboard.test.ts`、`admin.test.ts` 沒有被修改。
- 用真正的模型效能檔與暫存資料庫實際呼叫：模型效能顯示 Precision 20%、Recall 6%（目標 70%、80%）、未達標。

### 發現
- 實際一次計算只花約 0.0025 秒，四捨五入到小數 1 位後顯示「0.0 秒」，看不出差異。D-105 定的是小數 1 位，這次沒有改；是否改成毫秒或更多位數，待使用者決定。

### 尚未處理
- T-61（等 T-72 選出通知圖案與文字）、T-70～T-72。

## 2026-11-30｜T-70：邊界規則測試 B1～B6

### 使用者請我做的事
- push T-63；做 T-70。

### 我產出的東西
- `test-cases.md`：新增 11.5e 節 TC-B1～B6，寫明每條規則怎麼檢查。
- `tests/test_boundaries.py`：15 項，檢查程式碼結構：
  - B1：M2 不 import 資料庫、R 模組、伺服器、網路；只有 `risk_service` 與 `server` 使用 M2；`predict` 回傳一個數字。
  - B2：R11 沒有修改刪除方法、每張表都有擋 UPDATE／DELETE 的觸發器；補值另存一欄；計算紀錄不存 r；R10 中 r 只交給 `convert`（R4）與 `check_output`（R5）。
  - B3：`app/` 中只有 R10 呼叫 R4 換算，且 R10 呼叫 R5；只有 `risk_service` 呼叫 `predict`。
  - B4：`app/`、`devtools/` 沒有生成式 AI 或對外連線的函式庫；等級、通知時間、標籤、統計、監控、檢查等函式只定義在 `app/rules/`。
  - B5：`frontend/app/`、`frontend/admin/` 只呼叫 `/api/` 開頭的網址、沒有外部網址；程式中沒有設定檔裡的規則數值。
  - B6：後台只呼叫 `/api/admin/`；`/api/admin/summary` 的輸出沒有稱呼與任何編號欄位。

### 驗證
- 這是只寫測試的任務；15 項第一次執行就全部通過（程式本來就遵守邊界）。
- 為了確認測試抓得到違規，暫時在 `app/model/deepsurv.py` 加 `import sqlite3`、在 `frontend/admin/admin.ts` 加呼叫 `/api/bowel-logs` 與數值 2000、在 `app/admin_service.py` 定義 `risk_level`：B1、B4、B5、B6 對應的 4 項都失敗；之後還原三個檔案，再跑一次全部通過。
- 全部 Python 測試通過。

### 尚未處理
- T-61、T-71、T-72。

## 2026-11-30｜後台計算花費時間改用毫秒（D-106，修正 T-63）

### 使用者請我做的事
- 後台的計算花費時間改成毫秒顯示。

### 決定（`decisions.md` D-106）
- 一般四捨五入到**整數毫秒**（小數位數使用者沒有指定，由 Claude 預設，可再調整）。
- API 欄位改為 `max_ms_text`、`mean_ms_text`；後台文字改為「花費時間：最長 {max} 毫秒、平均 {mean} 毫秒」。

### 我做的事
- 先改測試（決策改變）：`tests/test_admin_api.py`、`frontend/tests/admin_dashboard.test.ts` 的欄位名稱、範例資料與預期文字（0.0025、0.0005 秒 → 最長 3、平均 2 毫秒）；改後 3 項失敗。
- 再改程式：`app/admin_service.py` 新增 `whole_milliseconds`（與 D-090 相同，先取最短十進位表示再一般四捨五入）；`frontend/admin/admin.ts` 的文字與欄位。
- 改程式前記錄 SHA-256，確認兩個測試檔之後沒有再被修改。

### 驗證
- 全部 Python 測試 454 項通過；`npm test` 66 項通過；型別檢查沒有錯誤；`npm run build` 成功。

## 2026-11-30｜T-61 F1 前端：風險顯示、通知與回報、0／5／10 分鐘再提醒（D-107、D-108）

### 使用者請我做的事
- 繼續還沒完成的任務。T-72（人工審查）需要組員與不知情的人，Claude 做不了；T-71 要等 T-61，所以做 T-61。

### 決定
- D-107：通知文字「該去放鬆一下囉」（使用者指定）、圖案用候選 B 的鈴鐺；使用者表示正式定案。`content/` 新增候選 D 並設為 `selected`。T-72 的人工審查仍要組內完成，不打勾。
- D-108（使用者採用 Claude 的建議）：
  - 開頁、送出飲食紀錄或重新計算後立刻查通知，另外每 30 秒查一次（`ui.notification_poll_seconds`）。
  - 通知在「已到的提醒時間 ≤ 現在 ≤ 進行中結束」且沒按過「知道了」時全畫面顯示；顯示後留著直到按「知道了」；第 5、10 分鐘依伺服器的 `shown_times` 再提醒。
  - 新增「目前狀況」分頁（風險＋回報）；送出飲食紀錄成功後自動切過去。
  - Claude 補充：R7 新增 `in_progress_until`，通知 API 多回傳這個欄位（再提醒被取消時，`scheduled_times` 的最後一個會早於第 10 分鐘）；`risk.probability` 去掉重複的「%」。

### 我做的事
- 先改文件：`decisions.md`（D-107、D-108、待確認表第 4 項）、`content/ui-text.zh-TW.json`、`content/README.md`、`content/preview.html`、`config/settings.json`、`tasks.md`。
- 先寫測試並確認失敗：`tests/test_notification.py`（2 項）、`tests/test_app_api.py`（2 項欄位）、`tests/test_settings.py`（參數清單）、`frontend/tests/app.test.ts`（假伺服器預設回應、導覽多「目前狀況」）、新檔 `frontend/tests/app_risk.test.ts`（20 項）。
- 實作：`app/rules/notification.py` 新增 `in_progress_until`、`is_in_progress` 改用它；`app/app_service.py` 回傳 `in_progress_until` 與 `notification_poll_ms`；`frontend/app/app.ts` 新增目前狀況分頁、回報、通知與再提醒計時；`frontend/app/style.css` 新增全畫面通知樣式。
- 實作前記錄測試檔的 SHA-256。實作後有 3 項是測試本身的問題，**經使用者同意**修改測試：
  - `app.test.ts` TC-R1-23 的允許按鈕清單加 `"risk"`（新的導覽按鈕）。
  - `app_risk.test.ts` 圖案比對改成先放進 DOM 再比（jsdom 會把 `<path/>` 改寫成 `<path></path>`）。
  - `app_risk.test.ts` 輪詢測試改成檢查 `setInterval` 以設定的毫秒數註冊、推 30 秒後新通知出現（`vi.waitFor` 會推動假時鐘，「差 1 毫秒」的判斷不準）。
  - 修改後重新記錄這兩個檔的 SHA-256 並確認沒有再變動；三個 Python 測試檔與實作前相同。

### 驗證
- 全部 Python 測試 456 項通過；`npm test` 86 項通過；型別檢查沒有錯誤；`npm run build` 成功。

### 已知限制
- 尚未在真正的瀏覽器中操作；手機瀏覽器在背景時計時器可能被暫停（L7）。
- 通知文字尚未經過 D-061 的審查（T-72）。

### 尚未處理
- T-71（範例情境整合測試）、T-72（通知文字人工審查）。

## 2026-11-30｜T-71 範例情境整合測試（TC-000、TC-R10-08、NFR-01）

### 使用者請我做的事
- T-71，先只寫測試；確認後實作、打勾、寫 DEVLOG、commit、push。

### 我做的事
- 先寫測試：
  - `tests/test_integration.py`（真的伺服器＋資料庫＋模型，經由 HTTP）：
    - TC-000：補值 250 毫升且原始輸入仍是留空、高風險、時窗 12:00～12:30、通知 12:01／12:06／12:11，12:07 按「知道了」後只出現 2 次、標籤＝有排便、日誌維持 1 筆、今天失禁 2 次、評估 TP 1 筆；後台計算紀錄可見且不含稱呼。
    - TC-R10-08：沒有模型時計算失敗，新增排便日誌、查看日誌、查看統計照常。
    - NFR-01（伺服器端）：前端程式呼叫的每個 API 都存在。
    - 這 3 項第一次執行就通過（功能已在前面的任務完成）。
  - `frontend/tests/e2e.test.ts`（NFR-01）：前端程式接上真的伺服器，依序操作建立長者、飲食紀錄、風險、通知與「知道了」、回報、排便日誌、查看日誌與每日失禁，最後檢查字體。第一次執行失敗（沒有 `devtools.e2e_server`）。
- 實作：`devtools/e2e_server.py`——在工作資料夾建立全新資料庫與一律高風險的測試模型（固定種子、H0＝5，與 TC-000 的替身相同），聽本機隨機埠、用真的時鐘，印出 `{"port": 埠號}`。只供測試使用。
- 實作前記錄兩個測試檔的 SHA-256，實作後確認沒有被修改。

### 驗證
- 全部 Python 測試 459 項通過；`npm test` 87 項通過；型別檢查沒有錯誤；`npm run build` 成功；測試結束後沒有殘留的伺服器程序。

### 發現的問題（尚未處理，待使用者決定）
- 最新一筆飲食紀錄如果沒有任何計算紀錄，`GET /api/risk/current` 與 `POST /api/risk/retry` 會讓連線直接中斷（`IndexError`，不回錯誤訊息）。正常操作下每筆飲食紀錄都會立刻有計算紀錄，只有伺服器在兩次寫入之間當掉時才會出現。規格與決策都沒有寫這種情況要回什麼。

### 已知限制
- jsdom 不是真的瀏覽器；在真的瀏覽器中操作仍需人工確認。
- 端到端測試用真的時鐘；剛好在午夜前後執行時，「今天」的失禁次數可能跨日。

### 尚未處理
- T-72（通知文字人工審查，需組員與不知情的人）。

## 2026-11-30｜T-74 計算中斷與伺服器非預期錯誤（D-109）

### 使用者請我做的事
- 針對 T-71 發現的斷線問題給建議；使用者採用建議，先只寫測試，確認後實作、打勾、寫 DEVLOG、commit、push。

### 決定（`decisions.md` D-109）
- 最新一筆飲食紀錄沒有計算紀錄（計算中斷）→ 由 R10 還原為「計算失敗」：顯示「目前無法計算」，中斷的那一次算第一次計算，之後依 D-053、D-091 可重新計算；補登已超過時間的則為「不計算」（Claude 補充，使用者同意）。不補寫計算紀錄。
- API 處理中的非預期錯誤 → 500 `{"error": "server_error"}`，錯誤記到伺服器 log，之後照常服務。

### 我做的事
- 先改文件：`decisions.md`（D-109）、`tasks.md`（新增 T-74）。
- 先寫測試並確認失敗：`tests/test_interrupted.py` 12 項（R10 規則 6 項、風險 API 4 項、非預期錯誤 2 項），失敗原因為缺少 `MealComputation.interrupted`、`IndexError` 與連線中斷。
- 實作：
  - `app/rules/risk_pipeline.py` 新增 `MealComputation.interrupted`。
  - `app/risk_service.py`：沒有計算紀錄時改用 `interrupted` 還原，回傳與一般失敗相同的欄位。
  - `app/server.py`：`do_GET`、`do_POST` 包一層 `_safely`，非預期錯誤記 log 並回 500。
- 實作前記錄測試檔 SHA-256，實作後確認沒有被修改。

### 驗證
- 全部 Python 測試 471 項通過；`npm test` 87 項通過。
- 手動確認：故意出錯時，伺服器 log 有記下請求網址與錯誤追蹤（Python 內建伺服器會把換行顯示成 `\x0a`，同一行較難讀）。

### 已知限制
- 中斷的那一次沒有計算紀錄，後台的計算次數、失敗次數不會算到它。
- 500 回應不說明原因，原因只在伺服器 log。

### 尚未處理
- T-72（通知文字人工審查，需組員與不知情的人）。

## 2026-11-30｜非預期錯誤的 log 分行顯示（D-110，補充 T-74）

### 使用者請我做的事
- log 改成分行顯示。

### 決定（`decisions.md` D-110）
- 第一行沿用內建格式「時間、來源、非預期錯誤：方法 網址」；錯誤追蹤接在下面，每一行各自一行。
- 換行以外的控制字元仍轉成 `\x..`，避免請求內容偽造出假的 log 行（Claude 補充；原本內建伺服器就有這個保護）。

### 我做的事
- 先寫測試並確認失敗：`tests/test_interrupted.py` 新增 2 項（標頭下一行就是 `Traceback`、不再出現 `\x0a`；錯誤訊息中的 `\r` 仍轉成 `\x0d`）。
- 實作：`app/server.py` 的 `_safely` 改為標頭用 `log_error`，錯誤追蹤逐行轉換控制字元後一次寫到標準錯誤輸出（避免和其他請求的 log 交錯）。
- 實作前記錄測試檔 SHA-256，實作後確認沒有被修改。

### 驗證
- 全部 Python 測試 473 項通過；`npm test` 87 項通過。

## 2026-12-01｜T-72 通知文字人工審查（D-111）

### 使用者請我做的事
- 準備審查資料；審查完成後回報「三項全部通過」，審查紀錄先略過。

### 我做的事
- 準備審查資料頁（Artifact，私人頁面，由使用者分享給組員）：通知畫面與受測模式、不知情者測試流程與紀錄表、簽核表、TC-R12-09 功能檢查表、食物舉例檢查表；「找誰、幾位」與「上廁所算不算猜到」標示為組內先決定，未自行填入。
- 記錄審查結果：`decisions.md` 新增 D-111，更新待確認表第 1、4、5 項；`tasks.md` 打勾 T-72 並更新阻塞清單；`content/README.md` 標示食物舉例與通知已通過審查。

### 審查結果（使用者回報）
- 通知（鈴鐺＋「該去放鬆一下囉」）：兩位組員同意，不知情的人猜不出和排便有關 → 通過。
- TC-R12-09：沒有任何限制或阻止長者如廁的功能 → 通過。
- 食物舉例：另一位組員檢查 → 通過。

### 已知限制
- 簽核表、測試紀錄表等審查紀錄未提供，無法從紀錄重現審查過程。
- 「不知情的人」找誰、幾位，以及回答「上廁所」算不算猜到，仍為待確認（D-061）。
- 其他畫面說明文字的檢查（C-07）不屬於 T-72，仍待組員檢查。

### 狀態
- `tasks.md` 的任務全部打勾。

## 2026-12-01｜C-07 說明文字審查（D-112）

### 使用者請我做的事
- 準備 C-07 說明文字審查用的資料；審查完成後回報「全部通過，文字不用改」，審查紀錄先略過。

### 我做的事
- 準備審查資料頁（Artifact，私人頁面）：沒有資料時的兩個畫面示意、所有可修改文字的編號清單（依畫面分組，附代入範例）、檢查注意事項、決策固定的文字。用程式比對 `content/ui-text.zh-TW.json`，確認沒有漏列；發現「失禁次數」（`diary.daily_incontinence`）畫面沒有用到，在頁面上註明。
- 記錄結果：`decisions.md` 新增 D-112、待確認表第 6 項標為已通過；`content/README.md` 標示畫面文字已通過檢查。文字內容沒有修改，不需要重跑測試。

### 已知限制
- 意見表等審查紀錄未提供；幾位組員檢查、怎樣算通過也沒有提供。
- 「失禁次數」保留在 content 中，畫面沒有用到。

## 2026-12-01｜文獻查證清單（未寫入決策）

### 使用者請我做的事
- 準備文獻查證用的資料；之後指示「文獻先列為待確認」。

### 我做的事
- 準備查證清單頁（Artifact，私人頁面）：9 項待補文獻（Breslow、法規名稱、參考文獻 2～4、餐後排便與 L1～L4、飲水上限出處、《常春月刊》、Balk 三個模擬參數），每項附要查什麼、用在哪裡、公開搜尋的線索、查不到時怎麼辦。
- 依使用者指示，`decisions.md` 不修改，所有文獻維持待確認（待確認表第 2、7、8、9、11 項）。

### 搜尋時發現的疑點（線索，未核對原文）
- 參考文獻 2：搜尋找不到「台灣約 2.2%」的出處；找到的臺大 2003 年社區調查為 13.1%。
- 參考文獻 4：找不到作者、日期、篇名完全相符的 Fawkes (2026) 文章。
- 參考文獻 3（PMC11730781）：PMC 擋下自動讀取，沒有取得任何資訊。

## 2026-12-01｜飲水數值出處查證資料（未寫入決策）

### 使用者請我做的事
- 準備飲水上限出處查證用的資料；之後指示「飲水上限先列為待確認」。

### 我做的事
- 準備查證資料頁（Artifact，私人頁面）：U（2,000 c.c.／一餐）、長期飲水不足門檻（1,500 c.c.／天）、W0（500 c.c.／餐）三個數值的用途、目前出處、公開搜尋線索、查不到時的處理，並以刻度圖對照「一天」與「一餐或一小時」的建議。
- 依使用者指示，`decisions.md` 不修改，維持待確認（待確認表第 2、11 項）。

### 搜尋時發現的疑點（線索，未核對原文）
- U 是一餐的提醒門檻，找得到的官方建議都是一天的總量；另有醫療機構建議一小時不超過約 1 公升。一天的建議量不能直接當成 U 的出處。
- 找到的《常春月刊》轉載文章數字（女性 1,600～2,000、男性 2,000～2,600 毫升）與使用者提供的「1,500～2,000 c.c. 以上」不完全相同，可能不是同一篇。
- 國健署 2026 新版飲食指南的飲水數字，各報導不一致。

## 2026-12-01｜修正 tasks.md 的 T-73 Recall

### 使用者請我做的事
- 把 tasks.md T-73 列中的「Recall 6.5%」改掉。

### 我做的事
- 改為 6.1%，與 `decisions.md` D-098 及 `data/model/acceptance.json`（Recall 0.0615）一致；6.5% 是重新訓練（D-097）前的結果，當時沒有同步更新。

## 2026-12-01｜正式版待確認事項的討論資料（未寫入決策）

### 使用者請我做的事
- 準備正式版待確認事項的資料；之後指示「正式版先列為待確認」。

### 我做的事
- 準備討論資料頁（Artifact，私人頁面）：5 件要決定的事（真實資料來源與規模、雲端存放、訓練資料與標籤、重新評估與監控、長者接收通知的裝置），依先後關係排列；以及已決定正式版要做的事（更換 PIN 與鎖定、同意程序與法規、機構多對一）。
- 依使用者指示，`decisions.md` 不修改，維持待確認（待確認表第 12 項）。

### 提醒
- 後台 PIN 0000 寫在 `config/settings.json` 並放進公開的 repo，等於公開；D-065、D-073、D-081 已決定正式版必須更換並加上鎖定。

## 2026-12-01｜不知情受測者人選的討論資料（未寫入決策）

### 使用者請我做的事
- 準備不知情受測者人選的討論資料；之後指示「受測者人選先列為待確認」。

### 我做的事
- 準備討論資料頁（Artifact，私人頁面）：可能看到通知的旁人示意圖，以及四個要決定的問題（找誰、找幾位、怎樣算猜到、何時重測與 T-72 是否補紀錄）。
- 依使用者指示，`decisions.md` 不修改，維持待確認（待確認表第 5 項）。

## 2026-12-01｜模擬參數調整的討論資料（未寫入決策）

### 使用者請我做的事
- 準備模擬參數調整的討論資料；之後指示「模擬參數先列為待確認」。

### 我做的事
- 準備討論資料頁（Artifact，私人頁面）：SP-7 的限制（不得為了達標而調整）與可以調整的理由、48 個參數依依據的分布（文獻 3、專家意見 1、自訂 44）、試跑看到的 7 個現象與相關參數、調整後要重做的流程（D-092）、完整參數表（由 `config/simulation.json` 產生）。
- 依使用者指示，`decisions.md` 與 `config/simulation.json` 都不修改，維持待確認（待確認表第 3 項）。

### 討論資料中最值得注意的現象
- 規劃是每人每天平均排便約 1 次，實際模擬為 2.13 次（餐後反應疊加在平日基準上）。這是寫實程度的問題，與模型結果無關。

## 2026-12-01｜T-14：待確認事項的建議方案寫入決策

### 使用者請我做的事
- 依五份討論資料（模擬參數、飲水數值出處、不知情受測者、文獻查證、正式版），提供可行性較高的方案；不影響 MVP 的先保留待確認。之後指示「都寫進去」。

### 我產出的東西
- `decisions.md`：D-113（飲水數值出處）、D-114（模擬參數維持不調整）、D-115（受測者標準、補做 T-72 紀錄）、D-116（文獻與法規處理方式）、D-117（正式版事項、repo 改為 Private）；待確認表更新為 2026-12-01 版。
- `tasks.md`：T-14 打勾；新增 T-75（補做受測紀錄）、T-76（文獻查證，期末報告前）。
- 用網路搜尋查 PMC11730781，仍找不到篇名，維持由組員用瀏覽器核對。

### 使用者做的修改與決定
- 採用全部建議。

### 尚未處理
- T-75、T-76；GitHub repo 改為 Private（使用者在 GitHub 設定）。
- 本次只改文件，沒有修改程式或設定檔，未重跑測試。

## 2026-12-01｜T-77 理論上限分析（D-118）

### 使用者請我做的事
- 新增任務：用 data/simulated 的 ground_truth.json，以模擬器真正的每分鐘機率算出每餐「30 分鐘內排便」的機率，在同一份測試集上用 R15 找門檻，算 Precision、Recall 的理論上限。只分析，不改模擬參數、不改模型。

### 決定（`decisions.md` D-118）
- `ground_truth.json` 只存參數與實際飲水量，沒有每分鐘機率；改用 elders.csv、meals.csv、ground_truth.json 重建，直接呼叫模擬器原本的 `_hazard`（不另寫公式）。
- 使用者選擇兩種都算：A 不看排便歷史（不用排便歷史的模型能達到的上限，與 T-73 比較）、B 含排便歷史（不應期 120 分鐘內不算；模擬世界中任何模型的上限）。
- 門檻在測試集上直接用 R15 挑，比 T-73 的做法樂觀，適合當上限。

### 我做的事
- 先寫測試並確認失敗：`tests/test_oracle_bound.py` 18 項（逐分鐘相乘、不含進食同一分鐘、含第 30 分鐘、早於下一餐、模擬結束、不應期、重建的每分鐘機率與模擬器完全相同、標籤與 meal_outcomes 相同、參數取自 ground_truth.json、B ≤ A、陽性餐次的 B 不為 0、只在測試集執行 R15 兩次、不寫入檔案）。
- 實作：`devtools/oracle_bound.py`。實作前記錄測試檔 SHA-256，實作後確認沒有被修改。
- 執行：`python -m devtools.oracle_bound`（約 3 秒）；執行前後 `data/simulated/` 的檔案 SHA-256 相同。

### 結果（測試集 4,891 餐，陽性 309 餐＝6.32%，與 T-73 相同）
| | 平均機率 | T_high | TP／FP／FN／TN | Precision | Recall | R15 情況 |
|---|---|---|---|---|---|---|
| T-73 模型（驗證集挑門檻） | — | 0.154 | 19／77／290／4,505 | 19.8% | 6.1% | 未達標 |
| A 不看排便歷史（上限） | 6.91% | 0.235 | 24／78／285／4,504 | 23.5% | 7.8% | neither |
| B 含排便歷史（上限） | 6.07% | 0.229 | 27／71／282／4,511 | 27.6% | 8.7% | neither |

- 測試集中每餐真正機率的最大值：A 38.0%、B 36.7%；沒有任何一餐 ≥ 50%，≥ 30% 的只有 3 餐（A）／2 餐（B）。
- B 的平均機率 6.07% 與實際陽性比例 6.32% 接近（B 是真正的機率，差距屬抽樣誤差）；A 沒有扣掉不應期，平均偏高。

### 解讀
- 即使完全知道模擬器的機率，Precision 也只有 23.5%（A）／27.6%（B），Recall 不到 9%；R15 都落在「都沒達 Precision 目標」的情況。
- 因為每一餐真正的機率最高只有約 38%，任何門檻挑出的餐次，預期 Precision 都不會超過約 38%；在目前的模擬規則下，NFR-04 的 Precision ≥ 70% **任何模型都不可能達到**。
- T-73 模型的 Precision 19.8% 約為上限 A（23.5%）的 84%：未達標主要來自模擬資料本身的隨機性，而不是模型沒學好。
- 這只是「目前模擬規則」下的結論；模擬規則本身沒有依據（D-083），不能推論真實情況。依 SP-7，不據此調整模擬參數。

### 驗證
- 全部 Python 測試 491 項通過。

### 編號更正
- 這項工作進行中，另一個 session 已 commit 並 push `04af5ff`（D-113～D-117、T-75、T-76）。本任務原本用的 D-113、T-75 與其重複，改為 **D-118**、**T-77**（commit `b038ffa` 的訊息仍寫 T-75、D-113）。
- 一併更新 `devtools/oracle_bound.py` 與 `tests/test_oracle_bound.py` 開頭說明中的編號（只改註解，測試內容不變）。

## 2026-12-07｜T-78 F1 前端畫面樣式（D-119）

### 使用者請我做的事
- 回報前端的 Tailwind 沒有渲染出來；確認原因後，請我補上畫面樣式，先寫測試，再實作、打勾、寫 DEVLOG、commit、push。

### 原因
- Tailwind 有正常編譯與載入（伺服器回傳 200、`text/css`），但 F1 只用了少數自訂 class，沒有做畫面設計；Tailwind 的基礎重設把按鈕外框與底色、標題大小都清掉，按鈕看起來和文字一樣。

### 決定（`decisions.md` D-119）
- 只改 F1；樣式寫在 `style.css`，`app.ts` 只加語意 class 與 `aria-current`。
- 按鈕分主要／次要，有外框與底色、聚焦外框，高度 ≥ 44px（WCAG 2.5.5）；導覽標出目前分頁；每頁內容放進卡片；顏色用 CSS 變數，文字對比 ≥ 4.5（WCAG 1.4.3）。實際色值為 Claude 預設。

### 我做的事
- 先寫測試並確認失敗：`frontend/tests/app_style.test.ts` 12 項（各畫面按鈕的 class 與卡片、導覽的 `aria-current`、CSS 顏色對比實際計算、按鈕外框底色與高度、主要按鈕用主色、聚焦外框、目前分頁與卡片樣式、字體下限）；11 項失敗、字體下限 1 項本來就符合。
- 實作：`frontend/app/app.ts` 加上 `btn`、`btn-primary`、`btn-secondary`、`nav-item`、`card` 與 `aria-current`；`frontend/app/style.css` 重寫（顏色變數、導覽、卡片、按鈕、表單欄位、選項、訊息、超量確認、日誌表格、通知）。
- 實作前記錄測試檔 SHA-256，實作後確認沒有被修改。

### 驗證
- `npm test` 99 項通過；型別檢查沒有錯誤；`npm run build` 成功（CSS 9.71 kB）；全部 Python 測試通過。
- jsdom 不會套用 CSS，實際畫面**尚未在瀏覽器確認**。

## 2026-12-07｜T-79、T-80 前台、後台放上 GitHub Pages；PIN 不進版本庫（D-120）

### 使用者請我做的事
- 前後台都放上 GitHub Pages，PIN 不要公開在 GitHub 上。

### 決定（`decisions.md` D-120，使用者選擇）
- 網頁放 GitHub Pages；Python 後端先在使用者自己的電腦執行（127.0.0.1:8000，D-082 不變）。
- repo 維持公開（修正 D-117）；後台憑證改用 `Authorization: Bearer`（修正 D-081、D-082）；模型檔進版本庫（修正 D-087、D-092）。
- PIN 不進版本庫（修正 D-073）：讀環境變數 `POPO_ADMIN_PIN`，或不進版本庫的 `config/secrets.json`；都沒有時登入回 503 `pin_not_configured`。新 PIN 由使用者自己決定。
- 只對 `https://taro7221.github.io` 回跨網站（CORS）標頭，並處理瀏覽器存取本機網路的預檢。

### 我做的事
- 先改測試並確認失敗：`tests/test_admin_auth.py`、`tests/test_server.py`、`tests/test_admin_api.py`、`tests/test_integration.py`、`tests/test_settings.py`（PIN 改由環境變數提供、憑證改用標頭、CORS、503）；新增 `tests/test_deploy.py`（版本庫規則、部署設定、Vite 前綴、允許的來源）；`frontend/tests/admin.test.ts`（憑證存 sessionStorage、標頭、失效時刪除、503 訊息）；新增 `frontend/tests/api_base.test.ts`。
- 實作：`app/admin_auth.py`（`configured_pin`）、`app/server.py`（CORS、OPTIONS、Bearer、503、啟動提醒）、`config/settings.json`（移除 `admin.pin`，新增 `admin.pin_file`、`server.allowed_origins`）、`.gitignore`（`data/*`、`!data/model/`、`config/secrets.json`）、`frontend/app/api_base.ts`、兩個 `main.ts`、`frontend/admin/admin.ts`、`frontend/vite.config.ts`、`.github/workflows/pages.yml`；`data/model/` 加入版本庫。
- 實作前記錄測試檔 SHA-256。實作時發現 `tests/test_storage.py` TC-R11-01 寫死 `.gitignore` 要有 `data/`（寫測試時漏改），**經使用者同意**改為用 `git check-ignore` 確認 `data/popo.db` 不進版本庫；其他測試檔沒有被修改。

### 驗證
- 全部 Python 測試 515 項通過；`npm test` 114 項通過；型別檢查沒有錯誤。
- 模擬 Pages 編譯：檔案路徑為 `/popo_prediction/assets/…`、API 位址 `http://127.0.0.1:8000`；本機編譯仍為 `/assets/…`、不帶 API 位址（Windows 的 Git Bash 會改寫 `/popo_prediction/`，驗證時以 `MSYS_NO_PATHCONV=1` 關閉；GitHub 的 Ubuntu 不受影響）。
- **尚未驗證**：實際部署到 GitHub Pages、在瀏覽器從 Pages 呼叫本機伺服器。

### 使用者要做的事
- 自己決定新 PIN，建立 `config/secrets.json`（內容 `{"admin_pin": "新 PIN"}`），或設環境變數 `POPO_ADMIN_PIN`。
- GitHub repo 的 Settings → Pages → Source 選「GitHub Actions」，再 push。

### 已知限制
- Pages 上的網頁只在執行本機伺服器的電腦上能用；瀏覽器可能詢問是否允許存取本機網路；Safari 可能不允許。
- 舊 PIN 0000 仍在 git 歷史中，已不再有效（沒有設定時不能登入）。

## 2026-12-07｜T-81 「從現在起 30 分鐘」：訓練資料、挑選最近幾餐、模型訓練與驗收（D-121）

### 使用者請我做的事
- 風險改成「從現在起 30 分鐘」；期末展示產品概念。使用者採用 Claude 的提案（DeepSurv＋Breslow 不變，訓練單位改為每 15 分鐘一個時間點，看最近 180 分鐘內最近 3 餐）。
- 使用者提到「必要時可以用虛擬數據達成目標」：Claude 說明可用模擬資料訓練與展示，但不會讓後台把模型效能顯示成「達標」；驗收結果照實記錄。

### 我做的事
- 先寫文件：`decisions.md` D-121、`tasks.md` T-81～T-83、`config/settings.json` 的 `nowcast.*`。
- 先寫測試並確認失敗：`tests/test_recent_meals.py`（8 項）、`tests/test_nowcast.py`（特徵、時間點、標籤、補值、訓練與驗收檔案、可重現）、`tests/test_settings.py`（新參數）。
- 實作：`app/rules/recent_meals.py`（R21）、`app/model/deepsurv.py` 的 `encode_now_features`（38 個特徵；`save_model` 改記實際的特徵數）、`devtools/nowcast.py`；`devtools/train.py` 的 `train_model` 依資料決定特徵數。
- 實作前記錄測試檔 SHA-256，實作後確認沒有被修改。

### 驗證
- 全部 Python 測試 537 項通過。

### 正式規模的訓練與驗收（輸出在暫存資料夾；`data/model/` 依 D-121 在 T-82 才換）
- 351,229 個時間點（訓練 245,366／驗證 52,136／測試 53,727），陽性約 7.3%；訓練約 4.5 分鐘，1,000 個 epoch 跑滿（最佳在第 999 個，尚未收斂）。
- 依 R15（D-088）：都沒達 Precision 目標 → 選驗證集 Precision 最高的門檻，結果只挑中 2 個時間點（1 對 1 錯）；T_high＝0.281。
- 測試集：TP 0、FP 1、FN 3,942、TN 49,784；Precision 0%、Recall 0%；**未達標**。照這個門檻，展示時幾乎不會出現高風險。
- 參考比較（驗證集挑門檻、測試集評估）：「Recall ≥ 20% 中 Precision 最高」→ 0.206，Precision 24.3%、Recall 17.9%；「F1 最高」→ 0.141，Precision 20.9%、Recall 58.2%。是否修改 R15 待使用者決定。

## 2026-12-07｜R15「都沒達標」時改為 Recall ≥ 20% 中 Precision 最高（D-122，修正 D-088）

### 使用者請我做的事
- T-81 的新模型依 D-088 選出的門檻只挑中 2 個時間點；使用者選擇改為「Recall ≥ 20% 中 Precision 最高」。

### 我做的事
- 先寫文件：`decisions.md` D-122；`config/settings.json` 新增 `evaluation.min_recall_when_not_met`＝0.2。
- 先寫測試並確認失敗：`tests/test_threshold_search.py` 新增 2 項（Precision 最高但 Recall < 20% 的門檻被排除；Recall 剛好 20% 可以選）；舊規則下分別選出 0.95、0.98，與預期不同而失敗。其中一項第一次寫時 0.4 的門檻 Precision 已達 83%（變成「只達 Precision」），在實作前修正。`tests/test_settings.py` 加入新參數。原本 3 項「都沒達標」的測試在新規則下結果不變。
- 實作：`devtools/threshold_search.py`。實作前記錄測試檔 SHA-256，實作後確認沒有被修改。

### 驗證
- 全部 Python 測試 539 項通過。
- 以新規則重跑 T-81 的正式規模訓練（暫存資料夾）：T_high＝0.2064；驗證集 Precision 27.2%、Recall 20.4%；測試集 TP 704、FP 2,193、FN 3,238、TN 47,592，**Precision 24.3%、Recall 17.9%，未達標**；約 5% 的時間點判為高風險。

## 2026-12-07｜T-82 「從現在起 30 分鐘」：伺服器與規則、換模型（D-121、D-122、D-123）

### 使用者請我做的事
- 依 D-121 完成伺服器與規則（使用者交由背景分支執行，不在電腦前）。

### 決定（`decisions.md` D-123；細節依 D-121 與使用者同意的設計）
- R10 新增 `assess_now`：以開始計算的現在為時窗起點，R4→R5（含逾時）→R6→R7；失敗可隨時重算，沒有「放棄計算」。原本的 `MealComputation` 保留但伺服器不再使用。
- GET /api/risk/current 每次以現在重算；沒有紀錄 → `no_diet_record`；180 分鐘內沒有進食 → `no_recent_meal`。
- 通知表的 meal_time 欄存時窗起點；計算紀錄只在 (狀態, 等級) 改變或新發通知時存。
- POST /api/diet-records 存檔後回傳現在的風險（補登不再「不計算」）；POST /api/risk/retry 以現在重算，沒有近期進食 → 409。
- D-109 中「沒有計算紀錄視為失敗」不再適用（已在 D-109 註記）；design.md R10、test-cases.md TC-000 已更新。

### 我做的事
- 先寫文件（D-123、D-109 註記、design.md、test-cases.md、tasks.md）。
- 先寫測試並確認失敗（31 項失敗／錯誤，原因為舊流程、舊門檻、尚無 `assess_now`）：新增 `tests/test_now_risk.py`（8 項）；改寫 `tests/test_risk_api.py`（時窗從現在起算、180 分鐘內補登照算、超過不算、通知與紀錄規則、重算不限次數、門檻 0.2064）、`tests/test_interrupted.py` 的 API 部分（沒有計算紀錄也會正常算出）、`tests/test_integration.py` 的 TC-000（時窗 12:01～12:31，模型替身 38 個特徵）、`tests/test_settings.py`（`risk.t_high`）。實作前記錄 SHA-256，實作後確認沒有被修改。
- 實作：`app/rules/risk_pipeline.py`（`assess_now`）、`app/risk_service.py`（改為每次以現在重算）、`config/settings.json`（`risk.t_high`＝0.20641882416798454，來源 D-122）、`devtools/e2e_server.py`（測試替身改 38 個特徵）。
- 換模型：執行 `python -m devtools.nowcast`，`data/model/` 換成新模型（38 個特徵）。

### 新模型驗收（data/model/acceptance.json，評估單位為時間點）
- T_high＝0.2064、H0＝0.2176；測試集 53,727 個時間點：TP 704、FP 2,193、FN 3,238、TN 47,592；**Precision 24.3%、Recall 17.9%，未達標**（D-042）；後台顯示「Precision 24%（目標 70%）未達標、Recall 18%（目標 80%）未達標」。

### 驗證
- 全部 Python 測試 550 項通過；`npm test` 117 項通過（含端到端）；型別檢查、`npm run build` 成功。

### 假設與待決定
- 風險高時，通知約每 10 分鐘重新開始一次（D-077 原規則，第一次通知第 10 分鐘後再算出高風險就發新通知）；是否合併或延長，待使用者決定。
- 舊的「每餐」工具（`devtools/train.py` 的 `run`、`select_threshold.py`、`acceptance.py`）執行時會把 `data/model/` 覆寫回舊模型；目前保留未刪。

## 2026-12-07｜T-83 「從現在起 30 分鐘」：畫面與整合測試（D-121、D-123）

### 使用者請我做的事
- 依 D-121 完成畫面與整合測試（背景分支執行）。

### 我做的事
- 先改文件：`content/ui-text.zh-TW.json`（草稿，D-100）：`risk.start_time` 改為「從 {time} 起的 {minutes} 分鐘」（依 D-100 數字用代入值，取自 `window_minutes`；使用者指示的文字是「從 {time} 起的 30 分鐘」，這裡把 30 改成代入值）；新增 `risk.no_recent_meal`「最近沒有進食紀錄，沒有風險提醒」。
- 先寫測試並確認失敗（3 項）：`frontend/tests/app_risk.test.ts` 起算說明帶入分鐘數、`no_recent_meal` 的說明、「目前狀況」顯示時每次輪詢重新載入風險；另加「不在目前狀況時輪詢不查風險」。整合測試（TC-000、端到端）已在 T-82 更新或沿用。實作前記錄 SHA-256，實作後確認沒有被修改。
- 實作：`frontend/app/app.ts`：`no_recent_meal` 狀態、起算說明代入分鐘數、`refreshRisk`（目前狀況顯示時，開頁、送出後、輪詢的通知查詢都重新載入風險）。
  - 實作時 T-61 的「重新計算」測試失敗：重算後查通知會重載風險、被假伺服器的舊結果蓋掉。D-123 列的重載時機是「開頁、送出後、輪詢」，不含重新計算，所以改為重新計算後查通知但不重載風險（`checkNotification(false)`）；**沒有修改測試**。

### 驗證
- `npm test` 117 項通過（含端到端：前端接真的伺服器，38 個特徵的測試替身）；型別檢查沒有錯誤；`npm run build` 成功；全部 Python 測試 550 項通過。
- **尚未在真正的瀏覽器中操作確認**。

## 2026-12-07｜T-85 舊的「每一餐」訓練工具加防護；通知維持每 10 分鐘（D-124）

### 使用者請我做的事
- T-82 回報的兩個問題：通知選擇維持每 10 分鐘（D-077 不變）；舊工具選擇加防護。

### 我做的事
- 先寫文件：`decisions.md` D-124、`tasks.md` T-85。
- 先寫測試：`tests/test_legacy_guard.py` 3 項（沒有指定或指定現用資料夾時 ValueError；acceptance 必須指定門檻；現用模型檔不得被動到）。
- **出錯並已還原**：確認測試失敗時，舊的 `train.run()` 還沒有防護，所以真的執行了訓練，把 `data/model/` 的 `deepsurv.pt`、`model.json`、`training_summary.json` 覆寫回舊的「每一餐」模型。已用 `git checkout -- data/model/` 從 T-82 的 commit 還原，確認與版本庫完全相同（38 個特徵）。`data/simulated/` 也被重寫，但同參數同種子，內容相同。原因是測試設計：在沒有防護的程式上測「會不會拒絕」會真的執行。
- 實作：`devtools/train.py` 新增 `legacy_model_dir`；三個工具的 `run` 必須指定其他資料夾，acceptance 另須指定 `t_high`；直接執行改用 `--model-dir`、`--t-high`。
- 實作前記錄測試檔 SHA-256，實作後確認沒有被修改。

### 驗證
- 全部 Python 測試 553 項通過；`data/model/` 與版本庫相同。

## 2026-12-07｜T-84 期末展示的示範模式（D-125）

### 使用者請我做的事
- 展示用的假資料：五位長者（劉大爺、王翠花、張阿姨、李叔叔、陳奶奶）；後台可以看整體與選擇個案；模型效能用「標示清楚的示範模式」（使用者同意 Claude 的提案）。Claude 說明不會把示範的達標數字放進非示範模式，也不改真實的驗收結果。

### 我做的事（由背景代理完成，Claude 驗證與收尾）
- 先寫文件：`decisions.md` D-125；`tasks.md` T-84；`config/settings.json` 的 `demo.*`；`config/demo.json`（示範用的模型效能）。
- 先寫測試並確認失敗：`tests/test_demo.py`、`frontend/tests/admin_demo.test.ts`、`tests/test_settings.py`。
- 實作：`devtools/demo_data.py`（五位長者的展示資料庫，固定種子，放在不進版本庫的 `data/demo/`）、`app/admin_data.py`（`combine_trends`）、`app/admin_service.py`（`demo_summary`）、`app/server.py`（`--demo <稱呼>`、後台 `?case=`）、`frontend/admin/admin.ts`（「示範資料，非實際結果」標示、「整體／個案 1～5」選單；後台不顯示稱呼）。
- 背景代理實作後有 2 項測試失敗，原因是測試本身寫錯（要求 14 天的期間平均剛好等於 0.8 等目標，但每天次數是整數，做不到）；依規則停在 commit 前。**經使用者同意**，把兩項測試的預期值改為「目標 × 14 四捨五入 ÷ 14」，並修正 D-125 那一句。修正後重新記錄 SHA-256。

### 驗證
- 全部 Python 測試 576 項通過；`npm test` 122 項通過；型別檢查沒有錯誤；`npm run build` 成功。
- `data/model/` 與版本庫相同；`data/demo/` 這次沒有產生，也不會進版本庫。
- **尚未在瀏覽器確認**。

### 展示方式
1. `python -m devtools.demo_data`（展示前重新產生：日期以產生當下為準）。
2. `python -m app.server --demo 劉大爺`（可換成其他四位）。
3. 後台登入後用上方選單切換「整體」或「個案 1～5」；整個後台固定顯示「示範資料，非實際結果」。
