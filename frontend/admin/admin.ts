// F2 後台畫面：PIN 登入與四區塊骨架（D-065、D-067、D-081、D-082、D-089）
// - 前端不檢查、不保存 PIN；輸入什麼就送什麼，由伺服器（R18）判斷（design B5）。
// - 憑證只在 HttpOnly Cookie，前端程式碰不到（D-082）。
// - T-63（D-105）：登入後呼叫 /api/admin/summary 顯示四項內容；百分比與小數由伺服器提供，前端不計算。
//   先畫出四個區塊（「尚無資料」），取得資料後再填入；取不到時維持「尚無資料」。

export const TEXT = {
  loginTitle: "後台登入",
  pinLabel: "PIN 碼",
  loginButton: "登入",
  wrongPin: "PIN 碼錯誤",
  unavailable: "無法連線，請稍後再試",
  noData: "尚無資料",
  sections: ["模型效能", "每日失禁趨勢", "計算狀況", "模型監控"],
  met: "達標",
  notMet: "未達標",
  precisionLine: "Precision {value}（目標 {target}）{met}",
  recallLine: "Recall {value}（目標 {target}）{met}",
  overallLine: "整體：{met}",
  trendColumns: ["日期", "期間", "次數"],
  baseline: "基準期",
  followup: "追蹤期",
  baselineMean: "基準期平均 {value} 次／天",
  followupMean: "追蹤期平均 {value} 次／天",
  reductionLine: "減少 {value}（目標 {target}）{met}",
  periodIncomplete: "期間未滿，尚無法比較",
  baselineZero: "基準期沒有失禁，無法計算減少比例",
  computationCounts: "計算次數 {attempts}；失敗 {failures}",
  computationSeconds: "花費時間：最長 {max} 秒、平均 {mean} 秒",
  monitoringLine: "最近 {window} 次通知 Precision {value}",
  monitoringFlag: "⚠ 低於 {threshold}，請檢視門檻（REQ-5-12）",
  insufficient: "資料不足",
} as const;

const SUMMARY_URL = "/api/admin/summary";

type Dict = Record<string, any>;

function fill(template: string, values: Record<string, string | number>): string {
  return template.replace(/\{(\w+)\}/g, (whole, key: string) => (key in values ? String(values[key]) : whole));
}

const SESSION_URL = "/api/admin/session";
const LOGIN_URL = "/api/admin/login";

function element<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  className = "",
  text?: string,
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function showMessage(root: HTMLElement, message: string): void {
  let alert = root.querySelector<HTMLElement>('[role="alert"]');
  if (alert === null) {
    alert = element("p", "mt-4 text-red-700");
    alert.setAttribute("role", "alert");
    root.append(alert);
  }
  alert.textContent = message;
}

function lines(...texts: string[]): HTMLElement[] {
  return texts.map((text) => element("p", "", text));
}

function performanceContent(p: Dict | null): HTMLElement[] | null {
  if (p === null) return null;
  const met = (ok: boolean) => (ok ? TEXT.met : TEXT.notMet);
  return lines(
    fill(TEXT.precisionLine, { value: p.precision_text, target: p.target_precision_text, met: met(p.precision_met) }),
    fill(TEXT.recallLine, { value: p.recall_text, target: p.target_recall_text, met: met(p.recall_met) }),
    fill(TEXT.overallLine, { met: met(p.passed) }),
  );
}

function trendContent(t: Dict | null): HTMLElement[] | null {
  if (t === null) return null;
  const table = element("table", "border-collapse");
  const head = element("thead");
  const headRow = element("tr");
  for (const column of TEXT.trendColumns) headRow.append(element("th", "border px-2", column));
  head.append(headRow);
  const body = element("tbody");
  const addRows = (days: Dict[], label: string) => {
    for (const d of days) {
      const row = element("tr");
      row.append(element("td", "border px-2", d.date), element("td", "border px-2", label), element("td", "border px-2", String(d.count)));
      body.append(row);
    }
  };
  addRows(t.baseline, TEXT.baseline);
  addRows(t.followup, TEXT.followup);
  table.append(head, body);

  const result: HTMLElement[] = [table];
  if (t.status === "period_incomplete") {
    result.push(...lines(TEXT.periodIncomplete));
    return result;
  }
  result.push(...lines(fill(TEXT.baselineMean, { value: t.baseline_mean_text }), fill(TEXT.followupMean, { value: t.followup_mean_text })));
  if (t.status === "baseline_zero") {
    result.push(...lines(TEXT.baselineZero));
  } else {
    result.push(...lines(fill(TEXT.reductionLine, { value: t.reduction_text, target: t.target_text, met: t.target_met ? TEXT.met : TEXT.notMet })));
  }
  return result;
}

function computationContent(c: Dict): HTMLElement[] | null {
  if (c.attempts === 0) return null;
  return lines(
    fill(TEXT.computationCounts, { attempts: c.attempts, failures: c.failures }),
    fill(TEXT.computationSeconds, { max: c.max_seconds_text, mean: c.mean_seconds_text }),
  );
}

function monitoringContent(m: Dict): HTMLElement[] {
  if (!m.sufficient) return lines(TEXT.insufficient);
  const result = lines(fill(TEXT.monitoringLine, { window: m.window, value: m.precision_text }));
  if (m.flagged) result.push(element("p", "text-red-700", fill(TEXT.monitoringFlag, { threshold: m.threshold_text })));
  return result;
}

function renderDashboard(root: HTMLElement, fetchFn: typeof fetch): void {
  root.replaceChildren();
  const main = element("main", "mx-auto max-w-4xl p-6 grid gap-4 sm:grid-cols-2");
  const bodies: HTMLElement[] = [];
  for (const title of TEXT.sections) {
    const section = element("section", "rounded border border-gray-300 p-4");
    const body = element("div");
    body.append(element("p", "text-gray-600", TEXT.noData));
    section.append(element("h2", "text-lg font-bold mb-2", title), body);
    bodies.push(body);
    main.append(section);
  }
  root.append(main);
  void loadSummary(main, bodies, fetchFn);
}

async function loadSummary(main: HTMLElement, bodies: HTMLElement[], fetchFn: typeof fetch): Promise<void> {
  try {
    const response = await fetchFn(SUMMARY_URL, { method: "GET", credentials: "same-origin" });
    if (!response.ok) return;
    const s = (await response.json()) as Dict;
    const contents = [
      performanceContent(s.model_performance),
      trendContent(s.incontinence_trend),
      computationContent(s.computation),
      monitoringContent(s.monitoring),
    ];
    contents.forEach((content, i) => {
      if (content !== null) bodies[i].replaceChildren(...content);
    });
  } catch {
    // 取不到資料時維持「尚無資料」
  } finally {
    main.setAttribute("data-loaded", "");
  }
}

function renderLogin(root: HTMLElement, fetchFn: typeof fetch): void {
  root.replaceChildren();
  const form = element("form", "mx-auto mt-16 max-w-sm p-6 rounded border border-gray-300");
  const heading = element("h1", "text-xl font-bold mb-4", TEXT.loginTitle);
  const label = element("label", "block mb-2", TEXT.pinLabel);
  const input = element("input", "block w-full border border-gray-400 rounded p-2 mb-4");
  input.type = "password";
  input.name = "pin";
  input.id = "pin";
  input.inputMode = "numeric";
  input.autocomplete = "off";
  label.htmlFor = "pin";
  const button = element("button", "w-full rounded bg-gray-800 text-white p-2", TEXT.loginButton);
  button.type = "submit";
  form.append(heading, label, input, button);
  root.append(form);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const pin = input.value; // 不檢查、不保存
    input.value = "";
    try {
      const response = await fetchFn(LOGIN_URL, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pin }),
      });
      if (response.status === 200) {
        renderDashboard(root, fetchFn);
      } else if (response.status === 401) {
        showMessage(form, TEXT.wrongPin);
      } else {
        showMessage(form, TEXT.unavailable);
      }
    } catch {
      showMessage(form, TEXT.unavailable);
    }
  });
}

export async function startAdmin(root: HTMLElement, fetchFn: typeof fetch): Promise<void> {
  try {
    const response = await fetchFn(SESSION_URL, { method: "GET", credentials: "same-origin" });
    if (response.status === 200) {
      renderDashboard(root, fetchFn);
    } else if (response.status === 401) {
      renderLogin(root, fetchFn);
    } else {
      root.replaceChildren();
      showMessage(root, TEXT.unavailable);
    }
  } catch {
    root.replaceChildren();
    showMessage(root, TEXT.unavailable);
  }
}
