import { NextRequest } from "next/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

const exchangeCodeForSession = vi.fn();
const verifyOtp = vi.fn();
const getUser = vi.fn();
const triggerWelcomeEmail = vi.fn();

vi.mock("@/lib/supabase/server", () => ({
  createClient: vi.fn(async () => ({
    auth: {
      exchangeCodeForSession,
      verifyOtp,
      getUser,
    },
  })),
}));

vi.mock("@/lib/auth/welcome-email", () => ({
  triggerWelcomeEmail: (...args: unknown[]) => triggerWelcomeEmail(...args),
}));

import { GET } from "./route";

describe("GET /auth/callback", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    triggerWelcomeEmail.mockResolvedValue(undefined);
  });

  it("triggers the welcome email once for a verified PKCE signup callback", async () => {
    exchangeCodeForSession.mockResolvedValue({
      data: { session: { access_token: "pkce-token" } },
      error: null,
    });
    getUser.mockResolvedValue({
      data: {
        user: {
          email_confirmed_at: "2026-12-01T18:00:00Z",
          user_metadata: { onboarding_completed: false },
        },
      },
    });

    const response = await GET(new NextRequest("http://localhost:3000/auth/callback?code=abc"));

    expect(triggerWelcomeEmail).toHaveBeenCalledOnce();
    expect(triggerWelcomeEmail).toHaveBeenCalledWith("pkce-token");
    expect(response.headers.get("location")).toBe("http://localhost:3000/onboarding");
  });

  it("triggers the welcome email once for a token_hash signup verification", async () => {
    verifyOtp.mockResolvedValue({
      data: { session: { access_token: "otp-token" } },
      error: null,
    });
    getUser.mockResolvedValue({
      data: {
        user: {
          email_confirmed_at: "2026-12-01T18:00:00Z",
          user_metadata: { onboarding_completed: true },
        },
      },
    });

    const response = await GET(
      new NextRequest("http://localhost:3000/auth/callback?token_hash=h1&type=signup"),
    );

    expect(triggerWelcomeEmail).toHaveBeenCalledOnce();
    expect(triggerWelcomeEmail).toHaveBeenCalledWith("otp-token");
    expect(response.headers.get("location")).toBe("http://localhost:3000/dashboard");
  });

  it("does not trigger the welcome email for password recovery links", async () => {
    verifyOtp.mockResolvedValue({
      data: { session: { access_token: "recovery-token" } },
      error: null,
    });
    getUser.mockResolvedValue({
      data: {
        user: {
          email_confirmed_at: "2026-12-01T18:00:00Z",
          user_metadata: { onboarding_completed: true },
        },
      },
    });

    const response = await GET(
      new NextRequest("http://localhost:3000/auth/callback?token_hash=h1&type=recovery"),
    );

    expect(triggerWelcomeEmail).not.toHaveBeenCalled();
    expect(response.headers.get("location")).toBe("http://localhost:3000/dashboard");
  });

  it("redirects to login without sending a welcome email when verification fails", async () => {
    exchangeCodeForSession.mockResolvedValue({
      data: { session: null },
      error: { code: "otp_expired" },
    });

    const response = await GET(new NextRequest("http://localhost:3000/auth/callback?code=bad"));

    expect(triggerWelcomeEmail).not.toHaveBeenCalled();
    expect(response.headers.get("location")).toBe("http://localhost:3000/login?error=otp_expired");
  });
});
