// @vitest-environment node
import { NextRequest } from "next/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { GET } from "./route";

const auth = {
  exchangeCodeForSession: vi.fn(),
  verifyOtp: vi.fn(),
  getUser: vi.fn(),
};

vi.mock("@/lib/supabase/server", () => ({ createClient: async () => ({ auth }) }));

const callback = (query: string) =>
  GET(new NextRequest(new URL(`/auth/callback${query}`, "http://localhost:3000")));
const location = (response: Response) => response.headers.get("location");

beforeEach(() => {
  vi.clearAllMocks();
  auth.getUser.mockResolvedValue({ data: { user: { user_metadata: {} } } });
});

describe("GET /auth/callback", () => {
  it("opens the set-new-password page for a valid reset link", async () => {
    auth.verifyOtp.mockResolvedValue({ error: null });
    const response = await callback("?token_hash=abc&type=recovery");

    expect(auth.verifyOtp).toHaveBeenCalledWith({ token_hash: "abc", type: "recovery" });
    expect(location(response)).toBe("http://localhost:3000/reset-password");
  });

  it("asks for a new link when the reset link has expired", async () => {
    auth.verifyOtp.mockResolvedValue({ error: { code: "otp_expired" } });
    const response = await callback("?token_hash=abc&type=recovery");

    expect(location(response)).toBe("http://localhost:3000/forgot-password?error=otp_expired");
  });

  it("asks for a new link when the reset link has no token", async () => {
    const response = await callback("?type=recovery");

    expect(location(response)).toBe(
      "http://localhost:3000/forgot-password?error=flow_state_not_found",
    );
  });

  it("still sends a confirmed email to onboarding", async () => {
    auth.exchangeCodeForSession.mockResolvedValue({ error: null });
    const response = await callback("?code=abc");

    expect(location(response)).toBe("http://localhost:3000/onboarding");
  });

  it("still sends a failed confirmation link to Log in", async () => {
    auth.exchangeCodeForSession.mockResolvedValue({ error: { code: "otp_expired" } });
    const response = await callback("?code=abc&next=%2Fplan");

    expect(location(response)).toBe("http://localhost:3000/login?error=otp_expired&next=%2Fplan");
  });

  it("verifies a token_hash signup link and opens onboarding", async () => {
    auth.verifyOtp.mockResolvedValue({ error: null });
    const response = await callback("?token_hash=hash-123&type=signup&next=%2Fplan");

    expect(auth.verifyOtp).toHaveBeenCalledWith({ token_hash: "hash-123", type: "signup" });
    expect(location(response)).toBe("http://localhost:3000/onboarding?next=%2Fplan");
  });

  it("sends a verified user with completed onboarding to dashboard or safe next", async () => {
    auth.exchangeCodeForSession.mockResolvedValue({ error: null });
    auth.getUser.mockResolvedValue({
      data: { user: { user_metadata: { onboarding_completed: true } } },
    });

    const toDashboard = await callback("?code=abc");
    const toNext = await callback("?code=abc&next=%2Fplan");

    expect(location(toDashboard)).toBe("http://localhost:3000/dashboard");
    expect(location(toNext)).toBe("http://localhost:3000/plan");
  });

  it("sends an expired token_hash signup link to Log in", async () => {
    auth.verifyOtp.mockResolvedValue({ error: { code: "otp_expired" } });
    const response = await callback("?token_hash=expired-hash&type=signup");

    expect(location(response)).toBe("http://localhost:3000/login?error=otp_expired");
  });

  it("handles invalid verification attempts across token_hash and PKCE code", async () => {
    auth.verifyOtp.mockResolvedValueOnce({ error: { code: "otp_disabled" } });
    const disabled = await callback("?token_hash=bad&type=signup");
    expect(location(disabled)).toBe("http://localhost:3000/login?error=otp_disabled");

    auth.verifyOtp.mockResolvedValueOnce({ error: {} });
    const fallback = await callback("?token_hash=bad&type=signup");
    expect(location(fallback)).toBe("http://localhost:3000/login?error=link_invalid");

    auth.exchangeCodeForSession.mockResolvedValueOnce({ error: { code: "bad_code_verifier" } });
    const badVerifier = await callback("?code=bad-code");
    expect(location(badVerifier)).toBe("http://localhost:3000/login?error=bad_code_verifier");
  });

  it("rejects callbacks missing both code and valid token_hash/type without calling Supabase", async () => {
    const empty = await callback("");
    const missingType = await callback("?token_hash=abc");

    expect(auth.exchangeCodeForSession).not.toHaveBeenCalled();
    expect(auth.verifyOtp).not.toHaveBeenCalled();
    expect(location(empty)).toBe("http://localhost:3000/login?error=flow_state_not_found");
    expect(location(missingType)).toBe("http://localhost:3000/login?error=flow_state_not_found");
  });

  it("sanitizes unsafe next parameters on both verification success and failure", async () => {
    auth.exchangeCodeForSession.mockResolvedValueOnce({ error: null });
    const onSuccess = await callback("?code=abc&next=//evil.example");
    expect(location(onSuccess)).toBe("http://localhost:3000/onboarding");

    auth.exchangeCodeForSession.mockResolvedValueOnce({ error: { code: "otp_expired" } });
    const onFailure = await callback("?code=abc&next=https://evil.example");
    expect(location(onFailure)).toBe("http://localhost:3000/login?error=otp_expired");
  });

  it("opens reset-password for a PKCE recovery code", async () => {
    auth.exchangeCodeForSession.mockResolvedValue({ error: null });
    const response = await callback("?code=recovery-code&type=recovery");

    expect(auth.exchangeCodeForSession).toHaveBeenCalledWith("recovery-code");
    expect(location(response)).toBe("http://localhost:3000/reset-password");
  });
});
