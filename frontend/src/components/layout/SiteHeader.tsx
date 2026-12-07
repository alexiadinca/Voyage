"use client";

import Link from "next/link";
import { useCallback, useEffect, useId, useRef, useState } from "react";

import { Logo } from "@/components/brand/Logo";
import { Button, ButtonLink, buttonStyles } from "@/components/ui/Button";
import { useSession } from "@/lib/session/SessionProvider";

import { Container } from "./Container";

export type HeaderUser = { firstName: string | null; isAdmin?: boolean };

type SiteHeaderProps = {
  /**
   * Overrides the app session. Pass `null` for signed out. When omitted, the header
   * reads the session from `SessionProvider`.
   */
  user?: HeaderUser | null;
  /** Logout handler for when `user` is passed; defaults to the session's sign-out. */
  onLogout?: () => void | Promise<void>;
};

export function SiteHeader({ user: userProp, onLogout }: SiteHeaderProps) {
  const session = useSession();
  const controlled = userProp !== undefined;
  const user = controlled ? userProp : session.user;
  const status = controlled ? (userProp ? "signed-in" : "signed-out") : session.status;
  const isAdmin = controlled ? userProp?.isAdmin === true : session.isAdmin;
  const logout = onLogout ?? session.signOut;

  return (
    <header className="glass-lagoon text-ivory sticky top-0 z-40">
      <Container className="relative flex h-16 items-center justify-between gap-4 lg:h-[4.5rem]">
        <Logo />
        {/* Narrow screens have no room for it here: see the account menu and the footer. */}
        <nav aria-label="Explore" className="mr-auto hidden items-center gap-1 sm:flex">
          <ButtonLink href="/plan" variant="ghost" surface="dark">
            Plan a trip
          </ButtonLink>
          <ButtonLink href="/destinations" variant="ghost" surface="dark">
            City map
          </ButtonLink>
        </nav>
        <nav aria-label="Account" className="flex items-center">
          {status === "loading" && (
            // Holds the space of the signed-out controls so the header does not jump.
            <div aria-hidden="true" className="h-11 w-[11.5rem]" />
          )}
          {status === "signed-out" && <SignedOutActions />}
          {status === "signed-in" && user && (
            <SignedInActions firstName={user.firstName} isAdmin={isAdmin} onLogout={logout} />
          )}
        </nav>
      </Container>
    </header>
  );
}

function SignedOutActions() {
  return (
    <div className="flex items-center gap-1 sm:gap-2">
      <ButtonLink href="/login" variant="ghost" surface="dark" className="px-3 sm:px-4">
        Log in
      </ButtonLink>
      <ButtonLink href="/register" variant="secondary" surface="dark">
        Register
      </ButtonLink>
    </div>
  );
}

function greeting(firstName: string | null) {
  return firstName ? `Hello, ${firstName}` : "Hello";
}

function useLogout(onLogout: () => void | Promise<void>) {
  const [pending, setPending] = useState(false);
  const run = useCallback(async () => {
    setPending(true);
    try {
      await onLogout();
    } finally {
      setPending(false);
    }
  }, [onLogout]);
  return { pending, run };
}

function SignedInActions({
  firstName,
  isAdmin,
  onLogout,
}: {
  firstName: string | null;
  isAdmin: boolean;
  onLogout: () => void | Promise<void>;
}) {
  const { pending, run } = useLogout(onLogout);

  return (
    <>
      <div className="hidden items-center gap-2 sm:flex">
        <p
          className="text-ivory mr-2 max-w-[14rem] truncate text-[0.9375rem]"
          title={greeting(firstName)}
        >
          {greeting(firstName)}
        </p>
        {isAdmin && (
          <ButtonLink href="/admin" variant="ghost" surface="dark">
            Admin
          </ButtonLink>
        )}
        <ButtonLink href="/profile" variant="ghost" surface="dark">
          Account
        </ButtonLink>
        <Button variant="outline" surface="dark" onClick={run} disabled={pending}>
          {pending ? "Logging out…" : "Logout"}
        </Button>
      </div>
      <CompactAccountMenu
        firstName={firstName}
        isAdmin={isAdmin}
        pending={pending}
        onLogout={run}
      />
    </>
  );
}

/** On narrow screens the greeting, Account and Logout share one disclosure menu. */
function CompactAccountMenu({
  firstName,
  isAdmin,
  pending,
  onLogout,
}: {
  firstName: string | null;
  isAdmin: boolean;
  pending: boolean;
  onLogout: () => void;
}) {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const rootRef = useRef<HTMLDivElement>(null);
  const toggleRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;

    function onPointerDown(event: PointerEvent) {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setOpen(false);
        toggleRef.current?.focus();
      }
    }

    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  const itemStyles = buttonStyles({
    variant: "ghost",
    surface: "dark",
    fullWidth: true,
    className: "justify-start",
  });

  return (
    <div ref={rootRef} className="sm:hidden">
      <button
        ref={toggleRef}
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((value) => !value)}
        className={buttonStyles({ variant: "outline", surface: "dark", className: "gap-2 px-3" })}
      >
        <MenuIcon open={open} />
        Menu
      </button>
      <div
        id={panelId}
        hidden={!open}
        className="rounded-card border-ivory/15 bg-lagoon absolute inset-x-4 top-full mt-2 border p-2 shadow-[0_12px_32px_-12px_rgb(22_54_68/0.5)]"
      >
        <p className="text-ivory truncate px-4 pt-3 pb-2 text-[0.9375rem]">{greeting(firstName)}</p>
        <Link href="/plan" className={itemStyles} onClick={() => setOpen(false)}>
          Plan a trip
        </Link>
        <Link href="/destinations" className={itemStyles} onClick={() => setOpen(false)}>
          City map
        </Link>
        {isAdmin && (
          <Link href="/admin" className={itemStyles} onClick={() => setOpen(false)}>
            Admin
          </Link>
        )}
        <Link href="/profile" className={itemStyles} onClick={() => setOpen(false)}>
          Account
        </Link>
        <button type="button" className={itemStyles} onClick={onLogout} disabled={pending}>
          {pending ? "Logging out…" : "Logout"}
        </button>
      </div>
    </div>
  );
}

function MenuIcon({ open }: { open: boolean }) {
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true" className="size-5" fill="none">
      <path
        d={open ? "M5 5l10 10M15 5L5 15" : "M3.5 6h13M3.5 10h13M3.5 14h13"}
        className="stroke-current"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
    </svg>
  );
}
