import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { AccountSection } from "./AccountSection";

describe("AccountSection", () => {
  it("starts collapsed and expands from the heading button", async () => {
    render(
      <AccountSection title="Account details" summary="Name, email and password">
        <button type="button">Save name</button>
      </AccountSection>,
    );

    const toggle = screen.getByRole("button", { name: "Account details" });
    const panel = document.getElementById(toggle.getAttribute("aria-controls")!)!;
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    // Collapsed content is inert: not focusable and hidden from assistive technology.
    expect(panel).toHaveAttribute("inert");

    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(panel).not.toHaveAttribute("inert");
  });

  it("has no expand control when it is not collapsible", () => {
    render(
      <AccountSection title="Your travel profile" collapsible={false}>
        <p>Take the quiz</p>
      </AccountSection>,
    );

    expect(screen.getByRole("heading", { name: "Your travel profile" })).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(screen.getByText("Take the quiz")).toBeVisible();
  });

  it("starts collapsed when keyed from non-collapsible to collapsible", () => {
    const { rerender } = render(
      <AccountSection key="locked" title="Your travel profile" collapsible={false}>
        <p>Take the quiz</p>
      </AccountSection>,
    );
    expect(screen.queryByRole("button")).not.toBeInTheDocument();

    rerender(
      <AccountSection key="ready" title="Your travel profile" collapsible>
        <p>Saved profile</p>
      </AccountSection>,
    );

    const toggle = screen.getByRole("button", { name: "Your travel profile" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
  });
});
