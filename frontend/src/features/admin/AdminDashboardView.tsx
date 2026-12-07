"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Container } from "@/components/layout/Container";
import { Button } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { withNext } from "@/lib/auth/redirect";
import { fetchUserProfile, getAccessToken, ProfileApiError } from "@/lib/profile/api";
import { useSession } from "@/lib/session/SessionProvider";

type GateState = { status: "loading" } | { status: "error"; message: string } | { status: "ready" };

export function AdminDashboardView() {
  const router = useRouter();
  const session = useSession();
  const [gateState, setGateState] = useState<GateState>({ status: "loading" });
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    if (session.status === "signed-out") {
      router.replace(withNext("/login", "/admin"));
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
          router.replace(withNext("/login", "/admin"));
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
          router.replace(withNext("/login", "/admin"));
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
          Loading admin dashboard…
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
      <div className="mx-auto flex max-w-5xl flex-col gap-10">
        <header className="flex flex-col items-center gap-2 text-center">
          <h1 className="text-ink font-serif text-[2rem] leading-tight tracking-tight sm:text-[2.5rem]">
            Admin dashboard
          </h1>
        </header>

        <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-3">
          <Link
            href="/admin/users"
            className="rounded-card border-ink/15 bg-ivory hover:bg-sky/15 hover:border-lagoon/50 shadow-soft focus-visible:outline-ink flex min-h-36 flex-col justify-between border p-6 transition-colors focus-visible:outline-2 focus-visible:outline-offset-2"
          >
            <h2 className="text-ink text-lg font-semibold">Manage user roles and see answers</h2>
            <p className="text-ink/75 mt-2 text-sm">
              Inspect travel profiles, update admin rights, and delete non-admin accounts.
            </p>
          </Link>
          <Link
            href="/admin/destinations"
            className="rounded-card border-ink/15 bg-ivory hover:bg-sky/15 hover:border-lagoon/50 shadow-soft focus-visible:outline-ink flex min-h-36 flex-col justify-between border p-6 transition-colors focus-visible:outline-2 focus-visible:outline-offset-2"
          >
            <h2 className="text-ink text-lg font-semibold">Destination scores &amp; cost review</h2>
            <p className="text-ink/75 mt-2 text-sm">
              Inspect and adjust destination interest scores, crowding index, and daily cost inputs.
            </p>
          </Link>
        </div>
      </div>
    </Container>
  );
}
