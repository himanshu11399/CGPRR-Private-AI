import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";

// The production bundle is written into the Python package and committed, so reviewers
// run `uv run cgprr-web` without Node. `npm run dev` proxies /api to that server.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  build: {
    outDir: fileURLToPath(new URL("../src/cgprr_ai/static", import.meta.url)),
    emptyOutDir: true,
    assetsDir: "assets",
    sourcemap: false,
  },
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:8000" } },
});
