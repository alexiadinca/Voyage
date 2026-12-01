import type { EmailOtpType } from "@supabase/supabase-js";
import { NextResponse, type NextRequest } from "next/server";

import { emailLinkTarget, safeNextPath } from "@/lib/auth/redirect";
import { createClient } from "@/lib/supabase/server";

/**
 * Target of the link in Supabase confirmation emails.
 * Accepts both link styles Supabase can send:
 *  - `?code=` (default PKCE flow), exchanged for a session;
 *  - `?token_hash=&type=` (custom email templates), verified directly.
 * On success the traveler is signed in and sent on (onboarding first if needed, except for
 * email-change links, which return to the account page).
 * On failure they land on /login with a message.
 */
export async function GET(request: NextRequest) {
  const { searchParams, origin } = request.nextUrl;
  const next = safeNextPath(searchParams.get("next"));
  const code = searchParams.get("code");
  const tokenHash = searchParams.get("token_hash");
  const type = searchParams.get("type") as EmailOtpType | null;

  const supabase = await createClient();

  let error: { code?: string } | null = { code: "flow_state_not_found" };
  if (code) {
    ({ error } = await supabase.auth.exchangeCodeForSession(code));
  } else if (tokenHash && type) {
    ({ error } = await supabase.auth.verifyOtp({ token_hash: tokenHash, type }));
  }

  if (error) {
    const login = new URL("/login", origin);
    login.searchParams.set("error", error.code ?? "link_invalid");
    if (next) login.searchParams.set("next", next);
    return NextResponse.redirect(login);
  }

  const { data } = await supabase.auth.getUser();
  const onboardingCompleted = data.user?.user_metadata?.onboarding_completed === true;
  const target = emailLinkTarget({
    intent: searchParams.get("intent"),
    onboardingCompleted,
    next,
  });

  return NextResponse.redirect(new URL(target, origin));
}
