import type { Metadata } from "next";

import { AdminDestinationsView } from "@/features/admin/AdminDestinationsView";

export const metadata: Metadata = {
  title: "Admin destinations – Voyage",
  description: "Admin-only destination score review placeholder.",
};

export default function AdminDestinationsPage() {
  return <AdminDestinationsView />;
}
