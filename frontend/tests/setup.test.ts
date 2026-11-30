// T-21：前端專案設定檢查（D-066、D-072）
import { describe, expect, it } from "vitest";
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import config from "../vite.config";

const frontendDir = resolve(__dirname, "..");
const projectDir = resolve(frontendDir, "..");

describe("Vite 編譯設定（D-072）", () => {
  it("編譯結果輸出到 app/static/", () => {
    const outDir = resolve(frontendDir, config.build?.outDir ?? "");
    expect(outDir).toBe(resolve(projectDir, "app", "static"));
  });

  it("前端與後台是兩個分開的入口（D-065）", () => {
    const input = config.build?.rollupOptions?.input as Record<string, string>;
    expect(Object.keys(input).sort()).toEqual(["admin", "app"]);
    expect(resolve(input.app)).toBe(resolve(frontendDir, "app", "index.html"));
    expect(resolve(input.admin)).toBe(resolve(frontendDir, "admin", "index.html"));
    expect(existsSync(input.app)).toBe(true);
    expect(existsSync(input.admin)).toBe(true);
  });
});

describe("頁面基本設定", () => {
  for (const name of ["app", "admin"]) {
    it(`${name}/index.html 的語言是繁體中文（D-025）`, () => {
      const html = readFileSync(resolve(frontendDir, name, "index.html"), "utf-8");
      expect(html).toMatch(/<html[^>]*lang="zh-Hant-TW"/);
    });

    it(`${name} 的樣式有載入 Tailwind`, () => {
      const css = readFileSync(resolve(frontendDir, name, "style.css"), "utf-8");
      expect(css).toContain('@import "tailwindcss"');
    });
  }
});

describe("測試環境", () => {
  it("可以使用 DOM（jsdom），供之後的畫面測試使用", () => {
    const div = document.createElement("div");
    div.textContent = "測試";
    document.body.appendChild(div);
    expect(document.body.textContent).toContain("測試");
  });
});
