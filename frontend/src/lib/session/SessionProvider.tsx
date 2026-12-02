"use client";

import type { SupabaseClient } from "@supabase/supabase-js";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { isProtectedPath } from "@/lib/auth/routes";
import { loadPage } from "@/lib/navigation";
import { fetchUserProfile } from "@/lib/profile/api";
import { clearAllOnboardingDrafts } from "@/lib/profile/draft-storage";
import { createClient } from "@/lib/supabase/client";
import { requestWelcomeEmail } from "@/lib/welcome-email";

import {
  isSupabaseConfigured,
  toSessionUser,
  type SessionStatus,
  type SessionUser,
} from "./session-user";

type SessionValue = {
  status: SessionStatus;
  user: SessionUser | null;
  isAdmin: boolean;
  signOut: () => Promise<void>;
};

const SIGNED_OUT = { status: "signed-out", user: null, isAdmin: false } as const;

const SessionContext = createContext<SessionValue>({
  ...SIGNED_OUT,
  signOut: async () => {},
});

/**
 * For a session that ended without the Logout button in this tab: signed-in pages send the
 * traveler Home, other pages reload so nothing from the old session stays in memory.
 */
function leaveSession() {
  const { pathname, search } = window.location;
  loadPage(isProtectedPath(pathname) ? "/" : `${pathname}${search}`);
}

/** Exposes the Supabase auth session to the app shell. Signed out when Supabase is not configured. */
export function SessionProvider({ children }: { children: React.ReactNode }) {
  const clientRef = useRef<SupabaseClient | null>(null);
  const signingOutRef = useRef(false);
  const [state, setState] = useState<{ status: SessionStatus; user: SessionUser | null }>(() =>
    isSupabaseConfigured() ? { status: "loading", user: null } : SIGNED_OUT,
  );
  const [isAdmin, setIsAdmin] = useState(false);

  useEffect(() => {
    if (!isSupabaseConfigured()) return;

    const supabase = createClient();
    clientRef.current = supabase;

    let signedIn = false;
    let activeUserId: string | null = null;
    let currentIsAdmin = false;
    let requestCounter = 0;

    async function refreshAdminStatus(userId: string, accessToken: string) {
      const requestId = ++requestCounter;
      try {
        const profile = await fetchUserProfile(accessToken);
        if (requestId !== requestCounter || activeUserId !== userId) return;
        const next = profile.is_admin === true;
        if (next !== currentIsAdmin) {
          currentIsAdmin = next;
          setIsAdmin(next);
        }
      } catch {
        // Backend issues never block signing in or navigation.
      }
    }

    // Fires INITIAL_SESSION right away, then on every sign-in, sign-out and token refresh,
    // including those made in other tabs.
    const { data } = supabase.auth.onAuthStateChange((_event, session) => {
      const ended = signedIn && !session?.user;
      signedIn = Boolean(session?.user);
      const nextUserId = session?.user?.id ?? null;
      if (nextUserId !== activeUserId) {
        activeUserId = nextUserId;
        requestCounter += 1;
        if (currentIsAdmin) {
          currentIsAdmin = false;
          setIsAdmin(false);
        }
      }
      setState(
        session?.user ? { status: "signed-in", user: toSessionUser(session.user) } : SIGNED_OUT,
      );
      // Covers the confirmation link and a later login alike.
      if (session?.user) {
        requestWelcomeEmail(session.user.id, session.access_token);
        if (session.access_token) {
          void refreshAdminStatus(session.user.id, session.access_token);
        }
      }
      // signOut() navigates on its own, after the server has been told.
      if (ended && !signingOutRef.current) leaveSession();
    });

    // The Back button can restore a page from the browser cache that was left while signed in.
    async function onPageShow(event: PageTransitionEvent) {
      if (!event.persisted || !signedIn) return;
      const { data } = await supabase.auth.getSession();
      if (!data.session) leaveSession();
    }
    window.addEventListener("pageshow", onPageShow);

    return () => {
      data.subscription.unsubscribe();
      window.removeEventListener("pageshow", onPageShow);
    };
  }, []);

  const signOut = useCallback(async () => {
    signingOutRef.current = true;
    clearAllOnboardingDrafts();
    try {
      // "local" ends this browser's session even when the server cannot be reached,
      // and leaves the traveler's other devices signed in.
      await clientRef.current?.auth.signOut({ scope: "local" });
    } finally {
      loadPage("/");
    }
  }, []);

  const value = useMemo(() => ({ ...state, isAdmin, signOut }), [state, isAdmin, signOut]);

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionValue {
  return useContext(SessionContext);
}
