// D-072：Vite 編譯；前端與後台兩個入口，輸出到 app/static/（由 Python 伺服器提供，D-059；GitHub Pages 見 D-120）
/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import tailwindcss from "@tailwindcss/vite";
import { resolve } from "node:path";

export default defineConfig({
  root: __dirname,
  base: process.env.VITE_BASE ?? "/", // D-120：GitHub Pages 用 /popo_prediction/
  plugins: [tailwindcss()],
  build: {
    outDir: resolve(__dirname, "..", "app", "static"),
    emptyOutDir: true,
    rollupOptions: {
      input: {
        app: resolve(__dirname, "app", "index.html"),
        admin: resolve(__dirname, "admin", "index.html"),
      },
    },
  },
  test: {
    environment: "jsdom",
    include: ["tests/**/*.test.ts"],
  },
});
