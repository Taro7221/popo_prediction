// F1 前端：建立長者、飲食紀錄、排便日誌、查看日誌（分頁）、每日失禁（T-60）
// - 畫面文字一律來自 /api/ui 的 text、food_examples；數值來自 settings（D-102、D-104）。
// - 程式中不寫死文字或數字；不實作規則，檢查一律交給伺服器（design B5）。
// - 送出時間由伺服器決定；時間以 ISO 8601 送出，伺服器換算成台北時間（D-104）。

import bundledText from "../../content/ui-text.zh-TW.json";

type Dict = Record<string, any>;

interface Ui {
  text: Dict;
  food_examples: Dict;
  icons: Record<string, string>;
  settings: { min_font_px: number; water_upper_limit_ml: number; late_entry_limit_minutes: number; window_minutes: number };
}

type View = "setup" | "diet" | "bowel" | "diary";

// 「刺激性」在 content 的鍵是 irritant，API 欄位是 stimulant（D-104）
const DIET_FIELDS: Array<{ api: string; content: string }> = [
  { api: "fiber", content: "fiber" },
  { api: "fat", content: "fat" },
  { api: "stimulant", content: "irritant" },
];

// ---------------------------------------------------------------- 工具
export function fill(template: string, values: Record<string, string | number>): string {
  return template.replace(/\{(\w+)\}/g, (whole, key: string) => (key in values ? String(values[key]) : whole));
}

export function formatTime(iso: string, template: string): string {
  const match = iso.match(/^(\d+)-(\d+)-(\d+)T(\d+):(\d+)/);
  if (match === null) return iso;
  const [, , month, day, hour, minute] = match;
  return fill(template, { month, day, hour, minute });
}

// 實際字體大小（像素）：px 直接用；em 依父元素、rem 依根元素換算；沒有設定時沿用父元素
function fontSizePx(node: Element): number {
  const value = getComputedStyle(node).fontSize;
  const parent = node.parentElement;
  const inherited = () => (parent === null ? Number.NaN : fontSizePx(parent));
  const amount = parseFloat(value);
  if (Number.isNaN(amount)) return inherited();
  if (value.endsWith("rem")) return amount * fontSizePx(document.documentElement);
  if (value.endsWith("em")) return amount * inherited();
  if (value.endsWith("px")) return amount;
  return inherited();
}

export function fontSizeViolations(root: Element, minPx: number): Element[] {
  const all = [root, ...root.querySelectorAll("*")];
  return all.filter((node) => {
    const size = fontSizePx(node);
    return !Number.isNaN(size) && size < minPx;
  });
}

function el<K extends keyof HTMLElementTagNameMap>(tag: K, attrs: Dict = {}, ...children: Array<Node | string>) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "className") node.className = String(value);
    else node.setAttribute(key, value === true ? "" : String(value));
  }
  node.append(...children);
  return node;
}

function toIso(localValue: string): string | null {
  if (!localValue) return null;
  const date = new Date(localValue);
  return Number.isNaN(date.getTime()) ? localValue : date.toISOString();
}

function toNumberOrRaw(value: string): number | string | null {
  if (value.trim() === "") return null;
  const n = Number(value);
  return Number.isNaN(n) ? value : n; // 是否為合格的數值由伺服器判斷
}

function checkedValue(form: HTMLFormElement, name: string): string | null {
  return form.querySelector<HTMLInputElement>(`input[name="${name}"]:checked`)?.value ?? null;
}

// ---------------------------------------------------------------- 主程式
export async function startApp(root: HTMLElement, fetchFn: typeof fetch): Promise<void> {
  let ui: Ui;
  let elderExists: boolean;
  try {
    const [uiResponse, elderResponse] = await Promise.all([fetchFn("/api/ui"), fetchFn("/api/elder")]);
    if (!uiResponse.ok || !elderResponse.ok) throw new Error("unavailable");
    ui = (await uiResponse.json()) as Ui;
    elderExists = ((await elderResponse.json()) as Dict).exists === true;
  } catch {
    // 連不到伺服器時拿不到 /api/ui；這一句改用編譯時從 content/ 讀進來的文字
    root.replaceChildren(el("p", { role: "alert" }, (bundledText as Dict).errors.unavailable));
    return;
  }

  const t = ui.text;
  document.title = t.app.title;
  document.documentElement.style.fontSize = `${ui.settings.min_font_px}px`; // D-013
  const api = (path: string, body?: unknown) =>
    fetchFn(path, body === undefined ? { method: "GET" } : {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });

  const nav = el("nav", { className: "app-nav" });
  const main = el("main", { className: "app-main" });

  function show(view: View): void {
    nav.hidden = view === "setup";
    if (view === "setup") main.replaceChildren(setupView());
    else if (view === "diet") main.replaceChildren(dietView());
    else if (view === "bowel") main.replaceChildren(bowelView());
    else main.replaceChildren(diaryView());
  }

  for (const [view, label] of [["diet", t.app.nav_diet], ["bowel", t.app.nav_bowel], ["diary", t.app.nav_diary]] as const) {
    const button = el("button", { type: "button", "data-nav": view }, label);
    button.addEventListener("click", () => show(view));
    nav.append(button);
  }
  root.replaceChildren(nav, main);

  // ---- 共用：送出與錯誤訊息
  function messageArea(): { alert: HTMLElement; status: HTMLElement } {
    return { alert: el("p", { role: "alert", className: "msg-error" }), status: el("p", { role: "status", className: "msg-ok" }) };
  }

  function fieldList(fields: string[], labels: Dict): string {
    return fill(t.validation.missing_fields, { fields: fields.map((f) => labels[f] ?? f).join(t.validation.field_separator) });
  }

  async function send(path: string, body: unknown, area: { alert: HTMLElement; status: HTMLElement }): Promise<{ ok: boolean; data: Dict } | null> {
    area.alert.textContent = "";
    area.status.textContent = "";
    try {
      const response = await api(path, body);
      const data = (await response.json()) as Dict;
      if (response.ok) return { ok: true, data };
      if (data.error === "no_elder") {
        show("setup");
        return null;
      }
      if (data.error === "validation" || data.error === "second_elder") return { ok: false, data };
      area.alert.textContent = t.errors.unavailable; // 格式錯誤、伺服器錯誤等
      return null;
    } catch {
      area.alert.textContent = t.errors.unavailable;
      return null;
    }
  }

  // ---- 建立長者（D-102）
  function setupView(): HTMLElement {
    const s = t.setup;
    const area = messageArea();
    const form = el("form", { "data-form": "setup", className: "stack" },
      el("h1", {}, s.title),
      el("p", {}, s.hint),
      el("label", {}, s.nickname, el("input", { name: "nickname", type: "text" })),
      el("button", { type: "submit" }, s.submit),
      area.alert,
    );
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const nickname = form.querySelector<HTMLInputElement>('input[name="nickname"]')!.value;
      const result = await send("/api/elder", { nickname }, area);
      if (result === null) return;
      if (result.ok) show("diet");
      else if (result.data.error === "second_elder") area.alert.textContent = t.validation.second_elder;
      else area.alert.textContent = s.nickname_required;
    });
    return el("section", { "data-view": "setup" }, form);
  }

  // ---- 飲食紀錄
  function dietView(): HTMLElement {
    const f = t.diet_form;
    const food = ui.food_examples;
    const levels = Object.keys(food.categories.fiber.levels);
    const levelLabel: Dict = { [levels[0]]: f.level_high, [levels[1]]: f.level_mid, [levels[levels.length - 1]]: f.level_low };
    const labels: Dict = { meal_time: f.meal_time, fiber: f.fiber, fat: f.fat, stimulant: f.irritant, water_ml: f.water };
    const area = messageArea();

    const groups = DIET_FIELDS.map(({ api: name, content }) =>
      el("fieldset", {},
        el("legend", {}, f[content]),
        ...levels.map((level) => el("label", { className: "choice" }, el("input", { type: "radio", name, value: level }), levelLabel[level])),
      ),
    );

    const help = el("div", { "data-panel": "food-help", hidden: true, className: "stack" },
      el("p", {}, food.mixed_meal_rule),
      ...DIET_FIELDS.map(({ content }) => {
        const category = food.categories[content];
        return el("div", {},
          el("h3", {}, category.label),
          el("p", {}, category.hint),
          ...Object.entries(category.levels as Record<string, string[]>).map(([level, examples]) =>
            el("p", {}, levelLabel[level], " ", examples.join(t.validation.field_separator)),
          ),
        );
      }),
    );
    const helpButton = el("button", { type: "button", "data-action": "food-help" }, f.how_to_judge);
    helpButton.addEventListener("click", () => { help.hidden = !help.hidden; });

    const form = el("form", { "data-form": "diet", className: "stack" },
      el("h1", {}, f.title),
      el("label", {}, f.meal_time, el("input", { name: "meal_time", type: "datetime-local" })),
      helpButton,
      help,
      ...groups,
      el("p", {}, f.mixed_meal_hint),
      el("label", {}, f.water, el("input", { name: "water_ml", type: "number", inputmode: "numeric" })),
      el("p", {}, f.no_edit_notice),
      el("button", { type: "submit" }, f.submit),
      area.alert,
      area.status,
    );

    async function submitDiet(confirmed: boolean): Promise<void> {
      const body: Dict = {
        meal_time: toIso(form.querySelector<HTMLInputElement>('input[name="meal_time"]')!.value),
        fiber: checkedValue(form, "fiber"),
        fat: checkedValue(form, "fat"),
        stimulant: checkedValue(form, "stimulant"),
        water_ml: toNumberOrRaw(form.querySelector<HTMLInputElement>('input[name="water_ml"]')!.value),
      };
      if (confirmed) body.confirmed_over_limit = true;
      const result = await send("/api/diet-records", body, area);
      if (result === null) return;
      if (result.ok) {
        area.status.textContent = f.saved;
        if (result.data.risk?.status === "not_computed") {
          area.status.append(el("br"), fill(t.validation.late_entry, { minutes: ui.settings.late_entry_limit_minutes }));
        }
        return;
      }
      const d = result.data;
      if (d.needs_confirmation && d.missing_fields.length === 0 && d.invalid_fields.length === 0) {
        openLimitDialog();
        return;
      }
      const messages: string[] = [];
      if (d.missing_fields.length > 0) messages.push(fieldList(d.missing_fields, labels));
      if (d.invalid_fields.includes("water_ml")) messages.push(t.validation.water_not_positive);
      if (d.invalid_fields.includes("meal_time")) messages.push(t.validation.future_time);
      area.alert.textContent = messages.join(" ");
    }

    function openLimitDialog(): void {
      const confirm = el("button", { type: "button", "data-action": "confirm" }, t.validation.confirm_submit);
      const cancel = el("button", { type: "button", "data-action": "cancel" }, t.validation.go_back);
      const dialog = el("div", { "data-dialog": "water-limit", role: "dialog", className: "dialog stack" },
        el("p", {}, fill(t.validation.water_over_limit, { limit: ui.settings.water_upper_limit_ml })),
        confirm,
        cancel,
      );
      cancel.addEventListener("click", () => dialog.remove());
      confirm.addEventListener("click", async () => {
        dialog.remove();
        await submitDiet(true);
      });
      form.append(dialog);
    }

    form.addEventListener("submit", (event) => {
      event.preventDefault();
      void submitDiet(false);
    });
    return el("section", { "data-view": "diet" }, form);
  }

  // ---- 排便日誌
  function bowelView(): HTMLElement {
    const b = t.bowel_form;
    const labels: Dict = { bowel_time: b.bowel_time, bristol: b.bristol, incontinent: b.incontinent };
    const area = messageArea();
    const form = el("form", { "data-form": "bowel", className: "stack" },
      el("h1", {}, b.title),
      el("label", { className: "choice" }, el("input", { type: "checkbox", name: "unrecorded" }), b.unrecorded),
      el("label", {}, b.bowel_time, el("input", { name: "bowel_time", type: "datetime-local" })),
      el("fieldset", {},
        el("legend", {}, b.bristol),
        ...Object.entries(b.bristol_types as Record<string, string>).map(([value, label]) =>
          el("label", { className: "choice" }, el("input", { type: "radio", name: "bristol", value }), label),
        ),
      ),
      el("fieldset", {},
        el("legend", {}, b.incontinent),
        el("label", { className: "choice" }, el("input", { type: "radio", name: "incontinent", value: "true" }), b.yes),
        el("label", { className: "choice" }, el("input", { type: "radio", name: "incontinent", value: "false" }), b.no),
      ),
      el("p", {}, b.no_edit_notice),
      el("button", { type: "submit" }, b.submit),
      area.alert,
      area.status,
    );
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const bristol = checkedValue(form, "bristol");
      const incontinent = checkedValue(form, "incontinent");
      const body = {
        unrecorded: form.querySelector<HTMLInputElement>('input[name="unrecorded"]')!.checked,
        bowel_time: toIso(form.querySelector<HTMLInputElement>('input[name="bowel_time"]')!.value),
        bristol: bristol === null ? null : Number(bristol),
        incontinent: incontinent === null ? null : incontinent === "true",
      };
      const result = await send("/api/bowel-logs", body, area);
      if (result === null) return;
      if (result.ok) {
        area.status.textContent = b.saved;
        return;
      }
      const d = result.data;
      const messages: string[] = [];
      if (d.missing_fields?.length > 0) messages.push(fieldList(d.missing_fields, labels));
      if (d.invalid_fields?.includes("bowel_time")) messages.push(t.validation.future_time);
      area.alert.textContent = messages.join(" ");
    });
    return el("section", { "data-view": "bowel" }, form);
  }

  // ---- 查看日誌與每日失禁
  function diaryView(): HTMLElement {
    const d = t.diary;
    const b = t.bowel_form;
    const section = el("section", { "data-view": "diary", className: "stack" }, el("h1", {}, d.title));
    const body = el("div");
    section.append(body);

    async function load(page: number): Promise<void> {
      try {
        const [logsResponse, dailyResponse] = await Promise.all([
          api(`/api/bowel-logs?page=${page}`),
          api("/api/incontinence/daily"),
        ]);
        const logs = (await logsResponse.json()) as Dict;
        const daily = (await dailyResponse.json()) as Dict;
        render(logs, el("p", { "data-diary": "today" }, fill(d.today_incontinence, { count: daily.count })));
      } catch {
        body.replaceChildren(el("p", { role: "alert" }, t.errors.unavailable));
      }
    }

    function render(logs: Dict, today: HTMLElement): void {
      if (logs.items.length === 0) {
        body.replaceChildren(today, el("p", { "data-diary": "empty" }, d.empty));
        return;
      }
      const rows = (logs.items as Dict[]).map((item) =>
        el("tr", {},
          el("td", { "data-col": "time" }, item.unrecorded ? d.unrecorded_label : formatTime(item.bowel_time, d.time_format)),
          el("td", { "data-col": "bristol" }, item.bristol === null ? "" : b.bristol_types[String(item.bristol)]),
          el("td", { "data-col": "incontinent" }, item.incontinent === null ? "" : item.incontinent ? b.yes : b.no),
        ),
      );
      const table = el("table", { className: "diary" },
        el("thead", {}, el("tr", {}, el("th", {}, d.col_time), el("th", {}, d.col_bristol), el("th", {}, d.col_incontinent))),
        el("tbody", {}, ...rows),
      );
      const prev = el("button", { type: "button", "data-action": "prev", disabled: logs.page <= 1 }, d.prev_page);
      const next = el("button", { type: "button", "data-action": "next", disabled: logs.page >= logs.total_pages }, d.next_page);
      prev.addEventListener("click", () => void load(logs.page - 1));
      next.addEventListener("click", () => void load(logs.page + 1));
      const info = el("p", { "data-diary": "page-info" }, fill(d.page_info, { page: logs.page, total: logs.total_pages }));
      body.replaceChildren(today, table, el("div", { className: "pager" }, prev, info, next));
    }

    void load(1);
    return section;
  }

  show(elderExists ? "diet" : "setup");
}
