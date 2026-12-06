export type InterestKey =
  | "culture"
  | "nature"
  | "adventure"
  | "relaxation"
  | "gastronomy"
  | "nightlife"
  | "beach"
  | "winter_sports";

export type TravelPace = "relaxed" | "balanced" | "active";
export type PreferredEnvironment = "urban" | "nature" | "mixed";
export type ClimatePreference = "cold" | "cool" | "mild" | "warm" | "no_preference";
export type CrowdTolerance = "low" | "medium" | "high";
export type PlanningStyle = "structured" | "flexible" | "spontaneous";
export type ComfortPreference = "economy" | "standard" | "premium";

export type PublicQuestionOption = {
  id: string;
  label: string;
};

export type PublicQuestion = {
  id: string;
  display_order: number;
  required: boolean;
  prompt: string;
  options: PublicQuestionOption[];
};

export type PublicQuestionnaire = {
  questionnaire_version: number;
  id: string;
  locale: string;
  title: string;
  description: string;
  total_questions: number;
  questions: PublicQuestion[];
};

export type InterestScores = Record<InterestKey, number>;

export type TravelPreferences = {
  travel_pace: TravelPace;
  preferred_environment: PreferredEnvironment;
  climate_preference: ClimatePreference;
  crowd_tolerance: CrowdTolerance;
  planning_style: PlanningStyle;
  comfort_preference: ComfortPreference;
};

export type UserProfile = {
  onboarding_completed: boolean;
  is_admin?: boolean;
  questionnaire_version: number | null;
  profile_revision: number;
  completed_at: string | null;
  interest_scores: InterestScores | null;
  travel_preferences: TravelPreferences | null;
  /** Ids of the place tags the traveler enjoys. */
  place_tags?: string[];
  /** True once the three lists of destination picks have been saved (VOY-142). */
  destination_picks_completed?: boolean;
};

export type ProfileSubmissionPayload = {
  questionnaire_version: number;
  answers: Record<string, string>;
};
