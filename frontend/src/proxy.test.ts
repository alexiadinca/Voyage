// @vitest-environment node
import type { CookieOptions } from "@supabase/ssr";
import { NextRequest } from "next/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { proxy } from "./proxy";

type CookieMethods = {
  setAll: (
    cookies: { name: string; value: string; options: CookieOptions }[],
    headers: Record<string, string>,
  ) => void;
};

const getClaims = vi.fn();
let cookieMethods: CookieMethods;
const configured = vi.fn(() => true);

vi.mock("@supabase/ssr", () => ({
  createServerClient: (_url: string, _key: string, options: { cookies: CookieMethods }) => {
    cookieMethods = options.cookies;
    return { auth: { getClaims } };
  },
}));
vi.mock("@/lib/session/session-user", () => ({ isSupabaseConfigured: () => configured() }));

const request = (path: string) => new NextRequest(new URL(path, "http://localhost:3000"));
const location = (response: Response) => response.headers.get("location");

beforeEach(() => {
  vi.clearAllMocks();
  configured.mockReturnValue(true);
  getClaims.mockResolvedValue({ data: null, error: null });
});

describe("proxy", () => {
  it("sends a signed-out visitor to Log in and remembers the page", async () => {
    const response = await proxy(request("/trips/42?tab=map"));

    expect(response.status).toBe(307);
    expect(location(response)).toBe("http://localhost:3000/login?next=%2Ftrips%2F42%3Ftab%3Dmap");
  });

  it.each(["/dashboard", "/onboarding", "/profile", "/plan"])(
    "redirects signed-out visitors on %s to Log in with next",
    async (path) => {
      const response = await proxy(request(path));

      expect(response.status).toBe(307);
      expect(location(response)).toBe(
        `http://localhost:3000/login?next=${encodeURIComponent(path)}`,
      );
    },
  );

  it("lets a signed-in traveler open a protected page", async () => {
    getClaims.mockResolvedValue({ data: { claims: { sub: "u1" } }, error: null });

    const response = await proxy(request("/profile"));

    expect(location(response)).toBeNull();
  });

  it("lets a signed-in traveler open /dashboard without redirecting", async () => {
    getClaims.mockResolvedValue({ data: { claims: { sub: "u1" } }, error: null });

    const response = await proxy(request("/dashboard"));

    expect(response.status).toBe(200);
    expect(location(response)).toBeNull();
  });

  it.each(["/", "/login", "/register", "/forgot-password", "/auth/callback?code=x"])(
    "leaves %s open to signed-out visitors",
    async (path) => {
      const response = await proxy(request(path));

      expect(location(response)).toBeNull();
    },
  );

  it("passes cleared session cookies on with the redirect", async () => {
    getClaims.mockImplementation(async () => {
      cookieMethods.setAll([{ name: "sb-test-auth-token", value: "", options: { maxAge: 0 } }], {
        "Cache-Control": "private, no-store",
      });
      return { data: null, error: { code: "session_not_found" } };
    });

    const response = await proxy(request("/profile"));

    expect(response.headers.get("set-cookie")).toContain("sb-test-auth-token=;");
    expect(response.headers.get("set-cookie")).toContain("Max-Age=0");
    expect(response.headers.get("cache-control")).toBe("private, no-store");
  });

  it("blocks nothing while Supabase is not configured", async () => {
    configured.mockReturnValue(false);

    const response = await proxy(request("/profile"));

    expect(location(response)).toBeNull();
    expect(getClaims).not.toHaveBeenCalled();
  });
});
