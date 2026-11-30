import { expect, test, type Page } from "@playwright/test";

const introAttribute = (page: Page) =>
  page.evaluate(() => document.documentElement.getAttribute("data-voyage-intro"));

const hero = (page: Page) =>
  page.getByRole("region", { name: "Where will your curiosity take you?" });

const heroPhoto = (page: Page) => hero(page).getByRole("img", { name: /Vernazza/ });

test("landing page loads", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveTitle(/Voyage/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Where will your curiosity take you?",
  );
  await expect(page.getByRole("heading", { level: 2, name: "How Voyage works" })).toBeVisible();
});

test.describe("hero intro", () => {
  test("plays on a fresh tab session that starts on Home, with the page usable at once", async ({
    page,
  }) => {
    await page.goto("/");
    expect(await introAttribute(page)).toBe("play");

    // Usable during the animation.
    await hero(page).getByRole("link", { name: "Start quiz" }).focus();
    await expect(hero(page).getByRole("link", { name: "Start quiz" })).toBeFocused();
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

  test("a session that starts on Account skips the intro on the way Home", async ({ page }) => {
    await page.goto("/profile");
    await page.getByRole("link", { name: "Voyage home" }).click();
    await expect(page).toHaveURL("/");
    expect(await introAttribute(page)).toBeNull();
    expect(await page.evaluate(() => sessionStorage.getItem("voyage:entry-route"))).toBe(
      "/profile",
    );
  });

  test("Home, then Account, then back to Home shows the final hero", async ({ page }) => {
    await page.goto("/");
    await page.goto("/profile");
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

test.describe("layout", () => {
  test("signed-out header links to login and register", async ({ page }) => {
    await page.goto("/");
    const nav = page.getByRole("navigation", { name: "Account", exact: true });
    await expect(nav.getByRole("link", { name: "Log in" })).toHaveAttribute("href", "/login");
    await expect(nav.getByRole("link", { name: "Register" })).toHaveAttribute("href", "/register");
  });

  test("hero actions lead to their flows", async ({ page }) => {
    await page.goto("/");
    await expect(hero(page).getByRole("link", { name: "Start quiz" })).toHaveAttribute(
      "href",
      "/onboarding",
    );
    await expect(hero(page).getByRole("link", { name: "Plan your vacation now" })).toHaveAttribute(
      "href",
      "/plan",
    );
  });

  test("at 360 px the copy and both actions come before the photo, with no overflow", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 360, height: 780 });
    await page.goto("/");

    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(0);

    const quiz = await hero(page).getByRole("link", { name: "Start quiz" }).boundingBox();
    const plan = await hero(page)
      .getByRole("link", { name: "Plan your vacation now" })
      .boundingBox();
    const photo = await heroPhoto(page).boundingBox();
    expect(quiz && plan && photo).toBeTruthy();
    expect(quiz!.y).toBeLessThan(plan!.y);
    expect(plan!.y + plan!.height).toBeLessThanOrEqual(photo!.y);

    for (const box of [quiz!, plan!]) expect(box.height).toBeGreaterThanOrEqual(44);
  });

  test("keyboard focus is visible on the lagoon header and on ivory", async ({ page }) => {
    await page.goto("/");
    const outline = (locator: ReturnType<Page["getByRole"]>) =>
      locator.evaluate(
        (el) => getComputedStyle(el).outlineStyle + " " + getComputedStyle(el).outlineWidth,
      );

    await page.keyboard.press("Tab"); // skip link
    await page.keyboard.press("Tab");
    const logo = page.getByRole("link", { name: "Voyage home" });
    await expect(logo).toBeFocused();
    expect(await outline(logo)).toMatch(/^solid [1-9]/);

    const quiz = hero(page).getByRole("link", { name: "Start quiz" });
    await quiz.focus();
    await page.keyboard.press("Shift+Tab");
    await page.keyboard.press("Tab");
    expect(await outline(quiz)).toMatch(/^solid [1-9]/);
  });
});
