import type { User } from "@supabase/supabase-js";

/** The slice of the signed-in user that the interface needs. */
export type SessionUser = {
  id: string;
  email: string | null;
  firstName: string | null;
  lastName: string | null;
  /** Set while an email change waits for confirmation from the new address. */
  pendingEmail: string | null;
  /** True once the onboarding questionnaire has been saved. */
  onboardingCompleted: boolean;
};

export type SessionStatus = "loading" | "signed-in" | "signed-out";

function text(value: unknown): string | null {
  return typeof value === "string" && value.trim() !== "" ? value.trim() : null;
}

function firstWord(value: string | null): string | null {
  return value ? (value.split(/\s+/)[0] ?? null) : null;
}

/** Maps a Supabase auth user to `SessionUser`, reading the first name from user metadata. */
export function toSessionUser(user: User): SessionUser {
  const meta: Record<string, unknown> = user.user_metadata ?? {};
  const firstName =
    text(meta.first_name) ??
    text(meta.given_name) ??
    firstWord(text(meta.full_name)) ??
    firstWord(text(meta.name));

  return {
    id: user.id,
    email: user.email ?? null,
    firstName,
    lastName: text(meta.last_name) ?? text(meta.family_name),
    pendingEmail: text(user.new_email),
    onboardingCompleted: meta.onboarding_completed === true,
  };
}

/** False while `.env.local` still holds the placeholder Supabase values. */
export function isSupabaseConfigured(): boolean {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
  if (!url || !key || key.startsWith("your-")) return false;
  try {
    return !new URL(url).hostname.startsWith("your-");
  } catch {
    return false;
  }
}
