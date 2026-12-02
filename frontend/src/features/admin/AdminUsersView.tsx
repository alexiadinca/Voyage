"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { Container } from "@/components/layout/Container";
import { Button, ButtonLink } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { InterestScoresCard, TravelStyleCard } from "@/features/onboarding/ProfileSummary";
import {
  AdminApiError,
  deleteAdminUser,
  fetchAdminUserDetail,
  fetchAdminUsers,
  updateUserAdminStatus,
} from "@/lib/admin/api";
import { withNext } from "@/lib/auth/redirect";
import { getAccessToken } from "@/lib/profile/api";
import { useSession } from "@/lib/session/SessionProvider";
import type { AdminUserDetail, AdminUserSummary } from "@/types/admin";

type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; users: AdminUserSummary[] };

type DetailState =
  | { status: "idle" }
  | { status: "loading"; userId: string }
  | { status: "error"; userId: string; message: string }
  | { status: "ready"; detail: AdminUserDetail };

type Feedback = { tone: "success" | "error"; message: string } | null;

function formatDate(iso: string | null): string {
  if (!iso) return "Not available";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export function AdminUsersView() {
  const router = useRouter();
  const session = useSession();

  const [loadState, setLoadState] = useState<LoadState>({ status: "loading" });
  const [detailState, setDetailState] = useState<DetailState>({ status: "idle" });
  const [feedback, setFeedback] = useState<Feedback>(null);
  const [pendingUserId, setPendingUserId] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<AdminUserSummary | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    if (session.status === "signed-out") {
      router.replace(withNext("/login", "/admin/users"));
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
          router.replace(withNext("/login", "/admin/users"));
          return;
        }
        const data = await fetchAdminUsers(token);
        if (!cancelled) setLoadState({ status: "ready", users: data.users });
      } catch (err) {
        if (cancelled) return;
        if (err instanceof AdminApiError && err.status === 401) {
          router.replace(withNext("/login", "/admin/users"));
          return;
        }
        if (err instanceof AdminApiError && err.status === 403) {
          router.replace("/dashboard");
          return;
        }
        setLoadState({
          status: "error",
          message: err instanceof Error ? err.message : "Could not load users.",
        });
      }
    }

    void run();
    return () => {
      cancelled = true;
    };
  }, [session.status, reloadKey, router]);

  useEffect(() => {
    if (!deleteTarget) return;
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape" && !deleting) {
        setDeleteTarget(null);
      }
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [deleteTarget, deleting]);

  const handleRetry = useCallback(() => {
    setLoadState({ status: "loading" });
    setReloadKey((prev) => prev + 1);
  }, []);

  async function handleInspectUser(userId: string) {
    setDetailState({ status: "loading", userId });
    try {
      const token = await getAccessToken();
      if (!token) {
        router.replace(withNext("/login", "/admin/users"));
        return;
      }
      const detail = await fetchAdminUserDetail(token, userId);
      setDetailState({ status: "ready", detail });
    } catch (err) {
      if (err instanceof AdminApiError && err.status === 401) {
        router.replace(withNext("/login", "/admin/users"));
        return;
      }
      if (err instanceof AdminApiError && err.status === 403) {
        router.replace("/dashboard");
        return;
      }
      setDetailState({
        status: "error",
        userId,
        message: err instanceof Error ? err.message : "Could not load user profile.",
      });
    }
  }

  async function handleToggleAdmin(user: AdminUserSummary) {
    setFeedback(null);
    setPendingUserId(user.user_id);
    const nextAdmin = !user.is_admin;
    try {
      const token = await getAccessToken();
      if (!token) {
        router.replace(withNext("/login", "/admin/users"));
        return;
      }
      const updated = await updateUserAdminStatus(token, user.user_id, nextAdmin);
      setLoadState((prev) =>
        prev.status === "ready"
          ? {
              status: "ready",
              users: prev.users.map((row) =>
                row.user_id === user.user_id ? { ...row, is_admin: updated.is_admin } : row,
              ),
            }
          : prev,
      );
      setDetailState((prev) =>
        prev.status === "ready" && prev.detail.user_id === user.user_id
          ? { ...prev, detail: { ...prev.detail, is_admin: updated.is_admin } }
          : prev,
      );
      setFeedback({
        tone: "success",
        message: updated.is_admin
          ? `Granted admin rights to ${user.email}.`
          : `Removed admin rights from ${user.email}.`,
      });
    } catch (err) {
      if (err instanceof AdminApiError && err.status === 401) {
        router.replace(withNext("/login", "/admin/users"));
        return;
      }
      if (err instanceof AdminApiError && err.status === 403) {
        router.replace("/dashboard");
        return;
      }
      setFeedback({
        tone: "error",
        message: err instanceof Error ? err.message : "Could not update admin rights.",
      });
    } finally {
      setPendingUserId(null);
    }
  }

  async function handleConfirmDelete() {
    if (!deleteTarget) return;
    setFeedback(null);
    setDeleting(true);
    try {
      const token = await getAccessToken();
      if (!token) {
        router.replace(withNext("/login", "/admin/users"));
        return;
      }
      await deleteAdminUser(token, deleteTarget.user_id);
      const removedEmail = deleteTarget.email;
      const removedId = deleteTarget.user_id;
      setLoadState((prev) =>
        prev.status === "ready"
          ? {
              status: "ready",
              users: prev.users.filter((row) => row.user_id !== removedId),
            }
          : prev,
      );
      setDetailState((prev) =>
        prev.status === "ready" && prev.detail.user_id === removedId ? { status: "idle" } : prev,
      );
      setDeleteTarget(null);
      setFeedback({
        tone: "success",
        message: `Deleted account ${removedEmail}.`,
      });
    } catch (err) {
      if (err instanceof AdminApiError && err.status === 401) {
        router.replace(withNext("/login", "/admin/users"));
        return;
      }
      if (err instanceof AdminApiError && err.status === 403) {
        router.replace("/dashboard");
        return;
      }
      setFeedback({
        tone: "error",
        message: err instanceof Error ? err.message : "Could not delete account.",
      });
      setDeleteTarget(null);
    } finally {
      setDeleting(false);
    }
  }

  if (session.status === "loading") {
    return (
      <Container className="py-12 sm:py-16">
        <p role="status" className="text-ink/75 text-base">
          Loading admin panel…
        </p>
      </Container>
    );
  }

  if (session.status === "signed-out" || !session.user) return null;

  if (loadState.status === "loading") {
    return (
      <Container className="py-12 sm:py-16">
        <p role="status" className="text-ink/75 text-base">
          Loading admin panel…
        </p>
      </Container>
    );
  }

  if (loadState.status === "error") {
    return (
      <Container className="py-12 sm:py-16">
        <div className="rounded-card border-ink/12 bg-ivory shadow-soft mx-auto flex max-w-2xl flex-col gap-4 border p-8">
          <StatusMessage tone="error">{loadState.message}</StatusMessage>
          <div>
            <Button variant="primary" onClick={handleRetry}>
              Try again
            </Button>
          </div>
        </div>
      </Container>
    );
  }

  const currentUserId = session.user.id;
  const { users } = loadState;

  return (
    <Container className="py-12 sm:py-16">
      <div className="mx-auto flex max-w-6xl flex-col gap-8">
        <header className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
          <div className="flex flex-col gap-2">
            <p className="text-lagoon text-sm font-semibold">Admin panel</p>
            <h1 className="text-ink font-serif text-[2rem] leading-tight tracking-tight sm:text-[2.5rem]">
              Users
            </h1>
            <p className="text-ink/80 max-w-[var(--container-prose)] text-base">
              Review registered travelers, inspect travel profiles, manage admin access, and remove
              non-admin accounts.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <ButtonLink href="/admin" variant="secondary" size="md">
              Admin dashboard
            </ButtonLink>
            <ButtonLink href="/admin/destinations" variant="secondary" size="md">
              See cities
            </ButtonLink>
          </div>
        </header>

        {feedback && <StatusMessage tone={feedback.tone}>{feedback.message}</StatusMessage>}

        <section
          aria-label="Registered users"
          className="rounded-card border-ink/12 bg-ivory shadow-soft overflow-hidden border"
        >
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead className="border-ink/12 bg-sky/20 text-ink border-b">
                <tr>
                  <th scope="col" className="px-4 py-3 font-semibold">
                    Email
                  </th>
                  <th scope="col" className="px-4 py-3 font-semibold">
                    Signed up
                  </th>
                  <th scope="col" className="px-4 py-3 font-semibold">
                    Email verified
                  </th>
                  <th scope="col" className="px-4 py-3 font-semibold">
                    Questionnaire
                  </th>
                  <th scope="col" className="px-4 py-3 font-semibold">
                    Role
                  </th>
                  <th scope="col" className="px-4 py-3 text-right font-semibold">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody className="divide-ink/10 divide-y">
                {users.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="text-ink/75 px-4 py-8 text-center">
                      No accounts found.
                    </td>
                  </tr>
                ) : (
                  users.map((row) => {
                    const isSelf = row.user_id === currentUserId;
                    const busy = pendingUserId === row.user_id;
                    return (
                      <tr key={row.user_id} className="hover:bg-sky/10">
                        <td className="text-ink px-4 py-3 font-medium">
                          <span>{row.email || "No email"}</span>
                          {isSelf && (
                            <span className="rounded-control bg-sky/40 text-ink ml-2 px-2 py-0.5 text-xs font-semibold">
                              You
                            </span>
                          )}
                        </td>
                        <td className="text-ink/80 px-4 py-3 whitespace-nowrap">
                          {formatDate(row.created_at)}
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          <span
                            className={
                              row.email_verified
                                ? "rounded-control bg-sage/60 text-ink inline-block px-2.5 py-0.5 text-xs font-semibold"
                                : "rounded-control bg-apricot/60 text-ink inline-block px-2.5 py-0.5 text-xs font-semibold"
                            }
                          >
                            {row.email_verified ? "Verified" : "Unverified"}
                          </span>
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          <span
                            className={
                              row.onboarding_completed
                                ? "rounded-control bg-sage/60 text-ink inline-block px-2.5 py-0.5 text-xs font-semibold"
                                : "rounded-control bg-sky/30 text-ink inline-block px-2.5 py-0.5 text-xs font-semibold"
                            }
                          >
                            {row.onboarding_completed ? "Completed" : "Not completed"}
                          </span>
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          <span
                            className={
                              row.is_admin
                                ? "rounded-control bg-lagoon text-ivory inline-block px-2.5 py-0.5 text-xs font-semibold"
                                : "rounded-control border-ink/20 text-ink inline-block border px-2.5 py-0.5 text-xs font-semibold"
                            }
                          >
                            {row.is_admin ? "Admin" : "User"}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-right whitespace-nowrap">
                          <div className="flex justify-end gap-2">
                            <Button
                              variant="secondary"
                              size="md"
                              onClick={() => void handleInspectUser(row.user_id)}
                            >
                              View
                            </Button>
                            <Button
                              variant="secondary"
                              size="md"
                              disabled={busy || (isSelf && row.is_admin)}
                              onClick={() => void handleToggleAdmin(row)}
                            >
                              {row.is_admin ? "Remove admin" : "Make admin"}
                            </Button>
                            <Button
                              variant="secondary"
                              size="md"
                              className="bg-blush text-ink hover:bg-blush/80 active:bg-blush/70"
                              disabled={busy || row.is_admin || isSelf}
                              onClick={() => setDeleteTarget(row)}
                            >
                              Delete
                            </Button>
                          </div>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </section>

        {detailState.status !== "idle" && (
          <section
            aria-label="Selected user profile"
            className="rounded-card border-ink/12 bg-ivory shadow-soft flex flex-col gap-6 border p-6"
          >
            {detailState.status === "loading" && (
              <p role="status" className="text-ink/75 text-sm">
                Loading traveler profile…
              </p>
            )}

            {detailState.status === "error" && (
              <StatusMessage tone="error">{detailState.message}</StatusMessage>
            )}

            {detailState.status === "ready" && (
              <>
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div className="flex flex-col gap-1">
                    <h2 className="text-ink font-serif text-2xl">
                      {detailState.detail.email || "Traveler profile"}
                    </h2>
                    <p className="text-ink/75 text-sm">
                      Signed up {formatDate(detailState.detail.created_at)}
                      {detailState.detail.questionnaire_version !== null &&
                        ` · Questionnaire v${detailState.detail.questionnaire_version}`}
                      {detailState.detail.completed_at &&
                        ` · Completed ${formatDate(detailState.detail.completed_at)}`}
                    </p>
                  </div>
                  <Button
                    variant="secondary"
                    size="md"
                    onClick={() => setDetailState({ status: "idle" })}
                  >
                    Close
                  </Button>
                </div>

                {detailState.detail.onboarding_completed &&
                detailState.detail.interest_scores &&
                detailState.detail.travel_preferences ? (
                  <div className="grid gap-6 lg:grid-cols-2">
                    <InterestScoresCard
                      scores={detailState.detail.interest_scores}
                      headingAs="h3"
                    />
                    <TravelStyleCard
                      preferences={detailState.detail.travel_preferences}
                      headingAs="h3"
                    />
                  </div>
                ) : (
                  <div className="rounded-control border-ink/12 bg-sky/15 border p-6">
                    <h3 className="text-ink text-base font-semibold">
                      Questionnaire not completed
                    </h3>
                    <p className="text-ink/80 mt-1 text-sm">
                      This user has not completed the onboarding travel questionnaire yet, so no
                      interest scores or travel preferences are available.
                    </p>
                  </div>
                )}
              </>
            )}
          </section>
        )}
      </div>

      {deleteTarget && (
        <div className="bg-ink/50 fixed inset-0 z-50 flex items-center justify-center p-4">
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="delete-user-dialog-title"
            className="rounded-card border-ink/15 bg-ivory shadow-float flex w-full max-w-md flex-col gap-4 border p-6"
          >
            <h2 id="delete-user-dialog-title" className="text-ink font-serif text-2xl">
              Delete account
            </h2>
            <p className="text-ink/85 text-sm leading-relaxed">
              Are you sure you want to permanently delete{" "}
              <span className="text-ink font-semibold">{deleteTarget.email}</span>? Deleting this
              account removes the user&apos;s profile, questionnaire answers, and trips, and the
              user&apos;s future city ratings and place labels will be removed as well.
            </p>
            <div className="flex justify-end gap-3 pt-2">
              <Button
                variant="secondary"
                size="md"
                disabled={deleting}
                onClick={() => setDeleteTarget(null)}
              >
                Cancel
              </Button>
              <Button
                variant="primary"
                size="md"
                className="bg-blush text-ink hover:bg-blush/80 active:bg-blush/70"
                disabled={deleting}
                onClick={() => void handleConfirmDelete()}
              >
                {deleting ? "Deleting…" : "Confirm delete"}
              </Button>
            </div>
          </div>
        </div>
      )}
    </Container>
  );
}
