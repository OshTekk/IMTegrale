import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { installFakeAppApi, installFakeEventSource } from "./app-fixtures";

async function openAverageBoard(page: Page) {
  const state = await installFakeAppApi(page, "imt");
  state.leaderboardProjectionFixture = true;
  await installFakeEventSource(page);
  await page.goto("/leaderboard");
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
  await expect(panel.getByRole("status")).toContainText("Rang dense projeté · 2 · 1 place gagnée");
  await grade.fill("0");
  await expect(panel.getByRole("status")).toContainText("Rang dense projeté · 4 · 1 place perdue");
  await grade.fill("20,01");
  await expect(grade).toHaveAttribute("aria-invalid", "true");
  await expect(panel.getByRole("status")).toContainText("Saisis une note de 0 à 20");

  await panel.getByLabel("Objectif").selectOption("average");
  const target = panel.getByRole("textbox", { name: "Moyenne générale cible sur 20" });
  await target.fill("16");
  await expect(panel.getByRole("status")).toContainText("Note minimale dans cette UE · 17,99 / 20");
  await target.fill("20");
  await expect(panel.getByRole("status")).toContainText("Objectif impossible");
  expect(state.leaderboardRequests).toHaveLength(requests);
  expect(state.externalRequests).toEqual([]);
});

test("explique les filtres TAF et campus sans extrapoler sur les lignes absentes", async ({ page }) => {
  const state = await openAverageBoard(page);
  const panel = page.getByRole("region", { name: "Ton rang" });
  await page.getByRole("combobox", { name: "Filtrer par TAF" }).selectOption("Cyber");
  await expect(panel).toContainText("Le filtre TAF masque ta ligne");
  await expect(panel).toContainText("Rang 3");
  await panel.getByRole("textbox", { name: "Note d’UE cible sur 20" }).fill("18");
  await expect(panel.getByRole("status")).toContainText("Moyenne projetée · 16 / 20");
  await expect(panel).toContainText("Sélectionne tous les TAF pour projeter un gain de places");
  await expect(panel.getByRole("status")).not.toContainText("Rang dense projeté");

  await page.getByRole("combobox", { name: "Campus", exact: true }).selectOption("brest");
  await expect(panel).toContainText("Ton campus est exclu");
  await expect(panel).toContainText("Sans rang");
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
      await expect(panel.getByRole("status")).toContainText("1 place gagnée");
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
