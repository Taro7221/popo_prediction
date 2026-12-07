// D-120：API 位址。GitHub Pages 上的網頁要呼叫本機伺服器，編譯時以 VITE_API_BASE 指定；
// 留空時就是同一個網站（本機直接開伺服器的情況）。app.ts 與後台程式仍只寫 /api/…（design B5、B6）。

export function withApiBase(base: string, fetchFn: typeof fetch): typeof fetch {
  const prefix = base.replace(/\/+$/, "");
  if (prefix === "") return fetchFn;
  return ((input: RequestInfo | URL, init?: RequestInit) =>
    fetchFn(typeof input === "string" ? prefix + input : input, init)) as typeof fetch;
}
