import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ForgotPasswordForm } from "./ForgotPasswordForm";
import { LoginForm } from "./LoginForm";
import { ResetPasswordForm } from "./ResetPasswordForm";

const auth = { resetPasswordForEmail: vi.fn(), updateUser: vi.fn(), signInWithPassword: vi.fn() };
const router = { replace: vi.fn(), refresh: vi.fn(), push: vi.fn() };
let session: { status: string; user: { onboardingCompleted: boolean } | null };

vi.mock("@/lib/supabase/client", () => ({ createClient: () => ({ auth }) }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));
vi.mock("@/lib/session/SessionProvider", () => ({ useSession: () => session }));
vi.mock("@/lib/session/session-user", () => ({ isSupabaseConfigured: () => true }));

const SIGNED_IN = { status: "signed-in", user: { onboardingCompleted: true } };

beforeEach(() => {
  vi.clearAllMocks();
  window.localStorage.clear();
  session = { status: "signed-out", user: null };
});

describe("LoginForm", () => {
  it("links to the password reset page", () => {
    render(<LoginForm next={null} linkError={null} />);
    expect(screen.getByRole("link", { name: "Forgot password?" })).toHaveAttribute(
      "href",
      "/forgot-password",
    );
  });
});

describe("ForgotPasswordForm", () => {
  async function submit(email = "ana@example.com") {
    await userEvent.type(screen.getByLabelText("Email"), email);
    await userEvent.click(screen.getByRole("button", { name: "Send reset link" }));
  }

  it("validates the email before calling Supabase", async () => {
    render(<ForgotPasswordForm linkError={null} />);
    await userEvent.click(screen.getByRole("button", { name: "Send reset link" }));

    expect(screen.getByLabelText("Email")).toHaveAccessibleDescription("Enter your email address.");
    expect(auth.resetPasswordForEmail).not.toHaveBeenCalled();
  });

  it("asks for a link that returns through /auth/callback and shows a neutral message", async () => {
    auth.resetPasswordForEmail.mockResolvedValue({ data: {}, error: null });
    render(<ForgotPasswordForm linkError={null} />);
    await submit(" ana@example.com ");

    expect(auth.resetPasswordForEmail).toHaveBeenCalledWith("ana@example.com", {
      redirectTo: `${window.location.origin}/auth/callback`,
    });
    expect(await screen.findByRole("status")).toHaveTextContent(
      "If an account exists for ana@example.com, we sent a link",
    );
  });

  it("shows the same message when Supabase reports a problem with the address", async () => {
    auth.resetPasswordForEmail.mockResolvedValue({
      data: null,
      error: { code: "user_not_found", status: 400 },
    });
    render(<ForgotPasswordForm linkError={null} />);
    await submit("nobody@example.com");

    expect(await screen.findByRole("status")).toHaveTextContent(
      "If an account exists for nobody@example.com, we sent a link",
    );
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows rate limit errors, which do not depend on the address", async () => {
    auth.resetPasswordForEmail.mockResolvedValue({
      data: null,
      error: { code: "over_email_send_rate_limit", status: 429 },
    });
    render(<ForgotPasswordForm linkError={null} />);
    await submit();

    expect(await screen.findByRole("alert")).toHaveTextContent("Too many emails were sent.");
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("explains an expired reset link and lets the traveler ask for another", async () => {
    auth.resetPasswordForEmail.mockResolvedValue({ data: {}, error: null });
    render(<ForgotPasswordForm linkError="otp_expired" />);

    expect(screen.getByRole("alert")).toHaveTextContent(
      "This link has expired. Request a new one.",
    );
    await submit();
    expect(auth.resetPasswordForEmail).toHaveBeenCalled();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("rejects an invalid email format without calling Supabase", async () => {
    render(<ForgotPasswordForm linkError={null} />);
    await submit("not-an-email");

    expect(screen.getByLabelText("Email")).toHaveAccessibleDescription(
      "Enter a valid email address, like name@example.com.",
    );
    expect(auth.resetPasswordForEmail).not.toHaveBeenCalled();
  });

  it("shows network errors instead of the neutral confirmation", async () => {
    auth.resetPasswordForEmail.mockResolvedValue({
      data: null,
      error: { status: 0, message: "Failed to fetch" },
    });
    render(<ForgotPasswordForm linkError={null} />);
    await submit();

    expect(await screen.findByRole("alert")).toHaveTextContent("We could not reach the server.");
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("updates the button label after sending and links back to Log in", async () => {
    auth.resetPasswordForEmail.mockResolvedValue({ data: {}, error: null });
    render(<ForgotPasswordForm linkError={null} />);
    await submit();

    expect(await screen.findByRole("button", { name: "Send the link again" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to log in" })).toHaveAttribute("href", "/login");
  });
});

describe("ResetPasswordForm", () => {
  async function fillIn(password: string, confirmation = password) {
    await userEvent.type(screen.getByLabelText("New password"), password);
    await userEvent.type(screen.getByLabelText("Confirm new password"), confirmation);
    await userEvent.click(screen.getByRole("button", { name: "Save new password" }));
  }

  it("shows the expired link message with a way to request a new email when there is no session", () => {
    render(<ResetPasswordForm />);

    expect(screen.getByRole("alert")).toHaveTextContent("This reset link has expired");
    expect(screen.getByRole("link", { name: "Request a new link" })).toHaveAttribute(
      "href",
      "/forgot-password",
    );
    expect(screen.queryByLabelText("New password")).not.toBeInTheDocument();
  });

  it("shows nothing until the session is known", () => {
    session = { status: "loading", user: null };
    const { container } = render(<ResetPasswordForm />);
    expect(container).toBeEmptyDOMElement();
  });

  it("applies the registration password rules", async () => {
    session = SIGNED_IN;
    render(<ResetPasswordForm />);
    await fillIn("short");

    expect(screen.getByLabelText("New password")).toHaveAccessibleDescription(
      "Use at least 8 characters.",
    );
    expect(auth.updateUser).not.toHaveBeenCalled();
  });

  it("requires both passwords to match", async () => {
    session = SIGNED_IN;
    render(<ResetPasswordForm />);
    await fillIn("voyage2026", "voyage2027");

    expect(screen.getByLabelText("Confirm new password")).toHaveAccessibleDescription(
      "The passwords do not match.",
    );
    expect(auth.updateUser).not.toHaveBeenCalled();
  });

  it("saves the password and continues signed in", async () => {
    session = SIGNED_IN;
    auth.updateUser.mockResolvedValue({
      data: { user: { user_metadata: { onboarding_completed: true } } },
      error: null,
    });
    render(<ResetPasswordForm />);
    await fillIn("voyage2026");

    expect(auth.updateUser).toHaveBeenCalledWith({ password: "voyage2026" });
    expect(router.replace).toHaveBeenCalledWith("/dashboard");
  });

  it("continues to onboarding when the profile is not finished", async () => {
    session = SIGNED_IN;
    auth.updateUser.mockResolvedValue({ data: { user: { user_metadata: {} } }, error: null });
    render(<ResetPasswordForm />);
    await fillIn("voyage2026");

    expect(router.replace).toHaveBeenCalledWith("/onboarding");
  });

  it("shows Supabase errors and stays on the page", async () => {
    session = SIGNED_IN;
    auth.updateUser.mockResolvedValue({
      data: { user: null },
      error: { code: "same_password", status: 422 },
    });
    render(<ResetPasswordForm />);
    await fillIn("voyage2026");

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Choose a password you have not used before.",
    );
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("requires both letters and numbers in the new password", async () => {
    session = SIGNED_IN;
    render(<ResetPasswordForm />);
    await fillIn("abcdefgh");

    expect(screen.getByLabelText("New password")).toHaveAccessibleDescription(
      "Use both letters and numbers.",
    );
    expect(auth.updateUser).not.toHaveBeenCalled();
  });

  it("respects the chosen homepage flow after saving the new password", async () => {
    window.localStorage.setItem("voyage:selected-flow", "plan");
    session = SIGNED_IN;
    auth.updateUser.mockResolvedValue({
      data: { user: { user_metadata: { onboarding_completed: true } } },
      error: null,
    });
    render(<ResetPasswordForm />);
    await fillIn("voyage2026");

    expect(router.replace).toHaveBeenCalledWith("/plan");
  });
});
