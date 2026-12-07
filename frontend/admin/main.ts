// F2 後台入口：只呼叫 startAdmin（D-089）；API 位址取自編譯時的 VITE_API_BASE（D-120）
import { startAdmin } from "./admin";
import { withApiBase } from "../app/api_base";

const root = document.getElementById("root");
if (root !== null) {
  void startAdmin(root, withApiBase(import.meta.env.VITE_API_BASE ?? "", window.fetch.bind(window)));
}
