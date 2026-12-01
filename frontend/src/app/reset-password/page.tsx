import type { Metadata } from "next";

import { AuthLayout } from "@/features/auth/AuthLayout";
import { ResetPasswordForm } from "@/features/auth/ResetPasswordForm";

export const metadata: Metadata = {
  title: "Choose a new password – Voyage",
};

export default function ResetPasswordPage() {
  return (
    <AuthLayout
      title="Choose a new password"
      description="Pick a password you have not used before. You will be logged in right after."
    >
      <ResetPasswordForm />
    </AuthLayout>
  );
}
