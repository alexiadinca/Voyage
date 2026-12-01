import type { Metadata } from "next";

import { ProfileView } from "@/features/profile/ProfileView";

export const metadata: Metadata = {
  title: "Your account – Voyage",
  description: "Review your travel profile and update your name, email and password.",
};

export default function ProfilePage() {
  return <ProfileView />;
}
