import type { User } from "@supabase/supabase-js";
import { describe, expect, it } from "vitest";

import { flowHref } from "@/lib/selected-flow";

import { toSessionUser } from "./session-user";

function user(metadata: Record<string, unknown>): User {
  return { id: "u1", email: "traveler@example.com", user_metadata: metadata } as unknown as User;
}

describe("toSessionUser", () => {
  it("prefers first_name from metadata", () => {
    expect(toSessionUser(user({ first_name: "Ana", full_name: "Maria Pop" })).firstName).toBe(
      "Ana",
    );
  });

  it("falls back to the first word of the full name", () => {
    expect(toSessionUser(user({ full_name: "  Maria  Pop " })).firstName).toBe("Maria");
  });

  it("returns null when no name is known", () => {
    expect(toSessionUser(user({})).firstName).toBeNull();
  });

  it("reads onboarding completion", () => {
    expect(toSessionUser(user({ onboarding_completed: true })).onboardingCompleted).toBe(true);
    expect(toSessionUser(user({})).onboardingCompleted).toBe(false);
  });
});

describe("flowHref", () => {
  it("sends the quiz to onboarding until the profile is complete", () => {
    expect(flowHref("discover", false)).toBe("/onboarding");
    expect(flowHref("discover", true)).toBe("/plan?start=suggest");
  });

  it("always sends planners to /plan", () => {
    expect(flowHref("plan", false)).toBe("/plan");
    expect(flowHref("plan", true)).toBe("/plan");
  });
});
