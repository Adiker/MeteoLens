import { readFile } from "node:fs/promises";
import { expect, test, type Page } from "@playwright/test";

// Real frontend, backend, worker and downloads. No external tiles or APIs.
test.beforeEach(async ({ page }) => {
  await page.route("**/*", (route) =>
    new URL(route.request().url()).hostname === "localhost" ? route.continue() : route.abort(),
  );
});

async function downloadReport(page: Page, kind: string) {
  const request = page.waitForResponse((response) =>
    new URL(response.url()).pathname === `/api/v1/reports/${kind}.pdf`
  );
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Pobierz PDF" }).click();
  const response = await request;
  expect(response.status()).toBe(200);
  expect(response.headers()["content-type"]).toBe("application/pdf");
  expect(response.headers()["cache-control"]).toContain("no-store");
  const file = await download;
  expect(file.suggestedFilename()).toMatch(new RegExp(`^meteolens-${kind}.*\\.pdf$`));
  const pdf = await readFile(await file.path());
  expect(pdf.length).toBeLessThanOrEqual(2 * 1024 * 1024);
  expect(pdf.subarray(0, 5).toString()).toBe("%PDF-");
  expect(pdf.subarray(-12).toString().trimEnd()).toMatch(/%%EOF$/);
  expect(pdf.equals(await response.body())).toBe(true);
  return new URL(response.url()).searchParams;
}

test("exports an inclusive UTC range on a narrow dark station sheet and preserves focus", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto("/?sel=s:hydro:151140030&t=d");
  const trigger = page.getByRole("button", { name: "Raport stacji · PDF" });
  await expect(trigger).toBeVisible();
  expect(await page.locator("html").evaluate((el) => el.scrollWidth)).toBeLessThanOrEqual(360);
  await trigger.click();
  const dialog = page.getByRole("dialog", { name: "Raport stacji · PDF" });
  await expect(page.locator("html")).toHaveClass(/dark/);
  await expect(dialog).toBeVisible();
  expect(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
  await expect(dialog.getByLabel("Od (UTC)")).toHaveValue("2026-06-24");
  await expect(dialog.getByLabel("Do (UTC)")).toHaveValue("2026-06-30");
  await expect(dialog.getByLabel("Metryka raportu")).toHaveValue("water_level");
  await page.keyboard.press("Escape");
  await expect(dialog).not.toBeVisible();
  await expect(trigger).toBeFocused();
  await page.keyboard.press("Enter");
  await dialog.getByLabel("Od (UTC)").fill("2026-05-01");
  await expect(dialog.getByRole("alert")).toContainText("do 31 dni");
  await expect(dialog.getByRole("button", { name: "Pobierz PDF" })).toBeDisabled();
  await dialog.getByLabel("Od (UTC)").fill("2026-06-23");
  await dialog.getByLabel("Metryka raportu").selectOption("water_temperature");
  const params = await downloadReport(page, "station");
  expect(Object.fromEntries(params)).toEqual({
    station_id: "hydro:151140030", from: "2026-06-23", to: "2026-06-30", metric: "water_temperature",
  });
  await expect(dialog).not.toBeVisible();
  await expect(trigger).toBeFocused();
});

test("downloads the selected map and data freshness from the keyboard", async ({ page }) => {
  await page.goto("/?l=hyd,wm&md=45&osc=1");
  const trigger = page.getByRole("button", { name: "Eksport danych" });
  await trigger.click();
  await expect(page.getByRole("menuitem", { name: /Raport mapy/ })).toBeFocused();
  await page.keyboard.press("Enter");
  const map = await downloadReport(page, "map");
  const bounds = map.get("bbox")!.split(",").map(Number);
  expect(bounds[0]).toBeLessThan(19);
  expect(bounds[1]).toBeLessThan(52);
  expect(bounds[2]).toBeGreaterThan(19);
  expect(bounds[3]).toBeGreaterThan(52);
  expect(Object.fromEntries(map)).toEqual({
    layers: "hydro_stations,warnings_meteo", max_delay_minutes: "45", stale_only: "true",
    bbox: expect.any(String),
  });
  await expect(trigger).toBeFocused();
  await page.keyboard.press("Enter");
  await page.keyboard.press("ArrowDown");
  await expect(page.getByRole("menuitem", { name: /Świeżość źródeł/ })).toBeFocused();
  await page.keyboard.press("Enter");
  const freshness = await downloadReport(page, "freshness");
  expect(freshness.size).toBe(0);
});

test("keeps local alerts separate from the selected warning", async ({ page }) => {
  await page.goto("/?sel=w:warningsmeteo:Sk20260630043222424");
  await page.getByRole("button", { name: "Raport ostrzeżenia · PDF" }).click();
  const dialog = page.getByRole("dialog", { name: "Raport ostrzeżenia · PDF" });
  await expect(dialog).toContainText("MeteoLens nie jest urzędowym systemem ostrzegania");
  // Simulate conflicting versions once, then let the user retry the real endpoint.
  await page.route("**/reports/warning.pdf?*", (route) => route.fulfill({
    status: 409,
    json: { detail: { error: { code: "ambiguous_warning" } } },
  }), { times: 1 });
  await dialog.getByRole("button", { name: "Pobierz PDF" }).click();
  await expect(dialog.getByRole("alert")).toContainText("sprzeczne wersje ostrzeżenia");
  expect(Object.fromEntries(await downloadReport(page, "warning"))).toEqual({
    warning_id: "warningsmeteo:Sk20260630043222424",
  });
});

test("confirms location sharing before exporting the fixture coordinates", async ({ page, context }) => {
  await context.grantPermissions(["geolocation"]);
  await context.setGeolocation({ latitude: 51.52, longitude: 14.82 });
  await page.goto("/");
  await page.getByLabel("Pokaż dane dla mojej lokalizacji").click();
  await page.getByRole("button", { name: "Raport lokalizacji · PDF" }).click();
  const dialog = page.getByRole("dialog", { name: "Raport lokalizacji · PDF" });
  await expect(dialog).toContainText("Raport zawiera współrzędne");
  expect(Object.fromEntries(await downloadReport(page, "location"))).toEqual({
    lat: "51.52", lon: "14.82", radius_km: "50",
  });
});
