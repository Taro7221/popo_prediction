// F1 前端入口：只呼叫 startApp（T-60）；API 位址取自編譯時的 VITE_API_BASE（D-120）
import { startApp } from "./app";
import { withApiBase } from "./api_base";

const root = document.getElementById("root");
if (root !== null) {
  void startApp(root, withApiBase(import.meta.env.VITE_API_BASE ?? "", window.fetch.bind(window)));
}
