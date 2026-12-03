import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const upstream = process.env.P05_API_UPSTREAM || "http://127.0.0.1:8000";
const proxy = Object.fromEntries(
  ["/api", "/health", "/openapi.json", "/docs", "/metrics", "/redoc"].map((path) => [path, upstream]),
);

export default defineConfig({
  plugins: [react()],
  server: { host: "127.0.0.1", port: 5205, strictPort: true, proxy },
  preview: { host: "127.0.0.1", port: 5205, strictPort: true, proxy },
});
