import type { Metadata } from "next";

import { DashboardView } from "@/features/dashboard/DashboardView";

export const metadata: Metadata = {
  title: "Dashboard – Voyage",
  description: "Your Voyage travel planning workspace.",
};

export default function DashboardPage() {
  return <DashboardView />;
}
