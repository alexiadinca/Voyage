"use client";

import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { authErrorMessage } from "@/lib/auth/errors";
import { emailCallbackUrl } from "@/lib/auth/redirect";
import { createClient } from "@/lib/supabase/client";

type ResendState = { kind: "idle" } | { kind: "sent" } | { kind: "error"; message: string };

/** Sends the confirmation email again for an account that has not been verified yet. */
export function ResendConfirmation({ email, next }: { email: string; next: string | null }) {
  const [pending, setPending] = useState(false);
  const [state, setState] = useState<ResendState>({ kind: "idle" });

  async function resend() {
    setPending(true);
    setState({ kind: "idle" });
    const { error } = await createClient().auth.resend({
      type: "signup",
      email,
      options: { emailRedirectTo: emailCallbackUrl(window.location.origin, next) },
    });
    setPending(false);
    setState(error ? { kind: "error", message: authErrorMessage(error) } : { kind: "sent" });
  }

  return (
    <div className="flex flex-col gap-3">
      <Button variant="secondary" fullWidth onClick={resend} disabled={pending}>
        {pending ? "Sending…" : "Resend confirmation email"}
      </Button>
      {state.kind === "sent" && (
        <StatusMessage tone="success" label="Sent">
          We sent a new link to {email}.
        </StatusMessage>
      )}
      {state.kind === "error" && <StatusMessage tone="error">{state.message}</StatusMessage>}
    </div>
  );
}
