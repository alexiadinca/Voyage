import type { Metadata } from "next";
import { Suspense } from "react";

import { AuthLayout } from "@/features/auth/AuthLayout";
import { RegisterForm } from "@/features/auth/RegisterForm";
import { safeNextPath } from "@/lib/auth/redirect";

export const metadata: Metadata = {
  title: "Create your account – Voyage",
};

export default function RegisterPage({ searchParams }: PageProps<"/register">) {
  return (
    <AuthLayout
      title="Create your account"
      description="Save your travel profile, get recommendations that fit you, and keep every trip in one place."
    >
      {/* The card is prerendered; the form reads ?next= at request time. */}
      <Suspense fallback={<RegisterForm next={null} />}>
        <RegisterFormWithParams searchParams={searchParams} />
      </Suspense>
    </AuthLayout>
  );
}

async function RegisterFormWithParams({
  searchParams,
}: Pick<PageProps<"/register">, "searchParams">) {
  const params = await searchParams;
  return <RegisterForm next={safeNextPath(params.next)} />;
}
