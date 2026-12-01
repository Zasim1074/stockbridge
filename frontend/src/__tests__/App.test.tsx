import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../App";
import { api, clearAccessToken, refreshAccessToken, sessionErrorMessage, setAccessToken } from "../services/apiClient";
import { renderApp } from "../test/render";

vi.mock("../services/apiClient", () => ({
  api: { get: vi.fn(), post: vi.fn() },
  apiErrorMessage: (_error: unknown, fallback: string) => fallback,
  clearAccessToken: vi.fn(),
  refreshAccessToken: vi.fn(),
  sessionErrorMessage: vi.fn(() => ""),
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
    expect(screen.queryByText("Checking your session...")).not.toBeInTheDocument();
  });

  it("restores an authenticated session after the page loads", async () => {
    vi.mocked(refreshAccessToken).mockResolvedValue("access-token");
    vi.mocked(api.get).mockImplementation(async (url) => ({
      data: url === "/api/v1/auth/me" ? { role: "owner", full_name: "Demo Owner", email: "owner@stockbridge.test" } : dashboard,
    } as never));

    renderApp(<App />);

    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect(refreshAccessToken).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("heading", { name: "Business at a glance" })).toBeInTheDocument();
    expect(screen.getByText("₹1,200")).toBeInTheDocument();
  });

  it("does not render a global header on authenticated pages", async () => {
    const user = userEvent.setup();
    vi.mocked(refreshAccessToken).mockResolvedValue("access-token");
    vi.mocked(api.get).mockImplementation(async (url) => ({
      data: url === "/api/v1/auth/me" ? { role: "owner", full_name: "Demo Owner", email: "owner@stockbridge.test" } : dashboard,
    } as never));

    renderApp(<App />);

    await screen.findByRole("heading", { name: "Dashboard" });
    expect(screen.queryByRole("banner")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Notification settings" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Open profile menu" })).toBeInTheDocument();
    const navigationToggle = screen.getByRole("button", { name: "Toggle navigation" });
    await user.click(navigationToggle);
    expect(navigationToggle).toHaveAttribute("aria-expanded", "true");
  });

  it("shows sign-in and a connection notice when session refresh cannot reach the backend", async () => {
    vi.mocked(refreshAccessToken).mockRejectedValue(new Error("network unavailable"));
    vi.mocked(sessionErrorMessage).mockReturnValue("Unable to reach the backend. Check your connection, API URL, and server CORS settings.");

    renderApp(<App />);

    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Unable to reach the backend");
    expect(screen.queryByText("Checking your session...")).not.toBeInTheDocument();
  });

  it("returns an expired session to sign-in", async () => {
    vi.mocked(refreshAccessToken).mockResolvedValue("access-token");
    vi.mocked(api.get).mockImplementation(async (url) => ({
      data: url === "/api/v1/auth/me" ? { role: "owner", full_name: "Demo Owner", email: "owner@stockbridge.test" } : dashboard,
    } as never));

    renderApp(<App />);
    await screen.findByRole("heading", { name: "Dashboard" });
    window.dispatchEvent(new CustomEvent("session-expired", { detail: "Your session expired. Please sign in again." }));

    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Your session expired");
  });

  it("redirects non-owners away from owner-only administration routes", async () => {
    vi.mocked(refreshAccessToken).mockResolvedValue("access-token");
    vi.mocked(api.get).mockImplementation(async (url) => ({
      data: url === "/api/v1/auth/me" ? { role: "salesperson", full_name: "Sales User", email: "sales@stockbridge.test" } : dashboard,
    } as never));

    renderApp(<App />, ["/audit"]);

    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Audit log" })).not.toBeInTheDocument();
  });

  it("limits navigation and direct routes to the signed-in operational role", async () => {
    vi.mocked(refreshAccessToken).mockResolvedValue("access-token");
    vi.mocked(api.get).mockImplementation(async (url) => ({
      data: url === "/api/v1/auth/me" ? { role: "salesperson", full_name: "Sales User", email: "sales@stockbridge.test" } : dashboard,
    } as never));

    renderApp(<App />, ["/inventory-operations"]);

    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sales" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Stock operations" })).not.toBeInTheDocument();
  });

  it("limits dashboard metrics to the signed-in operational role", async () => {
    vi.mocked(refreshAccessToken).mockResolvedValue("access-token");
    vi.mocked(api.get).mockImplementation(async (url) => ({
      data: url === "/api/v1/auth/me" ? { role: "warehouse_staff", full_name: "Warehouse User" } : dashboard,
    } as never));

    renderApp(<App />);

    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Today’s stock priorities" })).toBeInTheDocument();
    expect(screen.getByText("Items below reorder point")).toBeInTheDocument();
    expect(screen.getByText("Inventory value")).toBeInTheDocument();
    expect(screen.getAllByText("Pending orders")).toHaveLength(2);
    expect(screen.queryByText("Receivables")).not.toBeInTheDocument();
    expect(screen.queryByText("Payables")).not.toBeInTheDocument();
  });

  it("navigates to parties and signs out", async () => {
    const user = userEvent.setup();
    vi.mocked(refreshAccessToken).mockResolvedValue("access-token");
    vi.mocked(api.post).mockResolvedValue({ data: {} } as never);
    vi.mocked(api.get).mockImplementation(async (url) => ({
      data: url === "/api/v1/auth/me" ? { role: "owner", full_name: "Demo Owner", email: "owner@stockbridge.test" }
        : url === "/api/v1/dashboard" ? dashboard : { items: [] },
    } as never));

    renderApp(<App />);
    await screen.findByRole("heading", { name: "Dashboard" });
    await user.click(screen.getByRole("button", { name: /parties/i }));
    expect(await screen.findByRole("heading", { name: "Parties" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Open profile menu" }));
    await user.click(screen.getByRole("button", { name: /sign out/i }));
    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
    expect(api.post).toHaveBeenCalledWith("/api/v1/auth/logout");
    expect(clearAccessToken).toHaveBeenCalled();
  });

  it("changes the password from a separate profile dialog", async () => {
    const user = userEvent.setup();
    vi.mocked(refreshAccessToken).mockResolvedValue("access-token");
    vi.mocked(api.get).mockImplementation(async (url) => ({
      data: url === "/api/v1/auth/me" ? { role: "owner", full_name: "Demo Owner", email: "owner@stockbridge.test" } : dashboard,
    } as never));
    vi.mocked(api.post).mockResolvedValue({ data: {} } as never);

    renderApp(<App />);
    await screen.findByRole("heading", { name: "Dashboard" });
    await user.click(screen.getByRole("button", { name: "Open profile menu" }));
    expect(screen.queryByLabelText("Current password")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /password & security/i }));
    await user.type(screen.getByLabelText("Current password"), "Owner@123");
    await user.type(screen.getByLabelText("New password"), "NewOwner@1234");
    await user.click(screen.getByRole("button", { name: "Update password" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/api/v1/auth/change-password", {
      current_password: "Owner@123", new_password: "NewOwner@1234",
    }));
  });

  it("logs in and transitions to the authenticated dashboard", async () => {
    const user = userEvent.setup();
    vi.mocked(refreshAccessToken).mockRejectedValue(new Error("no refresh session"));
    vi.mocked(api.post).mockResolvedValue({ data: { access_token: "new-token" } } as never);
    vi.mocked(api.get).mockImplementation(async (url) => ({
      data: url === "/api/v1/auth/me" ? { role: "owner", full_name: "Demo Owner", email: "owner@stockbridge.test" } : dashboard,
    } as never));

    renderApp(<App />, ["/login"]);

    await user.type(await screen.findByLabelText("Email address"), "owner@stockbridge.test");
    await user.type(screen.getByLabelText("Password"), "Owner@123");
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
    await user.type(await screen.findByLabelText("Email address"), "owner@stockbridge.test");
    await user.type(screen.getByLabelText("Password"), "Owner@123");
    await user.click(await screen.findByRole("button", { name: "Sign in" }));

    expect(await screen.findByText("Invalid email or password")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign in" })).toBeEnabled();
  });

  it("disables sign-in while the request is pending", async () => {
    const user = userEvent.setup();
    vi.mocked(refreshAccessToken).mockRejectedValue(new Error("no refresh session"));
    vi.mocked(api.post).mockReturnValue(new Promise(() => {}) as never);

    renderApp(<App />, ["/login"]);
    await user.type(await screen.findByLabelText("Email address"), "owner@stockbridge.test");
    await user.type(screen.getByLabelText("Password"), "Owner@123");
    await user.click(await screen.findByRole("button", { name: "Sign in" }));

    expect(screen.getByRole("button", { name: "Signing in..." })).toBeDisabled();
  });
});
