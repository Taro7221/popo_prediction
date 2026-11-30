// T-63：F2 後台四項內容的資料顯示（D-067、D-068、D-089、D-094、D-105）
// 後台登入後呼叫 GET /api/admin/summary，依回傳內容顯示四個區塊；沒有資料的區塊維持「尚無資料」。
// 文字寫在 frontend/admin/admin.ts（D-105）；百分比與小數由伺服器提供，前端不計算（design B5）。
import { beforeEach, describe, expect, it, vi } from "vitest";
import { resolve } from "node:path";

type Admin = {
  TEXT: Record<string, unknown>;
  startAdmin(root: HTMLElement, fetchFn: typeof fetch): Promise<void>;
};
const admin = (await import(/* @vite-ignore */ resolve(__dirname, "..", "admin", "admin.ts"))) as Admin;

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const EMPTY = {
  model_performance: null,
  incontinence_trend: null,
  computation: { attempts: 0, failures: 0, durations_seconds: [], max_seconds_text: null, mean_seconds_text: null },
  monitoring: { sufficient: false, hits: null, total: null, precision: null, flagged: false, precision_text: null, threshold_text: "50%", window: 20 },
};

const FULL = {
  model_performance: {
    precision: 0.198, recall: 0.061, precision_met: false, recall_met: false, passed: false,
    precision_text: "20%", recall_text: "6%", target_precision_text: "70%", target_recall_text: "80%",
  },
  incontinence_trend: {
    baseline: [{ date: "2026-11-01", count: 2 }, { date: "2026-11-02", count: 2 }],
    followup: [{ date: "2026-11-15", count: 1 }],
    baseline_mean: 2, followup_mean: 1, reduction: 0.5, target_met: true, status: "complete",
    baseline_mean_text: "2.0", followup_mean_text: "1.0", reduction_text: "50%", target_text: "30%",
  },
  computation: { attempts: 3, failures: 1, durations_seconds: [0.25, 0.05, 0.1], max_seconds_text: "0.3", mean_seconds_text: "0.2" },
  monitoring: { sufficient: true, hits: 9, total: 20, precision: 0.45, flagged: true, precision_text: "45%", threshold_text: "50%", window: 20 },
};

let root: HTMLElement;
beforeEach(() => {
  document.body.innerHTML = '<div id="root"></div>';
  root = document.getElementById("root")!;
});

async function render(summary: unknown) {
  const calls: string[] = [];
  const fn = vi.fn(async (input: RequestInfo | URL): Promise<Response> => {
    const path = String(input);
    calls.push(path);
    if (path === "/api/admin/session") return json(200, { logged_in: true });
    if (path === "/api/admin/summary") return json(200, summary);
    throw new Error(`沒有預期的呼叫：${path}`);
  }) as unknown as typeof fetch;
  await admin.startAdmin(root, fn);
  await vi.waitFor(() => expect(calls).toContain("/api/admin/summary"));
  await vi.waitFor(() => expect(root.querySelector("[data-loaded]")).not.toBeNull());
  return calls;
}

function section(index: number): string {
  return root.querySelectorAll("section")[index]?.textContent ?? "";
}

describe("後台四項內容（D-105）", () => {
  it("沒有資料時每個區塊「尚無資料」；監控顯示「資料不足」", async () => {
    await render(EMPTY);
    expect(section(0)).toContain("尚無資料");
    expect(section(1)).toContain("尚無資料");
    expect(section(2)).toContain("尚無資料");
    expect(section(3)).toContain("資料不足");
  });

  it("模型效能", async () => {
    await render(FULL);
    expect(section(0)).toContain("Precision 20%（目標 70%）未達標");
    expect(section(0)).toContain("Recall 6%（目標 80%）未達標");
    expect(section(0)).toContain("整體：未達標");
  });

  it("每日失禁趨勢：表格、兩期平均、減少比例", async () => {
    await render(FULL);
    const rows = [...root.querySelectorAll("section")[1].querySelectorAll("tbody tr")].map((r) =>
      [...r.querySelectorAll("td")].map((c) => c.textContent),
    );
    expect(rows).toEqual([
      ["2026-11-01", "基準期", "2"],
      ["2026-11-02", "基準期", "2"],
      ["2026-11-15", "追蹤期", "1"],
    ]);
    expect(section(1)).toContain("基準期平均 2.0 次／天");
    expect(section(1)).toContain("追蹤期平均 1.0 次／天");
    expect(section(1)).toContain("減少 50%（目標 30%）達標");
  });

  it("每日失禁趨勢：期間未滿、基準期為 0", async () => {
    const trend = FULL.incontinence_trend;
    await render({ ...FULL, incontinence_trend: { ...trend, status: "period_incomplete", reduction: null, reduction_text: null, baseline_mean_text: null, followup_mean_text: null } });
    expect(section(1)).toContain("期間未滿，尚無法比較");
    expect(section(1)).not.toContain("減少");
    document.body.innerHTML = '<div id="root"></div>';
    root = document.getElementById("root")!;
    await render({ ...FULL, incontinence_trend: { ...trend, status: "baseline_zero", reduction: null, reduction_text: null, baseline_mean_text: "0.0" } });
    expect(section(1)).toContain("基準期沒有失禁，無法計算減少比例");
  });

  it("計算狀況", async () => {
    await render(FULL);
    expect(section(2)).toContain("計算次數 3；失敗 1");
    expect(section(2)).toContain("花費時間：最長 0.3 秒、平均 0.2 秒");
  });

  it("模型監控：低於門檻時標註", async () => {
    await render(FULL);
    expect(section(3)).toContain("最近 20 次通知 Precision 45%");
    expect(section(3)).toContain("⚠ 低於 50%，請檢視門檻（REQ-5-12）");
  });

  it("模型監控：沒有低於門檻時不標註", async () => {
    await render({ ...FULL, monitoring: { ...FULL.monitoring, precision: 0.75, flagged: false, precision_text: "75%" } });
    expect(section(3)).toContain("最近 20 次通知 Precision 75%");
    expect(section(3)).not.toContain("⚠");
  });

  it("不顯示 D-067 排除的項目", async () => {
    await render(FULL);
    expect(root.textContent).not.toContain("通知回報分布");
    expect(root.textContent).not.toContain("資料品質");
  });
});
