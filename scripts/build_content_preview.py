"""由 content/ 的 JSON 產生 content/preview.html，供團隊審查（D-097、D-061）。"""
import html, json, pathlib
root = pathlib.Path(__file__).resolve().parent.parent / "content"
ui = json.loads((root / "ui-text.zh-TW.json").read_text(encoding="utf-8"))
food = json.loads((root / "food-examples.json").read_text(encoding="utf-8"))
e = html.escape
parts = ['<!doctype html><html lang="zh-Hant-TW"><head><meta charset="utf-8"><title>內容草稿預覽</title>',
         '<style>body{font:24px sans-serif;margin:24px;color:#1f2937}h2{margin-top:40px}.card{display:inline-block;border:2px solid #9ca3af;border-radius:12px;padding:16px;margin:8px;width:300px;vertical-align:top}',
         'img{width:64px;height:64px}button{font:inherit;padding:8px 16px;margin-right:8px}table{border-collapse:collapse}td,th{border:1px solid #9ca3af;padding:8px;vertical-align:top}</style></head><body>',
         '<h1>內容草稿預覽（D-097）</h1><p>狀態：草稿，待團隊審查。</p>',
         '<h2>通知候選（請依 D-061 審查，選出一個）</h2>']
for key, c in ui["notification"]["candidates"].items():
    parts.append(f'<div class="card"><b>候選 {e(key)}</b><br><img src="{e(c["icon"])}" alt=""><p>{e(c["text"])}</p>'
                 f'<button>{e(ui["notification"]["acknowledge"])}</button> <button>{e(ui["notification"]["report"])}</button></div>')
parts.append(f'<h2>食物舉例</h2><p>{e(food["mixed_meal_rule"])}</p>')
for cat in food["categories"].values():
    parts.append(f'<h3><img src="{e(cat["icon"])}" alt="" style="width:32px;height:32px;vertical-align:middle"> {e(cat["label"])}</h3><p>{e(cat["hint"])}</p><table>')
    for level, items in cat["levels"].items():
        parts.append(f'<tr><th>{e(level)}</th><td>{"、".join(e(i) for i in items)}</td></tr>')
    parts.append('</table>')
parts.append('</body></html>')
(root / "preview.html").write_text("\n".join(parts), encoding="utf-8")
print("wrote", root / "preview.html")
