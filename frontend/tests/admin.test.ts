// T-62：F2 後台畫面——PIN 登入與四區塊骨架（D-065、D-067、D-081、D-082、D-089）
//
// F2 的介面（本測試同時定義）：
// - frontend/admin/admin.ts
//     export const TEXT：畫面上的固定文字（D-089）
//     export async function startAdmin(root: HTMLElement, fetchFn: typeof fetch): Promise<void>
//       開頁時呼叫 GET /api/admin/session：200 → 顯示四個區塊；401 → 顯示登入畫面；
//       其他錯誤或連不到 →「無法連線，請稍後再試」。
//       登入畫面：<form>，裡面有 input[name="pin"] 與送出按鈕；送出時 POST /api/admin/login {"pin": 輸入值}。
//       錯誤訊息放在 role="alert" 的元素。四個區塊是 <section>，標題為 <h2>。
//     D-120：登入成功回 {"token": 憑證}，存在 sessionStorage 的 "admin_token"（不存 PIN）；
//       之後的後台請求都帶 Authorization: Bearer 憑證；開頁時 session 回 401 就刪掉存著的憑證。
//       登入回 503 pin_not_configured →「後台 PIN 尚未設定」（TEXT.pinNotConfigured）。
// - frontend/admin/main.ts 只負責呼叫 startAdmin(document.getElementById("root"), withApiBase(VITE_API_BASE, fetch))。
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { readFileSync, readdirSync } from "node:fs";
import { resolve } from "node:path";

const frontendDir = resolve(__dirname, "..");

const SECTIONS = ["模型效能", "每日失禁趨勢", "計算狀況", "模型監控"];
const EXCLUDED = ["通知回報分布", "資料品質"];

type Admin = {
  TEXT: Record<string, unknown>;
  startAdmin(root: HTMLElement, fetchFn: typeof fetch): Promise<void>;
};
let admin: Admin | null = null;
try {
  // 執行時才載入：尚未實作時，讓每個案例各自顯示失敗，而不是整個檔案無法編譯
  const modulePath = resolve(frontendDir, "admin", "admin.ts");
  admin = (await import(/* @vite-ignore */ modulePath)) as Admin;
} catch {
  admin = null;
}

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8" },
  });
}

/** 依序回應的假 fetch；記下每次呼叫。 */
function fakeFetch(...responses: Array<Response | Error>) {
  const queue = [...responses];
  const mock = vi.fn(async (_input: RequestInfo | URL, _init?: RequestInit): Promise<Response> => {
    const next = queue.shift();
    if (next === undefined) throw new Error("沒有預期的呼叫");
    if (next instanceof Error) throw next;
    return next;
  });
  return mock as unknown as typeof fetch & { mock: typeof mock.mock };
}

function sectionTitles(root: HTMLElement): string[] {
  return [...root.querySelectorAll("section h2")].map((h) => h.textContent?.trim() ?? "");
}

function form(root: HTMLElement): HTMLFormElement | null {
  return root.querySelector("form");
}

async function submitPin(root: HTMLElement, pin: string) {
  const input = root.querySelector<HTMLInputElement>('input[name="pin"]');
  expect(input).not.toBeNull();
  input!.value = pin;
  form(root)!.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
}

function alertText(root: HTMLElement): string {
  return root.querySelector('[role="alert"]')?.textContent?.trim() ?? "";
}

function authorization(init?: RequestInit): string | null {
  return new Headers(init?.headers).get("Authorization");
}

let root: HTMLElement;

beforeEach(() => {
  document.body.innerHTML = '<div id="root"></div>';
  root = document.getElementById("root")!;
  localStorage.clear();
  sessionStorage.clear();
});

afterEach(() => {
  vi.restoreAllMocks();
});

function requireAdmin(): Admin {
  if (admin === null) throw new Error("frontend/admin/admin.ts 尚未實作");
  return admin;
}

describe("開頁（D-089）", () => {
  it("TC-F2-01 尚未登入 → 顯示登入畫面，不顯示四個區塊", async () => {
    const a = requireAdmin();
    const fetchFn = fakeFetch(json(401, { error: "unauthorized" }));
    await a.startAdmin(root, fetchFn);
    expect(fetchFn).toHaveBeenCalledTimes(1);
    const [url, init] = fetchFn.mock.calls[0];
    expect(String(url)).toBe("/api/admin/session");
    expect((init?.method ?? "GET").toUpperCase()).toBe("GET");
    expect(root.textContent).toContain("後台登入");
    expect(root.textContent).toContain("PIN 碼");
    expect(form(root)).not.toBeNull();
    expect(sectionTitles(root)).toEqual([]);
  });

  it("TC-F2-02 已登入 → 直接顯示四個區塊，每個區塊「尚無資料」", async () => {
    const a = requireAdmin();
    await a.startAdmin(root, fakeFetch(json(200, { logged_in: true })));
    expect(form(root)).toBeNull();
    expect(sectionTitles(root)).toEqual(SECTIONS);
    for (const section of root.querySelectorAll("section")) {
      expect(section.textContent).toContain("尚無資料");
    }
  });

  it("TC-F2-05 開頁時連不到伺服器 → 無法連線", async () => {
    const a = requireAdmin();
    await a.startAdmin(root, fakeFetch(new TypeError("Failed to fetch")));
    expect(alertText(root)).toBe("無法連線，請稍後再試");
    expect(sectionTitles(root)).toEqual([]);
  });
});

describe("登入（D-081、D-082、D-089）", () => {
  it("TC-F2-03 PIN 正確 → 送出輸入值，存憑證，顯示四個區塊；之後的請求帶 Authorization（D-120）", async () => {
    const a = requireAdmin();
    const fetchFn = fakeFetch(json(401, { error: "unauthorized" }), json(200, { token: "tok-1" }), json(500, { error: "x" }));
    await a.startAdmin(root, fetchFn);
    await submitPin(root, "0000");
    await vi.waitFor(() => expect(sectionTitles(root)).toEqual(SECTIONS));
    const [url, init] = fetchFn.mock.calls[1];
    expect(String(url)).toBe("/api/admin/login");
    expect(init?.method?.toUpperCase()).toBe("POST");
    expect(JSON.parse(String(init?.body))).toEqual({ pin: "0000" });
    expect(form(root)).toBeNull();
    expect(sessionStorage.getItem("admin_token")).toBe("tok-1");
    await vi.waitFor(() => expect(fetchFn).toHaveBeenCalledTimes(3));
    expect(String(fetchFn.mock.calls[2][0])).toBe("/api/admin/summary");
    expect(authorization(fetchFn.mock.calls[2][1])).toBe("Bearer tok-1");
  });

  it("登入回 503 pin_not_configured →「後台 PIN 尚未設定」（D-120）", async () => {
    const a = requireAdmin();
    expect(typeof a.TEXT.pinNotConfigured).toBe("string");
    await a.startAdmin(root, fakeFetch(json(401, { error: "unauthorized" }), json(503, { error: "pin_not_configured" })));
    await submitPin(root, "0000");
    await vi.waitFor(() => expect(alertText(root)).toBe(a.TEXT.pinNotConfigured));
    expect(form(root)).not.toBeNull();
  });

  it("登入成功但沒有憑證 → 無法連線", async () => {
    const a = requireAdmin();
    await a.startAdmin(root, fakeFetch(json(401, { error: "unauthorized" }), json(200, { ok: true })));
    await submitPin(root, "0000");
    await vi.waitFor(() => expect(alertText(root)).toBe("無法連線，請稍後再試"));
    expect(sessionStorage.getItem("admin_token")).toBeNull();
  });

  it("TC-F2-04 PIN 錯誤（401）→「PIN 碼錯誤」，仍在登入畫面", async () => {
    const a = requireAdmin();
    await a.startAdmin(root, fakeFetch(json(401, { error: "unauthorized" }), json(401, { error: "wrong_pin" })));
    await submitPin(root, "0001");
    await vi.waitFor(() => expect(alertText(root)).toBe("PIN 碼錯誤"));
    expect(form(root)).not.toBeNull();
    expect(sectionTitles(root)).toEqual([]);
  });

  it("TC-F2-05 登入時伺服器錯誤或連不到 → 無法連線", async () => {
    const a = requireAdmin();
    for (const failure of [json(500, { error: "x" }), new TypeError("Failed to fetch")]) {
      document.body.innerHTML = '<div id="root"></div>';
      root = document.getElementById("root")!;
      await a.startAdmin(root, fakeFetch(json(401, { error: "unauthorized" }), failure));
      await submitPin(root, "0000");
      await vi.waitFor(() => expect(alertText(root)).toBe("無法連線，請稍後再試"));
      expect(sectionTitles(root)).toEqual([]);
    }
  });

  it("TC-F2-06 前端不檢查也不保存 PIN（空白照送；儲存空間只有憑證、沒有 PIN）", async () => {
    const a = requireAdmin();
    const fetchFn = fakeFetch(json(401, { error: "unauthorized" }), json(401, { error: "wrong_pin" }), json(200, { token: "tok-2" }));
    await a.startAdmin(root, fetchFn);
    await submitPin(root, "");
    await vi.waitFor(() => expect(fetchFn).toHaveBeenCalledTimes(2));
    expect(JSON.parse(String(fetchFn.mock.calls[1][1]?.body))).toEqual({ pin: "" });
    await vi.waitFor(() => expect(alertText(root)).toBe("PIN 碼錯誤"));
    await submitPin(root, "0000");
    await vi.waitFor(() => expect(sectionTitles(root)).toEqual(SECTIONS));
    const stored = JSON.stringify({ ...localStorage }) + JSON.stringify({ ...sessionStorage });
    expect(stored).not.toContain("0000");
    expect(localStorage.length).toBe(0);
    expect(Object.keys({ ...sessionStorage })).toEqual(["admin_token"]);
  });

  it("PIN 輸入框不顯示明碼", async () => {
    const a = requireAdmin();
    await a.startAdmin(root, fakeFetch(json(401, { error: "unauthorized" })));
    expect(root.querySelector<HTMLInputElement>('input[name="pin"]')?.type).toBe("password");
  });
});

describe("憑證（D-120）", () => {
  it("開頁時有存著的憑證 → session 請求帶 Authorization", async () => {
    const a = requireAdmin();
    sessionStorage.setItem("admin_token", "tok-3");
    const fetchFn = fakeFetch(json(200, { logged_in: true }));
    await a.startAdmin(root, fetchFn);
    expect(authorization(fetchFn.mock.calls[0][1])).toBe("Bearer tok-3");
    expect(sectionTitles(root)).toEqual(SECTIONS);
  });

  it("沒有憑證 → session 請求不帶 Authorization", async () => {
    const a = requireAdmin();
    const fetchFn = fakeFetch(json(401, { error: "unauthorized" }));
    await a.startAdmin(root, fetchFn);
    expect(authorization(fetchFn.mock.calls[0][1])).toBeNull();
  });

  it("存著的憑證失效（401）→ 刪掉並顯示登入畫面", async () => {
    const a = requireAdmin();
    sessionStorage.setItem("admin_token", "old");
    await a.startAdmin(root, fakeFetch(json(401, { error: "unauthorized" })));
    expect(sessionStorage.getItem("admin_token")).toBeNull();
    expect(form(root)).not.toBeNull();
  });

  it("不再使用 Cookie（不帶 credentials）", async () => {
    const a = requireAdmin();
    const fetchFn = fakeFetch(json(401, { error: "unauthorized" }));
    await a.startAdmin(root, fetchFn);
    expect(fetchFn.mock.calls[0][1]?.credentials).toBeUndefined();
  });
});

describe("後台內容（D-067）", () => {
  it("TC-R19-01 顯示模型效能、每日失禁趨勢、計算狀況、模型監控四項", async () => {
    const a = requireAdmin();
    await a.startAdmin(root, fakeFetch(json(200, { logged_in: true })));
    expect(sectionTitles(root)).toEqual(SECTIONS);
  });

  it("TC-R19-02 不顯示通知回報分布與資料品質", async () => {
    const a = requireAdmin();
    await a.startAdmin(root, fakeFetch(json(200, { logged_in: true })));
    for (const word of EXCLUDED) expect(root.textContent).not.toContain(word);
    const source = readFileSync(resolve(frontendDir, "admin", "admin.ts"), "utf-8");
    for (const word of EXCLUDED) expect(source).not.toContain(word);
  });

  it("畫面文字與 D-089 一致", () => {
    const a = requireAdmin();
    expect(a.TEXT).toMatchObject({
      loginTitle: "後台登入",
      pinLabel: "PIN 碼",
      loginButton: "登入",
      wrongPin: "PIN 碼錯誤",
      unavailable: "無法連線，請稍後再試",
      noData: "尚無資料",
      sections: SECTIONS,
    });
  });

  it("頁面標題是「後台監測」", () => {
    const html = readFileSync(resolve(frontendDir, "admin", "index.html"), "utf-8");
    expect(html).toMatch(/<title>後台監測<\/title>/);
  });

  it("main.ts 只呼叫 startAdmin", () => {
    const main = readFileSync(resolve(frontendDir, "admin", "main.ts"), "utf-8");
    expect(main).toContain("startAdmin");
    expect(main).toContain("withApiBase"); // D-120
  });
});

describe("前端沒有後台入口（AC-FR-12.3）", () => {
  it("TC-R18-08 frontend/app 沒有通往後台的連結，也不需要登入", () => {
    const appDir = resolve(frontendDir, "app");
    for (const name of readdirSync(appDir)) {
      const text = readFileSync(resolve(appDir, name), "utf-8");
      expect(text, name).not.toMatch(/\/admin/i);
      expect(text, name).not.toMatch(/PIN|登入/);
    }
  });
});
