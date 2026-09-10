import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { installFakeAppApi, installFakeEventSource } from "./app-fixtures";

test("le parcours complet des vœux TAF persiste l'ordre et alimente le classement", async ({ page }) => {
  const state = await installFakeAppApi(page, "imt");
  await installFakeEventSource(page);
  await page.goto("/leaderboard");

  await expect(page.getByRole("heading", { name: "Mes vœux de TAF" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Tendances TAF" })).toBeVisible();
  await expect(page.locator(".taf-option-card")).toHaveCount(10);
  await expect(page.getByLabel("Mes préférences").getByText("Aucun vœu renseigné", { exact: true })).toBeVisible();

  for (const code of ["NetCloud", "Cyber", "ILSD"]) {
    await page.locator(".taf-option-card").filter({ hasText: code }).click();
  }
  await expect(page.locator(".taf-selected-item")).toHaveCount(3);
  await expect(page.locator(".taf-position").nth(0)).toHaveText("V1");

  const moveIlsdUp = page
    .locator(".taf-selected-item")
    .nth(2)
    .getByRole("button", { name: /Monter ILSD/ });
  await moveIlsdUp.focus();
  await page.keyboard.press("Enter");
  await expect(page.locator(".taf-selected-item").nth(1)).toContainText("ILSD");
  await page.getByRole("button", { name: "Enregistrer mes vœux" }).click();
  await expect(page.getByText("Tes vœux de TAF ont été enregistrés.")).toBeVisible();
  expect(state.tafWishSaves.at(-1)).toEqual({
    wishes: [
      { code: "NetCloud", rank: 1 },
      { code: "ILSD", rank: 2 },
      { code: "Cyber", rank: 3 },
    ],
  });

  await page.reload();
  await expect(page.locator(".taf-selected-item")).toHaveCount(3);
  await expect(page.locator(".taf-selected-item").nth(0)).toContainText("NetCloud");
  await expect(page.locator(".taf-selected-item").nth(1)).toContainText("ILSD");
  await expect(page.locator(".taf-inline-disclosure").first().locator("summary")).toContainText("V1 · NetCloud");
  await page.locator(".taf-inline-disclosure").first().locator("summary").click();
  await expect(page.locator(".taf-inline-disclosure").first()).toContainText("V2 · ILSD");
  await expect(page.locator(".taf-inline-disclosure").first()).toContainText("V3 · Cyber");

  await page.getByRole("combobox", { name: "Filtrer par TAF" }).selectOption("NetCloud");
  await page.getByRole("combobox", { name: "Portée du filtre TAF" }).selectOption("v1");
  await expect(page.getByRole("heading", { name: "1 participant" })).toBeVisible();
  await expect(page.getByText("Participants ayant déclaré NetCloud", { exact: false })).toBeVisible();
  await page.getByRole("combobox", { name: "Portée du filtre TAF" }).selectOption("top3");
  await expect(page.getByRole("heading", { name: "1 participant" })).toBeVisible();
  await page.getByRole("combobox", { name: "Portée du filtre TAF" }).selectOption("any");
  await expect(page.getByRole("heading", { name: "1 participant" })).toBeVisible();
  await expect.poll(() => state.leaderboardRequests.some((url) => url.includes("taf=NetCloud"))).toBe(true);

  const axe = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  expect(
    axe.violations
      .filter((violation) => violation.impact === "serious" || violation.impact === "critical")
      .map((violation) => violation.id),
  ).toEqual([]);
  expect(state.externalRequests).toEqual([]);
});

test("l'éditeur TAF reste utilisable sur mobile sans débordement horizontal", async ({ page }) => {
  const state = await installFakeAppApi(page, "imt");
  await installFakeEventSource(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/leaderboard");

  await expect(page.getByRole("heading", { name: "Mes vœux de TAF" })).toBeVisible();
  await page.locator(".taf-option-card").filter({ hasText: "NetCloud" }).click();
  await page.locator(".taf-option-card").filter({ hasText: "Cyber" }).click();
  await page
    .locator(".taf-selected-item")
    .nth(1)
    .getByRole("button", { name: /Monter Cyber/ })
    .click();
  await expect(page.locator(".taf-selected-item").first()).toContainText("Cyber");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  expect(state.externalRequests).toEqual([]);
});

test("l'éditeur gère retrait, annulation, erreur de sauvegarde et détail d'une tendance", async ({ page }) => {
  const state = await installFakeAppApi(page, "imt");
  await installFakeEventSource(page);
  await page.goto("/leaderboard");

  const wishesPanel = page.locator(".taf-wishes-panel");
  const editor = page.getByLabel("Mes préférences");
  const netCloud = page.locator(".taf-option-card").filter({ hasText: "NetCloud" });
  const cyber = page.locator(".taf-option-card").filter({ hasText: "Cyber" });
  await netCloud.click();
  await cyber.click();
  await expect(editor.locator(".taf-selected-item")).toHaveCount(2);

  await editor.getByRole("button", { name: "Supprimer NetCloud de mes vœux" }).click();
  await expect(editor.locator(".taf-selected-item")).toHaveCount(1);
  await netCloud.click();
  await editor.getByRole("button", { name: /Monter NetCloud/ }).click();
  await wishesPanel.getByRole("button", { name: "Annuler" }).click();
  await expect(editor.getByText("Aucun vœu renseigné", { exact: true })).toBeVisible();

  await netCloud.click();
  state.tafWishSaveError = true;
  await wishesPanel.getByRole("button", { name: "Enregistrer mes vœux" }).click();
  await expect(wishesPanel.getByRole("status")).toContainText("Enregistrement fictif indisponible.");
  expect(state.tafWishes).toEqual([]);

  state.tafWishSaveError = false;
  await wishesPanel.getByRole("button", { name: "Enregistrer mes vœux" }).click();
  await expect(page.getByText("Tes vœux de TAF ont été enregistrés.")).toBeVisible();
  await page.reload();

  const trend = page.locator(".taf-trend-card").filter({ hasText: "NetCloud" });
  await expect(trend.locator("dd").nth(0)).toHaveText("1");
  await expect(trend.locator("dd").nth(1)).toHaveText("1");
  await expect(trend.locator("dd").nth(2)).toHaveText("1");
  await trend.getByRole("button", { name: /NetCloud/ }).click();
  await expect(page.getByRole("combobox", { name: "Portée du filtre TAF" })).toHaveValue("any");
  await expect(page.getByRole("heading", { name: "1 participant" })).toBeVisible();
  await expect(page.getByText("Étudiante Fictive", { exact: true })).toBeVisible();
  await expect(page.locator(".taf-inline-disclosure").first().locator("summary")).toContainText("V1 · NetCloud");
  expect(state.externalRequests).toEqual([]);
});
