import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const fetchMock = vi.fn();

/** A fresh module stands for a fresh page load. */
async function loadModule() {
  vi.resetModules();
  return (await import("./welcome-email")).requestWelcomeEmail;
}

const settle = () => new Promise((resolve) => setTimeout(resolve));

beforeEach(() => {
  fetchMock.mockReset().mockResolvedValue({ ok: true });
  vi.stubGlobal("fetch", fetchMock);
  window.sessionStorage.clear();
});

afterEach(() => vi.unstubAllGlobals());

describe("requestWelcomeEmail", () => {
  it("calls the backend with the access token", async () => {
    const request = await loadModule();
    request("u1", "token-1");

    expect(fetchMock).toHaveBeenCalledExactlyOnceWith("http://localhost:8000/api/v1/auth/welcome", {
      method: "POST",
      headers: { Authorization: "Bearer token-1" },
      keepalive: true,
    });
  });

  it("asks once per page load, however often the session changes", async () => {
    const request = await loadModule();
    request("u1", "token-1");
    request("u1", "token-2");

    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it("does not ask again in this tab after a success", async () => {
    (await loadModule())("u1", "token-1");
    await settle();
    (await loadModule())("u1", "token-1");

    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it.each([
    ["an error response", () => fetchMock.mockResolvedValue({ ok: false, status: 503 })],
    ["an unreachable backend", () => fetchMock.mockRejectedValue(new TypeError("Failed to fetch"))],
  ])("stays silent after %s and tries again on the next page load", async (_name, fail) => {
    fail();
    expect((await loadModule())("u1", "token-1")).toBeUndefined();
    await settle();
    (await loadModule())("u1", "token-1");

    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("requests independently for a second user in the same tab without repeating either", async () => {
    const request = await loadModule();
    request("u1", "token-1");
    await settle();
    request("u1", "token-1");
    request("u2", "token-2");
    await settle();
    request("u2", "token-2");

    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(fetchMock).toHaveBeenNthCalledWith(1, "http://localhost:8000/api/v1/auth/welcome", {
      method: "POST",
      headers: { Authorization: "Bearer token-1" },
      keepalive: true,
    });
    expect(fetchMock).toHaveBeenNthCalledWith(2, "http://localhost:8000/api/v1/auth/welcome", {
      method: "POST",
      headers: { Authorization: "Bearer token-2" },
      keepalive: true,
    });
  });
});
