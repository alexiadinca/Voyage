import { describe, expect, it } from "vitest";

import { isProtectedPath, PROTECTED_PATHS } from "./routes";

describe("isProtectedPath", () => {
  it.each([
    ...PROTECTED_PATHS,
    "/admin/users",
    "/admin/destinations",
    "/trips/42",
    "/profile/settings",
  ])("protects %s", (path) => {
    expect(isProtectedPath(path)).toBe(true);
  });

  it.each(["/", "/login", "/register", "/auth/callback", "/destinations/rome", "/planner"])(
    "leaves %s public",
    (path) => {
      expect(isProtectedPath(path)).toBe(false);
    },
  );
});
