// T-61：F1 前端——風險顯示、通知與回報、0／5／10 分鐘再提醒
// 依據：FR-04～FR-07；D-016、D-024、D-028、D-029、D-053、D-077、D-090、D-107、D-108；design 3.4、B5
// D-121、D-123：風險「從現在起 30 分鐘」：起算說明「從 {time} 起的 {minutes} 分鐘」；
//   state "no_recent_meal" → TEXT.risk.no_recent_meal；「目前狀況」顯示時，每次查通知（每 30 秒）都重新載入風險。
// 對應案例：TC-F-04、TC-R7-11～14
//
// 介面（本測試同時定義，沿用 T-60 的 startApp）：
//   [data-nav=risk] 導覽「目前狀況」；[data-view=risk] 分頁
//   風險：[data-risk=title|probability|level|start|message]、[data-action=retry]；[role=status] 儲存成功
//   回報：[data-panel=report]、form[data-form=report]、input[name=option]（值＝選項文字）、[data-report=done]、[role=alert]
//   通知：[data-dialog=notification]（role=alertdialog）、[data-notify=icon]、[data-notify=text]、
//         [data-action=acknowledge]；data-shown-at＝最近一次已到的提醒時間（伺服器給的文字）
//   root 的 data-notify-checks＝已完成的通知查詢次數（測試用來等待查詢結束）
// 時間都是測試用的範例資料（fixture）。
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { readFileSync, readdirSync } from "node:fs";
import { resolve } from "node:path";

const frontendDir = resolve(__dirname, "..");
const contentDir = resolve(frontendDir, "..", "content");

type App = {
  fill(template: string, values: Record<string, string | number>): string;
  formatTime(iso: string, template: string): string;
  fontSizeViolations(root: Element, minPx: number): Element[];
  startApp(root: HTMLElement, fetchFn: typeof fetch): Promise<void>;
};
const app = (await import(/* @vite-ignore */ resolve(frontendDir, "app", "app.ts"))) as App;

function readContent(name: string) {
  const data = JSON.parse(readFileSync(resolve(contentDir, name), "utf-8"));
  delete data._meta;
  return data;
}
const TEXT = readContent("ui-text.zh-TW.json");
const FOOD = readContent("food-examples.json");
const ICONS: Record<string, string> = Object.fromEntries(
  readdirSync(resolve(contentDir, "icons"))
    .filter((n) => n.endsWith(".svg"))
    .map((n) => [`icons/${n}`, readFileSync(resolve(contentDir, "icons", n), "utf-8")]),
);
const SETTINGS = { min_font_px: 24, water_upper_limit_ml: 2000, late_entry_limit_minutes: 30, window_minutes: 30, notification_poll_ms: 30000 };
const UI = { text: TEXT, food_examples: FOOD, icons: ICONS, settings: SETTINGS };
const SELECTED = TEXT.notification.candidates[TEXT.notification.selected];

// ---- 假的伺服器
type Call = { method: string; path: string; body: unknown };
type Handler = (url: URL, init?: RequestInit) => Response | Promise<Response>;
function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}
function server(routes: Record<string, Handler>) {
  const calls: Call[] = [];
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const url = new URL(String(input), "http://localhost");
    const method = (init?.method ?? "GET").toUpperCase();
    calls.push({ method, path: url.pathname + url.search, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    const key = `${method} ${url.pathname}`;
    if (routes[key]) return routes[key](url, init);
    if (key === "GET /api/ui") return json(200, UI);
    if (key === "GET /api/elder") return json(200, { exists: true, nickname: "測試" });
    if (key === "GET /api/notifications/current") return json(200, { notification: null });
    if (key === "GET /api/risk/current") return json(200, { state: "no_diet_record", risk: null });
    throw new Error(`沒有預期的呼叫：${key}`);
  });
  return { fetch: fn as unknown as typeof fetch, calls };
}

// ---- 範例資料：12:00 進食、12:00 第一次通知
const T = (hhmm: string) => `2026-11-30T${hhmm}:00+08:00`;
function note(over: Record<string, unknown> = {}) {
  return {
    id: 7,
    meal_time: T("11:59"),
    scheduled_times: [T("12:00"), T("12:05"), T("12:10")],
    shown_times: [T("12:00"), T("12:05"), T("12:10")],
    in_progress_until: T("12:10"),
    acknowledged_at: null,
    report: null,
    ...over,
  };
}
const RISK_OK = {
  status: "ok", probability: 0.72, percent_text: "72%", level: "高",
  window_start: T("12:00"), window_end: T("12:30"), message: null, retry_available: false, notification: null,
};

let root: HTMLElement;
beforeEach(() => {
  document.body.innerHTML = '<div id="root"></div>';
  document.documentElement.removeAttribute("style");
  root = document.getElementById("root")!;
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

const view = (name: string) => root.querySelector<HTMLElement>(`[data-view="${name}"]`);
const q = (selector: string) => root.querySelector<HTMLElement>(selector);
const dialog = () => document.querySelector<HTMLElement>('[data-dialog="notification"]');
function click(selector: string) {
  const el = root.querySelector<HTMLElement>(selector) ?? document.querySelector<HTMLElement>(selector);
  expect(el, selector).not.toBeNull();
  el!.click();
}
const after = (calls: Call[], index: number, method: string, path: string) =>
  calls.slice(index + 1).some((c) => c.method === method && c.path.startsWith(path));
const indexOf = (calls: Call[], method: string, path: string) => calls.findIndex((c) => c.method === method && c.path.startsWith(path));

async function openRisk(routes: Record<string, Handler>) {
  const s = server(routes);
  await app.startApp(root, s.fetch);
  click('[data-nav="risk"]');
  await vi.waitFor(() => expect(view("risk")?.hasAttribute("data-loaded")).toBe(true));
  return s;
}

// ================================================================ 風險顯示
describe("目前狀況：風險（D-108）", () => {
  it("還沒有飲食紀錄", async () => {
    await openRisk({});
    expect(view("risk")!.textContent).toContain(TEXT.risk.no_diet_record);
    expect(q('[data-panel="report"]')).toBeNull(); // 沒有通知時不顯示回報區
  });

  it("計算成功：時窗、機率（伺服器的文字）、等級、起算時間", async () => {
    await openRisk({ "GET /api/risk/current": () => json(200, { state: "ok", record_id: 1, risk: RISK_OK }) });
    expect(q('[data-risk="title"]')!.textContent).toBe(app.fill(TEXT.risk.title, { minutes: SETTINGS.window_minutes }));
    expect(q('[data-risk="probability"]')!.textContent).toBe(app.fill(TEXT.risk.probability, { percent: "72%" }));
    expect(q('[data-risk="probability"]')!.textContent).not.toContain("%%");
    expect(q('[data-risk="level"]')!.textContent).toContain(TEXT.risk.level_label);
    expect(q('[data-risk="level"]')!.textContent).toContain("高");
    expect(q('[data-risk="start"]')!.textContent).toBe(
      app.fill(TEXT.risk.start_time, { time: app.formatTime(T("12:00"), TEXT.diary.time_format), minutes: SETTINGS.window_minutes }),
    );
    expect(q('[data-risk="start"]')!.textContent).not.toMatch(/\{/);
  });

  it("D-123：最近 180 分鐘內沒有進食 →「最近沒有進食紀錄」", async () => {
    await openRisk({ "GET /api/risk/current": () => json(200, { state: "no_recent_meal", risk: null }) });
    expect(typeof TEXT.risk.no_recent_meal).toBe("string");
    expect(q('[data-risk="message"]')!.textContent).toBe(TEXT.risk.no_recent_meal);
    expect(q('[data-action="retry"]')).toBeNull();
  });

  it("計算失敗、還能重試：「目前無法計算」與重新計算（D-028）", async () => {
    const failed = { ...RISK_OK, status: "failed", probability: null, percent_text: null, level: null, window_start: null, window_end: null, message: "目前無法計算", retry_available: true };
    const s = await openRisk({
      "GET /api/risk/current": () => json(200, { state: "failed", record_id: 1, risk: failed }),
      "POST /api/risk/retry": () => json(200, { record_id: 1, risk: RISK_OK }),
    });
    expect(q('[data-risk="message"]')!.textContent).toBe(TEXT.risk.unavailable);
    expect(q('[data-action="retry"]')!.textContent).toBe(TEXT.risk.retry);
    click('[data-action="retry"]');
    await vi.waitFor(() => expect(q('[data-risk="probability"]')?.textContent).toBe(app.fill(TEXT.risk.probability, { percent: "72%" })));
    const i = indexOf(s.calls, "POST", "/api/risk/retry");
    expect(i).toBeGreaterThanOrEqual(0);
    await vi.waitFor(() => expect(after(s.calls, i, "GET", "/api/notifications/current")).toBe(true));
  });

  it("計算失敗、不能重試：沒有重新計算按鈕", async () => {
    const failed = { ...RISK_OK, status: "failed", probability: null, percent_text: null, level: null, retry_available: false };
    await openRisk({ "GET /api/risk/current": () => json(200, { state: "failed", record_id: 1, risk: failed }) });
    expect(q('[data-risk="message"]')!.textContent).toBe(TEXT.risk.unavailable);
    expect(q('[data-action="retry"]')).toBeNull();
  });

  it("放棄計算（D-053）、補登超過時間不計算", async () => {
    const gaveUp = { ...RISK_OK, status: "gave_up", probability: null, percent_text: null, level: null };
    await openRisk({ "GET /api/risk/current": () => json(200, { state: "gave_up", record_id: 1, risk: gaveUp }) });
    expect(q('[data-risk="message"]')!.textContent).toBe(TEXT.risk.gave_up);
    expect(q('[data-action="retry"]')).toBeNull();

    document.body.innerHTML = '<div id="root"></div>';
    root = document.getElementById("root")!;
    const late = { ...gaveUp, status: "not_computed" };
    await openRisk({ "GET /api/risk/current": () => json(200, { state: "not_computed", record_id: 1, risk: late }) });
    expect(q('[data-risk="message"]')!.textContent).toBe(TEXT.risk.not_computed);
  });

  it("送出飲食紀錄成功後切到目前狀況，顯示已儲存，並立刻查通知", async () => {
    const s = server({
      "POST /api/diet-records": () => json(201, { record_id: 1, risk: RISK_OK }),
      "GET /api/risk/current": () => json(200, { state: "ok", record_id: 1, risk: RISK_OK }),
    });
    await app.startApp(root, s.fetch);
    const form = root.querySelector<HTMLFormElement>('form[data-form="diet"]')!;
    form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    await vi.waitFor(() => expect(view("risk")).not.toBeNull());
    await vi.waitFor(() => expect(view("risk")!.querySelector('[role="status"]')?.textContent).toBe(TEXT.diet_form.saved));
    await vi.waitFor(() => expect(q('[data-risk="probability"]')).not.toBeNull());
    const i = indexOf(s.calls, "POST", "/api/diet-records");
    await vi.waitFor(() => expect(after(s.calls, i, "GET", "/api/notifications/current")).toBe(true));
  });
});

// ================================================================ 回報
describe("目前狀況：回報（AC-FR-07.1、D-029、D-108）", () => {
  it("六個選項都來自 content；送出所選的選項，之後只顯示已回報", async () => {
    let current = note();
    const s = await openRisk({
      "GET /api/notifications/current": () => json(200, { notification: current }),
      "POST /api/notifications/7/report": () => {
        current = note({ acknowledged_at: T("12:01"), shown_times: [T("12:00")], report: { option: TEXT.report.options[2], reported_at: T("12:20") } });
        return json(201, {});
      },
    });
    await vi.waitFor(() => expect(q('[data-panel="report"]')).not.toBeNull());
    const panel = q('[data-panel="report"]')!;
    expect(panel.textContent).toContain(TEXT.notification.report);
    expect([...panel.querySelectorAll<HTMLInputElement>('input[name="option"]')].map((i) => i.value)).toEqual(TEXT.report.options);
    for (const option of TEXT.report.options) expect(panel.textContent).toContain(option);
    panel.querySelector<HTMLInputElement>(`input[name="option"][value="${TEXT.report.options[2]}"]`)!.checked = true;
    panel.querySelector("form")!.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    await vi.waitFor(() => expect(q('[data-report="done"]')).not.toBeNull());
    expect(s.calls.find((c) => c.method === "POST" && c.path === "/api/notifications/7/report")!.body).toEqual({ option: TEXT.report.options[2] });
    expect(q('[data-report="done"]')!.textContent).toContain(TEXT.report.saved);
    expect(q('[data-report="done"]')!.textContent).toContain(TEXT.report.options[2]);
    expect(q('input[name="option"]')).toBeNull();
  });

  it("沒選就送出：伺服器回 no_option → 請選擇一個結果", async () => {
    const s = await openRisk({
      "GET /api/notifications/current": () => json(200, { notification: note({ acknowledged_at: T("12:01") }) }),
      "POST /api/notifications/7/report": () => json(422, { error: "no_option" }),
    });
    await vi.waitFor(() => expect(q('[data-panel="report"] form')).not.toBeNull());
    q('[data-panel="report"] form')!.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    await vi.waitFor(() => expect(q('[data-panel="report"] [role="alert"]')?.textContent).toBe(TEXT.report.no_option));
    expect(s.calls.find((c) => c.method === "POST" && c.path === "/api/notifications/7/report")!.body).toEqual({ option: null });
  });

  it("已經回報過（409）→ 這則提醒已經回報過了", async () => {
    await openRisk({
      "GET /api/notifications/current": () => json(200, { notification: note({ acknowledged_at: T("12:01") }) }),
      "POST /api/notifications/7/report": () => json(409, { error: "already_reported" }),
    });
    await vi.waitFor(() => expect(q('[data-panel="report"] form')).not.toBeNull());
    root.querySelector<HTMLInputElement>('input[name="option"]')!.checked = true;
    q('[data-panel="report"] form')!.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    await vi.waitFor(() => expect(q('[data-panel="report"] [role="alert"]')?.textContent).toBe(TEXT.report.already_reported));
  });

  it("打開時已回報：只顯示結果，沒有可以修改的選項（D-029）", async () => {
    await openRisk({
      "GET /api/notifications/current": () =>
        json(200, { notification: note({ acknowledged_at: T("12:01"), report: { option: TEXT.report.options[0], reported_at: T("12:20") } }) }),
    });
    await vi.waitFor(() => expect(q('[data-report="done"]')).not.toBeNull());
    expect(q('[data-report="done"]')!.textContent).toContain(TEXT.report.options[0]);
    expect(q('input[name="option"]')).toBeNull();
  });
});

// ================================================================ 通知與再提醒
describe("通知（TC-R7-11～14、TC-F-04；D-077、D-107、D-108）", () => {
  function useClock(hhmmss: string) {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "Date"] });
    vi.setSystemTime(new Date(`2026-11-30T${hhmmss}+08:00`));
  }
  const checks = () => Number(root.getAttribute("data-notify-checks") ?? "0");
  async function start(routes: Record<string, Handler>) {
    const s = server(routes);
    await app.startApp(root, s.fetch);
    await vi.waitFor(() => expect(checks()).toBeGreaterThanOrEqual(1));
    return s;
  }

  it("TC-R7-12～14：進行中且沒按過 → 顯示選定的圖案與文字、「知道了」，字體不小於下限", async () => {
    useClock("12:00:10");
    await start({ "GET /api/notifications/current": () => json(200, { notification: note() }) });
    const d = dialog();
    expect(d).not.toBeNull();
    expect(d!.getAttribute("role")).toBe("alertdialog");
    expect(d!.querySelector('[data-notify="icon"]')!.innerHTML).toContain("<svg");
    const expected = document.createElement("div");
    expected.innerHTML = ICONS[SELECTED.icon]; // jsdom 會改寫自我結束的標籤，先放進 DOM 再比對
    expect(d!.querySelector('[data-notify="icon"]')!.innerHTML).toBe(expected.innerHTML);
    expect(d!.querySelector('[data-notify="text"]')!.textContent).toBe(SELECTED.text);
    expect(SELECTED.text.trim()).not.toBe("");
    expect(d!.querySelector('[data-action="acknowledge"]')!.textContent).toBe(TEXT.notification.acknowledge);
    expect(app.fontSizeViolations(d!, SETTINGS.min_font_px)).toEqual([]);
    expect(d!.getAttribute("data-shown-at")).toBe(T("12:00"));
  });

  it("D-107：選定的是鈴鐺＋「該去放鬆一下囉」", () => {
    expect(SELECTED).toEqual({ icon: "icons/notify-b-bell.svg", text: "該去放鬆一下囉" });
  });

  it("TC-F-04：第 5、10 分鐘依伺服器的時間再提醒；沒按就一直留著", async () => {
    useClock("12:00:10");
    await start({ "GET /api/notifications/current": () => json(200, { notification: note() }) });
    expect(dialog()!.getAttribute("data-shown-at")).toBe(T("12:00"));
    await vi.advanceTimersByTimeAsync(4 * 60 * 1000 + 49 * 1000); // 12:04:59
    expect(dialog()!.getAttribute("data-shown-at")).toBe(T("12:00"));
    await vi.advanceTimersByTimeAsync(1000); // 12:05:00
    expect(dialog()!.getAttribute("data-shown-at")).toBe(T("12:05"));
    await vi.advanceTimersByTimeAsync(5 * 60 * 1000); // 12:10:00
    expect(dialog()!.getAttribute("data-shown-at")).toBe(T("12:10"));
    await vi.advanceTimersByTimeAsync(2 * 60 * 1000); // 12:12:00：第 10 分鐘以後不會自動關閉
    expect(dialog()).not.toBeNull();
  });

  it("D-077：不在 shown_times 的再提醒（超過時窗）不再提醒", async () => {
    useClock("12:25:10");
    const cut = note({ meal_time: T("12:00"), scheduled_times: [T("12:25")], shown_times: [T("12:25")], in_progress_until: T("12:35") });
    await start({ "GET /api/notifications/current": () => json(200, { notification: cut }) });
    expect(dialog()!.getAttribute("data-shown-at")).toBe(T("12:25"));
    await vi.advanceTimersByTimeAsync(6 * 60 * 1000); // 12:31:10
    expect(dialog()!.getAttribute("data-shown-at")).toBe(T("12:25"));
  });

  it("按「知道了」：送出、關閉，之後的再提醒依伺服器取消", async () => {
    useClock("12:00:10");
    let current = note();
    const s = await start({
      "GET /api/notifications/current": () => json(200, { notification: current }),
      "POST /api/notifications/7/acknowledge": () => {
        current = note({ acknowledged_at: T("12:01"), shown_times: [T("12:00")] });
        return json(201, {});
      },
    });
    click('[data-action="acknowledge"]');
    await vi.advanceTimersByTimeAsync(0);
    await vi.waitFor(() => expect(dialog()).toBeNull());
    expect(s.calls.some((c) => c.method === "POST" && c.path === "/api/notifications/7/acknowledge")).toBe(true);
    await vi.advanceTimersByTimeAsync(10 * 60 * 1000); // 過了第 5、10 分鐘
    expect(dialog()).toBeNull();
  });

  it("打開網頁時已在進行中（第 3 分鐘）且沒按過 → 顯示", async () => {
    useClock("12:03:00");
    await start({ "GET /api/notifications/current": () => json(200, { notification: note() }) });
    expect(dialog()!.getAttribute("data-shown-at")).toBe(T("12:00"));
  });

  it("TC-R7-11：網頁沒開著就收不到；第 10 分鐘以後才打開不顯示", async () => {
    useClock("12:10:01");
    await start({ "GET /api/notifications/current": () => json(200, { notification: note() }) });
    expect(dialog()).toBeNull();
  });

  it("已按過「知道了」的通知不顯示", async () => {
    useClock("12:03:00");
    await start({ "GET /api/notifications/current": () => json(200, { notification: note({ acknowledged_at: T("12:01"), shown_times: [T("12:00")] }) }) });
    expect(dialog()).toBeNull();
  });

  it("每 30 秒查一次：別台裝置產生的通知會出現", async () => {
    useClock("12:00:00");
    const interval = vi.spyOn(globalThis, "setInterval");
    let current: unknown = null;
    await start({ "GET /api/notifications/current": () => json(200, { notification: current }) });
    expect(dialog()).toBeNull();
    expect(interval.mock.calls.some((call) => call[1] === SETTINGS.notification_poll_ms)).toBe(true);
    current = note();
    const done = checks();
    await vi.advanceTimersByTimeAsync(SETTINGS.notification_poll_ms);
    await vi.waitFor(() => expect(checks()).toBeGreaterThan(done));
    expect(dialog()).not.toBeNull();
  });

  it("D-123：「目前狀況」顯示時，每次輪詢都重新載入風險", async () => {
    useClock("12:00:00");
    let percent = "10%";
    const s = await start({
      "GET /api/risk/current": () => json(200, { state: "ok", record_id: 1, risk: { ...RISK_OK, percent_text: percent } }),
    });
    click('[data-nav="risk"]');
    await vi.waitFor(() => expect(q('[data-risk="probability"]')?.textContent).toBe(app.fill(TEXT.risk.probability, { percent: "10%" })));
    const riskCalls = () => s.calls.filter((c) => c.path === "/api/risk/current").length;
    const before = riskCalls();
    percent = "30%";
    await vi.advanceTimersByTimeAsync(SETTINGS.notification_poll_ms);
    await vi.waitFor(() => expect(riskCalls()).toBeGreaterThan(before));
    await vi.waitFor(() => expect(q('[data-risk="probability"]')?.textContent).toBe(app.fill(TEXT.risk.probability, { percent: "30%" })));
  });

  it("D-123：不在「目前狀況」時，輪詢不會查風險", async () => {
    useClock("12:00:00");
    const s = await start({});
    const riskCalls = () => s.calls.filter((c) => c.path === "/api/risk/current").length;
    const before = riskCalls();
    await vi.advanceTimersByTimeAsync(SETTINGS.notification_poll_ms * 2);
    expect(riskCalls()).toBe(before);
  });

  it("TC-R7-11：不使用推播或系統通知（規格書限制 L7）", () => {
    for (const name of readdirSync(resolve(frontendDir, "app")).filter((n) => n.endsWith(".ts"))) {
      const code = readFileSync(resolve(frontendDir, "app", name), "utf-8");
      expect(code).not.toMatch(/serviceWorker|PushManager|new Notification\b|Notification\.requestPermission/);
    }
  });
});
