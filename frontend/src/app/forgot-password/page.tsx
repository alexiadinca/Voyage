import type { Metadata } from "next";
import { Suspense } from "react";

import { AuthLayout } from "@/features/auth/AuthLayout";
import { ForgotPasswordForm } from "@/features/auth/ForgotPasswordForm";

export const metadata: Metadata = {
  title: "Reset your password – Voyage",
};

export default function ForgotPasswordPage({ searchParams }: PageProps<"/forgot-password">) {
  return (
    <AuthLayout
      title="Reset your password"
      description="Enter your email address and we will send you a link to choose a new password."
    >
      {/* The card is prerendered; the form reads ?error= at request time. */}
      <Suspense fallback={<ForgotPasswordForm linkError={null} />}>
        <ForgotPasswordFormWithParams searchParams={searchParams} />
      </Suspense>
    </AuthLayout>
  );
}

async function ForgotPasswordFormWithParams({
  searchParams,
}: Pick<PageProps<"/forgot-password">, "searchParams">) {
  const { error } = await searchParams;
  return <ForgotPasswordForm linkError={typeof error === "string" ? error : null} />;
}
