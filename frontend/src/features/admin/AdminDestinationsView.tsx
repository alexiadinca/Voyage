"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Container } from "@/components/layout/Container";
import { Button, ButtonLink } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { withNext } from "@/lib/auth/redirect";
import { fetchUserProfile, getAccessToken, ProfileApiError } from "@/lib/profile/api";
import { useSession } from "@/lib/session/SessionProvider";

type GateState = { status: "loading" } | { status: "error"; message: string } | { status: "ready" };

export function AdminDestinationsView() {
  const router = useRouter();
  const session = useSession();
  const [gateState, setGateState] = useState<GateState>({ status: "loading" });
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    if (session.status === "signed-out") {
      router.replace(withNext("/login", "/admin/destinations"));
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
          router.replace(withNext("/login", "/admin/destinations"));
          return;
        }
        const profile = await fetchUserProfile(token);
        if (cancelled) return;
        if (profile.is_admin !== true) {
          router.replace("/dashboard");
          return;
        }
        setGateState({ status: "ready" });
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ProfileApiError && err.status === 401) {
          router.replace(withNext("/login", "/admin/destinations"));
          return;
        }
        setGateState({
          status: "error",
          message: err instanceof Error ? err.message : "Could not verify admin access.",
        });
      }
    }

    void run();
    return () => {
      cancelled = true;
    };
  }, [session.status, reloadKey, router]);

  if (
    session.status === "loading" ||
    (session.status === "signed-in" && gateState.status === "loading")
  ) {
    return (
      <Container className="py-12 sm:py-16">
        <p role="status" className="text-ink/75 text-base">
          Loading destination review…
        </p>
      </Container>
    );
  }

  if (session.status === "signed-out" || !session.user) return null;

  if (gateState.status === "error") {
    return (
      <Container className="py-12 sm:py-16">
        <div className="rounded-card border-ink/12 bg-ivory shadow-soft mx-auto flex max-w-2xl flex-col gap-4 border p-8">
          <StatusMessage tone="error">{gateState.message}</StatusMessage>
          <div>
            <Button
              variant="primary"
              onClick={() => {
                setGateState({ status: "loading" });
                setReloadKey((prev) => prev + 1);
              }}
            >
              Try again
            </Button>
          </div>
        </div>
      </Container>
    );
  }

  return (
    <Container className="py-12 sm:py-16">
      <div className="mx-auto flex max-w-4xl flex-col gap-6">
        <header className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
          <div className="flex flex-col gap-2">
            <p className="text-lagoon text-sm font-semibold">Admin panel</p>
            <h1 className="text-ink font-serif text-[2rem] leading-tight tracking-tight sm:text-[2.5rem]">
              Destination scores
            </h1>
            <p className="text-ink/80 max-w-[var(--container-prose)] text-base">
              Destination score review and editing will be connected here in the next ticket.
            </p>
          </div>
          <ButtonLink href="/admin/users" variant="secondary" size="md">
            Back to users
          </ButtonLink>
        </header>

        <section className="rounded-card border-ink/12 bg-sky/15 shadow-soft border p-8">
          <h2 className="text-ink text-lg font-semibold">Coming soon</h2>
          <p className="text-ink/80 mt-2 text-sm">
            This placeholder reserves the admin-only entry point for reviewing destination feature
            scores across all 35 Voyage destinations.
          </p>
        </section>
      </div>
    </Container>
  );
}
