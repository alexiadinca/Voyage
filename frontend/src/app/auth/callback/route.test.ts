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
});
