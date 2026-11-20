import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

function appShellWorker(): Plugin {
  return {
    name: "app-shell-worker",
    apply: "build",
    generateBundle: {
      order: "post",
      handler(_options, bundle) {
        const shell = bundle["index.html"];
        if (!shell || shell.type !== "asset") throw new Error("PWA shell index.html is missing");

        const worker = readFileSync(new URL("./src/app-shell-worker.js", import.meta.url), "utf8");
        const publicFiles = ["favicon.svg", "site.webmanifest"];
        const version = createHash("sha256").update(worker).update(shell.source);
        for (const file of publicFiles) {
          version.update(readFileSync(new URL(`./public/${file}`, import.meta.url)));
        }

        const files = new Set<string>();
        const includeChunk = (fileName: string) => {
          const chunk = bundle[fileName];
          if (files.has(fileName) || chunk?.type !== "chunk") return;
          files.add(fileName);
          chunk.viteMetadata?.importedCss.forEach((css) => files.add(css));
          chunk.imports.forEach(includeChunk);
        };
        for (const chunk of Object.values(bundle)) {
          if (chunk.type !== "chunk") continue;
          if (
            chunk.isEntry ||
            chunk.facadeModuleId?.endsWith("/src/pages/OverviewPage.tsx") ||
            chunk.facadeModuleId?.endsWith("/src/pages/results/index.ts")
          ) {
            includeChunk(chunk.fileName);
          }
        }
        const assets = [...files].sort().map((fileName) => `/${fileName}`);
        version.update(JSON.stringify(assets));
        this.emitFile({
          type: "asset",
          fileName: "app-shell-worker.js",
          source:
            "const version = " +
            JSON.stringify(version.digest("hex")) +
            ";\n" +
            "const assets = " +
            JSON.stringify([...publicFiles.map((file) => `/${file}`), ...assets]) +
            ";\n" +
            worker,
        });
      },
    },
  };
}

export default defineConfig({
  plugins: [react(), appShellWorker()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: {
      "/api": "http://127.0.0.1:8080",
      "/health": "http://127.0.0.1:8080",
    },
  },
  preview: process.env.BOTNOTE_SYNTHETIC_PREVIEW === "1" ? { proxy: {} } : undefined,
  build: {
    manifest: true,
    sourcemap: false,
    target: "es2022",
  },
});
