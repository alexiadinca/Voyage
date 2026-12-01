"use client";

import { useId, useState, type ComponentProps, type ReactNode } from "react";

import { cn } from "@/lib/cn";

type TextFieldProps = Omit<ComponentProps<"input">, "id"> & {
  label: string;
  /** Helper text shown under the field while there is no error. */
  hint?: string;
  /** Validation message. Marks the field invalid and replaces the hint. */
  error?: string | null;
  /** Control placed inside the field on the right, such as a show-password toggle. */
  trailing?: ReactNode;
};

const inputBase =
  "block min-h-12 w-full rounded-control border bg-ivory px-4 text-base text-ink placeholder:text-ink/45 " +
  "transition-[border-color,box-shadow] duration-150 ease-out motion-reduce:transition-none " +
  "focus:border-lagoon focus:outline-2 focus:outline-offset-2 focus:outline-ink " +
  "disabled:opacity-60";

/** Labeled text input with hint and error text, wired up for screen readers. */
export function TextField({
  label,
  hint,
  error,
  trailing,
  className,
  ...inputProps
}: TextFieldProps) {
  const id = useId();
  const messageId = `${id}-message`;
  const message = error || hint;

  return (
    <div className={cn("flex flex-col gap-2", className)}>
      <label htmlFor={id} className="text-ink text-[0.9375rem] font-semibold">
        {label}
      </label>
      <div className="relative">
        <input
          id={id}
          aria-invalid={error ? true : undefined}
          aria-describedby={message ? messageId : undefined}
          className={cn(
            inputBase,
            error ? "border-ink border-2" : "border-ink/25 hover:border-ink/45",
            trailing ? "pr-24" : undefined,
          )}
          {...inputProps}
        />
        {trailing && <div className="absolute inset-y-0 right-1 flex items-center">{trailing}</div>}
      </div>
      {message && (
        <p
          id={messageId}
          className={cn(
            "flex items-start gap-2 text-sm",
            error ? "text-ink font-medium" : "text-ink/75",
          )}
        >
          {error && (
            <span
              aria-hidden="true"
              className="bg-blush text-ink mt-0.5 inline-flex size-4 shrink-0 items-center justify-center rounded-full text-[0.6875rem] font-bold"
            >
              !
            </span>
          )}
          <span>{message}</span>
        </p>
      )}
    </div>
  );
}

type PasswordFieldProps = Omit<TextFieldProps, "type" | "trailing">;

/** Password input with a Show / Hide toggle. */
export function PasswordField(props: PasswordFieldProps) {
  const [visible, setVisible] = useState(false);

  return (
    <TextField
      {...props}
      type={visible ? "text" : "password"}
      trailing={
        <button
          type="button"
          onClick={() => setVisible((value) => !value)}
          aria-pressed={visible}
          aria-label={
            visible ? `Hide ${props.label.toLowerCase()}` : `Show ${props.label.toLowerCase()}`
          }
          className="rounded-control text-lagoon hover:bg-sky/40 focus-visible:outline-ink min-h-11 min-w-11 px-3 text-sm font-semibold transition-colors duration-150 focus-visible:outline-2 motion-reduce:transition-none"
        >
          {visible ? "Hide" : "Show"}
        </button>
      }
    />
  );
}
