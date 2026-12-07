import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { SiteHeader } from "./SiteHeader";

describe("SiteHeader", () => {
  it("links the logo home with an accessible name", () => {
    render(<SiteHeader user={null} />);
    expect(screen.getByRole("link", { name: "Voyage home" })).toHaveAttribute("href", "/");
  });

  it("links Home for everyone and shows Dashboard only when signed in", () => {
    const { rerender } = render(<SiteHeader user={null} />);
    expect(screen.getByRole("link", { name: "Home" })).toHaveAttribute("href", "/");
    expect(screen.queryByRole("link", { name: "Dashboard" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "City map" })).not.toBeInTheDocument();

    rerender(<SiteHeader user={{ firstName: "Ana" }} onLogout={() => {}} />);
    expect(screen.getAllByRole("link", { name: "Home" })[0]).toHaveAttribute("href", "/");
    expect(screen.getAllByRole("link", { name: "Dashboard" })[0]).toHaveAttribute(
      "href",
      "/dashboard",
    );
    expect(screen.queryByRole("link", { name: "City map" })).not.toBeInTheDocument();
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

  it("greets the signed-in traveler by first name with Logout and no Account link", async () => {
    const onLogout = vi.fn();
    render(<SiteHeader user={{ firstName: "Ana" }} onLogout={onLogout} />);

    expect(screen.getAllByText("Hello, Ana").length).toBeGreaterThan(0);
    expect(screen.queryByRole("link", { name: "Account" })).not.toBeInTheDocument();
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

  it("does not show Admin, Account, or City map links in the header even for admins", () => {
    render(<SiteHeader user={{ firstName: "Ana", isAdmin: true }} onLogout={() => {}} />);
    expect(screen.queryByRole("link", { name: "Admin" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Account" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "City map" })).not.toBeInTheDocument();
  });
});
