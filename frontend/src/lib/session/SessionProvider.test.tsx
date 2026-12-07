import type { AuthChangeEvent, Session } from "@supabase/supabase-js";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { SiteHeader } from "@/components/layout/SiteHeader";

import { SessionProvider, useSession } from "./SessionProvider";

type Listener = (event: AuthChangeEvent, session: Session | null) => void;

let emit: Listener;
const auth = {
  onAuthStateChange: vi.fn((listener: Listener) => {
    emit = listener;
    return { data: { subscription: { unsubscribe: vi.fn() } } };
  }),
  signOut: vi.fn(),
  getSession: vi.fn(),
};
const loadPage = vi.fn();
const requestWelcomeEmail = vi.fn();
const fetchUserProfile = vi.fn();

vi.mock("@/lib/supabase/client", () => ({ createClient: () => ({ auth }) }));
vi.mock("@/lib/navigation", () => ({ loadPage: (path: string) => loadPage(path) }));
vi.mock("@/lib/welcome-email", () => ({
  requestWelcomeEmail: (userId: string, token: string) => requestWelcomeEmail(userId, token),
}));
vi.mock("@/lib/profile/api", () => ({
  fetchUserProfile: (token: string) => fetchUserProfile(token),
}));
vi.mock("./session-user", async (importOriginal) => ({
  ...(await importOriginal<typeof import("./session-user")>()),
  isSupabaseConfigured: () => true,
}));

const session = {
  access_token: "token-1",
  user: { id: "u1", user_metadata: { first_name: "Ana" } },
} as unknown as Session;

function renderSignedIn(path = "/") {
  window.history.replaceState(null, "", path);
  render(
    <SessionProvider>
      <SiteHeader />
    </SessionProvider>,
  );
  act(() => emit("INITIAL_SESSION", session));
}

const logOut = () => userEvent.click(screen.getAllByRole("button", { name: "Logout" })[0]);

function restoreFromBrowserCache() {
  const event = new Event("pageshow");
  Object.defineProperty(event, "persisted", { value: true });
  window.dispatchEvent(event);
}

beforeEach(() => {
  vi.clearAllMocks();
  window.sessionStorage.clear();
  fetchUserProfile.mockResolvedValue({
    onboarding_completed: false,
    is_admin: false,
    questionnaire_version: null,
    profile_revision: 0,
    completed_at: null,
    interest_scores: null,
    travel_preferences: null,
  });
  // The real client announces SIGNED_OUT before its request to the server has finished.
  auth.signOut.mockImplementation(async () => {
    emit("SIGNED_OUT", null);
    return { error: null };
  });
});

function SessionProbe() {
  const { status, user } = useSession();
  return (
    <div data-testid="session-probe">
      {status}:{user ? String(user.onboardingCompleted) : "none"}
    </div>
  );
}

describe("welcome email", () => {
  it("is requested for a signed-in traveler", () => {
    renderSignedIn();

    expect(requestWelcomeEmail).toHaveBeenCalledWith("u1", "token-1");
  });

  it("is not requested for a visitor", () => {
    render(
      <SessionProvider>
        <SiteHeader />
      </SessionProvider>,
    );
    act(() => emit("INITIAL_SESSION", null));

    expect(requestWelcomeEmail).not.toHaveBeenCalled();
  });
});

describe("logout", () => {
  it("ends this browser's session, shows the signed-out header and opens Home", async () => {
    renderSignedIn("/profile");
    await logOut();

    expect(auth.signOut).toHaveBeenCalledWith({ scope: "local" });
    expect(screen.getByRole("link", { name: "Log in" })).toBeInTheDocument();
    expect(screen.queryByText("Hello, Ana")).not.toBeInTheDocument();
    expect(loadPage).toHaveBeenCalledExactlyOnceWith("/");
  });

  it("waits for the server request before leaving the page", async () => {
    let finish = () => {};
    auth.signOut.mockImplementation(() => {
      emit("SIGNED_OUT", null);
      return new Promise((resolve) => {
        finish = () => resolve({ error: null });
      });
    });
    renderSignedIn("/profile");
    await logOut();

    expect(loadPage).not.toHaveBeenCalled();
    await act(async () => finish());
    expect(loadPage).toHaveBeenCalledExactlyOnceWith("/");
  });

  it("still leaves when the server cannot be reached", async () => {
    auth.signOut.mockImplementation(async () => {
      emit("SIGNED_OUT", null);
      return { error: { status: 0, message: "Failed to fetch" } };
    });
    renderSignedIn();
    await logOut();

    expect(loadPage).toHaveBeenCalledExactlyOnceWith("/");
  });
});

describe("a session that ends elsewhere", () => {
  it("sends a signed-in page Home", () => {
    renderSignedIn("/trips/42");
    act(() => emit("SIGNED_OUT", null));

    expect(loadPage).toHaveBeenCalledExactlyOnceWith("/");
    expect(screen.getByRole("link", { name: "Log in" })).toBeInTheDocument();
  });

  it("reloads a public page in place", () => {
    renderSignedIn("/login?next=%2Fplan");
    act(() => emit("SIGNED_OUT", null));

    expect(loadPage).toHaveBeenCalledExactlyOnceWith("/login?next=%2Fplan");
  });

  it("does nothing for a visitor who was never signed in", () => {
    render(
      <SessionProvider>
        <SiteHeader />
      </SessionProvider>,
    );
    act(() => emit("INITIAL_SESSION", null));
    act(() => emit("SIGNED_OUT", null));

    expect(loadPage).not.toHaveBeenCalled();
  });

  it("leaves a page restored by the Back button after signing out", async () => {
    auth.getSession.mockResolvedValue({ data: { session: null } });
    renderSignedIn("/profile");
    restoreFromBrowserCache();

    await waitFor(() => expect(loadPage).toHaveBeenCalledExactlyOnceWith("/"));
  });

  it("keeps a restored page while the session is still valid", async () => {
    auth.getSession.mockResolvedValue({ data: { session } });
    renderSignedIn("/profile");
    await act(async () => restoreFromBrowserCache());

    expect(loadPage).not.toHaveBeenCalled();
  });
});

describe("session restoration and isolation", () => {
  it.each([false, true])(
    "restores onboardingCompleted=%s across remounts from INITIAL_SESSION",
    (onboardingCompleted) => {
      const restored = {
        access_token: "token-restored",
        user: {
          id: "u1",
          user_metadata: { first_name: "Ana", onboarding_completed: onboardingCompleted },
        },
      } as unknown as Session;

      const firstRender = render(
        <SessionProvider>
          <SessionProbe />
        </SessionProvider>,
      );
      act(() => emit("INITIAL_SESSION", restored));
      expect(screen.getByTestId("session-probe")).toHaveTextContent(
        `signed-in:${String(onboardingCompleted)}`,
      );
      firstRender.unmount();

      render(
        <SessionProvider>
          <SessionProbe />
        </SessionProvider>,
      );
      act(() => emit("INITIAL_SESSION", restored));
      expect(screen.getByTestId("session-probe")).toHaveTextContent(
        `signed-in:${String(onboardingCompleted)}`,
      );
    },
  );

  it("clears user-scoped onboarding drafts on logout while keeping unrelated keys", async () => {
    window.sessionStorage.setItem("voyage:onboarding-draft:u1:v1", '{"answers":{"Q01":"A01"}}');
    window.sessionStorage.setItem("unrelated:key", "keep");

    renderSignedIn("/onboarding");
    await logOut();

    expect(window.sessionStorage.getItem("voyage:onboarding-draft:u1:v1")).toBeNull();
    expect(window.sessionStorage.getItem("unrelated:key")).toBe("keep");
    expect(loadPage).toHaveBeenCalledExactlyOnceWith("/");
  });

  it("requests the welcome email separately for distinct accounts", () => {
    renderSignedIn();
    const secondSession = {
      access_token: "token-2",
      user: { id: "u2", user_metadata: { first_name: "Bogdan" } },
    } as unknown as Session;

    act(() => emit("SIGNED_IN", secondSession));

    expect(requestWelcomeEmail).toHaveBeenNthCalledWith(1, "u1", "token-1");
    expect(requestWelcomeEmail).toHaveBeenNthCalledWith(2, "u2", "token-2");
  });

  it("reports isAdmin=true only when the profile reports is_admin=true", async () => {
    fetchUserProfile.mockResolvedValueOnce({
      onboarding_completed: true,
      is_admin: true,
      questionnaire_version: 1,
      profile_revision: 1,
      completed_at: "2026-12-01T10:00:00Z",
      interest_scores: null,
      travel_preferences: null,
    });

    function AdminFlag() {
      const { isAdmin } = useSession();
      return <span data-testid="admin-flag">{String(isAdmin)}</span>;
    }

    window.history.replaceState(null, "", "/");
    render(
      <SessionProvider>
        <SiteHeader />
        <AdminFlag />
      </SessionProvider>,
    );
    act(() => emit("INITIAL_SESSION", session));

    await waitFor(() => {
      expect(screen.getByTestId("admin-flag")).toHaveTextContent("true");
    });
    expect(screen.queryByRole("link", { name: "Admin" })).not.toBeInTheDocument();

    const nonAdminSession = {
      access_token: "token-2",
      user: { id: "u2", user_metadata: { first_name: "Bogdan" } },
    } as unknown as Session;

    act(() => emit("SIGNED_IN", nonAdminSession));

    await waitFor(() => {
      expect(screen.getByTestId("admin-flag")).toHaveTextContent("false");
    });
  });
});
