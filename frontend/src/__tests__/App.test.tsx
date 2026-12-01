import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../App";
import { api } from "../api";
import { renderApp } from "../test/render";

vi.mock("../api", () => ({ api: { get: vi.fn(), post: vi.fn() } }));

const dashboard = {
  sales: 1200, purchases: 800, gross_margin: 400, inventory_value: 2500,
  receivables: 300, payables: 100, cash_in: 90, cash_out: 20,
  low_stock: 1, pending_orders: 2, recent: [],
};

afterEach(() => {
  localStorage.clear();
});

describe("application access and navigation", () => {
  it("redirects unauthenticated users to sign-in", () => {
    renderApp(<App />, ["/inventory"]);
    expect(screen.getByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
  });

  it("opens the dashboard for an authenticated user", async () => {
    localStorage.setItem("access_token", "access-token");
    vi.mocked(api.get).mockResolvedValue({ data: dashboard } as never);

    renderApp(<App />);

    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect(screen.getByText("₹1,200")).toBeInTheDocument();
  });

  it("navigates to parties and signs out", async () => {
    const user = userEvent.setup();
    localStorage.setItem("access_token", "access-token");
    vi.mocked(api.get).mockImplementation(async (url) => ({
      data: url === "/api/v1/dashboard" ? dashboard : { items: [] },
    } as never));

    renderApp(<App />);
    await screen.findByRole("heading", { name: "Dashboard" });
    await user.click(screen.getByRole("button", { name: /parties/i }));
    expect(await screen.findByRole("heading", { name: "Parties" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /sign out/i }));
    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
    expect(localStorage.getItem("access_token")).toBeNull();
  });

  it("logs in and transitions to the authenticated dashboard", async () => {
    const user = userEvent.setup();
    vi.mocked(api.post).mockResolvedValue({ data: { access_token: "new-token" } } as never);
    vi.mocked(api.get).mockResolvedValue({ data: dashboard } as never);

    renderApp(<App />, ["/login"]);

    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect(api.post).toHaveBeenCalledWith("/api/v1/auth/login", {
      email: "owner@distribuerp.test", password: "Owner@123",
    });
    expect(localStorage.getItem("access_token")).toBe("new-token");
  });

  it("shows a sign-in error when authentication fails", async () => {
    const user = userEvent.setup();
    vi.mocked(api.post).mockRejectedValue(new Error("unauthorized"));

    renderApp(<App />, ["/login"]);
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByText("Invalid email or password")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign in" })).toBeEnabled();
  });

  it("disables sign-in while the request is pending", async () => {
    const user = userEvent.setup();
    vi.mocked(api.post).mockReturnValue(new Promise(() => {}) as never);

    renderApp(<App />, ["/login"]);
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(screen.getByRole("button", { name: "Signing in..." })).toBeDisabled();
  });
});
