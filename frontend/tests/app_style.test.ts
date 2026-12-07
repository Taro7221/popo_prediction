// T-78：F1 前端的畫面樣式（D-119）
// jsdom 不會套用 style.css，所以分兩部分檢查：
//   1. 畫面元素有沒有加上語意 class 與 aria-current（app.ts）
//   2. style.css 原始碼有沒有對應的樣式、顏色對比、字體下限
//
// 介面（本測試同時定義）：
//   每個 <button> 都有 class「btn」或「nav-item」；
//   主要動作（送出、建立、確定送出、知道了、重新計算、回報送出）加「btn-primary」，
//   次要動作（怎麼判斷？、返回修改、上一頁、下一頁）加「btn-secondary」；
//   導覽按鈕為「nav-item」，目前所在分頁有 aria-current="page"，其他沒有；
//   每個 [data-view] 本身或裡面有「card」。
//   style.css：:root 定義 --c-bg、--c-ink、--c-primary、--c-on-primary、--c-error、--c-ok（十六進位色碼）；
//   有「.btn」「.btn-primary」「.btn:focus-visible」「.nav-item[aria-current="page"]」「.card」規則。
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

const frontendDir = resolve(__dirname, "..");
const contentDir = resolve(frontendDir, "..", "content");
const CSS = readFileSync(resolve(frontendDir, "app", "style.css"), "utf-8");

type App = { startApp(root: HTMLElement, fetchFn: typeof fetch): Promise<void> };
const app = (await import(/* @vite-ignore */ resolve(frontendDir, "app", "app.ts"))) as App;

function readContent(name: string) {
  const data = JSON.parse(readFileSync(resolve(contentDir, name), "utf-8"));
  delete data._meta;
  return data;
}
const TEXT = readContent("ui-text.zh-TW.json");
const FOOD = readContent("food-examples.json");
const SETTINGS = { min_font_px: 24, water_upper_limit_ml: 2000, late_entry_limit_minutes: 30, window_minutes: 30, notification_poll_ms: 30000 };
const UI = { text: TEXT, food_examples: FOOD, icons: {}, settings: SETTINGS };

// ---- 假的伺服器
type Handler = (url: URL, init?: RequestInit) => Response;
function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}
const iso = (offsetMs: number) => new Date(Date.now() + offsetMs).toISOString();
function activeNote() {
  return {
    id: 7, meal_time: iso(-120_000),
    scheduled_times: [iso(-10_000)], shown_times: [iso(-10_000)], in_progress_until: iso(600_000),
    acknowledged_at: null, report: null,
  };
}
const FAILED = {
  status: "failed", probability: null, percent_text: null, level: null, window_start: null, window_end: null,
  message: "目前無法計算", retry_available: true, notification: null,
};
function server(routes: Record<string, Handler> = {}, elderExists = true) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const url = new URL(String(input), "http://localhost");
    const key = `${(init?.method ?? "GET").toUpperCase()} ${url.pathname}`;
    if (routes[key]) return routes[key](url, init);
    if (key === "GET /api/ui") return json(200, UI);
    if (key === "GET /api/elder") return json(200, elderExists ? { exists: true, nickname: "測試" } : { exists: false });
    if (key === "GET /api/bowel-logs") return json(200, { items: [{ id: 1, unrecorded: false, bowel_time: "2026-11-30T08:00:00+08:00", bristol: 4, incontinent: false }], page: 1, total_pages: 2 });
    if (key === "GET /api/incontinence/daily") return json(200, { date: "2026-11-30", count: 0 });
    if (key === "GET /api/notifications/current") return json(200, { notification: activeNote() });
    if (key === "GET /api/risk/current") return json(200, { state: "failed", record_id: 1, risk: FAILED });
    if (key === "POST /api/diet-records") return json(422, { error: "validation", missing_fields: [], invalid_fields: [], needs_confirmation: true });
    throw new Error(`沒有預期的呼叫：${key}`);
  });
  return fn as unknown as typeof fetch;
}

let root: HTMLElement;
beforeEach(() => {
  document.body.innerHTML = '<div id="root"></div>';
  document.documentElement.removeAttribute("style");
  root = document.getElementById("root")!;
});
afterEach(() => vi.restoreAllMocks());

const q = (selector: string) => root.querySelector<HTMLElement>(selector);
const view = (name: string) => q(`[data-view="${name}"]`);
const classes = (el: Element | null) => [...(el?.classList ?? [])];
function everyButtonStyled() {
  for (const b of root.querySelectorAll("button")) {
    const c = classes(b);
    expect(c.includes("btn") || c.includes("nav-item"), b.outerHTML).toBe(true);
  }
}
function expectKind(selector: string, kind: "btn-primary" | "btn-secondary") {
  const el = q(selector);
  expect(el, selector).not.toBeNull();
  expect(classes(el)).toEqual(expect.arrayContaining(["btn", kind]));
}
function expectCard(name: string) {
  const v = view(name);
  expect(v, name).not.toBeNull();
  expect(v!.classList.contains("card") || v!.querySelector(".card") !== null, name).toBe(true);
}

// ================================================================ 1. 畫面元素
describe("按鈕的 class（D-119）", () => {
  it("建立長者：送出是主要按鈕；有卡片", async () => {
    await app.startApp(root, server({}, false));
    expectKind('form[data-form="setup"] button[type="submit"]', "btn-primary");
    expectCard("setup");
    everyButtonStyled();
  });

  it("記錄飲食：送出主要、怎麼判斷次要；超量確認的確定主要、返回次要", async () => {
    await app.startApp(root, server());
    expectKind('form[data-form="diet"] button[type="submit"]', "btn-primary");
    expectKind('[data-action="food-help"]', "btn-secondary");
    expectCard("diet");
    q('form[data-form="diet"]')!.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    await vi.waitFor(() => expect(q('[data-dialog="water-limit"]')).not.toBeNull());
    expectKind('[data-action="confirm"]', "btn-primary");
    expectKind('[data-action="cancel"]', "btn-secondary");
    everyButtonStyled();
  });

  it("記錄排便：送出是主要按鈕；有卡片", async () => {
    await app.startApp(root, server());
    q('[data-nav="bowel"]')!.click();
    expectKind('form[data-form="bowel"] button[type="submit"]', "btn-primary");
    expectCard("bowel");
    everyButtonStyled();
  });

  it("排便日誌：上一頁、下一頁是次要按鈕；有卡片", async () => {
    await app.startApp(root, server());
    q('[data-nav="diary"]')!.click();
    await vi.waitFor(() => expect(q('[data-action="next"]')).not.toBeNull());
    expectKind('[data-action="prev"]', "btn-secondary");
    expectKind('[data-action="next"]', "btn-secondary");
    expectCard("diary");
    everyButtonStyled();
  });

  it("目前狀況：重新計算、回報送出是主要按鈕；有卡片", async () => {
    await app.startApp(root, server());
    q('[data-nav="risk"]')!.click();
    await vi.waitFor(() => expect(q('[data-action="retry"]')).not.toBeNull());
    await vi.waitFor(() => expect(q('form[data-form="report"]')).not.toBeNull());
    expectKind('[data-action="retry"]', "btn-primary");
    expectKind('form[data-form="report"] button[type="submit"]', "btn-primary");
    expectCard("risk");
    everyButtonStyled();
  });

  it("通知：知道了是主要按鈕", async () => {
    await app.startApp(root, server());
    await vi.waitFor(() => expect(q('[data-dialog="notification"]')).not.toBeNull());
    expectKind('[data-action="acknowledge"]', "btn-primary");
    everyButtonStyled();
  });
});

describe("導覽標出目前所在分頁（D-119）", () => {
  it("只有目前分頁有 aria-current=page，切換後跟著改", async () => {
    await app.startApp(root, server());
    const navs = [...root.querySelectorAll<HTMLElement>("[data-nav]")];
    expect(navs.length).toBe(4);
    for (const n of navs) expect(n.classList.contains("nav-item"), n.outerHTML).toBe(true);
    const current = () => navs.filter((n) => n.getAttribute("aria-current") === "page").map((n) => n.dataset.nav);
    expect(current()).toEqual(["diet"]);
    q('[data-nav="diary"]')!.click();
    expect(current()).toEqual(["diary"]);
    q('[data-nav="risk"]')!.click();
    expect(current()).toEqual(["risk"]);
  });

  it("送出飲食紀錄後自動切到目前狀況時也跟著改", async () => {
    await app.startApp(root, server({ "POST /api/diet-records": () => json(201, { record_id: 1, risk: FAILED }) }));
    q('form[data-form="diet"]')!.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    await vi.waitFor(() => expect(view("risk")).not.toBeNull());
    expect(q('[data-nav="risk"]')!.getAttribute("aria-current")).toBe("page");
    expect(q('[data-nav="diet"]')!.hasAttribute("aria-current")).toBe(false);
  });
});

// ================================================================ 2. style.css
function rule(selector: string): string | null {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = CSS.match(new RegExp(`(^|[},\\s])${escaped}\\s*\\{([^}]*)\\}`, "m"));
  return match ? match[2] : null;
}
function colorVar(name: string): string {
  const root = rule(":root");
  expect(root, ":root").not.toBeNull();
  const match = root!.match(new RegExp(`${name}\\s*:\\s*(#[0-9a-fA-F]{3,6})\\b`));
  expect(match, name).not.toBeNull();
  return match![1];
}
function luminance(hex: string): number {
  let h = hex.slice(1);
  if (h.length === 3) h = [...h].map((c) => c + c).join("");
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) / 255)
    .map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
function contrast(a: string, b: string): number {
  const [l1, l2] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (l1 + 0.05) / (l2 + 0.05);
}

describe("style.css（D-119）", () => {
  it("顏色變數齊全，文字與底色對比 ≥ 4.5（WCAG 1.4.3）", () => {
    const bg = colorVar("--c-bg");
    expect(contrast(colorVar("--c-ink"), bg)).toBeGreaterThanOrEqual(4.5);
    expect(contrast(colorVar("--c-on-primary"), colorVar("--c-primary"))).toBeGreaterThanOrEqual(4.5);
    expect(contrast(colorVar("--c-error"), bg)).toBeGreaterThanOrEqual(4.5);
    expect(contrast(colorVar("--c-ok"), bg)).toBeGreaterThanOrEqual(4.5);
  });

  it("按鈕有外框、底色，最小高度 ≥ 44px（WCAG 2.5.5）", () => {
    const body = rule(".btn");
    expect(body, ".btn").not.toBeNull();
    expect(body).toMatch(/border/);
    expect(body).toMatch(/background|bg-/);
    const height = body!.match(/min-height\s*:\s*(\d+(?:\.\d+)?)px/);
    expect(height, "min-height（px）").not.toBeNull();
    expect(Number(height![1])).toBeGreaterThanOrEqual(44);
  });

  it("主要按鈕用主色；鍵盤聚焦有外框；目前分頁有樣式；有卡片樣式", () => {
    const primary = rule(".btn-primary");
    expect(primary, ".btn-primary").not.toBeNull();
    expect(primary).toMatch(/--c-primary/);
    expect(primary).toMatch(/--c-on-primary/);
    expect(rule(".btn:focus-visible"), ".btn:focus-visible").toMatch(/outline/);
    expect(rule('.nav-item[aria-current="page"]')?.trim(), "目前分頁").toBeTruthy();
    expect(rule(".card")?.trim(), ".card").toBeTruthy();
  });

  it("不設定比根元素小的字體（D-013）", () => {
    expect(CSS).not.toMatch(/\btext-(xs|sm|base)\b/);
    for (const [, value, unit] of CSS.matchAll(/font-size\s*:\s*(\d*\.?\d+)(px|rem|em)/g)) {
      if (unit === "px") expect(Number(value), `${value}${unit}`).toBeGreaterThanOrEqual(SETTINGS.min_font_px);
      else expect(Number(value), `${value}${unit}`).toBeGreaterThanOrEqual(1);
    }
  });
});
