import { readFile } from "node:fs/promises";
import { expect, test, type Page } from "@playwright/test";

import type { ExtremesResponse } from "../src/api/extremesTypes";

// The local FastAPI server reads the throwaway SQLite history built from
// synthetic ZIPs. Block every non-loopback request, including external tiles.
test.beforeEach(async ({ page }) => {
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    return ["localhost", "127.0.0.1"].includes(url.hostname) ? route.continue() : route.abort();
  });
});

async function open(page: Page) {
  await page.goto("/");
  const toggle = page.getByRole("button", { name: "Ekstrema", exact: true });
  await toggle.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Ekstrema i klimat" })).toBeFocused();
  await expect(page.getByText(/SYNOP · 62 na mapie/)).toBeVisible();
  // HTML marker labels can appear even if WebGL has not drawn a single
  // feature. Check for both the translucent land fill and orange stations.
  const canvas = page.locator(".maplibregl-canvas");
  await expect.poll(() => canvas.evaluate((element) => {
    const copy = element.ownerDocument.createElement("canvas");
    copy.width = element.clientWidth;
    copy.height = element.clientHeight;
    const ctx = copy.getContext("2d")!;
    ctx.drawImage(element, 0, 0, copy.width, copy.height);
    const pixels = ctx.getImageData(0, 0, copy.width, copy.height).data;
    let land = 0, stations = 0;
    for (let i = 0; i < pixels.length; i += 4) {
      const alpha = pixels[i + 3];
      if (alpha > 0 && alpha < 128 && pixels[i] < pixels[i + 2]) land++;
      if (alpha > 200 && pixels[i] > 190 && pixels[i + 2] < 50) stations++;
    }
    return land > 1000 && stations > 100;
  }), { timeout: 10000 }).toBe(true);
}

async function submit(page: Page, action = "Analizuj"): Promise<ExtremesResponse> {
  const request = page.waitForResponse((response) =>
    new URL(response.url()).pathname === "/api/v1/extremes");
  await page.getByRole("button", { name: action, exact: true }).click();
  const response = await request;
  expect(response.status()).toBe(200);
  await expect(page.getByRole("button", { name: "Zmień parametry" })).toBeVisible();
  return response.json();
}

async function capture(page: Page, name: string) {
  if (process.env.EXTREMES_REVIEW_DIR) {
    await page.screenshot({ path: process.env.EXTREMES_REVIEW_DIR + "/" + name + ".png" });
  }
}

test("links the map, periods, daily ranking and machine-readable offline exports", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await open(page);
  await page.getByRole("button", { name: "Poznań-Ławica · 22.06.2021" }).click();
  const initial = await submit(page);
  expect(initial.stations[0].target.days[21]).toMatchObject({ day: "2021-06-22", value: 42.6 });
  await expect(page.getByText(/kod 352160330/)).toBeVisible();
  await page.getByText("Zmień parametry").click();
  // Two geographically close SYNOP points. Piła has no imported rows in this fixture.
  for (const code of ["synop:12418", "synop:12230"]) {
    await page.getByLabel("Dodaj stację").fill(code);
    await page.getByRole("button", { name: "Dodaj", exact: true }).click();
  }
  await page.getByLabel("Porównaj okresy").check();
  const result = await submit(page);
  expect(result.synthetic).toBe(true);
  expect(result.stations[0].target.observed_days).toBe(29);
  expect(result.stations[0].target.reference.valid_years).toBe(10);
  expect(result.stations[1].target.reference.anomaly).toBeNull();
  expect(result.stations[1].target.observed_days).toBe(26);
  expect(result.stations[2].target.observed_days).toBe(0);
  await expect(page.getByRole("row").filter({ hasText: /A · Leszno/ })).toContainText("26/30");
  await expect(page.getByRole("row").filter({ hasText: /A · Piła/ })).toContainText("brak danych");
  expect(result.stations[0].comparison?.start).toBe("2020-06-01");
  await expect(page.getByText(/Dane syntetyczne ·/)).toBeVisible();
  await expect(page.getByRole("img", { name: /Przebieg dobowy/ })).toBeVisible();
  await expect(page.getByLabel("Dzień na mapie")).toHaveValue("2021-06-22");
  const markers = page.locator(".maplibregl-marker");
  await expect(markers.filter({ hasText: "42,6 mm" })).toBeVisible();
  await expect(markers.filter({ hasText: "18,3 mm" })).toBeVisible();
  await expect(markers.filter({ hasText: "brak danych" })).toBeVisible();
  await capture(page, "01-porownanie");
  await page.getByRole("heading", { name: /Stacje i okresy/ })
    .evaluate((heading) => heading.scrollIntoView({ block: "center" }));
  await capture(page, "05-dostepnosc");
  for (const format of ["JSON", "CSV"]) {
    const downloaded = page.waitForEvent("download");
    await page.getByLabel("Pobierz " + format).click();
    const file = await downloaded;
    const content = await readFile(await file.path(), "utf8");
    expect(file.suggestedFilename()).toContain("synthetic");
    if (format === "JSON") {
      expect(JSON.parse(content)).toEqual(result);
    } else {
      for (const text of [
        "IMGW-PIB", "MeteoLens", "ostrze", "SMDB/WSMDB:9", "no_precipitation",
        "source_missing", "archive_import", "1d", "expected_days", "missing_days",
        "2020-06-01", "synop:12418", "352160330", "https://example.invalid/synop.zip",
        "synthetic-stage27", "reference_start", "2011", "algorith", "42.6",
      ]) expect(content).toContain(text);
      expect(content.split("\r\n").filter((line) => line.startsWith('"synop:'))).toHaveLength(180);
    }
    if (process.env.EXTREMES_REVIEW_DIR) {
      await file.saveAs(process.env.EXTREMES_REVIEW_DIR + "/../" + file.suggestedFilename());
    }
  }
  await page.getByLabel("Dzień na wykresie").press("ArrowLeft");
  await expect(page.getByLabel("Dzień na mapie")).toHaveValue("2021-06-21");
  await page.getByRole("button", { name: "22.06.2021", exact: true }).click();
  await expect(page.getByLabel("Dzień na mapie")).toHaveValue("2021-06-22");
  await page.getByRole("button", { name: /B · 01.06.2020/ }).click();
  await expect(page.getByLabel("Dzień na mapie")).toHaveValue("2020-06-22");
  await page.getByRole("button", { name: /A · 01.06.2021/ }).click();
  await page.getByRole("heading", { name: /Ranking dni/ }).scrollIntoViewIfNeeded();
  await capture(page, "02-ranking");
  await page.getByText("Kalendarz · czerwiec 2021").click();
  await page.getByRole("button", { name: /09.06.2021 · 0 mm/ }).click();
  await expect(page.getByText(/Status 9 · brak opadu/)).toBeVisible();
  await page.getByRole("button", { name: /22.06.2021 · 42,6 mm/ }).click();
  await capture(page, "04-kalendarz");
  const year = await submit(page, "Rok");
  expect(year.stations[0].target.expected_days).toBe(365);
  expect(year.stations[0].target.reference.anomaly).toBeNull();
  expect((await submit(page, "Dzień")).stations[0].target.total).toBe(42.6);
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: "Ekstrema", exact: true })).toBeFocused();
});

test("mobile dark mode, temperature episodes, CODZ and unavailable range", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ colorScheme: "dark" });
  await open(page);
  await expect(page.locator("html")).toHaveClass(/dark/);
  await page.getByLabel("Metryka").selectOption("max_temperature");
  const result = await submit(page);
  expect(result.stations[0].target.spells[0].days).toBe(5);
  await expect(page.getByText(/5 dni · maks/)).toBeVisible();
  expect(await page.locator("html").evaluate((element) => element.scrollWidth)).toBeLessThanOrEqual(390);
  await capture(page, "03-telefon");
  await page.getByText("Zmień parametry").click();
  await page.getByLabel("Metryka").selectOption("flow");
  await page.getByLabel("Dodaj stację").fill("hydro:151140030");
  await page.getByRole("button", { name: "Dodaj", exact: true }).click();
  const hydro = await submit(page);
  expect(hydro.unit).toBe("m³/s");
  expect(hydro.stations[0].target.total).toBeNull();
  await expect(page.getByText(/CODZ · COPRZP/)).toBeVisible();
  await page.getByText("Zmień parametry").click();
  await page.getByLabel("Od", { exact: true }).fill("2000-06-01");
  await page.getByLabel("Do", { exact: true }).fill("2000-06-30");
  const empty = await submit(page);
  expect(empty.empty_state?.code).toBe("no_daily_archive");
  await expect(page.getByText(/Brak użytecznych obserwacji/)).toBeVisible();
});
