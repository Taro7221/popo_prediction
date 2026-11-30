// F2 後台入口：只呼叫 startAdmin（D-089）
import { startAdmin } from "./admin";

const root = document.getElementById("root");
if (root !== null) {
  void startAdmin(root, window.fetch.bind(window));
}
