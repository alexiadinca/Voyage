"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { PasswordField } from "@/components/ui/TextField";
import { authErrorMessage } from "@/lib/auth/errors";
import { postAuthPath } from "@/lib/auth/redirect";
import { readSelectedFlow } from "@/lib/selected-flow";
import { useSession } from "@/lib/session/SessionProvider";
import { createClient } from "@/lib/supabase/client";

import { authLinkStyles } from "./AuthLayout";
import { PASSWORD_MIN_LENGTH, validateNewPassword } from "./validation";

type FieldErrors = { password?: string; confirmation?: string };

/**
 * Opened from the reset email. The link has already signed the traveler in on the
 * `/auth/callback` route, so without a session the link was missing, used or expired.
 */
export function ResetPasswordForm() {
  const router = useRouter();
  const session = useSession();

  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  if (session.status === "loading") return null;

  if (session.status === "signed-out") {
    return (
      <div className="flex flex-col gap-5">
        <StatusMessage tone="error">
          This reset link has expired or was already used. Request a new one to continue.
        </StatusMessage>
        <p className="text-center text-[0.9375rem]">
          <Link href="/forgot-password" className={authLinkStyles}>
            Request a new link
          </Link>
        </p>
      </div>
    );
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const errors: FieldErrors = {
      password: validateNewPassword(password),
      confirmation: confirmation === password ? undefined : "The passwords do not match.",
    };
    setFieldErrors(errors);
    setFormError(null);
    if (errors.password || errors.confirmation) return;

    setPending(true);
    const { data, error } = await createClient().auth.updateUser({ password });
    if (error) {
      setPending(false);
      setFormError(authErrorMessage(error));
      return;
    }

    const onboardingCompleted = data.user?.user_metadata?.onboarding_completed === true;
    router.replace(postAuthPath({ onboardingCompleted, flow: readSelectedFlow() }));
    router.refresh();
  }

  return (
    <form noValidate onSubmit={onSubmit} className="flex flex-col gap-5">
      {formError && <StatusMessage tone="error">{formError}</StatusMessage>}

      <PasswordField
        label="New password"
        name="password"
        autoComplete="new-password"
        value={password}
        onChange={(event) => setPassword(event.target.value)}
        hint={`At least ${PASSWORD_MIN_LENGTH} characters, with letters and numbers.`}
        error={fieldErrors.password}
        required
      />
      <PasswordField
        label="Confirm new password"
        name="confirmation"
        autoComplete="new-password"
        value={confirmation}
        onChange={(event) => setConfirmation(event.target.value)}
        error={fieldErrors.confirmation}
        required
      />

      <Button type="submit" size="lg" fullWidth disabled={pending}>
        {pending ? "Saving…" : "Save new password"}
      </Button>
    </form>
  );
}
