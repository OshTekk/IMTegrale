import { spawnSync } from "node:child_process";
import { mkdtempSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, relative, resolve } from "node:path";

const root = resolve(import.meta.dirname, "..");
const generated = join(root, "src", "generated", "api");

function snapshot(directory) {
  const files = new Map();
  const visit = (current) => {
    for (const entry of readdirSync(current, { withFileTypes: true })) {
      const path = join(current, entry.name);
      if (entry.isDirectory()) visit(path);
      else files.set(relative(directory, path), readFileSync(path, "utf8"));
    }
  };
  visit(directory);
  return files;
}

const scratch = mkdtempSync(join(tmpdir(), "imtegrale-openapi-"));
try {
  const result = spawnSync(join(root, "node_modules", ".bin", "openapi-ts"), ["--output", scratch, "--no-log-file"], {
    cwd: root,
    stdio: "inherit",
  });
  if (result.error) throw result.error;
  if (result.status !== 0) {
    throw new Error(`OpenAPI generation failed (${result.signal ?? result.status})`);
  }

  const expected = snapshot(scratch);
  const actual = snapshot(generated);
  const paths = new Set([...expected.keys(), ...actual.keys()]);
  const changed = [...paths].filter((path) => expected.get(path) !== actual.get(path)).sort();
  if (changed.length) {
    console.error("Generated API client drift detected:");
    for (const path of changed) console.error(`- src/generated/api/${path}`);
    console.error("Run `pnpm generate:api` and commit the generated files.");
    process.exitCode = 1;
  } else {
    console.log(`generated API client: current (${expected.size} files)`);
  }
} finally {
  rmSync(scratch, { recursive: true, force: true });
}
