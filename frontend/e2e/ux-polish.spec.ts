import { expect, test } from "@playwright/test";

test.describe("auth and navigation UX polish (VOY-148)", () => {
  test("login page uses a neutral greeting and preserves next on the register link", async ({
    page,
  }) => {
    await page.goto("/login?next=%2Fonboarding");

    const heading = page.getByRole("heading", { level: 1 });
    await expect(heading).toHaveText("Welcome to Voyage");
    await expect(heading).not.toHaveText(/welcome back/i);

    await expect(page.getByRole("link", { name: "Create an account" })).toHaveAttribute(
      "href",
      "/register?next=%2Fonboarding",
    );
  });

  test("destinations map clamps world bounds and keeps the city list visible on phones", async ({
    page,
  }) => {
    const requestedTileUrls: string[] = [];
    await page.route("**/api/v1/destinations", (route) =>
      route.fulfill({
        json: {
          items: [
            {
              id: "paris",
              slug: "paris",
              city: "Paris",
              country: "France",
              primary_category: "city_break_cultural",
              latitude: 48.86,
              longitude: 2.35,
              description: "About Paris.",
            },
            {
              id: "tokyo",
              slug: "tokyo",
              city: "Tokyo",
              country: "Japan",
              primary_category: "city_break_cultural",
              latitude: 35.68,
              longitude: 139.69,
              description: "About Tokyo.",
            },
          ],
          total: 2,
        },
        headers: { "access-control-allow-origin": "*" },
      }),
    );
    await page.route(/tile\.openstreetmap\.org/, (route) => {
      requestedTileUrls.push(route.request().url());
      return route.abort();
    });

    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/destinations");

    const map = page.getByRole("region", { name: "Map of supported cities" });
    const cityList = page.getByRole("list", { name: "Cities" });
    await expect(map).toBeVisible();
    await expect(cityList).toBeInViewport();

    // Zoom out to minimum and ensure no out-of-range wrapped tile coordinates are requested.
    const zoomOut = page.getByRole("button", { name: "Zoom out" });
    await expect
      .poll(
        async () => {
          const disabled = await zoomOut.evaluate((el) =>
            el.classList.contains("leaflet-disabled"),
          );
          if (!disabled) await zoomOut.click();
          return zoomOut.evaluate((el) => el.classList.contains("leaflet-disabled"));
        },
        { timeout: 10000, intervals: [300] },
      )
      .toBe(true);

    for (const url of requestedTileUrls) {
      const match = url.match(/\/(\d+)\/(-?\d+)\/(-?\d+)\.png/);
      if (!match) continue;
      const z = Number(match[1]);
      const x = Number(match[2]);
      const y = Number(match[3]);
      const maxIndex = 2 ** z - 1;
      expect(x).toBeGreaterThanOrEqual(0);
      expect(x).toBeLessThanOrEqual(maxIndex);
      expect(y).toBeGreaterThanOrEqual(0);
      expect(y).toBeLessThanOrEqual(maxIndex);
    }
  });

  test("footer has no broken /plan 404 link and every footer link loads", async ({
    page,
    request,
  }) => {
    await page.goto("/");
    const footer = page.getByRole("contentinfo");
    const links = footer.getByRole("link");
    const hrefs = await links.evaluateAll((els) =>
      els.map((el) => el.getAttribute("href")).filter((href): href is string => Boolean(href)),
    );

    expect(hrefs.length).toBeGreaterThan(0);
    expect(hrefs).not.toContain("/plan");

    for (const href of hrefs) {
      const response = await request.get(href);
      expect(response.status(), `Footer link ${href} should not 404`).toBeLessThan(400);
    }
  });
});
