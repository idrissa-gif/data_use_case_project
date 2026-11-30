import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// `npm run dev`: the dev server forwards /v1 to the gateway, like nginx does in the container.
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/v1": "http://localhost:8000" } },
});
