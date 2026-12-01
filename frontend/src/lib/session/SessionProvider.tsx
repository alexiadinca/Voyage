"use client";

import type { SupabaseClient } from "@supabase/supabase-js";
import { useRouter } from "next/navigation";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { clearAllOnboardingDrafts } from "@/lib/profile/draft-storage";
import { createClient } from "@/lib/supabase/client";

import {
  isSupabaseConfigured,
  toSessionUser,
  type SessionStatus,
  type SessionUser,
} from "./session-user";

type SessionValue = {
  status: SessionStatus;
  user: SessionUser | null;
  signOut: () => Promise<void>;
};

const SIGNED_OUT = { status: "signed-out", user: null } as const;

const SessionContext = createContext<SessionValue>({
  ...SIGNED_OUT,
  signOut: async () => {},
});

/** Exposes the Supabase auth session to the app shell. Signed out when Supabase is not configured. */
export function SessionProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const clientRef = useRef<SupabaseClient | null>(null);
  const [state, setState] = useState<{ status: SessionStatus; user: SessionUser | null }>(() =>
    isSupabaseConfigured() ? { status: "loading", user: null } : SIGNED_OUT,
  );

  useEffect(() => {
    if (!isSupabaseConfigured()) return;

    const supabase = createClient();
    clientRef.current = supabase;

    // Fires INITIAL_SESSION right away, then on every sign-in, sign-out and token refresh.
    const { data } = supabase.auth.onAuthStateChange((_event, session) => {
      setState(
        session?.user ? { status: "signed-in", user: toSessionUser(session.user) } : SIGNED_OUT,
      );
    });

    return () => data.subscription.unsubscribe();
  }, []);

  const signOut = useCallback(async () => {
    clearAllOnboardingDrafts();
    await clientRef.current?.auth.signOut();
    setState(SIGNED_OUT);
    router.push("/");
    router.refresh();
  }, [router]);

  const value = useMemo(() => ({ ...state, signOut }), [state, signOut]);

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionValue {
  return useContext(SessionContext);
}
