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
});
