// F1 前端入口：只呼叫 startApp（T-60）
import { startApp } from "./app";

const root = document.getElementById("root");
if (root !== null) {
  void startApp(root, window.fetch.bind(window));
}
