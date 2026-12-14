import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// strictPort keeps the app on http://localhost:5173, the origin the API allows
// by default (API_ALLOWED_ORIGINS). A different port would be refused by CORS.
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, strictPort: true },
});
