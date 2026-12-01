import { describe, expect, it } from "vitest";

import { authErrorMessage, GENERIC_AUTH_ERROR, NETWORK_AUTH_ERROR } from "./errors";

describe("authErrorMessage", () => {
  it("maps known Supabase error codes to plain sentences", () => {
    expect(authErrorMessage({ code: "invalid_credentials" })).toBe(
      "The email or password is incorrect.",
    );
    expect(authErrorMessage({ code: "email_not_confirmed" })).toMatch(/confirm your email/);
  });

  it("reports network failures", () => {
    expect(authErrorMessage({ status: 0, message: "Failed to fetch" })).toBe(NETWORK_AUTH_ERROR);
  });

  it("never shows raw server messages for unknown errors", () => {
    expect(authErrorMessage({ code: "something_new", message: "internal detail" })).toBe(
      GENERIC_AUTH_ERROR,
    );
    expect(authErrorMessage(null)).toBe(GENERIC_AUTH_ERROR);
  });
});
