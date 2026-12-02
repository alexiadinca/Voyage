import { expect, test, type Page } from "@playwright/test";

const city = (
  slug: string,
  name: string,
  category: string,
  latitude: number,
  longitude: number,
) => ({
  id: slug,
  slug,
  city: name,
  country: "Somewhere",
  primary_category: category,
  latitude,
  longitude,
  description: `About ${name}.`,
});

const catalog = [
  city("paris", "Paris", "city_break_cultural", 48.86, 2.35),
  city("ibiza", "Ibiza", "beach_seaside", 38.91, 1.43),
  city("tokyo", "Tokyo", "city_break_cultural", 35.68, 139.69),
];

// The catalog and the map tiles are stubbed, so the test needs no backend and no internet.
async function stubServices(page: Page) {
  await page.route("**/api/v1/destinations", (route) =>
    route.fulfill({
      json: { items: catalog, total: catalog.length },
      headers: { "access-control-allow-origin": "*" },
    }),
  );
  await page.route(/tile\.openstreetmap\.org/, (route) => route.abort());
}

const popup = (page: Page) => page.locator(".leaflet-popup-content");
const listItem = (page: Page, name: string) =>
  page.getByRole("list", { name: "Cities" }).getByRole("button", { name: new RegExp(name) });

test.beforeEach(async ({ page }) => {
  await stubServices(page);
});

test("keeps the city list and the map in step", async ({ page }) => {
  await page.goto("/destinations");
  await expect(page.locator(".map-pin")).toHaveCount(3);

  for (const name of ["Paris", "Ibiza", "Tokyo", "Paris"]) {
    await listItem(page, name).click();
    // The previous popup fades out, so wait until only the new one is left.
    await expect(popup(page).filter({ hasText: `About ${name}.` })).toBeVisible();
    await expect(popup(page)).toHaveCount(1);
    await expect(listItem(page, name)).toHaveAttribute("aria-pressed", "true");
  }

  // Changing the filter fits every marker back into view.
  await page.getByRole("button", { name: "Beach and seaside", exact: true }).click();
  await page.getByRole("button", { name: "All cities" }).click();
  await expect(page.locator(".map-pin")).toHaveCount(3);
  const ibiza = page.locator('.map-pin[title^="Ibiza"]');
  // Centre it first, so the sticky header cannot cover the marker.
  await ibiza.evaluate((pin) => pin.scrollIntoView({ block: "center", behavior: "instant" }));
  await ibiza.click();
  await expect(popup(page)).toContainText(["About Ibiza."]);
  await expect(listItem(page, "Ibiza")).toHaveAttribute("aria-pressed", "true");

  await expect(popup(page)).toHaveCount(1);
  await page.getByRole("button", { name: "Close popup" }).click();
  await expect(listItem(page, "Ibiza")).toHaveAttribute("aria-pressed", "false");
});

test("opens on Europe, also after a refresh and after coming back", async ({ page }) => {
  const map = page.getByRole("region", { name: "Map of supported cities" });
  const paris = map.getByRole("button", { name: /^Paris/ });
  const tokyo = map.getByRole("button", { name: /^Tokyo/ });
  const expectEurope = async () => {
    await expect(paris).toBeInViewport();
    await expect(tokyo).not.toBeInViewport();
  };

  await page.goto("/destinations");
  await map.scrollIntoViewIfNeeded();
  await expectEurope();

  // A filter fits its own cities, and "All cities" returns to Europe.
  await page.getByRole("button", { name: "City break", exact: true }).click();
  await expect(tokyo).toBeInViewport();
  await page.getByRole("button", { name: "All cities" }).click();
  await map.scrollIntoViewIfNeeded();
  await expectEurope();

  await page.reload();
  await map.scrollIntoViewIfNeeded();
  await expectEurope();

  await page.getByRole("link", { name: "Voyage home" }).click();
  await expect(page).toHaveURL("/");
  await page.getByRole("link", { name: "Explore the city map" }).click();
  await map.scrollIntoViewIfNeeded();
  await expectEurope();
});

test("brings the map into view when a city is picked from the list", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 700 });
  await page.goto("/destinations");
  await expect(page.locator(".map-pin")).toHaveCount(3);

  await listItem(page, "Tokyo").click();
  await expect(popup(page)).toContainText("About Tokyo.");
  await expect(page.getByRole("region", { name: "Map of supported cities" })).toBeInViewport({
    ratio: 0.9,
  });
});

test("filters markers and list together", async ({ page }) => {
  await page.goto("/destinations");
  await page.getByRole("button", { name: "Beach and seaside", exact: true }).click();

  await expect(page.locator(".map-pin")).toHaveCount(1);
  await expect(page.getByRole("list", { name: "Cities" }).getByRole("listitem")).toHaveCount(1);
});

test("the map still works after navigating away and back", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/destinations");
  await listItem(page, "Paris").click();
  await expect(popup(page)).toContainText("About Paris.");

  await page.getByRole("link", { name: "Voyage home" }).click();
  await expect(page).toHaveURL("/");
  await page.getByRole("link", { name: "Explore the city map" }).click();
  await expect(page).toHaveURL("/destinations");

  await expect(page.locator(".map-pin:visible")).toHaveCount(3);
  // Leaving the page closes the popup, and the list agrees.
  await expect(listItem(page, "Paris")).toHaveAttribute("aria-pressed", "false");
  await listItem(page, "Tokyo").click();
  await expect(popup(page)).toContainText("About Tokyo.");
  await page.getByRole("button", { name: "Zoom in" }).click();
  expect(errors).toEqual([]);
});
