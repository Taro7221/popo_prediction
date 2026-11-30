// F2 後台畫面：PIN 登入與四區塊骨架（D-065、D-067、D-081、D-082、D-089）
// - 前端不檢查、不保存 PIN；輸入什麼就送什麼，由伺服器（R18）判斷（design B5）。
// - 憑證只在 HttpOnly Cookie，前端程式碰不到（D-082）。
// - 四個區塊的資料顯示於 T-63 加入；目前一律「尚無資料」。

export const TEXT = {
  loginTitle: "後台登入",
  pinLabel: "PIN 碼",
  loginButton: "登入",
  wrongPin: "PIN 碼錯誤",
  unavailable: "無法連線，請稍後再試",
  noData: "尚無資料",
  sections: ["模型效能", "每日失禁趨勢", "計算狀況", "模型監控"],
} as const;

const SESSION_URL = "/api/admin/session";
const LOGIN_URL = "/api/admin/login";

function element<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  className = "",
  text?: string,
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function showMessage(root: HTMLElement, message: string): void {
  let alert = root.querySelector<HTMLElement>('[role="alert"]');
  if (alert === null) {
    alert = element("p", "mt-4 text-red-700");
    alert.setAttribute("role", "alert");
    root.append(alert);
  }
  alert.textContent = message;
}

function renderDashboard(root: HTMLElement): void {
  root.replaceChildren();
  const main = element("main", "mx-auto max-w-4xl p-6 grid gap-4 sm:grid-cols-2");
  for (const title of TEXT.sections) {
    const section = element("section", "rounded border border-gray-300 p-4");
    section.append(element("h2", "text-lg font-bold mb-2", title), element("p", "text-gray-600", TEXT.noData));
    main.append(section);
  }
  root.append(main);
}

function renderLogin(root: HTMLElement, fetchFn: typeof fetch): void {
  root.replaceChildren();
  const form = element("form", "mx-auto mt-16 max-w-sm p-6 rounded border border-gray-300");
  const heading = element("h1", "text-xl font-bold mb-4", TEXT.loginTitle);
  const label = element("label", "block mb-2", TEXT.pinLabel);
  const input = element("input", "block w-full border border-gray-400 rounded p-2 mb-4");
  input.type = "password";
  input.name = "pin";
  input.id = "pin";
  input.inputMode = "numeric";
  input.autocomplete = "off";
  label.htmlFor = "pin";
  const button = element("button", "w-full rounded bg-gray-800 text-white p-2", TEXT.loginButton);
  button.type = "submit";
  form.append(heading, label, input, button);
  root.append(form);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const pin = input.value; // 不檢查、不保存
    input.value = "";
    try {
      const response = await fetchFn(LOGIN_URL, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pin }),
      });
      if (response.status === 200) {
        renderDashboard(root);
      } else if (response.status === 401) {
        showMessage(form, TEXT.wrongPin);
      } else {
        showMessage(form, TEXT.unavailable);
      }
    } catch {
      showMessage(form, TEXT.unavailable);
    }
  });
}

export async function startAdmin(root: HTMLElement, fetchFn: typeof fetch): Promise<void> {
  try {
    const response = await fetchFn(SESSION_URL, { method: "GET", credentials: "same-origin" });
    if (response.status === 200) {
      renderDashboard(root);
    } else if (response.status === 401) {
      renderLogin(root, fetchFn);
    } else {
      root.replaceChildren();
      showMessage(root, TEXT.unavailable);
    }
  } catch {
    root.replaceChildren();
    showMessage(root, TEXT.unavailable);
  }
}
