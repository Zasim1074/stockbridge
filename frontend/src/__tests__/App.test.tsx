import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../App";
import { api, clearAccessToken, refreshAccessToken, setAccessToken } from "../services/apiClient";
import { renderApp } from "../test/render";

vi.mock("../services/apiClient", () => ({
  api: { get: vi.fn(), post: vi.fn() },
  apiErrorMessage: (_error: unknown, fallback: string) => fallback,
  clearAccessToken: vi.fn(),
  refreshAccessToken: vi.fn(),
  setAccessToken: vi.fn(),
}));

const dashboard = {
  sales: 1200, purchases: 800, gross_margin: 400, inventory_value: 2500,
  receivables: 300, payables: 100, cash_in: 90, cash_out: 20,
  low_stock: 1, pending_orders: 2, recent: [],
};

afterEach(() => {
  localStorage.clear();
});

describe("application access and navigation", () => {
  it("redirects unauthenticated users to sign-in", async () => {
    vi.mocked(refreshAccessToken).mockRejectedValue(new Error("no refresh session"));
    renderApp(<App />, ["/inventory"]);
    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
  });

  it("opens the dashboard for an authenticated user", async () => {
    vi.mocked(refreshAccessToken).mockResolvedValue("access-token");
    vi.mocked(api.get).mockResolvedValue({ data: dashboard } as never);

    renderApp(<App />);

    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect(screen.getByText("₹1,200")).toBeInTheDocument();
  });

  it("navigates to parties and signs out", async () => {
    const user = userEvent.setup();
    vi.mocked(refreshAccessToken).mockResolvedValue("access-token");
    vi.mocked(api.post).mockResolvedValue({ data: {} } as never);
    vi.mocked(api.get).mockImplementation(async (url) => ({
      data: url === "/api/v1/dashboard" ? dashboard : { items: [] },
    } as never));

    renderApp(<App />);
    await screen.findByRole("heading", { name: "Dashboard" });
    await user.click(screen.getByRole("button", { name: /parties/i }));
    expect(await screen.findByRole("heading", { name: "Parties" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /sign out/i }));
    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
    expect(api.post).toHaveBeenCalledWith("/api/v1/auth/logout");
    expect(clearAccessToken).toHaveBeenCalled();
  });

  it("logs in and transitions to the authenticated dashboard", async () => {
    const user = userEvent.setup();
    vi.mocked(refreshAccessToken).mockRejectedValue(new Error("no refresh session"));
    vi.mocked(api.post).mockResolvedValue({ data: { access_token: "new-token" } } as never);
    vi.mocked(api.get).mockResolvedValue({ data: dashboard } as never);

    renderApp(<App />, ["/login"]);

    await user.click(await screen.findByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect(api.post).toHaveBeenCalledWith("/api/v1/auth/login", {
      email: "owner@stockbridge.test", password: "Owner@123", captcha_token: "test-captcha-token",
    });
    expect(setAccessToken).toHaveBeenCalledWith("new-token");
  });

  it("shows a sign-in error when authentication fails", async () => {
    const user = userEvent.setup();
    vi.mocked(refreshAccessToken).mockRejectedValue(new Error("no refresh session"));
    vi.mocked(api.post).mockRejectedValue(new Error("unauthorized"));

    renderApp(<App />, ["/login"]);
    await user.click(await screen.findByRole("button", { name: "Sign in" }));

    expect(await screen.findByText("Invalid email or password")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign in" })).toBeEnabled();
  });

  it("disables sign-in while the request is pending", async () => {
    const user = userEvent.setup();
    vi.mocked(refreshAccessToken).mockRejectedValue(new Error("no refresh session"));
    vi.mocked(api.post).mockReturnValue(new Promise(() => {}) as never);

    renderApp(<App />, ["/login"]);
    await user.click(await screen.findByRole("button", { name: "Sign in" }));

    expect(screen.getByRole("button", { name: "Signing in..." })).toBeDisabled();
  });
});
