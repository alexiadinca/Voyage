import type { EmailOtpType } from "@supabase/supabase-js";
import { NextResponse, type NextRequest } from "next/server";

import {
  emailLinkTarget,
  linkFailurePath,
  linkSuccessPath,
  safeNextPath,
} from "@/lib/auth/redirect";
import { createClient } from "@/lib/supabase/server";

/**
 * Target of the link in Supabase confirmation emails.
 * Accepts both link styles Supabase can send:
 *  - `?code=` (default PKCE flow), exchanged for a session;
 *  - `?token_hash=&type=` (custom email templates), verified directly.
 * On success the traveler is signed in and sent on: onboarding first if needed, a password reset
 * link (`type=recovery`) to the set-new-password page, and an email-change link
 * (`intent=email-change`) back to the account page.
 * On failure they land on /login with a message, or on /forgot-password for a reset link.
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
    return NextResponse.redirect(
      new URL(linkFailurePath(type, error.code ?? "link_invalid", next), origin),
    );
  }

  const { data } = await supabase.auth.getUser();
  const onboardingCompleted = data.user?.user_metadata?.onboarding_completed === true;
  const intent = searchParams.get("intent");
  const successTarget =
    intent === "email-change"
      ? emailLinkTarget({ intent, onboardingCompleted, next })
      : linkSuccessPath(type, { onboardingCompleted, next });

  return NextResponse.redirect(new URL(successTarget, origin));
}
