import type { Metadata } from "next";
import { Suspense } from "react";

import { AuthLayout } from "@/features/auth/AuthLayout";
import { LoginForm } from "@/features/auth/LoginForm";
import { safeNextPath } from "@/lib/auth/redirect";

export const metadata: Metadata = {
  title: "Log in – Voyage",
};

export default function LoginPage({ searchParams }: PageProps<"/login">) {
  return (
    <AuthLayout
      title="Welcome to Voyage"
      description="Log in to access your travel profile and saved trips, or create an account below."
    >
      {/* The card is prerendered; the form reads ?next= and ?error= at request time. */}
      <Suspense fallback={<LoginForm next={null} linkError={null} />}>
        <LoginFormWithParams searchParams={searchParams} />
      </Suspense>
    </AuthLayout>
  );
}

async function LoginFormWithParams({ searchParams }: Pick<PageProps<"/login">, "searchParams">) {
  const params = await searchParams;
  const error = params.error;
  return (
    <LoginForm
      next={safeNextPath(params.next)}
      linkError={typeof error === "string" ? error : null}
    />
  );
}
