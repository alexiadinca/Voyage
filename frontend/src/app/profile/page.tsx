import type { Metadata } from "next";

import { ProfileView } from "@/features/profile/ProfileView";

export const metadata: Metadata = {
  title: "Travel profile – Voyage",
  description: "Review and update your saved Voyage travel preferences.",
};

export default function ProfilePage() {
  return <ProfileView />;
}
