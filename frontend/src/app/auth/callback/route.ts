import type { EmailOtpType } from "@supabase/supabase-js";
import { NextResponse, type NextRequest } from "next/server";

import { postAuthPath, safeNextPath } from "@/lib/auth/redirect";
import { triggerWelcomeEmail } from "@/lib/auth/welcome-email";
import { createClient } from "@/lib/supabase/server";

/**
 * Target of the link in Supabase confirmation emails.
 * Accepts both link styles Supabase can send:
 *  - `?code=` (default PKCE flow), exchanged for a session;
 *  - `?token_hash=&type=` (custom email templates), verified directly.
 * On success the traveler is signed in and sent on (onboarding first if needed).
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
  let accessToken: string | null = null;
  if (code) {
    const result = await supabase.auth.exchangeCodeForSession(code);
    error = result.error;
    accessToken = result.data.session?.access_token ?? null;
  } else if (tokenHash && type) {
    const result = await supabase.auth.verifyOtp({ token_hash: tokenHash, type });
    error = result.error;
    accessToken = result.data.session?.access_token ?? null;
  }

  if (error) {
    const login = new URL("/login", origin);
    login.searchParams.set("error", error.code ?? "link_invalid");
    if (next) login.searchParams.set("next", next);
    return NextResponse.redirect(login);
  }

  const { data } = await supabase.auth.getUser();
  if (type !== "recovery" && accessToken && data.user?.email_confirmed_at) {
    await triggerWelcomeEmail(accessToken);
  }

  const onboardingCompleted = data.user?.user_metadata?.onboarding_completed === true;
  const target = postAuthPath({ onboardingCompleted, next });

  return NextResponse.redirect(new URL(target, origin));
}
