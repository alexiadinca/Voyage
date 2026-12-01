"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { PasswordField, TextField } from "@/components/ui/TextField";
import { authErrorMessage } from "@/lib/auth/errors";
import { postAuthPath, withNext } from "@/lib/auth/redirect";
import { readSelectedFlow } from "@/lib/selected-flow";
import { useSession } from "@/lib/session/SessionProvider";
import { isSupabaseConfigured } from "@/lib/session/session-user";
import { createClient } from "@/lib/supabase/client";

import { authLinkStyles } from "./AuthLayout";
import { ResendConfirmation } from "./ResendConfirmation";
import { validateEmail, validateRequired } from "./validation";

type LoginFormProps = {
  /** Page to continue to after signing in (already checked to be same-site). */
  next: string | null;
  /** Error code from a failed email confirmation link (`/login?error=`). */
  linkError: string | null;
};

type FieldErrors = { email?: string; password?: string };

export function LoginForm({ next, linkError }: LoginFormProps) {
  const router = useRouter();
  const session = useSession();
  const configured = isSupabaseConfigured();
  const redirected = useRef(false);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(
    linkError ? authErrorMessage({ code: linkError }) : null,
  );
  const [unconfirmedEmail, setUnconfirmedEmail] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  function continueAs(onboardingCompleted: boolean) {
    if (redirected.current) return;
    redirected.current = true;
    router.replace(postAuthPath({ onboardingCompleted, next, flow: readSelectedFlow() }));
    router.refresh();
  }

  // Already signed in (for example, opened /login in a second tab): move on.
  useEffect(() => {
    if (session.status === "signed-in" && session.user) {
      continueAs(session.user.onboardingCompleted);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- run when the session changes only
  }, [session.status, session.user]);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const errors: FieldErrors = {
      email: validateEmail(email),
      password: validateRequired(password, "Enter your password."),
    };
    setFieldErrors(errors);
    setFormError(null);
    setUnconfirmedEmail(null);
    if (errors.email || errors.password) return;

    setPending(true);
    const { data, error } = await createClient().auth.signInWithPassword({
      email: email.trim(),
      password,
    });

    if (error) {
      setPending(false);
      setFormError(authErrorMessage(error));
      if (error.code === "email_not_confirmed") setUnconfirmedEmail(email.trim());
      return;
    }

    continueAs(data.user?.user_metadata?.onboarding_completed === true);
  }

  return (
    <form noValidate onSubmit={onSubmit} className="flex flex-col gap-5">
      {!configured && (
        <StatusMessage tone="info">
          Sign-in is not set up in this environment. Add the Supabase URL and anon key to{" "}
          <code>frontend/.env.local</code>.
        </StatusMessage>
      )}
      {formError && <StatusMessage tone="error">{formError}</StatusMessage>}
      {unconfirmedEmail && <ResendConfirmation email={unconfirmedEmail} next={next} />}

      <TextField
        label="Email"
        type="email"
        name="email"
        autoComplete="email"
        inputMode="email"
        value={email}
        onChange={(event) => setEmail(event.target.value)}
        error={fieldErrors.email}
        required
      />
      <PasswordField
        label="Password"
        name="password"
        autoComplete="current-password"
        value={password}
        onChange={(event) => setPassword(event.target.value)}
        error={fieldErrors.password}
        required
      />
      <p className="-mt-2 text-[0.9375rem]">
        <Link href="/forgot-password" className={authLinkStyles}>
          Forgot password?
        </Link>
      </p>

      <Button type="submit" size="lg" fullWidth disabled={pending || !configured}>
        {pending ? "Logging in…" : "Log in"}
      </Button>

      <p className="text-ink/80 text-center text-[0.9375rem]">
        New to Voyage?{" "}
        <Link href={withNext("/register", next)} className={authLinkStyles}>
          Create an account
        </Link>
      </p>
    </form>
  );
}
