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

vi.mock("@/lib/supabase/client", () => ({ createClient: () => ({ auth }) }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));
vi.mock("@/lib/session/SessionProvider", () => ({
  useSession: () => ({ status: "signed-out", user: null, signOut: vi.fn() }),
}));
vi.mock("@/lib/session/session-user", () => ({ isSupabaseConfigured: () => true }));

beforeEach(() => {
  vi.clearAllMocks();
  window.localStorage.clear();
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
});
