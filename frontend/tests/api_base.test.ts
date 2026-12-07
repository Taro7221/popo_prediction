// T-80：API 位址（D-120）
// GitHub Pages 上的網頁要呼叫本機伺服器，所以編譯時用 VITE_API_BASE 指定 API 位址；
// 由 main.ts 把 fetch 包一層，app.ts、admin.ts 仍只寫 /api/…（design B5、B6）。
//
// 介面（本測試同時定義）：frontend/app/api_base.ts
//   export function withApiBase(base: string, fetchFn: typeof fetch): typeof fetch
//     base 是空字串時原樣呼叫；否則在路徑前面加上 base（base 結尾的 / 去掉）；init 原樣傳下去。
import { describe, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

const frontendDir = resolve(__dirname, "..");
type Mod = { withApiBase(base: string, fetchFn: typeof fetch): typeof fetch };
let mod: Mod | null = null;
try {
  mod = (await import(/* @vite-ignore */ resolve(frontendDir, "app", "api_base.ts"))) as Mod;
} catch {
  mod = null;
}
function requireMod(): Mod {
  if (mod === null) throw new Error("frontend/app/api_base.ts 尚未實作");
  return mod;
}

function spy() {
  return vi.fn(async (_input: RequestInfo | URL, _init?: RequestInit) => new Response("{}"));
}

describe("withApiBase（D-120）", () => {
  it("沒有設定 API 位址時原樣呼叫（本機同一個網站）", async () => {
    const inner = spy();
    await requireMod().withApiBase("", inner as unknown as typeof fetch)("/api/ui");
    expect(String(inner.mock.calls[0][0])).toBe("/api/ui");
  });

  it("有設定時加在路徑前面", async () => {
    const inner = spy();
    await requireMod().withApiBase("http://127.0.0.1:8000", inner as unknown as typeof fetch)("/api/bowel-logs?page=2");
    expect(String(inner.mock.calls[0][0])).toBe("http://127.0.0.1:8000/api/bowel-logs?page=2");
  });

  it("結尾多的斜線去掉", async () => {
    const inner = spy();
    await requireMod().withApiBase("http://127.0.0.1:8000/", inner as unknown as typeof fetch)("/api/ui");
    expect(String(inner.mock.calls[0][0])).toBe("http://127.0.0.1:8000/api/ui");
  });

  it("init 原樣傳下去", async () => {
    const inner = spy();
    const init = { method: "POST", headers: { Authorization: "Bearer x" }, body: "{}" };
    await requireMod().withApiBase("http://127.0.0.1:8000", inner as unknown as typeof fetch)("/api/admin/login", init);
    expect(inner.mock.calls[0][1]).toBe(init);
  });
});

describe("main.ts 用編譯時的 VITE_API_BASE（D-120）", () => {
  for (const folder of ["app", "admin"]) {
    it(`${folder}/main.ts`, () => {
      const main = readFileSync(resolve(frontendDir, folder, "main.ts"), "utf-8");
      expect(main).toContain("withApiBase");
      expect(main).toContain("import.meta.env.VITE_API_BASE");
    });
  }
});
