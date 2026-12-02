import type { Metadata } from "next";

import { AdminUsersView } from "@/features/admin/AdminUsersView";

export const metadata: Metadata = {
  title: "Admin users – Voyage",
  description: "Manage Voyage user accounts, travel profiles, and admin access.",
};

export default function AdminUsersPage() {
  return <AdminUsersView />;
}
