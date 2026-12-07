import { describe, expect, it } from "vitest";

import {
  emailCallbackUrl,
  emailLinkTarget,
  linkFailurePath,
  linkSuccessPath,
  postAuthPath,
  safeNextPath,
  withNext,
} from "./redirect";

describe("safeNextPath", () => {
  it.each(["/plan", "/trips/42?tab=map", "/"])("keeps same-site path %s", (path) => {
    expect(safeNextPath(path)).toBe(path);
  });

  it.each([
    null,
    undefined,
    "",
    "plan",
    "https://evil.example",
    "//evil.example",
    "/\\evil.example",
  ])("rejects %s", (value) => {
    expect(safeNextPath(value)).toBeNull();
  });

  it("uses the first value of a repeated parameter", () => {
    expect(safeNextPath(["/plan", "/other"])).toBe("/plan");
  });
});

describe("postAuthPath", () => {
  it("sends travelers without a profile to onboarding, keeping where they were going", () => {
    expect(postAuthPath({ onboardingCompleted: false })).toBe("/onboarding");
    expect(postAuthPath({ onboardingCompleted: false, next: "/plan" })).toBe(
      "/onboarding?next=%2Fplan",
    );
  });

  it("prefers next, then the chosen homepage path, then Dashboard", () => {
    expect(postAuthPath({ onboardingCompleted: true, next: "/trips", flow: "plan" })).toBe(
      "/trips",
    );
    expect(postAuthPath({ onboardingCompleted: true, flow: "plan" })).toBe("/plan");
    expect(postAuthPath({ onboardingCompleted: true, flow: "discover" })).toBe(
      "/plan?start=suggest",
    );
    expect(postAuthPath({ onboardingCompleted: true })).toBe("/dashboard");
  });

  it("ignores an unsafe next", () => {
    expect(postAuthPath({ onboardingCompleted: true, next: "//evil.example" })).toBe("/dashboard");
  });
});

describe("link helpers", () => {
  it("builds the email callback URL", () => {
    expect(emailCallbackUrl("http://localhost:3000", null)).toBe(
      "http://localhost:3000/auth/callback",
    );
    expect(emailCallbackUrl("http://localhost:3000", "/plan")).toBe(
      "http://localhost:3000/auth/callback?next=%2Fplan",
    );
    expect(emailCallbackUrl("http://localhost:3000", "/profile", "email-change")).toBe(
      "http://localhost:3000/auth/callback?next=%2Fprofile&intent=email-change",
    );
  });

  it("returns email-change links to the account page, even before onboarding", () => {
    expect(
      emailLinkTarget({ intent: "email-change", onboardingCompleted: false, next: "/profile" }),
    ).toBe("/profile");
    expect(
      emailLinkTarget({ intent: "email-change", onboardingCompleted: false, next: null }),
    ).toBe("/profile");
    expect(emailLinkTarget({ intent: null, onboardingCompleted: false, next: "/profile" })).toBe(
      "/onboarding?next=%2Fprofile",
    );
  });

  it("carries next between Log in and Register", () => {
    expect(withNext("/login", null)).toBe("/login");
    expect(withNext("/register", "/plan")).toBe("/register?next=%2Fplan");
  });
});

describe("linkSuccessPath", () => {
  it("sends a reset link to the set-new-password page, ignoring onboarding and next", () => {
    expect(linkSuccessPath("recovery", { onboardingCompleted: false, next: "/plan" })).toBe(
      "/reset-password",
    );
  });

  it("treats every other link like signing in", () => {
    expect(linkSuccessPath("signup", { onboardingCompleted: false })).toBe("/onboarding");
    expect(linkSuccessPath(null, { onboardingCompleted: true, next: "/plan" })).toBe("/plan");
  });
});

describe("linkFailurePath", () => {
  it("sends a failed reset link to the form that requests a new one", () => {
    expect(linkFailurePath("recovery", "otp_expired", "/plan")).toBe(
      "/forgot-password?error=otp_expired",
    );
  });

  it("sends other failed links to Log in, keeping where the traveler was going", () => {
    expect(linkFailurePath("signup", "otp_expired", null)).toBe("/login?error=otp_expired");
    expect(linkFailurePath(null, "flow_state_not_found", "/plan")).toBe(
      "/login?error=flow_state_not_found&next=%2Fplan",
    );
  });
});
