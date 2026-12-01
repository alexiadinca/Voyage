"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Container } from "@/components/layout/Container";
import { Button } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { withNext } from "@/lib/auth/redirect";
import { fetchUserProfile, getAccessToken, ProfileApiError } from "@/lib/profile/api";
import { useSession } from "@/lib/session/SessionProvider";
import type { UserProfile } from "@/types/profile";

import { ProfileSummary } from "../onboarding/ProfileSummary";

export function ProfileView() {
  const router = useRouter();
  const session = useSession();

  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    if (session.status === "signed-out") {
      router.replace(withNext("/login", "/profile"));
    }
  }, [session.status, router]);

  useEffect(() => {
    if (session.status !== "signed-in") return;
    let cancelled = false;

    async function run() {
      try {
        const token = await getAccessToken();
        if (cancelled) return;
        if (!token) {
          router.replace(withNext("/login", "/profile"));
          return;
        }
        const data = await fetchUserProfile(token);
        if (cancelled) return;
        if (!data.onboarding_completed) {
          router.replace("/onboarding?next=%2Fprofile");
          return;
        }
        setProfile(data);
        setError(null);
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ProfileApiError && err.status === 401) {
          router.replace(withNext("/login", "/profile"));
          return;
        }
        setError(err instanceof Error ? err.message : "Could not load your profile.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void run();
    return () => {
      cancelled = true;
    };
  }, [session.status, reloadKey, router]);

  function handleRetry() {
    setLoading(true);
    setError(null);
    setReloadKey((prev) => prev + 1);
  }

  if (session.status === "loading" || (session.status === "signed-in" && loading)) {
    return (
      <Container className="py-12 sm:py-16">
        <p role="status" className="text-ink/75 text-base">
          Loading your travel profile…
        </p>
      </Container>
    );
  }

  if (session.status === "signed-out") return null;

  if (error || !profile) {
    return (
      <Container className="py-12 sm:py-16">
        <div className="rounded-card border-ink/12 bg-ivory shadow-soft mx-auto flex max-w-2xl flex-col gap-4 border p-8">
          <StatusMessage tone="error">{error ?? "Could not load your profile."}</StatusMessage>
          <div>
            <Button variant="primary" onClick={handleRetry}>
              Try again
            </Button>
          </div>
        </div>
      </Container>
    );
  }

  return (
    <Container className="py-12 sm:py-16">
      <div className="mx-auto flex max-w-4xl flex-col gap-8">
        <div className="rounded-card border-ink/12 bg-sky/20 border px-6 py-4">
          <p className="text-ink/75 text-sm">Signed in as</p>
          <p className="text-ink text-base font-semibold">
            {session.user?.firstName ? `${session.user.firstName} · ` : ""}
            {session.user?.email}
          </p>
        </div>

        <ProfileSummary
          profile={profile}
          primaryHref="/dashboard"
          primaryLabel="Back to dashboard"
          editHref="/onboarding?mode=edit&next=%2Fprofile"
        />
      </div>
    </Container>
  );
}
