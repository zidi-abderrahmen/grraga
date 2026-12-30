import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const rootDir = path.dirname(fileURLToPath(import.meta.url));

function readEnvFile(fileName) {
  const filePath = path.join(rootDir, fileName);
  let content = "";
  try {
    content = readFileSync(filePath, "utf8");
  } catch {
    return {};
  }
  const values = {};
  for (const rawLine of content.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#") || !line.includes("=")) continue;
    const index = line.indexOf("=");
    const key = line.slice(0, index).trim();
    let value = line.slice(index + 1).trim();
    if (
      value.length >= 2 &&
      value[0] === value[value.length - 1] &&
      (value[0] === '"' || value[0] === "'")
    ) {
      value = value.slice(1, -1);
    }
    if (key) values[key] = value;
  }
  return values;
}

export default defineConfig(({ command }) => {
  const envFile = command === "serve" ? ".env.local" : ".env";
  const fileEnv = readEnvFile(envFile);
  const apiBaseUrl = (
    process.env.VITE_API_BASE_URL ||
    fileEnv.VITE_API_BASE_URL ||
    ""
  ).replace(/\/+$/, "");

  return {
    plugins: [react(), tailwindcss()],
    define: {
      __API_BASE_URL__: JSON.stringify(apiBaseUrl),
    },
    server: {
      proxy: {
        "/api": apiBaseUrl || "http://localhost:8000",
      },
    },
  };
});
