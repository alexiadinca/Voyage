"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type ChangeEvent, type FormEvent } from "react";

import { Button } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { PasswordField, TextField } from "@/components/ui/TextField";
import { authErrorMessage } from "@/lib/auth/errors";
import { emailCallbackUrl, postAuthPath, withNext } from "@/lib/auth/redirect";
import { readSelectedFlow } from "@/lib/selected-flow";
import { isSupabaseConfigured } from "@/lib/session/session-user";
import { createClient } from "@/lib/supabase/client";

import { authLinkStyles } from "./AuthLayout";
import { ResendConfirmation } from "./ResendConfirmation";
import {
  PASSWORD_MIN_LENGTH,
  validateEmail,
  validateNewPassword,
  validateRequired,
} from "./validation";

type Fields = { firstName: string; lastName: string; email: string; password: string };
type FieldErrors = Partial<Record<keyof Fields, string>>;

const EMPTY: Fields = { firstName: "", lastName: "", email: "", password: "" };

function validate(fields: Fields): FieldErrors {
  return {
    firstName: validateRequired(fields.firstName, "Enter your first name."),
    lastName: validateRequired(fields.lastName, "Enter your last name."),
    email: validateEmail(fields.email),
    password: validateNewPassword(fields.password),
  };
}

export function RegisterForm({ next }: { next: string | null }) {
  const router = useRouter();
  const configured = isSupabaseConfigured();

  const [fields, setFields] = useState<Fields>(EMPTY);
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [sentTo, setSentTo] = useState<string | null>(null);

  function update(name: keyof Fields) {
    return (event: ChangeEvent<HTMLInputElement>) =>
      setFields((current) => ({ ...current, [name]: event.target.value }));
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const errors = validate(fields);
    setFieldErrors(errors);
    setFormError(null);
    if (Object.values(errors).some(Boolean)) return;

    setPending(true);
    const email = fields.email.trim();
    const { data, error } = await createClient().auth.signUp({
      email,
      password: fields.password,
      options: {
        // Stored as user_metadata; the header greets the traveler by first_name.
        data: { first_name: fields.firstName.trim(), last_name: fields.lastName.trim() },
        emailRedirectTo: emailCallbackUrl(window.location.origin, next),
      },
    });
    setPending(false);

    if (error) {
      setFormError(authErrorMessage(error));
      return;
    }

    // Email confirmation turned off in Supabase: the traveler is signed in right away.
    if (data.session) {
      router.replace(postAuthPath({ onboardingCompleted: false, next, flow: readSelectedFlow() }));
      router.refresh();
      return;
    }

    setSentTo(email);
  }

  if (sentTo) {
    return <CheckEmail email={sentTo} next={next} onBack={() => setSentTo(null)} />;
  }

  return (
    <form noValidate onSubmit={onSubmit} className="flex flex-col gap-5">
      {!configured && (
        <StatusMessage tone="info">
          Registration is not set up in this environment. Add the Supabase URL and anon key to{" "}
          <code>frontend/.env.local</code>.
        </StatusMessage>
      )}
      {formError && <StatusMessage tone="error">{formError}</StatusMessage>}

      <div className="grid gap-5 sm:grid-cols-2">
        <TextField
          label="First name"
          name="firstName"
          autoComplete="given-name"
          value={fields.firstName}
          onChange={update("firstName")}
          error={fieldErrors.firstName}
          required
        />
        <TextField
          label="Last name"
          name="lastName"
          autoComplete="family-name"
          value={fields.lastName}
          onChange={update("lastName")}
          error={fieldErrors.lastName}
          required
        />
      </div>
      <TextField
        label="Email"
        type="email"
        name="email"
        autoComplete="email"
        inputMode="email"
        value={fields.email}
        onChange={update("email")}
        error={fieldErrors.email}
        required
      />
      <PasswordField
        label="Password"
        name="password"
        autoComplete="new-password"
        value={fields.password}
        onChange={update("password")}
        hint={`At least ${PASSWORD_MIN_LENGTH} characters, with letters and numbers.`}
        error={fieldErrors.password}
        minLength={PASSWORD_MIN_LENGTH}
        required
      />

      <Button type="submit" size="lg" fullWidth disabled={pending || !configured}>
        {pending ? "Creating account…" : "Create account"}
      </Button>

      <p className="text-ink/80 text-center text-[0.9375rem]">
        Already have an account?{" "}
        <Link href={withNext("/login", next)} className={authLinkStyles}>
          Log in
        </Link>
      </p>
    </form>
  );
}

function CheckEmail({
  email,
  next,
  onBack,
}: {
  email: string;
  next: string | null;
  onBack: () => void;
}) {
  return (
    <div className="flex flex-col gap-5">
      <StatusMessage tone="success" label="Almost there">
        We sent a confirmation link to <strong className="font-semibold">{email}</strong>. Open it
        to verify your email and continue to your travel profile.
      </StatusMessage>
      <p className="text-ink/80 text-[0.9375rem]">
        No email after a few minutes? Check your spam folder, or send it again.
      </p>
      <ResendConfirmation email={email} next={next} />
      <button type="button" onClick={onBack} className={`${authLinkStyles} mx-auto min-h-11`}>
        Use a different email
      </button>
    </div>
  );
}
