import { afterEach, describe, expect, it, vi } from "vitest";

import { triggerWelcomeEmail } from "./welcome-email";

describe("triggerWelcomeEmail", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("posts to the backend welcome-email endpoint with the bearer token", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true });
    vi.stubGlobal("fetch", fetchMock);

    await triggerWelcomeEmail("token-123");

    expect(fetchMock).toHaveBeenCalledOnce();
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/auth\/welcome-email$/);
    expect(init.method).toBe("POST");
    expect(init.headers).toEqual({ Authorization: "Bearer token-123" });
    expect(init.cache).toBe("no-store");
  });

  it("swallows network errors so verification continues uninterrupted", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
    await expect(triggerWelcomeEmail("token-123")).resolves.toBeUndefined();
  });
});
