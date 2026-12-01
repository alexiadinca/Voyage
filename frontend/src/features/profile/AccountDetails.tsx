"use client";

import { useState, type FormEvent, type ReactNode } from "react";

import { Button } from "@/components/ui/Button";
import { StatusMessage, type StatusTone } from "@/components/ui/StatusMessage";
import { PasswordField, TextField } from "@/components/ui/TextField";
import { authErrorMessage } from "@/lib/auth/errors";
import { emailCallbackUrl } from "@/lib/auth/redirect";
import type { SessionUser } from "@/lib/session/session-user";
import { createClient } from "@/lib/supabase/client";

import {
  PASSWORD_MIN_LENGTH,
  validateEmail,
  validateNewPassword,
  validateRequired,
} from "../auth/validation";

type Feedback = { tone: StatusTone; text: ReactNode } | null;

/**
 * Lets the signed-in traveler change their own name, email and password.
 * Every call goes through their own Supabase session, so it can only ever touch their account.
 */
export function AccountDetails({ user }: { user: SessionUser }) {
  return (
    <section aria-labelledby="account-details-heading" className="flex flex-col gap-5">
      <div className="flex flex-col gap-1">
        <h2
          id="account-details-heading"
          className="text-ink font-serif text-[1.625rem] leading-tight tracking-tight sm:text-[1.75rem]"
        >
          Account details
        </h2>
        <p className="text-ink/75 text-[0.9375rem]">Only you can see and change these details.</p>
      </div>

      <div className="rounded-card border-ink/12 bg-ivory shadow-soft divide-ink/10 divide-y border">
        <SettingsRow title="Name" description="Voyage greets you by your first name.">
          <NameForm user={user} />
        </SettingsRow>
        <SettingsRow
          title="Email"
          description="You log in with this address. A change takes effect once you confirm it."
        >
          <EmailForm user={user} />
        </SettingsRow>
        <SettingsRow
          title="Password"
          description="Enter your current password to choose a new one."
        >
          <PasswordForm email={user.email} />
        </SettingsRow>
      </div>
    </section>
  );
}

function SettingsRow({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <div className="grid gap-5 p-6 sm:p-8 md:grid-cols-[13rem_1fr] md:gap-10">
      <div className="flex flex-col gap-1">
        <h3 className="text-ink text-lg font-semibold">{title}</h3>
        <p className="text-ink/75 text-sm">{description}</p>
      </div>
      <div className="max-w-md">{children}</div>
    </div>
  );
}

function FormFeedback({ feedback }: { feedback: Feedback }) {
  if (!feedback) return null;
  return <StatusMessage tone={feedback.tone}>{feedback.text}</StatusMessage>;
}

function NameForm({ user }: { user: SessionUser }) {
  const [firstName, setFirstName] = useState(user.firstName ?? "");
  const [lastName, setLastName] = useState(user.lastName ?? "");
  const [errors, setErrors] = useState<{ firstName?: string; lastName?: string }>({});
  const [feedback, setFeedback] = useState<Feedback>(null);
  const [pending, setPending] = useState(false);

  const unchanged =
    firstName.trim() === (user.firstName ?? "") && lastName.trim() === (user.lastName ?? "");

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const next = {
      firstName: validateRequired(firstName, "Enter your first name."),
      lastName: validateRequired(lastName, "Enter your last name."),
    };
    setErrors(next);
    setFeedback(null);
    if (next.firstName || next.lastName) return;

    setPending(true);
    const { error } = await createClient().auth.updateUser({
      data: { first_name: firstName.trim(), last_name: lastName.trim() },
    });
    setPending(false);

    setFeedback(
      error
        ? { tone: "error", text: authErrorMessage(error) }
        : { tone: "success", text: "Name saved." },
    );
  }

  return (
    <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
      <FormFeedback feedback={feedback} />
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField
          label="First name"
          name="firstName"
          autoComplete="given-name"
          value={firstName}
          onChange={(event) => setFirstName(event.target.value)}
          error={errors.firstName}
          required
        />
        <TextField
          label="Last name"
          name="lastName"
          autoComplete="family-name"
          value={lastName}
          onChange={(event) => setLastName(event.target.value)}
          error={errors.lastName}
          required
        />
      </div>
      <div>
        <Button type="submit" disabled={pending || unchanged}>
          {pending ? "Saving name…" : "Save name"}
        </Button>
      </div>
    </form>
  );
}

function EmailForm({ user }: { user: SessionUser }) {
  const [email, setEmail] = useState(user.email ?? "");
  const [error, setError] = useState<string | undefined>();
  const [feedback, setFeedback] = useState<Feedback>(null);
  const [pending, setPending] = useState(false);

  const unchanged = email.trim().toLowerCase() === (user.email ?? "").toLowerCase();

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fieldError = validateEmail(email);
    setError(fieldError);
    setFeedback(null);
    if (fieldError || unchanged) return;

    setPending(true);
    const target = email.trim();
    const { error: updateError } = await createClient().auth.updateUser(
      { email: target },
      { emailRedirectTo: emailCallbackUrl(window.location.origin, "/profile") },
    );
    setPending(false);

    if (updateError) {
      setFeedback({ tone: "error", text: authErrorMessage(updateError) });
      return;
    }
    setFeedback({
      tone: "success",
      text: (
        <>
          We sent a confirmation link to <strong className="font-semibold">{target}</strong>. Your
          email changes once you open it.
        </>
      ),
    });
  }

  return (
    <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
      <FormFeedback feedback={feedback} />
      {!feedback && user.pendingEmail && (
        <StatusMessage tone="info" label="Waiting for confirmation">
          Open the link sent to <strong className="font-semibold">{user.pendingEmail}</strong> to
          finish changing your email.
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
        error={error}
        required
      />
      <div>
        <Button type="submit" disabled={pending || unchanged}>
          {pending ? "Sending link…" : "Change email"}
        </Button>
      </div>
    </form>
  );
}

type PasswordFields = { current: string; next: string; confirm: string };
const EMPTY_PASSWORDS: PasswordFields = { current: "", next: "", confirm: "" };

function PasswordForm({ email }: { email: string | null }) {
  const [fields, setFields] = useState<PasswordFields>(EMPTY_PASSWORDS);
  const [errors, setErrors] = useState<Partial<PasswordFields>>({});
  const [feedback, setFeedback] = useState<Feedback>(null);
  const [pending, setPending] = useState(false);

  function update(name: keyof PasswordFields) {
    return (event: React.ChangeEvent<HTMLInputElement>) =>
      setFields((prev) => ({ ...prev, [name]: event.target.value }));
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const next: Partial<PasswordFields> = {
      current: fields.current ? undefined : "Enter your current password.",
      next:
        validateNewPassword(fields.next) ??
        (fields.next === fields.current
          ? "Choose a password different from your current one."
          : undefined),
      confirm: fields.confirm === fields.next ? undefined : "The two new passwords do not match.",
    };
    setErrors(next);
    setFeedback(null);
    if (Object.values(next).some(Boolean) || !email) return;

    setPending(true);
    const supabase = createClient();

    // Confirm it is really the account owner before changing the password.
    const { error: verifyError } = await supabase.auth.signInWithPassword({
      email,
      password: fields.current,
    });
    if (verifyError) {
      setPending(false);
      if (verifyError.code === "invalid_credentials") {
        setErrors({ current: "This is not your current password." });
      } else {
        setFeedback({ tone: "error", text: authErrorMessage(verifyError) });
      }
      return;
    }

    const { error: updateError } = await supabase.auth.updateUser({ password: fields.next });
    setPending(false);

    if (updateError) {
      setFeedback({ tone: "error", text: authErrorMessage(updateError) });
      return;
    }
    setFields(EMPTY_PASSWORDS);
    setFeedback({ tone: "success", text: "Password changed. Use it the next time you log in." });
  }

  return (
    <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
      <FormFeedback feedback={feedback} />
      {/* Lets password managers attach the new password to the right account. */}
      <input
        type="email"
        name="username"
        autoComplete="username"
        value={email ?? ""}
        readOnly
        hidden
      />
      <PasswordField
        label="Current password"
        name="currentPassword"
        autoComplete="current-password"
        value={fields.current}
        onChange={update("current")}
        error={errors.current}
        required
      />
      <PasswordField
        label="New password"
        name="newPassword"
        autoComplete="new-password"
        value={fields.next}
        onChange={update("next")}
        hint={`At least ${PASSWORD_MIN_LENGTH} characters, with letters and numbers.`}
        error={errors.next}
        minLength={PASSWORD_MIN_LENGTH}
        required
      />
      <PasswordField
        label="Confirm new password"
        name="confirmPassword"
        autoComplete="new-password"
        value={fields.confirm}
        onChange={update("confirm")}
        error={errors.confirm}
        required
      />
      <div>
        <Button type="submit" disabled={pending || !email}>
          {pending ? "Changing password…" : "Change password"}
        </Button>
      </div>
    </form>
  );
}
