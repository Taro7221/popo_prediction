// T-84：後台的示範模式與整體／個案選單（D-125）
// 介面（本測試同時定義）：
//   /api/admin/summary 回傳 demo、cases、selected。
//   demo 為 true：root 最上方 [data-admin="demo-banner"]（role="note"）顯示 TEXT.demoBanner「示範資料，非實際結果」；
//     [data-admin="cases"] 內有按鈕 [data-case="all"]（TEXT.overall「整體」）與 [data-case="1".."5"]（「個案 n」），
//     目前選的有 aria-current="page"；點選後呼叫 /api/admin/summary?case=<值>（帶 Authorization），重畫內容。
//   demo 為 false：沒有標示、沒有選單；呼叫的網址不帶 case。
//   四個區塊仍是 <section>（選單與標示不是 section）。
import { beforeEach, describe, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

type Admin = {
  TEXT: Record<string, unknown>;
  startAdmin(root: HTMLElement, fetchFn: typeof fetch): Promise<void>;
};
const admin = (await import(/* @vite-ignore */ resolve(__dirname, "..", "admin", "admin.ts"))) as Admin;

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function summary(extra: Record<string, unknown>) {
  return {
    model_performance: null,
    incontinence_trend: null,
    computation: { attempts: 0, failures: 0, durations_seconds: [], max_ms_text: null, mean_ms_text: null },
    monitoring: { sufficient: false, hits: null, total: null, precision: null, flagged: false, precision_text: null, threshold_text: "50%", window: 20 },
    ...extra,
  };
}

let root: HTMLElement;
beforeEach(() => {
  document.body.innerHTML = '<div id="root"></div>';
  root = document.getElementById("root")!;
  sessionStorage.clear();
  sessionStorage.setItem("admin_token", "tok");
});

async function start(handler: (path: string) => unknown) {
  const calls: Array<{ path: string; auth: string | null }> = [];
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const path = String(input);
    calls.push({ path, auth: new Headers(init?.headers).get("Authorization") });
    if (path === "/api/admin/session") return json(200, { logged_in: true });
    if (path.startsWith("/api/admin/summary")) return json(200, handler(path));
    throw new Error(`沒有預期的呼叫：${path}`);
  }) as unknown as typeof fetch;
  await admin.startAdmin(root, fn);
  await vi.waitFor(() => expect(root.querySelector("[data-loaded]")).not.toBeNull());
  return calls;
}

const DEMO = (selected: string) => summary({ demo: true, cases: ["1", "2", "3", "4", "5"], selected });

describe("示範模式（D-125）", () => {
  it("最上方顯示「示範資料，非實際結果」", async () => {
    expect(admin.TEXT.demoBanner).toBe("示範資料，非實際結果");
    await start(() => DEMO("all"));
    const banner = root.querySelector<HTMLElement>('[data-admin="demo-banner"]');
    expect(banner?.textContent).toBe("示範資料，非實際結果");
    expect(banner?.getAttribute("role")).toBe("note");
    expect(root.firstElementChild).toBe(banner);
  });

  it("選單：整體與個案 1～5，目前選的有 aria-current", async () => {
    await start(() => DEMO("all"));
    const buttons = [...root.querySelectorAll<HTMLElement>('[data-admin="cases"] [data-case]')];
    expect(buttons.map((b) => b.dataset.case)).toEqual(["all", "1", "2", "3", "4", "5"]);
    expect(buttons.map((b) => b.textContent)).toEqual(["整體", "個案 1", "個案 2", "個案 3", "個案 4", "個案 5"]);
    expect(buttons.filter((b) => b.getAttribute("aria-current") === "page").map((b) => b.dataset.case)).toEqual(["all"]);
    expect(root.querySelectorAll("section").length).toBe(4);
  });

  it("點個案 2 → 帶 case 參數與憑證重新取資料", async () => {
    const calls = await start((path) => DEMO(path.endsWith("case=2") ? "2" : "all"));
    root.querySelector<HTMLElement>('[data-case="2"]')!.click();
    await vi.waitFor(() => expect(calls.some((c) => c.path === "/api/admin/summary?case=2")).toBe(true));
    const call = calls.find((c) => c.path === "/api/admin/summary?case=2")!;
    expect(call.auth).toBe("Bearer tok");
    await vi.waitFor(() =>
      expect(root.querySelector('[data-case="2"]')?.getAttribute("aria-current")).toBe("page"),
    );
    expect(root.querySelector('[data-case="all"]')?.hasAttribute("aria-current")).toBe(false);
  });
});

describe("非示範模式（D-125）", () => {
  it("沒有標示、沒有選單、網址不帶 case", async () => {
    const calls = await start(() => summary({ demo: false, cases: [], selected: null }));
    expect(root.querySelector('[data-admin="demo-banner"]')).toBeNull();
    expect(root.querySelector('[data-admin="cases"]')).toBeNull();
    expect(root.textContent).not.toContain("示範資料");
    expect(calls.filter((c) => c.path.startsWith("/api/admin/summary")).map((c) => c.path)).toEqual(["/api/admin/summary"]);
  });
});

describe("後台不顯示稱呼（REQ-6-06）", () => {
  it("admin.ts 沒有展示長者的稱呼", () => {
    const code = readFileSync(resolve(__dirname, "..", "admin", "admin.ts"), "utf-8");
    for (const name of ["劉大爺", "王翠花", "張阿姨", "李叔叔", "陳奶奶"]) expect(code).not.toContain(name);
  });
});
