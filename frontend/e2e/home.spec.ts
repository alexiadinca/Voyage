import { expect, test, type Locator, type Page } from "@playwright/test";

const introAttribute = (page: Page) =>
  page.evaluate(() => document.documentElement.getAttribute("data-voyage-intro"));

const hero = (page: Page) =>
  page.getByRole("region", { name: "Where will your curiosity take you?" });

// The photo in the hero's figure, whichever place it shows, so a new photo does not break this.
const heroPhoto = (page: Page) => hero(page).getByRole("figure").getByRole("img");

const getStarted = (page: Page) => hero(page).getByRole("link", { name: "Let’s get started" });

const paths = (page: Page) =>
  page.getByRole("region", { name: "Start from a question, or from a place" });

test("landing page loads", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveTitle(/Voyage/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Where will your curiosity take you?",
  );
  await expect(page.getByRole("heading", { level: 2, name: "How Voyage works" })).toBeAttached();
});

test.describe("hero intro", () => {
  test("plays on a fresh tab session that starts on Home, with the page usable at once", async ({
    page,
  }) => {
    await page.goto("/");
    expect(await introAttribute(page)).toBe("play");

    // Usable during the animation.
    await getStarted(page).focus();
    await expect(getStarted(page)).toBeFocused();
    await expect(page.getByRole("link", { name: "Voyage home" })).toBeVisible();

    // Cleared once the sequence ends, leaving the final hero.
    await expect.poll(() => introAttribute(page), { timeout: 5000 }).toBeNull();
    await expect(heroPhoto(page)).toBeVisible();
  });

  test("plays again when Home is refreshed", async ({ page }) => {
    await page.goto("/");
    await page.reload();
    expect(await introAttribute(page)).toBe("play");
  });

  test("a session that starts on Log in skips the intro on the way Home", async ({ page }) => {
    await page.goto("/login");
    await page.getByRole("link", { name: "Voyage home" }).click();
    await expect(page).toHaveURL("/");
    expect(await introAttribute(page)).toBeNull();
    expect(await page.evaluate(() => sessionStorage.getItem("voyage:entry-route"))).toBe("/login");
  });

  test("Home, then Log in, then back to Home shows the final hero", async ({ page }) => {
    await page.goto("/");
    await page.goto("/login");
    await page.goBack();
    await expect(page).toHaveURL("/");
    expect(await introAttribute(page)).toBeNull();

    await page.goForward();
    await page.getByRole("link", { name: "Voyage home" }).click();
    await expect(page).toHaveURL("/");
    expect(await introAttribute(page)).toBeNull();
  });

  test("reduced motion shows the static final frame", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/");
    expect(await introAttribute(page)).toBeNull();
    await page.reload();
    expect(await introAttribute(page)).toBeNull();
    await expect(heroPhoto(page)).toBeVisible();
  });
});

test.describe("getting started", () => {
  test("Let's get started scrolls to the two entry points", async ({ page }, testInfo) => {
    await page.goto("/");
    await expect(getStarted(page)).toHaveAttribute("href", "#get-started");
    await expect(hero(page).getByRole("link", { name: "Start quiz" })).toHaveCount(0);

    await getStarted(page).click();
    await expect(page).toHaveURL(/#get-started$/);
    await expect(paths(page).getByRole("heading", { level: 2 })).toBeInViewport();
    if (testInfo.project.name === "chromium") {
      // On a desktop screen both entry points are visible right after the jump.
      await expect(paths(page).getByRole("link", { name: "Start quiz" })).toBeInViewport();
      await expect(
        paths(page).getByRole("link", { name: "Plan your vacation now" }),
      ).toBeInViewport();
    }
  });

  test("the entry points lead to their flows", async ({ page }) => {
    await page.goto("/");
    await expect(paths(page).getByRole("link", { name: "Start quiz" })).toHaveAttribute(
      "href",
      "/onboarding",
    );
    await expect(paths(page).getByRole("link", { name: "Plan your vacation now" })).toHaveAttribute(
      "href",
      "/plan",
    );
  });

  test("the entry points come after How Voyage works", async ({ page }) => {
    await page.goto("/");
    const tutorial = await page.locator("#how-it-works").boundingBox();
    const quiz = await paths(page).getByRole("link", { name: "Start quiz" }).boundingBox();
    expect(tutorial && quiz).toBeTruthy();
    expect(quiz!.y).toBeGreaterThan(tutorial!.y + tutorial!.height - 1);
  });

  test("illustrations animate in when scrolled into view", async ({ page }) => {
    await page.goto("/");
    const stage = page.locator("[data-observe]").filter({ hasText: "Your destination ranking" });
    await expect(stage).not.toHaveAttribute("data-inview");
    await stage.scrollIntoViewIfNeeded();
    await expect(stage).toHaveAttribute("data-inview", "");
  });

  test("with reduced motion the illustrations are static and complete", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/");
    await expect(page.locator("[data-observe]")).toHaveCount(0);
  });
});

test.describe("layout", () => {
  test("signed-out header links to login and register", async ({ page }) => {
    await page.goto("/");
    const nav = page.getByRole("navigation", { name: "Account", exact: true });
    await expect(nav.getByRole("link", { name: "Log in" })).toHaveAttribute("href", "/login");
    await expect(nav.getByRole("link", { name: "Register" })).toHaveAttribute("href", "/register");
  });

  test("at 360 px the intro and its action come before the photo, with no overflow", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 360, height: 780 });
    await page.goto("/");

    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(0);

    const cta = await getStarted(page).boundingBox();
    const photo = await heroPhoto(page).boundingBox();
    expect(cta && photo).toBeTruthy();
    expect(cta!.y + cta!.height).toBeLessThanOrEqual(photo!.y);

    const targets: Locator[] = [
      getStarted(page),
      paths(page).getByRole("link", { name: "Start quiz" }),
      paths(page).getByRole("link", { name: "Plan your vacation now" }),
    ];
    for (const target of targets) {
      const box = await target.boundingBox();
      expect(box!.height).toBeGreaterThanOrEqual(44);
    }
  });

  test("keyboard focus is visible on the lagoon header and on ivory", async ({ page }) => {
    await page.goto("/");
    const outline = (locator: Locator) =>
      locator.evaluate(
        (el) => getComputedStyle(el).outlineStyle + " " + getComputedStyle(el).outlineWidth,
      );

    await page.keyboard.press("Tab"); // skip link
    await page.keyboard.press("Tab");
    const logo = page.getByRole("link", { name: "Voyage home" });
    await expect(logo).toBeFocused();
    expect(await outline(logo)).toMatch(/^solid [1-9]/);

    await getStarted(page).focus();
    await page.keyboard.press("Shift+Tab");
    await page.keyboard.press("Tab");
    expect(await outline(getStarted(page))).toMatch(/^solid [1-9]/);
  });
});
