// T-71：NFR-01「瀏覽器可使用 FR-01～FR-07」（D-082）——前端程式接上真的伺服器，從頭操作一次
// 伺服器：python -m devtools.e2e_server <工作資料夾>（本測試同時定義）
//   - 在工作資料夾建立全新的資料庫，以及固定種子、H0 很大的模型（一律高風險，與 TC-000 的替身相同）
//   - 聽 127.0.0.1 的隨機埠，用真的時鐘（Asia/Taipei）；啟動後在標準輸出印一行 {"port": 埠號}
// 前端：startApp(root, fetch)，fetch 把 /api/… 轉到這個伺服器（不用假的伺服器）
// 限制：jsdom 不是真的瀏覽器；在真的瀏覽器中操作仍需人工確認。
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { spawn, type ChildProcess } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const repo = resolve(__dirname, "..", "..");
const python = resolve(repo, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
const TEXT = JSON.parse(readFileSync(resolve(repo, "content", "ui-text.zh-TW.json"), "utf-8"));

type App = {
  fill(template: string, values: Record<string, string | number>): string;
  fontSizeViolations(root: Element, minPx: number): Element[];
  startApp(root: HTMLElement, fetchFn: typeof fetch): Promise<void>;
};
const app = (await import(/* @vite-ignore */ resolve(__dirname, "..", "app", "app.ts"))) as App;

let child: ChildProcess | null = null;
let base = "";
let workdir = "";

beforeAll(async () => {
  workdir = mkdtempSync(join(tmpdir(), "popo-e2e-"));
  const proc = spawn(python, ["-m", "devtools.e2e_server", workdir], {
    cwd: repo,
    env: { ...process.env, PYTHONIOENCODING: "utf-8" },
  });
  child = proc;
  base = await new Promise<string>((done, fail) => {
    let output = "";
    let errors = "";
    proc.stdout!.on("data", (chunk) => {
      output += String(chunk);
      const match = output.match(/\{"port":\s*(\d+)\}/);
      if (match) done(`http://127.0.0.1:${match[1]}`);
    });
    proc.stderr!.on("data", (chunk) => { errors += String(chunk); });
    proc.on("exit", (code) => fail(new Error(`伺服器沒有啟動（結束代碼 ${code}）：${errors}`)));
  });
}, 120_000);

afterAll(() => {
  child?.kill();
  if (workdir) rmSync(workdir, { recursive: true, force: true });
});

function localInput(minutesAgo: number): string {
  const d = new Date(Date.now() - minutesAgo * 60_000);
  const two = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}T${two(d.getHours())}:${two(d.getMinutes())}`;
}

async function until(check: () => void, timeout = 20_000) {
  const start = Date.now();
  for (;;) {
    try {
      check();
      return;
    } catch (error) {
      if (Date.now() - start > timeout) throw error;
      await new Promise((r) => setTimeout(r, 50));
    }
  }
}

describe("NFR-01：前端＋真的伺服器，FR-01～FR-07 走一次（TC-000 的流程）", () => {
  it("建立長者 → 飲食紀錄 → 風險與通知 → 知道了 → 回報 → 排便日誌 → 查看日誌與每日失禁", async () => {
    document.body.innerHTML = '<div id="root"></div>';
    const root = document.getElementById("root")!;
    const realFetch = globalThis.fetch;
    const fetchFn = ((input: RequestInfo | URL, init?: RequestInit) => realFetch(base + String(input), init)) as typeof fetch;
    const q = <T extends Element = HTMLElement>(selector: string) => root.querySelector<T>(selector);
    const submit = (form: string) =>
      q(`form[data-form="${form}"]`)!.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    const choose = (name: string, value: string) => {
      q<HTMLInputElement>(`input[name="${name}"][value="${value}"]`)!.checked = true;
    };

    await app.startApp(root, fetchFn);

    // 第一次使用：建立長者（D-102）
    await until(() => expect(q('[data-view="setup"]')).not.toBeNull());
    q<HTMLInputElement>('input[name="nickname"]')!.value = "阿公";
    submit("setup");
    await until(() => expect(q('[data-view="diet"]')).not.toBeNull());

    // FR-01：飲食紀錄（飲水量留空）
    q<HTMLInputElement>('input[name="meal_time"]')!.value = localInput(1);
    choose("fiber", "多");
    choose("fat", "適中");
    choose("stimulant", "少");
    submit("diet");

    // FR-04、FR-05：目前狀況顯示高風險
    await until(() => expect(q('[data-risk="level"]')?.textContent).toContain("高"));
    expect(q('[data-view="risk"] [role="status"]')!.textContent).toBe(TEXT.diet_form.saved);

    // FR-06：通知出現，按「知道了」後關閉
    const selected = TEXT.notification.candidates[TEXT.notification.selected];
    await until(() => expect(q('[data-dialog="notification"] [data-notify="text"]')?.textContent).toBe(selected.text));
    q('[data-action="acknowledge"]')!.click();
    await until(() => expect(q('[data-dialog="notification"]')).toBeNull());

    // FR-07：回報「沒去—有排便」
    await until(() => expect(q('[data-panel="report"] form')).not.toBeNull());
    choose("option", "沒去—有排便");
    submit("report");
    await until(() => expect(q('[data-report="done"]')?.textContent).toContain("沒去—有排便"));

    // FR-02：排便日誌（失禁＝是）
    q('[data-nav="bowel"]')!.click();
    q<HTMLInputElement>('input[name="bowel_time"]')!.value = localInput(2);
    choose("bristol", "6");
    choose("incontinent", "true");
    submit("bowel");
    await until(() => expect(q('[data-view="bowel"] [role="status"]')?.textContent).toBe(TEXT.bowel_form.saved));

    // FR-03、FR-10：查看日誌與今天的失禁次數（回報 1＋日誌 1）
    q('[data-nav="diary"]')!.click();
    await until(() => expect(root.querySelectorAll("tbody tr").length).toBe(1));
    expect(q('[data-diary="today"]')!.textContent).toBe(app.fill(TEXT.diary.today_incontinence, { count: 2 }));

    // TC-R12-01：整個操作過程的畫面字體都不小於下限
    expect(app.fontSizeViolations(document.body, Number(getComputedStyle(document.documentElement).fontSize.replace("px", "")))).toEqual([]);
  }, 120_000);
});
