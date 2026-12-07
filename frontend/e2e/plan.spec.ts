import { expect, test } from "@playwright/test";

/*
 * The planner and the trip pages need a signed-in traveler, which needs a real Supabase
 * session, so these checks cover what a visitor sees: every way into the planner, and the
 * sign-in step that keeps where they were going. The signed-in flow is covered by the unit
 * tests of PlanTripWizard and TripView.
 */

/** The login page, set to return to `path`; Playwright resolves it against the base URL. */
const loginReturningTo = (path: string) => `/login?next=${encodeURIComponent(path)}`;

test("the footer link opens the planner, after signing in", async ({ page }) => {
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Start planning" })
    .getByRole("link", { name: "Plan a trip" })
    .click();
  await expect(page).toHaveURL(loginReturningTo("/plan"));
});

test("the header stays minimal on wide screens while the footer keeps Plan a trip", async ({
  page,
  isMobile,
}) => {
  test.skip(isMobile, "Primary header links collapse into the menu on narrow screens.");
  await page.goto("/");
  const primary = page.getByRole("navigation", { name: "Primary" });
  await expect(primary.getByRole("link", { name: "Home" })).toHaveAttribute("href", "/");
  await expect(primary.getByRole("link", { name: "Plan a trip" })).toHaveCount(0);
});

for (const path of ["/plan?destination=lisbon", "/plan?start=suggest", "/trips/some-trip"]) {
  test(`signing in returns to ${path}`, async ({ page }) => {
    await page.goto(path);
    await expect(page).toHaveURL(loginReturningTo(path));
  });
}
