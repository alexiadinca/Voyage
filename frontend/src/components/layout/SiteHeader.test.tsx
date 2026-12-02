import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { SiteHeader } from "./SiteHeader";

describe("SiteHeader", () => {
  it("links the logo home with an accessible name", () => {
    render(<SiteHeader user={null} />);
    expect(screen.getByRole("link", { name: "Voyage home" })).toHaveAttribute("href", "/");
  });

  it.each([null, { firstName: "Ana" }])("links to the city map for everyone (%o)", (user) => {
    render(<SiteHeader user={user} />);
    expect(screen.getByRole("link", { name: "City map" })).toHaveAttribute("href", "/destinations");
  });

  it("shows Log in and Register when signed out", () => {
    render(<SiteHeader user={null} />);
    const nav = screen.getByRole("navigation", { name: "Account" });
    expect(within(nav).getByRole("link", { name: "Log in" })).toHaveAttribute("href", "/login");
    expect(within(nav).getByRole("link", { name: "Register" })).toHaveAttribute(
      "href",
      "/register",
    );
    expect(within(nav).queryByText(/Hello/)).not.toBeInTheDocument();
  });

  it("greets the signed-in traveler by first name with Account and Logout", async () => {
    const onLogout = vi.fn();
    render(<SiteHeader user={{ firstName: "Ana" }} onLogout={onLogout} />);

    expect(screen.getAllByText("Hello, Ana").length).toBeGreaterThan(0);
    expect(screen.getAllByRole("link", { name: "Account" })[0]).toHaveAttribute("href", "/profile");
    expect(screen.queryByRole("link", { name: "Log in" })).not.toBeInTheDocument();

    await userEvent.click(screen.getAllByRole("button", { name: "Logout" })[0]);
    expect(onLogout).toHaveBeenCalledOnce();
  });

  it("opens and closes the compact account menu", async () => {
    render(<SiteHeader user={{ firstName: "Ana" }} onLogout={() => {}} />);
    const toggle = screen.getByRole("button", { name: "Menu" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");

    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");

    await userEvent.keyboard("{Escape}");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(toggle).toHaveFocus();
  });

  it("hides the Admin link for normal users and shows it for admins", () => {
    const { rerender } = render(<SiteHeader user={{ firstName: "Ana", isAdmin: false }} />);
    expect(screen.queryByRole("link", { name: "Admin" })).not.toBeInTheDocument();

    rerender(<SiteHeader user={{ firstName: "Ana", isAdmin: true }} />);
    const adminLinks = screen.getAllByRole("link", { name: "Admin" });
    expect(adminLinks.length).toBeGreaterThan(0);
    expect(adminLinks[0]).toHaveAttribute("href", "/admin");
  });
});
