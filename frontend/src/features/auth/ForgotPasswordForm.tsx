"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { TextField } from "@/components/ui/TextField";
import { authErrorMessage } from "@/lib/auth/errors";
import { emailCallbackUrl } from "@/lib/auth/redirect";
import { isSupabaseConfigured } from "@/lib/session/session-user";
import { createClient } from "@/lib/supabase/client";

import { authLinkStyles } from "./AuthLayout";
import { validateEmail } from "./validation";

type ForgotPasswordFormProps = {
  /** Error code from a failed reset link (`/forgot-password?error=`). */
  linkError: string | null;
};

type AuthFailure = { code?: string; status?: number };

/**
 * Only failures that say nothing about the account are shown. Any other answer from
 * Supabase gets the same neutral message, so the form cannot reveal which emails exist.
 */
function isGeneralFailure(error: AuthFailure): boolean {
  return error.status === 0 || error.code?.startsWith("over_") === true;
}

export function ForgotPasswordForm({ linkError }: ForgotPasswordFormProps) {
  const configured = isSupabaseConfigured();

  const [email, setEmail] = useState("");
  const [fieldError, setFieldError] = useState<string | undefined>();
  const [formError, setFormError] = useState<string | null>(
    linkError ? authErrorMessage({ code: linkError }) : null,
  );
  const [pending, setPending] = useState(false);
  const [sentTo, setSentTo] = useState<string | null>(null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const error = validateEmail(email);
    setFieldError(error);
    setFormError(null);
    if (error) return;

    setPending(true);
    const address = email.trim();
    const { error: authError } = await createClient().auth.resetPasswordForEmail(address, {
      redirectTo: emailCallbackUrl(window.location.origin, null),
    });
    setPending(false);

    if (authError && isGeneralFailure(authError)) {
      setFormError(authErrorMessage(authError));
      return;
    }
    setSentTo(address);
  }

  return (
    <form noValidate onSubmit={onSubmit} className="flex flex-col gap-5">
      {!configured && (
        <StatusMessage tone="info">
          Password reset is not set up in this environment. Add the Supabase URL and anon key to{" "}
          <code>frontend/.env.local</code>.
        </StatusMessage>
      )}
      {formError && <StatusMessage tone="error">{formError}</StatusMessage>}
      {sentTo && (
        <StatusMessage tone="success" label="Check your email">
          If an account exists for {sentTo}, we sent a link to choose a new password. It can take a
          few minutes to arrive.
        </StatusMessage>
      )}

      <TextField
        label="Email"
        type="email"
        name="email"
        autoComplete="email"
        inputMode="email"
        value={email}
        onChange={(event) => setEmail(event.target.value)}
        error={fieldError}
        required
      />

      <Button type="submit" size="lg" fullWidth disabled={pending || !configured}>
        {pending ? "Sending…" : sentTo ? "Send the link again" : "Send reset link"}
      </Button>

      <p className="text-ink/80 text-center text-[0.9375rem]">
        <Link href="/login" className={authLinkStyles}>
          Back to log in
        </Link>
      </p>
    </form>
  );
}
