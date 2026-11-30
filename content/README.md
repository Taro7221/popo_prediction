# content/ — 前端文字、圖案、食物舉例（草稿）

- 狀態：**草稿（D-100）**。由 Claude 依使用者要求起草，**尚未經團隊審查**，不可視為定案。
- 預覽：用瀏覽器打開 `content/preview.html`（由 `scripts/build_content_preview.py` 產生；修改 JSON 後重跑即可）。

| 檔案 | 內容 | 解除的待確認事項 | 定案前需要 |
|---|---|---|---|
| `ui-text.zh-TW.json` | 前端（F1）所有畫面文字 | C-07 說明文字（D-062） | **已通過**組員檢查（D-112）；「固定」文字依決策不可改 |
| `food-examples.json` | 纖維／油脂／刺激性 × 多／適中／少，各 3 種食物與判斷提示 | C-01 食物舉例（D-001、D-062） | **已通過**組員檢查（D-111） |
| `icons/notify-*.svg` | 通知圖案候選 A（時鐘）、B（鈴鐺）、C（走路）；**定案為 D＝鈴鐺＋「該去放鬆一下囉」（D-107）** | C-05 通知圖案（D-014、D-062） | **已通過** D-061 的人工審查（D-111） |
| `icons/food-*.svg` | 三類成分的小圖示 | — | — |

## 文字來源

以下文字由決策固定，**不可修改**：
- 「目前無法計算」（D-028）、「請改用原本的照顧方式」（D-053）、「資料不足」（D-068）
- 六個回報選項（AC-FR-07.1、D-020）
- 等級名稱「多／適中／少」（D-001）、「高／中／低」（REQ-3-14）

以下為 Claude 起草，可以修改：其餘所有文字、通知候選文字、食物舉例。

## 代入值

`{fields}`、`{limit}`、`{minutes}`、`{count}`、`{page}`、`{total}`、`{percent}`、`{time}` 由程式在執行時代入；數值一律取自 `config/settings.json`，文字中不寫死數字。
`{limit}`（飲水量上限 U）已由 D-097 決定，取自 `config/settings.json`。

## 圖案

所有 SVG 均為原創的簡單線條圖，使用 `currentColor`，可由 CSS 調整顏色與大小。

## T-60 補充（D-104，同樣是 Claude 起草的草稿，待團隊審查）

- 新增：`validation.field_separator`（多個欄位名稱之間的分隔符號）、`diary.time_format`（日誌時間格式）、`setup.*`（第一次使用時建立長者的畫面）。
- 修改：`validation.water_not_positive` 改為同時涵蓋「≤ 0」與「不是整數」（D-099）；伺服器不區分兩者，前端不自行判斷（design B5）。
- `diary.time_format` 的代入值 `{month}`、`{day}`、`{hour}`、`{minute}` 取自伺服器回傳的台北時間，一律兩位數（例如 `01/05 07:30`）。


## T-61 補充（D-107、D-108）

- 通知：新增候選 `D`（鈴鐺＋「該去放鬆一下囉」），`notification.selected` 為 `"D"`；由使用者定案（D-107）。
- 修改：`risk.probability` 改為「排便機率 {percent}」；伺服器給的百分比文字已含「%」（D-090、D-108）。
