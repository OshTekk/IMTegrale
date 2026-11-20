import { expect, test, type Page } from "@playwright/test";
import { installFakeAppApi, installFakeEventSource, syntheticDashboard } from "./app-fixtures";

const accountA = "UE-DEMO";
const accountB = "UE-COMPTE-B";
const resultCard = (page: Page, code: string) => page.locator(".results-ue-card").filter({ hasText: code });
const resultsLink = (page: Page) =>
  page.getByRole("navigation", { name: "Navigation principale" }).getByRole("link", { name: "Résultats" });

test.use({ serviceWorkers: "allow", viewport: { width: 1440, height: 900 } });

test("la coque PWA contrôlée se recharge hors ligne sans données privées", async ({ page, context }) => {
  const state = await installFakeAppApi(page);
  await installFakeEventSource(page);
  await page.goto("/results?view=ues");
  await expect(resultCard(page, accountA)).toBeVisible();
  await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);

  const cdp = await context.newCDPSession(page);
  const manifest = await cdp.send("Page.getAppManifest");
  expect(manifest.errors).toEqual([]);
  const installability = await cdp.send("Page.getInstallabilityErrors");
  expect(installability.installabilityErrors).toEqual([]);

  const cachePaths = await page.evaluate(async () =>
    (await Promise.all((await caches.keys()).map(async (key) => await (await caches.open(key)).keys())))
      .flat()
      .map((entry) => new URL(entry.url).pathname),
  );
  expect(cachePaths).toContain("/index.html");
  expect(cachePaths).toContain("/site.webmanifest");
  expect(cachePaths.filter((path) => path.startsWith("/api/"))).toEqual([]);
  expect(state.externalRequests).toEqual([]);

  await context.setOffline(true);
  // Browser intercepts can fulfill while offline. Remove the API fixture for this check.
  await page.unrouteAll({ behavior: "wait" });
  await page
    .getByRole("navigation", { name: "Navigation principale" })
    .getByRole("link", { name: "Vue d'ensemble" })
    .click();
  await expect(page.getByRole("region", { name: "Indicateurs principaux" })).toBeVisible();
  await resultsLink(page).click();
  await expect(resultCard(page, accountA)).toBeVisible();
  const response = await page.reload();
  expect(response?.fromServiceWorker()).toBe(true);
  await expect(page.getByRole("heading", { name: "Session indisponible" })).toBeVisible();
  await expect(resultCard(page, accountA)).toHaveCount(0);
  await expect(
    page.evaluate(() =>
      fetch("/api/v1/dashboard").then(
        () => true,
        () => false,
      ),
    ),
  ).resolves.toBe(false);
  const adminTab = await context.newPage();
  try {
    await expect(adminTab.goto("/admin")).rejects.toThrow(/ERR_INTERNET_DISCONNECTED/);
  } finally {
    await adminTab.close();
  }
  await installFakeAppApi(page, "imt", state);
  await context.setOffline(false);
  await expect(resultCard(page, accountA)).toBeVisible();
  expect(state.externalRequests).toEqual([]);
});

test("SWR conserve les résultats pendant une panne puis revalide", async ({ page }) => {
  const state = await installFakeAppApi(page);
  await installFakeEventSource(page);
  await page.clock.install();
  await page.goto("/");
  await expect(page.getByRole("region", { name: "Indicateurs principaux" })).toBeVisible();
  await page.clock.fastForward(21_000);
  state.dashboardError = true;
  state.dashboardDelayMs = 600;
  await resultsLink(page).click();
  await expect(resultCard(page, accountA)).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: "Derniers résultats disponibles" })).toBeVisible();
  await expect(resultCard(page, accountA)).toBeVisible();
  expect(state.dashboardRequests).toBeGreaterThanOrEqual(3);

  state.dashboardError = false;
  state.dashboard = dashboardWithCode("UE-RAFRAICHIE");
  await page.getByRole("button", { name: "Réessayer", exact: true }).click();
  await expect(resultCard(page, "UE-RAFRAICHIE")).toBeVisible();
  await expect(resultCard(page, accountA)).toHaveCount(0);
  expect(state.externalRequests).toEqual([]);
});

for (const status of [401, 403]) {
  test(`un refus ${status} purge les résultats chauds dans les deux onglets`, async ({ page, context }) => {
    const state = await installFakeAppApi(page);
    const other = await context.newPage();
    await installFakeAppApi(other, "imt", state);
    await Promise.all([installFakeEventSource(page), installFakeEventSource(other)]);
    await page.clock.install();
    await other.goto("/results?view=ues");
    await expect(resultCard(other, accountA)).toBeVisible();
    await page.goto("/");
    await expect(page.getByRole("region", { name: "Indicateurs principaux" })).toBeVisible();
    await page.route("**/api/v1/dashboard", async (route) => {
      state.session = { authenticated: false };
      await route.fulfill({ status, json: { detail: status === 403 ? "Compte désactivé" : "Session expirée" } });
    });
    await page.clock.fastForward(21_000);
    await resultsLink(page).click();
    for (const tab of [page, other]) {
      await expect(tab.getByRole("heading", { name: "Connexion avec ton compte IMT" })).toBeVisible();
      await expect(resultCard(tab, accountA)).toHaveCount(0);
    }
    expect(state.externalRequests).toEqual([]);
  });
}

function dashboardWithCode(code: string) {
  const dashboard = structuredClone(syntheticDashboard);
  dashboard.ues[0]!.code = code;
  dashboard.notes.filter((note) => note.ue_code === accountA).forEach((note) => (note.ue_code = code));
  return dashboard;
}

test("un changement de compte puis le retour à A exigent des résultats neufs", async ({ page, context }) => {
  const state = await installFakeAppApi(page);
  const other = await context.newPage();
  await installFakeAppApi(other, "imt", state);
  await Promise.all([installFakeEventSource(page), installFakeEventSource(other)]);
  for (const tab of [page, other]) {
    await tab.goto("/results?view=ues");
    await expect(resultCard(tab, accountA)).toBeVisible();
  }

  state.dashboard = dashboardWithCode(accountB);
  state.dashboardDelayMs = 800;
  state.logoutMode = "principal-changed";
  await page.getByRole("button", { name: /Ouvrir le profil/ }).click();
  await page.getByRole("menuitem", { name: "Se déconnecter" }).click();
  for (const tab of [page, other]) {
    await expect(resultCard(tab, accountA)).toHaveCount(0);
    await expect(resultCard(tab, accountB)).toBeVisible();
  }

  state.logoutMode = "success";
  await page.getByRole("button", { name: /Ouvrir le profil/ }).click();
  await page.getByRole("menuitem", { name: "Se déconnecter" }).click();
  for (const tab of [page, other]) {
    await expect(tab.getByRole("heading", { name: "Connexion avec ton compte IMT" })).toBeVisible();
    await expect(resultCard(tab, accountB)).toHaveCount(0);
  }
  state.dashboard = dashboardWithCode("UE-COMPTE-A-RECONNECTE");
  const requestsBeforeLogin = state.dashboardRequests;
  // This tab stayed in the same document throughout both session changes.
  await other.getByLabel("Identifiant CAS / IMT Atlantique").fill("demo.fictif");
  await other.getByLabel("Mot de passe IMT").fill("mot-de-passe-fictif");
  await other.getByRole("button", { name: "Se connecter avec l'IMT", exact: true }).click();
  await expect(resultCard(other, accountA)).toHaveCount(0);
  await expect(resultCard(other, accountB)).toHaveCount(0);
  await expect(resultCard(other, "UE-COMPTE-A-RECONNECTE")).toBeVisible();
  expect(state.dashboardRequests).toBeGreaterThan(requestsBeforeLogin);
  expect(state.externalRequests).toEqual([]);
});
