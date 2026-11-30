// T-60：F1 前端——建立長者、飲食紀錄、排便日誌、查看日誌（分頁）、每日失禁
// 依據：D-001、D-007、D-013、D-025、D-054、D-099、D-100～D-104；design B5；TC-R12-01～08、TC-F-01、TC-F-03、TC-R1-23
//
// F1 的介面（本測試同時定義）：frontend/app/app.ts
//   export function fill(template, values)：把 {名稱} 換成值
//   export function formatTime(iso, template)：取伺服器回傳文字中的月、日、時、分代入（D-104）
//   export function fontSizeViolations(root, minPx)：找出字體小於下限的元素（TC-R12-01～03）
//   export async function startApp(root, fetchFn)：GET /api/ui、GET /api/elder 後顯示建立長者或主畫面
// 畫面以 data-* 屬性標示（測試不靠文字找元素）：
//   [data-view=setup|diet|bowel|diary]、[data-nav=diet|bowel|diary]、form[data-form=setup|diet|bowel]、
//   [role=alert] 錯誤訊息、[role=status] 儲存成功、[data-dialog=water-limit] 與 [data-action=confirm|cancel]、
//   [data-action=food-help] 與 [data-panel=food-help]、
//   日誌：tbody tr 的 [data-col=time|bristol|incontinent]、[data-diary=today|page-info|empty]、[data-action=prev|next]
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
let app: App | null = null;
try {
  app = (await import(/* @vite-ignore */ resolve(frontendDir, "app", "app.ts"))) as App;
} catch {
  app = null; // 尚未實作時，讓每個案例各自顯示失敗
}
function requireApp(): App {
  if (app === null) throw new Error("frontend/app/app.ts 尚未實作");
  return app;
}

// ---- 畫面內容：用 content/ 的實際檔案（與伺服器 /api/ui 相同，不含 _meta）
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
type Handler = (url: URL, init?: RequestInit) => Response | Promise<Response>;
function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}
function server(routes: Record<string, Handler>, elderExists = true) {
  const calls: Array<{ method: string; path: string; body: unknown }> = [];
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const url = new URL(String(input), "http://localhost");
    const method = (init?.method ?? "GET").toUpperCase();
    calls.push({ method, path: url.pathname + url.search, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    const key = `${method} ${url.pathname}`;
    if (routes[key]) return routes[key](url, init);
    if (key === "GET /api/ui") return json(200, UI);
    if (key === "GET /api/elder") return json(200, elderExists ? { exists: true, nickname: "測試" } : { exists: false });
    if (key === "GET /api/bowel-logs") return json(200, { items: [], page: 1, total_pages: 0 });
    if (key === "GET /api/incontinence/daily") return json(200, { date: "2026-11-30", count: 0 });
    if (key === "GET /api/notifications/current") return json(200, { notification: null }); // T-61（D-108）
    if (key === "GET /api/risk/current") return json(200, { state: "no_diet_record", risk: null });
    throw new Error(`沒有預期的呼叫：${key}`);
  });
  return { fetch: fn as unknown as typeof fetch, calls };
}

let root: HTMLElement;
beforeEach(() => {
  document.body.innerHTML = '<div id="root"></div>';
  document.documentElement.removeAttribute("style");
  root = document.getElementById("root")!;
});
afterEach(() => vi.restoreAllMocks());

const view = (name: string) => root.querySelector<HTMLElement>(`[data-view="${name}"]`);
const alertText = (scope: ParentNode = root) => scope.querySelector('[role="alert"]')?.textContent?.trim() ?? "";
const statusText = (scope: ParentNode = root) => scope.querySelector('[role="status"]')?.textContent?.trim() ?? "";
function setValue(name: string, value: string, scope: ParentNode = root) {
  const el = scope.querySelector<HTMLInputElement>(`[name="${name}"]`);
  expect(el, name).not.toBeNull();
  el!.value = value;
}
function choose(name: string, value: string, scope: ParentNode = root) {
  const el = scope.querySelector<HTMLInputElement>(`input[name="${name}"][value="${value}"]`);
  expect(el, `${name}=${value}`).not.toBeNull();
  el!.checked = true;
}
function submit(form: string) {
  root.querySelector(`form[data-form="${form}"]`)!.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
}
function click(selector: string) {
  const el = root.querySelector<HTMLElement>(selector);
  expect(el, selector).not.toBeNull();
  el!.click();
}
const lastCall = (calls: Array<{ method: string; path: string; body: unknown }>, method: string, path: string) =>
  [...calls].reverse().find((c) => c.method === method && c.path.startsWith(path));

// ================================================================ 工具函式
describe("工具函式", () => {
  it("fill 把 {名稱} 換成值", () => {
    expect(requireApp().fill(TEXT.diary.page_info, { page: 2, total: 5 })).toBe("第 2 頁，共 5 頁");
  });

  it("formatTime 取台北時間的月、日、時、分（D-104）", () => {
    expect(requireApp().formatTime("2026-01-05T07:30:00+08:00", TEXT.diary.time_format)).toBe("01/05 07:30");
  });

  it("TC-R12-02、03：剛好下限通過，小 1px 不通過", () => {
    const a = requireApp();
    document.body.innerHTML = '<p id="ok" style="font-size:24px">x</p><p id="small" style="font-size:23px">y</p>';
    const bad = a.fontSizeViolations(document.body, 24);
    expect(bad.map((e) => e.id)).toEqual(["small"]);
  });
});

// ================================================================ 建立長者
describe("建立長者（D-102）", () => {
  it("還沒有長者時先顯示設定畫面", async () => {
    const s = server({}, false);
    await requireApp().startApp(root, s.fetch);
    const setup = view("setup")!;
    expect(setup).not.toBeNull();
    for (const t of [TEXT.setup.title, TEXT.setup.hint, TEXT.setup.nickname, TEXT.setup.submit]) {
      expect(setup.textContent).toContain(t);
    }
    expect(view("diet")).toBeNull();
  });

  it("建立成功後進入主畫面", async () => {
    const s = server({ "POST /api/elder": () => json(201, { id: 1 }) }, false);
    await requireApp().startApp(root, s.fetch);
    setValue("nickname", "阿嬤");
    submit("setup");
    await vi.waitFor(() => expect(view("diet")).not.toBeNull());
    expect(lastCall(s.calls, "POST", "/api/elder")!.body).toEqual({ nickname: "阿嬤" });
  });

  it("稱呼不合格、已有長者時顯示對應訊息", async () => {
    let reply = json(422, { error: "validation", invalid_fields: ["nickname"] });
    const s = server({ "POST /api/elder": () => reply }, false);
    await requireApp().startApp(root, s.fetch);
    submit("setup");
    await vi.waitFor(() => expect(alertText()).toBe(TEXT.setup.nickname_required));
    reply = json(409, { error: "second_elder" });
    setValue("nickname", "阿公");
    submit("setup");
    await vi.waitFor(() => expect(alertText()).toBe(TEXT.validation.second_elder));
  });
});

// ================================================================ 主畫面
describe("主畫面", () => {
  it("導覽、標題、字體下限（TC-R12-01、04）", async () => {
    await requireApp().startApp(root, server({}).fetch);
    expect(root.querySelector('[data-nav="diet"]')?.textContent).toBe(TEXT.app.nav_diet);
    expect(root.querySelector('[data-nav="bowel"]')?.textContent).toBe(TEXT.app.nav_bowel);
    expect(root.querySelector('[data-nav="diary"]')?.textContent).toBe(TEXT.app.nav_diary);
    expect(root.querySelector('[data-nav="risk"]')?.textContent).toBe(TEXT.app.nav_risk); // D-108
    expect(document.title).toBe(TEXT.app.title);
    expect(document.documentElement.style.fontSize).toBe(`${SETTINGS.min_font_px}px`);
    expect(requireApp().fontSizeViolations(document.body, SETTINGS.min_font_px)).toEqual([]);
    const html = readFileSync(resolve(frontendDir, "app", "index.html"), "utf-8");
    expect(html).toMatch(/<html[^>]*lang="zh-Hant-TW"/);
  });

  it("一開始顯示飲食紀錄；點導覽切換畫面", async () => {
    await requireApp().startApp(root, server({}).fetch);
    expect(view("diet")).not.toBeNull();
    click('[data-nav="bowel"]');
    expect(view("bowel")).not.toBeNull();
    expect(view("diet")).toBeNull();
  });

  it("連不到伺服器時顯示無法連線", async () => {
    const fn = vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    }) as unknown as typeof fetch;
    await requireApp().startApp(root, fn);
    expect(root.textContent).toContain(TEXT.errors.unavailable);
  });
});

// ================================================================ 飲食紀錄
describe("飲食紀錄", () => {
  const ok = () => json(201, { record_id: 1, risk: { status: "ok" } });

  async function open(routes: Record<string, Handler> = {}) {
    const s = server({ "POST /api/diet-records": ok, ...routes });
    await requireApp().startApp(root, s.fetch);
    return s;
  }
  function fillDiet(water = "250") {
    setValue("meal_time", "2026-11-30T12:20");
    choose("fiber", "多");
    choose("fat", "適中");
    choose("stimulant", "少");
    setValue("water_ml", water);
  }

  it("欄位名稱與等級都來自 content", async () => {
    await open();
    const diet = view("diet")!;
    const f = TEXT.diet_form;
    for (const t of [f.title, f.meal_time, f.fiber, f.fat, f.irritant, f.level_high, f.level_mid, f.level_low, f.water, f.no_edit_notice, f.submit]) {
      expect(diet.textContent).toContain(t);
    }
    for (const name of ["fiber", "fat", "stimulant"]) {
      const values = [...diet.querySelectorAll<HTMLInputElement>(`input[name="${name}"]`)].map((i) => i.value);
      expect(values.sort()).toEqual(Object.keys(FOOD.categories.fiber.levels).sort());
    }
  });

  it("食物舉例（D-060、C-01）", async () => {
    await open();
    click('[data-action="food-help"]');
    const panel = root.querySelector('[data-panel="food-help"]')!;
    expect(panel.textContent).toContain(FOOD.mixed_meal_rule);
    for (const cat of Object.values(FOOD.categories) as Array<{ label: string; hint: string; levels: Record<string, string[]> }>) {
      expect(panel.textContent).toContain(cat.hint);
      for (const examples of Object.values(cat.levels)) for (const e of examples) expect(panel.textContent).toContain(e);
    }
  });

  it("送出成功：送出的內容與儲存訊息", async () => {
    const s = await open();
    fillDiet();
    submit("diet");
    await vi.waitFor(() => expect(statusText()).toBe(TEXT.diet_form.saved));
    expect(lastCall(s.calls, "POST", "/api/diet-records")!.body).toEqual({
      meal_time: new Date("2026-11-30T12:20").toISOString(),
      fiber: "多",
      fat: "適中",
      stimulant: "少",
      water_ml: 250,
    });
  });

  it("飲水量留空送 null（D-003）", async () => {
    const s = await open();
    fillDiet("");
    submit("diet");
    await vi.waitFor(() => expect(statusText()).toBe(TEXT.diet_form.saved));
    expect((lastCall(s.calls, "POST", "/api/diet-records")!.body as Record<string, unknown>).water_ml).toBeNull();
  });

  it("補登已超過時間：儲存並說明不會計算（D-049、D-091）", async () => {
    await open({ "POST /api/diet-records": () => json(201, { record_id: 1, risk: { status: "not_computed" } }) });
    fillDiet();
    submit("diet");
    await vi.waitFor(() =>
      expect(root.textContent).toContain(requireApp().fill(TEXT.validation.late_entry, { minutes: SETTINGS.late_entry_limit_minutes })),
    );
  });

  it("缺欄位：用欄位名稱與分隔符號列出（D-045）", async () => {
    await open({ "POST /api/diet-records": () => json(422, { error: "validation", missing_fields: ["meal_time", "stimulant"], invalid_fields: [], needs_confirmation: false }) });
    submit("diet");
    const fields = [TEXT.diet_form.meal_time, TEXT.diet_form.irritant].join(TEXT.validation.field_separator);
    await vi.waitFor(() => expect(alertText()).toBe(requireApp().fill(TEXT.validation.missing_fields, { fields })));
  });

  it("飲水量或時間錯誤：顯示對應訊息（D-099、D-104）", async () => {
    let reply = json(422, { error: "validation", missing_fields: [], invalid_fields: ["water_ml"], needs_confirmation: false });
    await open({ "POST /api/diet-records": () => reply });
    fillDiet("250.5");
    submit("diet");
    await vi.waitFor(() => expect(alertText()).toContain(TEXT.validation.water_not_positive));
    reply = json(422, { error: "validation", missing_fields: [], invalid_fields: ["meal_time"], needs_confirmation: false });
    submit("diet");
    await vi.waitFor(() => expect(alertText()).toContain(TEXT.validation.future_time));
  });

  it("TC-R1-17、18：超過上限先確認；確認後再送，取消就不送", async () => {
    const s = await open({
      "POST /api/diet-records": (_u, init) =>
        JSON.parse(String(init?.body)).confirmed_over_limit
          ? ok()
          : json(422, { error: "validation", missing_fields: [], invalid_fields: [], needs_confirmation: true }),
    });
    fillDiet("2001");
    submit("diet");
    await vi.waitFor(() => expect(root.querySelector('[data-dialog="water-limit"]')).not.toBeNull());
    const dialog = root.querySelector('[data-dialog="water-limit"]')!;
    expect(dialog.textContent).toContain(requireApp().fill(TEXT.validation.water_over_limit, { limit: SETTINGS.water_upper_limit_ml }));
    expect(dialog.textContent).toContain(TEXT.validation.confirm_submit);
    expect(dialog.textContent).toContain(TEXT.validation.go_back);

    click('[data-dialog="water-limit"] [data-action="cancel"]');
    expect(root.querySelector('[data-dialog="water-limit"]')).toBeNull();
    expect(s.calls.filter((c) => c.method === "POST").length).toBe(1);

    submit("diet");
    await vi.waitFor(() => expect(root.querySelector('[data-dialog="water-limit"]')).not.toBeNull());
    click('[data-dialog="water-limit"] [data-action="confirm"]');
    await vi.waitFor(() => expect(statusText()).toBe(TEXT.diet_form.saved));
    expect((lastCall(s.calls, "POST", "/api/diet-records")!.body as Record<string, unknown>).confirmed_over_limit).toBe(true);
  });

  it("還沒有長者（409）時回到設定畫面", async () => {
    await open({ "POST /api/diet-records": () => json(409, { error: "no_elder" }) });
    fillDiet();
    submit("diet");
    await vi.waitFor(() => expect(view("setup")).not.toBeNull());
  });

  it("伺服器錯誤時顯示無法連線", async () => {
    await open({ "POST /api/diet-records": () => json(500, { error: "x" }) });
    fillDiet();
    submit("diet");
    await vi.waitFor(() => expect(alertText()).toBe(TEXT.errors.unavailable));
  });

  it("TC-R1-23：送出後沒有修改或刪除的按鈕", async () => {
    await open();
    fillDiet();
    submit("diet");
    await vi.waitFor(() => expect(statusText()).toBe(TEXT.diet_form.saved));
    const actions = [...root.querySelectorAll("button")].map((b) => b.getAttribute("data-action") ?? b.getAttribute("data-nav") ?? b.type);
    expect(actions.every((a) => ["diet", "risk", "bowel", "diary", "food-help", "submit"].includes(a))).toBe(true);
  });
});

// ================================================================ 排便日誌
describe("排便日誌", () => {
  async function open(routes: Record<string, Handler> = {}) {
    const s = server({ "POST /api/bowel-logs": () => json(201, { id: 1 }), ...routes });
    await requireApp().startApp(root, s.fetch);
    click('[data-nav="bowel"]');
    return s;
  }

  it("欄位與七種型態說明都來自 content", async () => {
    await open();
    const bowel = view("bowel")!;
    const b = TEXT.bowel_form;
    for (const t of [b.title, b.bowel_time, b.bristol, b.incontinent, b.yes, b.no, b.unrecorded, b.no_edit_notice, b.submit]) {
      expect(bowel.textContent).toContain(t);
    }
    for (const t of Object.values(b.bristol_types) as string[]) expect(bowel.textContent).toContain(t);
  });

  it("送出一般紀錄", async () => {
    const s = await open();
    setValue("bowel_time", "2026-11-30T11:50");
    choose("bristol", "4");
    choose("incontinent", "true");
    submit("bowel");
    await vi.waitFor(() => expect(statusText()).toBe(TEXT.bowel_form.saved));
    expect(lastCall(s.calls, "POST", "/api/bowel-logs")!.body).toEqual({
      unrecorded: false,
      bowel_time: new Date("2026-11-30T11:50").toISOString(),
      bristol: 4,
      incontinent: true,
    });
  });

  it("「未記錄」可以不填其他欄（D-006）", async () => {
    const s = await open();
    root.querySelector<HTMLInputElement>('input[name="unrecorded"]')!.checked = true;
    submit("bowel");
    await vi.waitFor(() => expect(statusText()).toBe(TEXT.bowel_form.saved));
    expect(lastCall(s.calls, "POST", "/api/bowel-logs")!.body).toEqual({
      unrecorded: true, bowel_time: null, bristol: null, incontinent: null,
    });
  });

  it("缺欄位時列出欄位名稱", async () => {
    await open({ "POST /api/bowel-logs": () => json(422, { error: "validation", missing_fields: ["bowel_time", "bristol", "incontinent"], invalid_fields: [] }) });
    submit("bowel");
    const b = TEXT.bowel_form;
    const fields = [b.bowel_time, b.bristol, b.incontinent].join(TEXT.validation.field_separator);
    await vi.waitFor(() => expect(alertText()).toBe(requireApp().fill(TEXT.validation.missing_fields, { fields })));
  });
});

// ================================================================ 查看日誌與每日失禁
describe("查看日誌（D-007、D-054）與每日失禁（FR-10）", () => {
  const item = (id: number, time: string | null, bristol: number | null, incontinent: boolean | null, unrecorded = false) => ({
    id, unrecorded, bowel_time: time, bristol, incontinent, submitted_at: "2026-11-30T12:00:00+08:00",
  });

  async function open(pages: Record<string, unknown>, count = 0) {
    const s = server({
      "GET /api/bowel-logs": (url) => json(200, pages[url.searchParams.get("page") ?? "1"]),
      "GET /api/incontinence/daily": () => json(200, { date: "2026-11-30", count }),
    });
    await requireApp().startApp(root, s.fetch);
    click('[data-nav="diary"]');
    await vi.waitFor(() => expect(view("diary")?.querySelector("[data-diary]")).not.toBeNull());
    return s;
  }
  const cells = (col: string) => [...root.querySelectorAll(`tbody tr [data-col="${col}"]`)].map((c) => c.textContent?.trim() ?? "");

  it("今天的失禁次數", async () => {
    await open({ "1": { items: [], page: 1, total_pages: 0 } }, 3);
    expect(root.querySelector('[data-diary="today"]')?.textContent).toBe(requireApp().fill(TEXT.diary.today_incontinence, { count: 3 }));
  });

  it("TC-R12-08：沒有紀錄時顯示說明", async () => {
    await open({ "1": { items: [], page: 1, total_pages: 0 } });
    expect(root.querySelector('[data-diary="empty"]')?.textContent).toBe(TEXT.diary.empty);
    expect(root.querySelectorAll("tbody tr").length).toBe(0);
  });

  it("TC-R12-05：照伺服器的順序（最新在上）；型態顯示完整說明；未記錄只在時間欄顯示「未記錄」（D-102）", async () => {
    await open({
      "1": {
        items: [
          item(3, "2026-11-30T11:50:00+08:00", 4, true),
          item(2, null, null, true, true),
          item(1, "2026-11-29T07:05:00+08:00", 6, false),
        ],
        page: 1, total_pages: 1,
      },
    });
    const b = TEXT.bowel_form;
    expect(cells("time")).toEqual(["11/30 11:50", TEXT.diary.unrecorded_label, "11/29 07:05"]);
    expect(cells("bristol")).toEqual([b.bristol_types["4"], "", b.bristol_types["6"]]);
    expect(cells("incontinent")).toEqual([b.yes, b.yes, b.no]);
    for (const t of [TEXT.diary.col_time, TEXT.diary.col_bristol, TEXT.diary.col_incontinent]) {
      expect(view("diary")!.textContent).toContain(t);
    }
  });

  it("TC-R12-06：只有 1 頁時不能翻頁", async () => {
    const items = Array.from({ length: 10 }, (_, i) => item(i, "2026-11-30T11:50:00+08:00", 4, false));
    await open({ "1": { items, page: 1, total_pages: 1 } });
    expect(root.querySelector('[data-diary="page-info"]')?.textContent).toBe(requireApp().fill(TEXT.diary.page_info, { page: 1, total: 1 }));
    expect(root.querySelector<HTMLButtonElement>('[data-action="next"]')?.disabled).toBe(true);
    expect(root.querySelector<HTMLButtonElement>('[data-action="prev"]')?.disabled).toBe(true);
  });

  it("TC-R12-07：2 頁時可以翻到第 2 頁再回來", async () => {
    const first = Array.from({ length: 10 }, (_, i) => item(11 - i, "2026-11-30T11:50:00+08:00", 4, false));
    const s = await open({
      "1": { items: first, page: 1, total_pages: 2 },
      "2": { items: [item(1, "2026-11-20T08:00:00+08:00", 3, false)], page: 2, total_pages: 2 },
    });
    expect(root.querySelector('[data-action="next"]')?.textContent).toBe(TEXT.diary.next_page);
    click('[data-action="next"]');
    await vi.waitFor(() => expect(cells("time")).toEqual(["11/20 08:00"]));
    expect(lastCall(s.calls, "GET", "/api/bowel-logs")!.path).toBe("/api/bowel-logs?page=2");
    expect(root.querySelector('[data-diary="page-info"]')?.textContent).toBe(requireApp().fill(TEXT.diary.page_info, { page: 2, total: 2 }));
    expect(root.querySelector<HTMLButtonElement>('[data-action="next"]')?.disabled).toBe(true);
    click('[data-action="prev"]');
    await vi.waitFor(() => expect(cells("time").length).toBe(10));
  });

  it("日誌沒有修改或刪除的按鈕（D-029）", async () => {
    await open({ "1": { items: [item(1, "2026-11-30T11:50:00+08:00", 4, false)], page: 1, total_pages: 1 } });
    expect(root.querySelectorAll("tbody button").length).toBe(0);
  });
});

// ================================================================ 程式碼檢查
describe("程式中不寫死文字或數字（D-102、D-104；TC-F-03）", () => {
  const appDir = resolve(frontendDir, "app");
  const sources = readdirSync(appDir).filter((n) => n.endsWith(".ts"));
  const stripComments = (code: string) => code.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:])\/\/.*$/gm, "$1");

  it("有程式檔可以檢查", () => {
    requireApp();
    expect(sources).toContain("app.ts");
  });

  for (const name of sources) {
    it(`${name} 去掉註解後沒有中文字`, () => {
      const code = stripComments(readFileSync(resolve(appDir, name), "utf-8"));
      expect(code.match(/[　-〿一-鿿＀-￯]/g) ?? []).toEqual([]);
    });

    it(`${name} 去掉註解後沒有 0、1 以外的數字`, () => {
      const code = stripComments(readFileSync(resolve(appDir, name), "utf-8"));
      const numbers = (code.match(/(?<![A-Za-z_$])\d+(\.\d+)?/g) ?? []).filter((n) => n !== "0" && n !== "1");
      expect(numbers).toEqual([]);
    });

    it(`${name} 不使用比下限小的字體樣式`, () => {
      const code = readFileSync(resolve(appDir, name), "utf-8");
      expect(code).not.toMatch(/text-(xs|sm|base)\b|font-size\s*:/);
    });
  }
});
