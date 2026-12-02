import type { InterestScores, TravelPreferences } from "./profile";

export type AdminUserSummary = {
  user_id: string;
  email: string;
  created_at: string;
  email_verified: boolean;
  onboarding_completed: boolean;
  is_admin: boolean;
};

export type AdminUserListResponse = {
  users: AdminUserSummary[];
  total: number;
};

export type AdminUserDetail = {
  user_id: string;
  email: string;
  created_at: string;
  email_verified: boolean;
  is_admin: boolean;
  onboarding_completed: boolean;
  questionnaire_version: number | null;
  profile_revision: number;
  completed_at: string | null;
  interest_scores: InterestScores | null;
  travel_preferences: TravelPreferences | null;
};

export type UpdateAdminStatusResponse = {
  user_id: string;
  is_admin: boolean;
};
