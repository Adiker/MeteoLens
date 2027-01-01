import { expect, test } from "@playwright/test";

// The webServer config seeds the backend cache from the parser test fixtures
// (backend/tests/fixtures), so station/warning ids and values below mirror
// those fixtures — see backend/tests/e2e_seed_cache.py.
test.beforeEach(async ({ page }) => {
  await page.route("https://tile.openstreetmap.org/**", (route) => route.abort());
});

const HYDRO_STATION_ID = "hydro:151140030";
const METEO_WARNING_ID = "warningsmeteo:Sk20260630043222424";

test("loads the map shell with attribution and layer toggles", async ({ page }) => {
  const layers: string[] = [];
  // StrictMode cancels its throwaway mount. Count completed responses here.
  page.on("response", (response) => {
    if (response.url().includes("/api/v1/map/layers")) layers.push(response.url());
  });
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "MeteoLens" })).toBeVisible();
  await expect(page.getByLabel("Mapa MeteoLens")).toBeVisible();
  await expect(page.getByText("Źródło danych: IMGW-PIB.")).toBeVisible();
  await expect(page.getByText(/Państwowy Rejestr Granic/)).toBeVisible();
  await expect(page.getByLabel("Warstwa Stacje synoptyczne")).toBeChecked();
  await expect.poll(() => layers.length).toBe(1);
});

test("searches for a station and shows its details honestly, including missing values", async ({
  page,
}) => {
  await page.goto("/");

  await page.getByLabel("Szukaj stacji").fill("Przewo");
  await page.getByRole("button", { name: /Przewoźniki/ }).click();

  const panel = page.getByRole("dialog", { name: "Panel szczegółów" });
  await expect(panel.getByRole("heading", { name: "Przewoźniki" })).toBeVisible();
  // temperatura_wody is null in the seeded fixture — it must render as an
  // explicit missing value, never silently coerced to 0.
  await expect(
    panel.getByText("Braki danych: temperatura_wody, temperatura_wody_data_pomiaru"),
  ).toBeVisible();

  const csvLink = panel.getByRole("link", { name: "CSV" });
  await expect(csvLink).toHaveAttribute(
    "href",
    new RegExp(
      `/export/station/${encodeURIComponent(HYDRO_STATION_ID)}/observations\\.csv\\?metric=water_level&limit=5000$`,
    ),
  );

  await panel.getByRole("button", { name: "Wykres" }).click();
  await expect(panel.locator("canvas").first()).toBeVisible();
  await panel.getByLabel("Zamknij panel szczegółów").click();
  await expect(panel).not.toBeVisible();
});

test("toggling a layer checkbox updates its checked state", async ({ page }) => {
  await page.goto("/");
  const checkbox = page.getByLabel("Warstwa Stacje synoptyczne");

  await expect(checkbox).toBeChecked();
  await checkbox.click();
  await expect(checkbox).not.toBeChecked();
  await checkbox.click();
  await expect(checkbox).toBeChecked();
});

test("opens and closes keyboard shortcut help", async ({ page }) => {
  await page.goto("/");

  await page.keyboard.press("?");
  const dialog = page.getByRole("dialog", { name: "Skróty klawiszowe" });
  await expect(dialog).toBeVisible();

  await page.keyboard.press("Escape");
  await expect(dialog).not.toBeVisible();
});

test("deep-links to a warning and surfaces resolved geometry status", async ({ page }) => {
  await page.goto(`/?sel=w:${METEO_WARNING_ID}`);

  const panel = page.getByRole("dialog", { name: "Panel szczegółów" });
  await expect(panel.getByRole("heading", { name: "Burze" })).toBeVisible();
  await expect(panel.getByText("Geometria obszaru dostępna")).toBeVisible();
  await expect(panel.getByText("Brak geometrii obszaru")).not.toBeVisible();
});

test("filters warning history and opens an attributed ambiguous timeline", async ({ page }) => {
  await page.goto("/");

  await page.getByRole("tab", { name: "Historia" }).click();
  await page.getByLabel("Zmiana").selectOption("removed_from_source");

  const event = page.getByRole("button", { name: /Zniknęło ze źródła.*niepotwierdzone/ });
  await expect(event).toBeVisible();
  await event.click();

  const panel = page.getByRole("dialog", { name: "Panel szczegółów" });
  await expect(panel.getByText("Oś zmian")).toBeVisible();
  await expect(panel.getByText(/niepotwierdzone przez źródło/)).toBeVisible();
  await expect(
    panel.getByText(/MeteoLens nie jest urzędowym systemem ostrzegania/),
  ).toBeVisible();
  await expect(panel.getByText("Źródło danych: IMGW-PIB.")).toBeVisible();
});
