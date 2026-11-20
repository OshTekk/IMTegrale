import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium, expect, test } from "@playwright/test";

test.skip(process.env.BOTNOTE_NATIVE_PWA !== "1", "Requires a local Chromium desktop session");

test("Chromium installe, lance puis désinstalle la PWA dans un profil jetable", async ({ baseURL }, testInfo) => {
  test.setTimeout(60_000);
  const manifestId = new URL("/", baseURL).href;
  const origin = new URL(manifestId).origin;
  expect(origin).toBe("http://127.0.0.1:4173");
  const profile = await mkdtemp(join(tmpdir(), "imtegrale-pwa-"));
  try {
    const context = await chromium.launchPersistentContext(profile, { headless: false, serviceWorkers: "allow" });
    try {
      await context.route("**/*", async (route) => {
        const url = new URL(route.request().url());
        if (url.origin !== origin) {
          await route.abort("blockedbyclient");
        } else if (url.pathname === "/api/v1/auth/session") {
          await route.fulfill({ json: { authenticated: false }, headers: { "Cache-Control": "no-store" } });
        } else if (url.pathname.startsWith("/api/")) {
          await route.abort("blockedbyclient");
        } else {
          await route.continue();
        }
      });
      const page = context.pages()[0]!;
      await page.goto(manifestId);
      await expect(page.getByRole("heading", { name: "Connexion avec ton compte IMT" })).toBeVisible();
      await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);
      const cdp = await context.newCDPSession(page);
      const manifest = await cdp.send("Page.getAppManifest");
      const installability = await cdp.send("Page.getInstallabilityErrors");
      expect(manifest.manifest?.id).toBe(manifestId);
      expect(manifest.errors).toEqual([]);
      expect(installability.installabilityErrors).toEqual([]);

      await cdp.send("PWA.install", { manifestId, installUrlOrBundleUrl: manifestId });
      let displayMode: boolean;
      try {
        // CDP installs as a browser shortcut by default. Choose the app-window setting.
        await cdp.send("PWA.changeAppUserSettings", { manifestId, displayMode: "standalone" });
        const [launched] = await Promise.all([
          context.waitForEvent("page", { timeout: 10_000 }),
          cdp.send("PWA.launch", { manifestId }),
        ]);
        await expect(launched.getByRole("heading", { name: "Connexion avec ton compte IMT" })).toBeVisible();
        await expect(launched).toHaveURL(manifestId);
        displayMode = await launched.evaluate(() => matchMedia("(display-mode: standalone)").matches);
        expect(displayMode).toBe(true);
      } finally {
        await cdp.send("PWA.uninstall", { manifestId });
      }
      await expect(cdp.send("PWA.launch", { manifestId })).rejects.toThrow();
      const evidence = { manifestId, installability, installed: true, standalone: displayMode, uninstalled: true };
      await testInfo.attach("pwa-install.json", {
        body: JSON.stringify(evidence, null, 2),
        contentType: "application/json",
      });
      console.log("Installation PWA", JSON.stringify(evidence));
    } finally {
      await context.close();
    }
  } finally {
    await rm(profile, { recursive: true, force: true });
  }
});
