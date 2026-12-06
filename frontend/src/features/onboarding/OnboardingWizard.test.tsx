import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Activity } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { PublicQuestionnaire, UserProfile } from "@/types/profile";

import { OnboardingWizard } from "./OnboardingWizard";

const router = { replace: vi.fn(), refresh: vi.fn(), push: vi.fn() };
const updateUser = vi.fn();

const mockApi = {
  getAccessToken: vi.fn(),
  fetchPublicQuestionnaire: vi.fn(),
  fetchUserProfile: vi.fn(),
  submitUserProfile: vi.fn(),
};

vi.mock("next/navigation", () => ({ useRouter: () => router }));
vi.mock("@/lib/supabase/client", () => ({
  createClient: () => ({ auth: { updateUser } }),
}));
vi.mock("@/lib/session/SessionProvider", () => ({
  useSession: () => ({
    status: "signed-in",
    user: {
      id: "user-123",
      email: "adrian@example.com",
      firstName: "Adrian",
      onboardingCompleted: false,
    },
    signOut: vi.fn(),
  }),
}));
vi.mock("@/lib/profile/api", () => ({
  ProfileApiError: class ProfileApiError extends Error {
    status: number;
    constructor(message: string, status: number) {
      super(message);
      this.status = status;
    }
  },
  getAccessToken: (...args: unknown[]) => mockApi.getAccessToken(...args),
  fetchPublicQuestionnaire: (...args: unknown[]) => mockApi.fetchPublicQuestionnaire(...args),
  fetchUserProfile: (...args: unknown[]) => mockApi.fetchUserProfile(...args),
  submitUserProfile: (...args: unknown[]) => mockApi.submitUserProfile(...args),
}));

function buildThirtyQuestionFixture(): PublicQuestionnaire {
  return {
    questionnaire_version: 1,
    id: "voyage_travel_preferences",
    locale: "en",
    title: "Discover your travel preferences",
    description: "Choose the answers that best reflect your own travel preferences.",
    total_questions: 30,
    questions: Array.from({ length: 30 }, (_, index) => {
      const num = index + 1;
      const id = `Q${String(num).padStart(2, "0")}`;
      const isPref = num % 5 === 0;
      const optionCount = isPref ? 3 : 5;
      return {
        id,
        display_order: num,
        required: true,
        prompt: `Travel prompt number ${num}`,
        options: Array.from({ length: optionCount }, (_, optIndex) => ({
          id: `A0${optIndex + 1}`,
          label: `Choice ${optIndex + 1} for ${id}`,
        })),
      };
    }),
  };
}

const INCOMPLETE_PROFILE: UserProfile = {
  onboarding_completed: false,
  questionnaire_version: null,
  profile_revision: 0,
  completed_at: null,
  interest_scores: null,
  travel_preferences: null,
};

const COMPLETED_PROFILE: UserProfile = {
  onboarding_completed: true,
  questionnaire_version: 1,
  profile_revision: 1,
  completed_at: "2026-12-01T16:00:00Z",
  interest_scores: {
    culture: 0.75,
    nature: 0.5,
    adventure: 0.25,
    relaxation: 0.8333,
    gastronomy: 1.0,
    nightlife: 0.3333,
    beach: 0.9167,
    winter_sports: 0.0833,
  },
  travel_preferences: {
    travel_pace: "balanced",
    preferred_environment: "mixed",
    climate_preference: "warm",
    crowd_tolerance: "medium",
    planning_style: "flexible",
    comfort_preference: "standard",
  },
  destination_picks_completed: true,
};

// Right after the first questionnaire: the destination picks are still to come.
const COMPLETED_WITHOUT_PICKS: UserProfile = {
  ...COMPLETED_PROFILE,
  destination_picks_completed: false,
};

function seedFinalStepDraft() {
  const answers: Record<string, string> = {};
  for (let step = 1; step <= 29; step += 1) {
    answers[`Q${String(step).padStart(2, "0")}`] = "A02";
  }
  window.sessionStorage.setItem(
    "voyage:onboarding-draft:user-123:v1",
    JSON.stringify({ answers, stepIndex: 29 }),
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  window.sessionStorage.clear();
  mockApi.getAccessToken.mockResolvedValue("test-access-token");
  mockApi.fetchPublicQuestionnaire.mockResolvedValue(buildThirtyQuestionFixture());
  mockApi.fetchUserProfile.mockResolvedValue(INCOMPLETE_PROFILE);
  mockApi.submitUserProfile.mockResolvedValue(COMPLETED_WITHOUT_PICKS);
  updateUser.mockResolvedValue({ data: { user: {} }, error: null });
});

describe("OnboardingWizard", () => {
  it("walks all 30 steps in order without exposing scoring labels and submits once", async () => {
    const user = userEvent.setup();
    render(<OnboardingWizard next={null} editMode={false} />);

    expect(await screen.findByText("Question 1 of 30")).toBeInTheDocument();
    expect(screen.getByText("Travel prompt number 1")).toBeInTheDocument();

    // No option is preselected and Continue is disabled until a choice is picked.
    const radios = screen.getAllByRole("radio");
    for (const radio of radios) {
      expect(radio).toHaveAttribute("aria-checked", "false");
    }
    expect(screen.getByRole("button", { name: "Continue" })).toBeDisabled();

    // Internal feature/scoring labels must never appear during the questionnaire.
    expect(document.body.textContent).not.toMatch(
      /feature_key|score_contributions|winter_sports|travel_pace/i,
    );

    const expectedAnswers: Record<string, string> = {};
    for (let step = 1; step <= 30; step += 1) {
      const qid = `Q${String(step).padStart(2, "0")}`;
      expect(screen.getByText(`Question ${step} of 30`)).toBeInTheDocument();
      const optionId = step % 5 === 0 ? "A02" : "A04";
      expectedAnswers[qid] = optionId;

      const labelIndex = step % 5 === 0 ? 2 : 4;
      await user.click(screen.getByRole("radio", { name: `Choice ${labelIndex} for ${qid}` }));

      const nextButton = screen.getByRole("button", {
        name: step === 30 ? "Save preferences" : "Continue",
      });
      expect(nextButton).toBeEnabled();
      await user.click(nextButton);
    }

    await waitFor(() => {
      expect(mockApi.submitUserProfile).toHaveBeenCalledTimes(1);
    });
    expect(mockApi.submitUserProfile).toHaveBeenCalledWith("test-access-token", {
      questionnaire_version: 1,
      answers: expectedAnswers,
    });
    expect(updateUser).toHaveBeenCalledWith({
      data: { onboarding_completed: true },
    });

    // The destination picks come next, before any dashboard or summary.
    expect(router.push).toHaveBeenCalledWith("/onboarding/destinations?next=%2Fdashboard");
    expect(screen.getByRole("status")).toHaveTextContent("Opening your destination picks");
    expect(screen.queryByRole("heading", { name: "Your travel preferences" })).toBeNull();
    expect(window.sessionStorage.length).toBe(0);
  });

  it("keeps the next address through the destination picks", async () => {
    const user = userEvent.setup();
    seedFinalStepDraft();
    render(<OnboardingWizard next="/destinations/paris" editMode={false} />);

    await user.click(await screen.findByRole("radio", { name: "Choice 2 for Q30" }));
    await user.click(screen.getByRole("button", { name: "Save preferences" }));

    await waitFor(() =>
      expect(router.push).toHaveBeenCalledWith(
        "/onboarding/destinations?next=%2Fdestinations%2Fparis",
      ),
    );
  });

  it("sends a finished questionnaire without picks back to the picks", async () => {
    mockApi.fetchUserProfile.mockResolvedValue(COMPLETED_WITHOUT_PICKS);
    render(<OnboardingWizard next={null} editMode={false} />);

    await waitFor(() =>
      expect(router.replace).toHaveBeenCalledWith("/onboarding/destinations?next=%2Fdashboard"),
    );
    expect(screen.queryByRole("heading", { name: "Your travel preferences" })).toBeNull();
  });

  it("does not ask for the picks again after a retake", async () => {
    const user = userEvent.setup();
    seedFinalStepDraft();
    mockApi.fetchUserProfile.mockResolvedValue(COMPLETED_PROFILE);
    mockApi.submitUserProfile.mockResolvedValue({ ...COMPLETED_PROFILE, profile_revision: 2 });
    render(<OnboardingWizard next="/profile" editMode />);

    await user.click(await screen.findByRole("radio", { name: "Choice 2 for Q30" }));
    await user.click(screen.getByRole("button", { name: "Save preferences" }));

    expect(await screen.findByRole("heading", { name: "Your travel preferences" })).toBeVisible();
    expect(router.push).not.toHaveBeenCalled();
    expect(router.replace).not.toHaveBeenCalled();
    expect(screen.queryByRole("link", { name: "Pick place tags" })).toBeNull();
  });

  it("offers place tags above the summary after the picks, and the offer can be skipped", async () => {
    const user = userEvent.setup();
    mockApi.fetchUserProfile.mockResolvedValue(COMPLETED_PROFILE);
    render(<OnboardingWizard next={null} editMode={false} offerPlaceTags />);

    // Result screen displays computed scores and preferences cleanly.
    expect(await screen.findByRole("heading", { name: "Your travel preferences" })).toBeVisible();
    expect(screen.getByRole("progressbar", { name: "Gastronomy" })).toHaveAttribute(
      "aria-valuenow",
      "100",
    );
    expect(screen.getByRole("progressbar", { name: "Winter sports" })).toHaveAttribute(
      "aria-valuenow",
      "8",
    );
    expect(screen.getByText("Balanced")).toBeVisible();
    expect(screen.getByRole("link", { name: "Continue to dashboard" })).toHaveAttribute(
      "href",
      "/dashboard",
    );

    expect(screen.getByRole("link", { name: "Pick place tags" })).toHaveAttribute(
      "href",
      "/profile/place-tags?next=%2Fdashboard",
    );
    await user.click(screen.getByRole("button", { name: "Skip for now" }));
    expect(screen.queryByRole("link", { name: "Pick place tags" })).not.toBeInTheDocument();
  });

  it("retains selected answers when navigating Back and forward", async () => {
    const user = userEvent.setup();
    render(<OnboardingWizard next={null} editMode={false} />);

    expect(await screen.findByText("Question 1 of 30")).toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "Choice 5 for Q01" }));
    await user.click(screen.getByRole("button", { name: "Continue" }));

    expect(screen.getByText("Question 2 of 30")).toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "Choice 3 for Q02" }));
    await user.click(screen.getByRole("button", { name: "Back" }));

    expect(screen.getByText("Question 1 of 30")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Choice 5 for Q01" })).toHaveAttribute(
      "aria-checked",
      "true",
    );

    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(screen.getByText("Question 2 of 30")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Choice 3 for Q02" })).toHaveAttribute(
      "aria-checked",
      "true",
    );
  });

  it("prevents duplicate submissions and supports retry after an error", async () => {
    const user = userEvent.setup();
    // Seed draft on the final step with Q01..Q29 already answered.
    const draftAnswers: Record<string, string> = {};
    for (let step = 1; step <= 29; step += 1) {
      draftAnswers[`Q${String(step).padStart(2, "0")}`] = "A02";
    }
    window.sessionStorage.setItem(
      "voyage:onboarding-draft:user-123:v1",
      JSON.stringify({ answers: draftAnswers, stepIndex: 29 }),
    );

    let rejectFirst!: (reason?: unknown) => void;
    mockApi.submitUserProfile
      .mockImplementationOnce(
        () =>
          new Promise((_resolve, reject) => {
            rejectFirst = reject;
          }),
      )
      .mockResolvedValueOnce(COMPLETED_PROFILE);

    render(<OnboardingWizard next={null} editMode={false} />);
    expect(await screen.findByText("Question 30 of 30")).toBeInTheDocument();

    await user.click(screen.getByRole("radio", { name: "Choice 2 for Q30" }));
    const saveButton = screen.getByRole("button", { name: "Save preferences" });

    // Rapid double click triggers only one network request.
    await user.click(saveButton);
    await user.click(saveButton);
    expect(mockApi.submitUserProfile).toHaveBeenCalledTimes(1);

    // Simulate failure; selection remains intact and user can retry.
    rejectFirst(new Error("Temporary server error"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Temporary server error");
    expect(screen.getByRole("radio", { name: "Choice 2 for Q30" })).toHaveAttribute(
      "aria-checked",
      "true",
    );

    await user.click(screen.getByRole("button", { name: "Save preferences" }));
    expect(await screen.findByRole("heading", { name: "Your travel preferences" })).toBeVisible();
    expect(mockApi.submitUserProfile).toHaveBeenCalledTimes(2);
  });

  it("starts from the saved profile after leaving and returning to the preserved page", async () => {
    const user = userEvent.setup();
    seedFinalStepDraft();
    const page = (mode: "visible" | "hidden") => (
      <Activity mode={mode}>
        <OnboardingWizard next={null} editMode={false} />
      </Activity>
    );
    const { rerender } = render(page("visible"));
    await user.click(await screen.findByRole("radio", { name: "Choice 2 for Q30" }));
    await user.click(screen.getByRole("button", { name: "Save preferences" }));
    await waitFor(() => expect(router.push).toHaveBeenCalledTimes(1));

    // The picks were saved meanwhile.
    mockApi.fetchUserProfile.mockResolvedValue(COMPLETED_PROFILE);
    rerender(page("hidden"));
    rerender(page("visible"));

    expect(await screen.findByRole("heading", { name: "Your travel preferences" })).toBeVisible();
    expect(screen.queryByRole("link", { name: "Pick place tags" })).not.toBeInTheDocument();
  });

  it("shows the saved profile immediately when onboarding is already completed", async () => {
    mockApi.fetchUserProfile.mockResolvedValue(COMPLETED_PROFILE);
    render(<OnboardingWizard next={null} editMode={false} />);

    expect(await screen.findByRole("heading", { name: "Your travel preferences" })).toBeVisible();
    expect(screen.getByText(/Questionnaire v1 · Revision 1/)).toBeVisible();
    expect(screen.getByRole("button", { name: "Edit answers" })).toBeVisible();
    expect(screen.queryByRole("link", { name: "Pick place tags" })).not.toBeInTheDocument();
  });
});
