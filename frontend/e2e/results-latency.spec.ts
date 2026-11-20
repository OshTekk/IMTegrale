import { expect, test, type Page } from "@playwright/test";
import { installFakeAppApi, installFakeEventSource } from "./app-fixtures";

const firstCard = ".results-ue-card";
const expectedCode = "UE-DEMO";
const viewport = { width: 1440, height: 900 };

function percentile95(samples: number[]): number {
  return [...samples].sort((a, b) => a - b)[Math.ceil(samples.length * 0.95) - 1]!;
}

async function measureNextResultsFrame(page: Page, from: "click" | "navigation"): Promise<void> {
  await page.evaluate(
    ({ selector, code, from }) => {
      const browser = window as Window & { resultsLatency?: Promise<number> };
      browser.resultsLatency = new Promise<number>((resolve) => {
        const observe = (start: number) => {
          let readyInPreviousFrame = false;
          const check = () => {
            const card = [...document.querySelectorAll<HTMLElement>(selector)].find((node) =>
              node.textContent.includes(code),
            );
            const rect = card?.getBoundingClientRect();
            const visible = Boolean(
              !document.activeViewTransition &&
              card?.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true }) &&
              rect &&
              rect.width > 0 &&
              rect.height > 0 &&
              rect.top < innerHeight &&
              rect.bottom > 0,
            );
            // The previous animation frame gave Chromium a rendering opportunity.
            if (visible && readyInPreviousFrame) {
              resolve(performance.now() - start);
              return;
            }
            readyInPreviousFrame = visible;
            requestAnimationFrame(check);
          };
          requestAnimationFrame(check);
        };
        if (from === "navigation") observe(0);
        else {
          const onClick = (event: MouseEvent) => {
            if (
              !event.isTrusted ||
              !(event.target instanceof Element) ||
              !event.target.closest('.sidebar-nav a[href="/results"]')
            )
              return;
            document.removeEventListener("click", onClick, true);
            observe(event.timeStamp);
          };
          document.addEventListener("click", onClick, true);
        }
      });
    },
    { selector: firstCard, code: expectedCode, from },
  );
}

async function readLatency(page: Page): Promise<number> {
  return page.evaluate(async () => {
    const sample = (window as Window & { resultsLatency?: Promise<number> }).resultsLatency!;
    return Promise.race([
      sample,
      new Promise<never>((_, reject) => setTimeout(() => reject(new Error("Aucun résultat affiché")), 4_000)),
    ]);
  });
}

test.use({ viewport, serviceWorkers: "allow" });

test("30 clics vers les résultats chauds sous 50 ms au p95", async ({ page, browser }, testInfo) => {
  const state = await installFakeAppApi(page);
  await installFakeEventSource(page);
  await page.goto("/");
  const nav = page.getByRole("navigation", { name: "Navigation principale" });
  const results = nav.getByRole("link", { name: "Résultats" });
  const overview = nav.getByRole("link", { name: "Vue d'ensemble" });
  const metrics = page.getByRole("region", { name: "Indicateurs principaux" });
  await expect(metrics).toBeVisible();
  await results.click();
  await expect(page.locator(firstCard).filter({ hasText: expectedCode })).toBeInViewport();

  const requestsBefore = state.dashboardRequests;
  const samples = [];
  for (let index = 0; index < 30; index += 1) {
    await overview.click();
    await expect(metrics).toBeVisible();
    await expect(page.locator(firstCard)).toHaveCount(0);
    await page.evaluate(() => document.activeViewTransition?.finished);
    await measureNextResultsFrame(page, "click");
    await results.click();
    samples.push(await readLatency(page));
  }
  const p95 = percentile95(samples);
  const evidence = { chromium: browser.version(), viewport, reducedMotion: false, samples, p95, threshold: 50 };
  await testInfo.attach("warm.json", { body: JSON.stringify(evidence, null, 2), contentType: "application/json" });
  console.log("Résultats chauds", JSON.stringify(evidence));
  expect(state.dashboardRequests).toBe(requestsBefore);
  expect(state.externalRequests).toEqual([]);
  expect(p95).toBeLessThan(50);
});

test("démarrage à froid dans cinq contextes neufs", async ({ browser }, testInfo) => {
  const samples = [];
  for (let index = 0; index < 5; index += 1) {
    const context = await browser.newContext({
      baseURL: "http://127.0.0.1:4173",
      viewport,
      serviceWorkers: "allow",
    });
    try {
      const page = await context.newPage();
      const state = await installFakeAppApi(page);
      await installFakeEventSource(page);
      await page.goto("/results?view=ues", { waitUntil: "commit" });
      await measureNextResultsFrame(page, "navigation");
      samples.push(await readLatency(page));
      expect(state.sessionRequests).toBe(1);
      expect(state.dashboardRequests).toBe(1);
      expect(state.externalRequests).toEqual([]);
    } finally {
      await context.close();
    }
  }
  const evidence = { chromium: browser.version(), viewport, reducedMotion: false, samples, p95: percentile95(samples) };
  await testInfo.attach("cold.json", { body: JSON.stringify(evidence, null, 2), contentType: "application/json" });
  console.log("Résultats à froid", JSON.stringify(evidence));
});
