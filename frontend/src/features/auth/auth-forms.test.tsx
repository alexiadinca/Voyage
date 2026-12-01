import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { LoginForm } from "./LoginForm";
import { RegisterForm } from "./RegisterForm";

const auth = {
  signInWithPassword: vi.fn(),
  signUp: vi.fn(),
  resend: vi.fn(),
};
const router = { replace: vi.fn(), refresh: vi.fn(), push: vi.fn() };
let session: {
  status: "loading" | "signed-in" | "signed-out";
  user: {
    id: string;
    email: string | null;
    firstName: string | null;
    onboardingCompleted: boolean;
  } | null;
  signOut: () => Promise<void>;
};

vi.mock("@/lib/supabase/client", () => ({ createClient: () => ({ auth }) }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));
vi.mock("@/lib/session/SessionProvider", () => ({
  useSession: () => session,
}));
vi.mock("@/lib/session/session-user", () => ({ isSupabaseConfigured: () => true }));

beforeEach(() => {
  vi.clearAllMocks();
  window.localStorage.clear();
  session = { status: "signed-out", user: null, signOut: vi.fn() };
});

describe("LoginForm", () => {
  it("validates before calling Supabase", async () => {
    render(<LoginForm next={null} linkError={null} />);
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));

    expect(screen.getByLabelText("Email")).toHaveAccessibleDescription("Enter your email address.");
    expect(screen.getByLabelText("Password")).toHaveAccessibleDescription("Enter your password.");
    expect(auth.signInWithPassword).not.toHaveBeenCalled();
  });

  it("signs in and continues to onboarding for a new traveler", async () => {
    auth.signInWithPassword.mockResolvedValue({
      data: { user: { user_metadata: {} } },
      error: null,
    });
    render(<LoginForm next="/plan" linkError={null} />);

    await userEvent.type(screen.getByLabelText("Email"), " ana@example.com ");
    await userEvent.type(screen.getByLabelText("Password"), "secret123");
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));

    expect(auth.signInWithPassword).toHaveBeenCalledWith({
      email: "ana@example.com",
      password: "secret123",
    });
    expect(router.replace).toHaveBeenCalledWith("/onboarding?next=%2Fplan");
  });

  it("goes to the chosen path once onboarding is complete", async () => {
    window.localStorage.setItem("voyage:selected-flow", "plan");
    auth.signInWithPassword.mockResolvedValue({
      data: { user: { user_metadata: { onboarding_completed: true } } },
      error: null,
    });
    render(<LoginForm next={null} linkError={null} />);

    await userEvent.type(screen.getByLabelText("Email"), "ana@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "secret123");
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));

    expect(router.replace).toHaveBeenCalledWith("/plan");
  });

  it("shows wrong credentials as an error", async () => {
    auth.signInWithPassword.mockResolvedValue({
      data: { user: null },
      error: { code: "invalid_credentials", status: 400 },
    });
    render(<LoginForm next={null} linkError={null} />);

    await userEvent.type(screen.getByLabelText("Email"), "ana@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "wrong");
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Error: The email or password is incorrect.",
    );
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("offers to resend the confirmation email for an unverified account", async () => {
    auth.signInWithPassword.mockResolvedValue({
      data: { user: null },
      error: { code: "email_not_confirmed", status: 400 },
    });
    auth.resend.mockResolvedValue({ error: null });
    render(<LoginForm next={null} linkError={null} />);

    await userEvent.type(screen.getByLabelText("Email"), "ana@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "secret123");
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));
    await userEvent.click(screen.getByRole("button", { name: "Resend confirmation email" }));

    expect(auth.resend).toHaveBeenCalledWith(
      expect.objectContaining({ type: "signup", email: "ana@example.com" }),
    );
    expect(await screen.findByText(/We sent a new link/)).toBeInTheDocument();
  });

  it("explains a failed confirmation link", () => {
    render(<LoginForm next={null} linkError="otp_expired" />);
    expect(screen.getByRole("alert")).toHaveTextContent("This link has expired.");
  });

  it("toggles password visibility", async () => {
    render(<LoginForm next={null} linkError={null} />);
    const password = screen.getByLabelText("Password");
    expect(password).toHaveAttribute("type", "password");
    await userEvent.click(screen.getByRole("button", { name: "Show password" }));
    expect(password).toHaveAttribute("type", "text");
  });

  it("rejects an invalid email format before calling Supabase", async () => {
    render(<LoginForm next={null} linkError={null} />);
    await userEvent.type(screen.getByLabelText("Email"), "not-an-email");
    await userEvent.type(screen.getByLabelText("Password"), "secret123");
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));

    expect(screen.getByLabelText("Email")).toHaveAccessibleDescription(
      "Enter a valid email address, like name@example.com.",
    );
    expect(auth.signInWithPassword).not.toHaveBeenCalled();
  });

  it("routes to /onboarding when onboarding_completed is false and no next is set", async () => {
    auth.signInWithPassword.mockResolvedValue({
      data: { user: { user_metadata: { onboarding_completed: false } } },
      error: null,
    });
    render(<LoginForm next={null} linkError={null} />);

    await userEvent.type(screen.getByLabelText("Email"), "ana@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "secret123");
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));

    expect(router.replace).toHaveBeenCalledWith("/onboarding");
    expect(router.refresh).toHaveBeenCalled();
  });

  it("routes to /dashboard when onboarding_completed is true without next or selected flow", async () => {
    auth.signInWithPassword.mockResolvedValue({
      data: { user: { user_metadata: { onboarding_completed: true } } },
      error: null,
    });
    render(<LoginForm next={null} linkError={null} />);

    await userEvent.type(screen.getByLabelText("Email"), "ana@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "secret123");
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));

    expect(router.replace).toHaveBeenCalledWith("/dashboard");
    expect(router.refresh).toHaveBeenCalled();
  });

  it.each([
    [false, "/onboarding"],
    [true, "/dashboard"],
  ])(
    "redirects an already signed-in user (onboardingCompleted=%s) away from /login",
    (onboardingCompleted, expectedPath) => {
      session = {
        status: "signed-in",
        user: { id: "u1", email: "ana@example.com", firstName: "Ana", onboardingCompleted },
        signOut: vi.fn(),
      };
      render(<LoginForm next={null} linkError={null} />);

      expect(router.replace).toHaveBeenCalledWith(expectedPath);
    },
  );

  it.each([
    ["flow_state_not_found", "This link is no longer valid."],
    ["bad_code_verifier", "Open the link in the same browser you registered with"],
    ["flow_state_expired", "This link has expired."],
  ])("shows link error message for %s", (code, expectedText) => {
    render(<LoginForm next={null} linkError={code} />);
    expect(screen.getByRole("alert")).toHaveTextContent(expectedText);
  });

  it.each([
    [{ status: 0, message: "Failed to fetch" }, "We could not reach the server."],
    [{ code: "over_request_rate_limit", status: 429 }, "Too many attempts."],
    [{ code: "user_banned", status: 403 }, "This account has been suspended."],
  ])("shows %o without navigating", async (error, expectedText) => {
    auth.signInWithPassword.mockResolvedValue({ data: { user: null }, error });
    render(<LoginForm next={null} linkError={null} />);

    await userEvent.type(screen.getByLabelText("Email"), "ana@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "secret123");
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(expectedText);
    expect(router.replace).not.toHaveBeenCalled();
  });
});

describe("RegisterForm", () => {
  async function fillIn(password = "voyage2026") {
    await userEvent.type(screen.getByLabelText("First name"), "Ana");
    await userEvent.type(screen.getByLabelText("Last name"), "Pop");
    await userEvent.type(screen.getByLabelText("Email"), "ana@example.com");
    await userEvent.type(screen.getByLabelText("Password"), password);
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
  }

  it("rejects a weak password without calling Supabase", async () => {
    render(<RegisterForm next={null} />);
    await fillIn("short");

    expect(screen.getByLabelText("Password")).toHaveAccessibleDescription(
      "Use at least 8 characters.",
    );
    expect(auth.signUp).not.toHaveBeenCalled();
  });

  it("registers with the name in user metadata and asks the traveler to check their email", async () => {
    auth.signUp.mockResolvedValue({ data: { user: { id: "u1" }, session: null }, error: null });
    render(<RegisterForm next="/plan" />);
    await fillIn();

    expect(auth.signUp).toHaveBeenCalledWith({
      email: "ana@example.com",
      password: "voyage2026",
      options: {
        data: { first_name: "Ana", last_name: "Pop" },
        emailRedirectTo: `${window.location.origin}/auth/callback?next=%2Fplan`,
      },
    });
    expect(await screen.findByRole("status")).toHaveTextContent(
      "We sent a confirmation link to ana@example.com.",
    );
    expect(screen.getByRole("button", { name: "Resend confirmation email" })).toBeInTheDocument();
  });

  it("continues straight to onboarding when email confirmation is off", async () => {
    auth.signUp.mockResolvedValue({
      data: { user: { id: "u1" }, session: { access_token: "t" } },
      error: null,
    });
    render(<RegisterForm next={null} />);
    await fillIn();

    expect(router.replace).toHaveBeenCalledWith("/onboarding");
  });

  it("shows Supabase errors", async () => {
    auth.signUp.mockResolvedValue({
      data: { user: null, session: null },
      error: { code: "over_email_send_rate_limit", status: 429 },
    });
    render(<RegisterForm next={null} />);
    await fillIn();

    expect(await screen.findByRole("alert")).toHaveTextContent("Too many emails were sent.");
  });

  it("validates missing names, invalid email, and letters-only password before calling Supabase", async () => {
    render(<RegisterForm next={null} />);
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));

    expect(screen.getByLabelText("First name")).toHaveAccessibleDescription(
      "Enter your first name.",
    );
    expect(screen.getByLabelText("Last name")).toHaveAccessibleDescription("Enter your last name.");
    expect(screen.getByLabelText("Email")).toHaveAccessibleDescription("Enter your email address.");
    expect(auth.signUp).not.toHaveBeenCalled();

    await userEvent.type(screen.getByLabelText("First name"), "Ana");
    await userEvent.type(screen.getByLabelText("Last name"), "Pop");
    await userEvent.type(screen.getByLabelText("Email"), "invalid-email");
    await userEvent.type(screen.getByLabelText("Password"), "abcdefgh");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));

    expect(screen.getByLabelText("Email")).toHaveAccessibleDescription(
      "Enter a valid email address, like name@example.com.",
    );
    expect(screen.getByLabelText("Password")).toHaveAccessibleDescription(
      "Use both letters and numbers.",
    );
    expect(auth.signUp).not.toHaveBeenCalled();
  });

  it("shows duplicate account error when user_already_exists is returned", async () => {
    auth.signUp.mockResolvedValue({
      data: { user: null, session: null },
      error: { code: "user_already_exists", status: 422 },
    });
    render(<RegisterForm next={null} />);
    await fillIn();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "An account with this email already exists.",
    );
  });

  it("resends confirmation email, surfaces resend errors, and lets the user change email", async () => {
    auth.signUp.mockResolvedValue({ data: { user: { id: "u1" }, session: null }, error: null });
    auth.resend
      .mockResolvedValueOnce({ error: null })
      .mockResolvedValueOnce({ error: { code: "over_email_send_rate_limit", status: 429 } });

    render(<RegisterForm next="/plan" />);
    await fillIn();

    await userEvent.click(screen.getByRole("button", { name: "Resend confirmation email" }));
    expect(auth.resend).toHaveBeenCalledWith({
      type: "signup",
      email: "ana@example.com",
      options: { emailRedirectTo: `${window.location.origin}/auth/callback?next=%2Fplan` },
    });
    expect(await screen.findByText(/We sent a new link to ana@example.com/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Resend confirmation email" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Too many emails were sent.");

    await userEvent.click(screen.getByRole("button", { name: "Use a different email" }));
    expect(screen.getByRole("button", { name: "Create account" })).toBeInTheDocument();
  });
});
