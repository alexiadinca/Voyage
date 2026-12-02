import type { Metadata } from "next";

import { AdminDashboardView } from "@/features/admin/AdminDashboardView";

export const metadata: Metadata = {
  title: "Admin dashboard – Voyage",
  description: "Administrative tools for Voyage.",
};

export default function AdminPage() {
  return <AdminDashboardView />;
}
