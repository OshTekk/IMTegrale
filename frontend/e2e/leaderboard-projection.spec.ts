import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page, type Route } from "@playwright/test";
import type { LeaderboardResponse } from "../src/generated/api/types.gen";
import { installFakeAppApi, installFakeEventSource, SYNTHETIC_LOGOUT_ACCOUNT_B_ID } from "./app-fixtures";

async function openAverageBoard(page: Page) {
  const state = await installFakeAppApi(page, "imt");
  state.leaderboardProjectionFixture = true;
  await installFakeEventSource(page);
  await page.goto("/leaderboard");
  await expect(page.getByRole("status", { name: "Position dans le classement" })).toContainText("Rang 1");
  await page.getByRole("button", { name: "Moyenne générale" }).click();
  await expect(page.getByRole("region", { name: "Ton rang" })).toContainText("Rang 3");
  return state;
}

test("projette localement une note UE, une moyenne, une égalité et une cible impossible", async ({ page }) => {
  const state = await openAverageBoard(page);
  const panel = page.getByRole("region", { name: "Ton rang" });
  const requests = state.leaderboardRequests.length;
  const grade = panel.getByRole("textbox", { name: "Note d’UE cible sur 20" });
  await panel.getByLabel("UE à simuler").focus();
  await page.keyboard.press("Tab");
  await expect(grade).toBeFocused();
  await grade.fill("18,00");
  await expect(panel.getByRole("status", { name: "Résultat de la simulation" })).toContainText(
    "Rang dense projeté · 2 · 1 place gagnée",
  );
  await grade.fill("0");
  await expect(panel.getByRole("status", { name: "Résultat de la simulation" })).toContainText(
    "Rang dense projeté · 4 · 1 place perdue",
  );
  await grade.fill("20,01");
  await expect(grade).toHaveAttribute("aria-invalid", "true");
  await expect(panel.getByRole("status", { name: "Résultat de la simulation" })).toContainText(
    "Saisis une note de 0 à 20",
  );

  await panel.getByLabel("Objectif").selectOption("average");
  const target = panel.getByRole("textbox", { name: "Moyenne générale cible sur 20" });
  await target.fill("16");
  await expect(panel.getByRole("status", { name: "Résultat de la simulation" })).toContainText(
    "Note minimale dans cette UE · 17,99 / 20",
  );
  await target.fill("20");
  await expect(panel.getByRole("status", { name: "Résultat de la simulation" })).toContainText("Objectif impossible");
  expect(state.leaderboardRequests).toHaveLength(requests);
  expect(state.externalRequests).toEqual([]);
});

test("explique les filtres TAF et campus sans extrapoler sur les lignes absentes", async ({ page }) => {
  const state = await openAverageBoard(page);
  const panel = page.getByRole("region", { name: "Ton rang" });
  await page.getByRole("combobox", { name: "Filtrer par TAF" }).selectOption("Cyber");
  await expect(panel).toContainText("Le filtre TAF masque ta ligne");
  await expect(panel).toContainText("Rang 3");
  await expect(page.getByRole("row").filter({ hasText: "Étudiante Fictive" })).toHaveCount(0);
  await panel.getByRole("textbox", { name: "Note d’UE cible sur 20" }).fill("18");
  await expect(panel.getByRole("status", { name: "Résultat de la simulation" })).toContainText(
    "Moyenne projetée · 16 / 20",
  );
  await expect(panel).toContainText("Sélectionne tous les TAF pour projeter un gain de places");
  await expect(panel.getByRole("status", { name: "Résultat de la simulation" })).not.toContainText(
    "Rang dense projeté",
  );

  await page.getByRole("combobox", { name: "Campus", exact: true }).selectOption("brest");
  await expect(panel).toContainText("Ton campus est exclu");
  await expect(panel).toContainText("Sans rang");
  expect(state.externalRequests).toEqual([]);
});

test("conserve le focus clavier et annonce le rang après un changement de filtre", async ({ page }) => {
  const state = await openAverageBoard(page);
  state.leaderboardDelayMs = 600;
  const campus = page.getByRole("combobox", { name: "Campus", exact: true });
  await campus.focus();
  await campus.press("b");
  await campus.press("Enter");
  const announcement = page.getByRole("status", { name: "Position dans le classement" });
  await expect(announcement).toHaveText("Chargement du classement…");
  await expect(page.getByRole("table")).toHaveCount(0);
  await expect(campus).toBeFocused();
  await expect(announcement).toContainText("Sans rang");
  await expect(announcement).toContainText("Ton campus est exclu");
  await expect(campus).toBeFocused();
  expect(state.externalRequests).toEqual([]);
});

test("explique le filtre TAF même quand le score du propriétaire est trop ancien", async ({ page }) => {
  const state = await installFakeAppApi(page, "imt");
  state.leaderboardOwnerStale = true;
  await installFakeEventSource(page);
  await page.goto("/leaderboard");
  const position = page.getByRole("status", { name: "Position dans le classement" });
  const ownerRow = page.getByRole("row").filter({ hasText: "Étudiante Fictive" });
  await expect(position).toContainText("Sans rang");
  await expect(ownerRow).toBeVisible();

  await page.getByRole("combobox", { name: "Filtrer par TAF" }).selectOption("Cyber");
  await expect(page.getByRole("heading", { name: "Aucun participant pour ces filtres" })).toBeVisible();
  await expect(ownerRow).toHaveCount(0);
  await expect(position).toContainText("Ton dernier score est trop ancien");
  await expect(position).toContainText("Le filtre TAF masque ta ligne");
  expect(state.externalRequests).toEqual([]);
});

test("une réponse de classement tardive du compte A reste invisible après le passage à B", async ({ page }) => {
  const state = await installFakeAppApi(page, "imt");
  await installFakeEventSource(page);
  const isLeaderboard = (url: string) => new URL(url).pathname === "/api/v1/leaderboard";
  const initialResponse = page.waitForResponse((response) => isLeaderboard(response.url()));
  await page.goto("/leaderboard");
  const boardA: LeaderboardResponse = await (await initialResponse).json();
  const ownerA = page.getByRole("row").filter({ hasText: "Étudiante Fictive" });
  const ownerB = page.getByRole("row").filter({ hasText: "Étudiant Fictif B" });
  await expect(ownerA).toBeVisible();

  const requestA = Promise.withResolvers<Route>();
  const requestB = Promise.withResolvers<Route>();
  await page.route(
    (url) => isLeaderboard(url.href),
    (route) => {
      const id = (state.session.account as { id: string }).id;
      (id === SYNTHETIC_LOGOUT_ACCOUNT_B_ID ? requestB : requestA).resolve(route);
    },
  );
  await page.getByRole("combobox", { name: "Campus", exact: true }).selectOption("rennes");
  const pendingA = await requestA.promise;
  await expect(page.getByRole("status", { name: "Position dans le classement" })).toHaveText(
    "Chargement du classement…",
  );

  state.session = {
    ...state.session,
    account: { id: SYNTHETIC_LOGOUT_ACCOUNT_B_ID, display_name: "Étudiant fictif B", imt_username: "demo.b.fictif" },
  };
  await page.evaluate(() =>
    window.dispatchEvent(
      new StorageEvent("storage", { key: "botnote:session-change", newValue: "synthetic-principal-change" }),
    ),
  );
  await expect(page.getByRole("button", { name: /Ouvrir le profil de Étudiant fictif B/ })).toBeVisible();
  const pendingB = await requestB.promise;
  await expect(page.getByRole("heading", { name: "Ton rang" })).toHaveCount(0);
  await expect(ownerA).toHaveCount(0);

  const boardB = structuredClone(boardA);
  boardB.board!.campus_filter = "rennes";
  boardB.board!.entries[0]!.official_name = "Étudiant Fictif B";
  await pendingB.fulfill({ json: boardB });
  await expect(ownerB).toBeVisible();

  boardA.board!.campus_filter = "rennes";
  const oldResponse = page.waitForResponse((response) => response.request() === pendingA.request());
  await pendingA.fulfill({ json: boardA });
  await (await oldResponse).finished();
  await expect(ownerA).toHaveCount(0);
  await expect(ownerB).toBeVisible();
  expect(state.externalRequests).toEqual([]);
});

for (const viewport of [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
]) {
  for (const theme of ["light", "dark"] as const) {
    const name = `classement-${viewport.width}-${theme}`;
    test(`preuve visuelle ${name}`, async ({ page }, testInfo) => {
      await page.setViewportSize(viewport);
      await page.emulateMedia({ colorScheme: theme, reducedMotion: "reduce" });
      await page.clock.setFixedTime(new Date("2026-01-06T08:30:00Z"));
      const state = await openAverageBoard(page);
      const panel = page.getByRole("region", { name: "Ton rang" });
      await panel.getByLabel("Objectif").selectOption("average");
      await panel.getByRole("textbox", { name: "Moyenne générale cible sur 20" }).fill("16");
      await expect(panel.getByRole("status", { name: "Résultat de la simulation" })).toContainText("1 place gagnée");
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
      const axe = await new AxeBuilder({ page })
        .include(".leaderboard-owner")
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
        .analyze();
      expect(axe.violations.map((violation) => violation.id)).toEqual([]);
      expect(state.externalRequests).toEqual([]);
      if (!process.env.CI) {
        await page.evaluate(() => document.activeElement instanceof HTMLElement && document.activeElement.blur());
        if (viewport.width === 390) {
          await panel.evaluate((element) => window.scrollBy(0, element.getBoundingClientRect().top - 82));
        } else {
          await page.evaluate(() => window.scrollTo(0, 0));
        }
        await page.screenshot({
          path: testInfo.outputPath(`${name}.png`),
          animations: "disabled",
          scale: "css",
        });
      }
    });
  }
}
