import { describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { api } from "../services/apiClient";
import Dashboard from "../pages/Dashboard";
import Documents from "../pages/Documents";
import Inventory from "../pages/Inventory";
import Parties from "../pages/Parties";
import Products from "../pages/Products";
import Reports from "../pages/Reports";
import Warehouses from "../pages/Warehouses";
import AdminUsers from "../pages/Users";
import Audit from "../pages/Audit";
import Returns from "../pages/Returns";
import StockOperations from "../pages/StockOperations";
import Expenses from "../pages/Expenses";
import Approvals from "../pages/Approvals";
import OrganizationSettings from "../pages/OrganizationSettings";
import { renderApp } from "../test/render";

vi.mock("../services/apiClient", () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn() },
  apiErrorMessage: (_error: unknown, fallback: string) => fallback,
}));

describe("dashboard", () => {
  it("shows loading, then dashboard metrics and empty activity", async () => {
    let resolveRequest!: (response: { data: object }) => void;
    vi.mocked(api.get).mockReturnValue(new Promise((resolve) => { resolveRequest = resolve; }) as never);

    renderApp(<Dashboard />);
    expect(screen.getByText("Loading dashboard...")).toBeInTheDocument();

    resolveRequest({
      data: {
        sales: 100, purchases: 50, gross_margin: 50, inventory_value: 75,
        receivables: 20, payables: 10, cash_in: 4, cash_out: 2,
        low_stock: 0, pending_orders: 0, recent: [],
      },
    });

    expect(await screen.findByText("₹100")).toBeInTheDocument();
    expect(screen.getByText("No recent activity")).toBeInTheDocument();
  });

  it("shows a useful error when dashboard loading fails", async () => {
    vi.mocked(api.get).mockRejectedValue(new Error("network error"));
    renderApp(<Dashboard />);
    expect(await screen.findByText("Unable to load dashboard data.")).toBeInTheDocument();
  });
});

describe("parties", () => {
  it("hides party create and edit actions from warehouse staff", async () => {
    vi.mocked(api.get).mockResolvedValue({
      data: { items: [{ id: "p1", code: "C1", name: "Metro Retail", kind: "customer", credit_limit: 500, credit_days: 30, is_active: true }] },
    } as never);

    renderApp(<Parties role="warehouse_staff" />);

    expect(await screen.findByText("Metro Retail")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /new party/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
  });

  it("lists and searches parties", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockResolvedValue({
      data: { items: [{ id: "p1", code: "C1", name: "Metro Retail", kind: "customer", credit_limit: 500, credit_days: 30, is_active: true }] },
    } as never);

    renderApp(<Parties />);
    expect(await screen.findByText("Metro Retail")).toBeInTheDocument();
    await user.type(screen.getByPlaceholderText("Search parties"), "Metro");

    await waitFor(() => expect(api.get).toHaveBeenLastCalledWith("/api/v1/parties", { params: { search: "Metro" } }));
  });

  it("creates a party and closes the form on success", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockResolvedValue({ data: { items: [] } } as never);
    vi.mocked(api.post).mockResolvedValue({ data: {} } as never);

    renderApp(<Parties />);
    await user.click(await screen.findByRole("button", { name: /new party/i }));
    await user.type(screen.getByLabelText("Code"), "C-100");
    await user.type(screen.getByLabelText("Name"), "Corner Shop");
    await user.click(screen.getByRole("button", { name: "Create" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/api/v1/parties", {
      code: "C-100", name: "Corner Shop", kind: "customer", credit_limit: 0, credit_days: 0,
    }));
    await waitFor(() => expect(screen.queryByRole("heading", { name: "Create party" })).not.toBeInTheDocument());
  });

  it("shows an error and keeps the party form open when creation fails", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockResolvedValue({ data: { items: [] } } as never);
    vi.mocked(api.post).mockRejectedValue(new Error("server error"));

    renderApp(<Parties />);
    await user.click(await screen.findByRole("button", { name: /new party/i }));
    await user.type(screen.getByLabelText("Code"), "C-500");
    await user.type(screen.getByLabelText("Name"), "Failed Shop");
    await user.click(screen.getByRole("button", { name: "Create" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Unable to create party");
    expect(screen.getByRole("heading", { name: "Create party" })).toBeInTheDocument();
  });

  it("shows an error when the parties request fails", async () => {
    vi.mocked(api.get).mockRejectedValue(new Error("network error"));
    renderApp(<Parties />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Unable to load parties");
  });

  it("loads party details and updates a party", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockImplementation(async (url) => ({
      data: url.includes("/ledger") ? [] : {
        items: [{ id: "p1", code: "C1", name: "Metro Retail", kind: "customer", credit_limit: 500, credit_days: 30, is_active: true }],
      },
    } as never));
    vi.mocked(api.put).mockResolvedValue({ data: {} } as never);

    renderApp(<Parties />);
    await user.click(await screen.findByRole("button", { name: "Details" }));
    expect(await screen.findByText("No posted ledger entries.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Close" }));
    await user.click(screen.getByRole("button", { name: "Edit" }));
    await user.clear(screen.getByLabelText("Name"));
    await user.type(screen.getByLabelText("Name"), "Updated Retail");
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    await waitFor(() => expect(api.put).toHaveBeenCalledWith("/api/v1/parties/p1", expect.objectContaining({
      code: "C1", name: "Updated Retail", kind: "customer",
    })));
  });
});

describe("products and inventory", () => {
  it("loads and filters products", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockResolvedValue({
      data: { items: [{ id: "sku1", sku: "RICE-1", name: "Rice", category: "Food", unit: "bag", standard_cost: 10, selling_price: 15, reorder_point: 5, is_active: true }] },
    } as never);

    renderApp(<Products />);
    expect(await screen.findByText("Rice")).toBeInTheDocument();
    await user.type(screen.getByPlaceholderText("Search products"), "Rice");
    await waitFor(() => expect(api.get).toHaveBeenLastCalledWith("/api/v1/products", { params: { search: "Rice" } }));
  });

  it("renders inventory availability and highlights low stock", async () => {
    vi.mocked(api.get).mockResolvedValue({
      data: [{ id: "b1", sku: "RICE-1", product: "Rice", warehouse: "Main", physical: 5, reserved: 2, available: 3, average_cost: 10, value: 50, reorder_point: 4 }],
    } as never);

    renderApp(<Inventory />);
    expect(await screen.findByText("Rice")).toBeInTheDocument();
    expect(screen.getByText("3")).toHaveClass("danger");
    expect(screen.getByText("₹50")).toBeInTheDocument();
  });

  it("shows errors instead of a misleading empty product or inventory list", async () => {
    vi.mocked(api.get).mockRejectedValue(new Error("network error"));
    const { unmount } = renderApp(<Products />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Unable to load products");

    unmount();
    renderApp(<Inventory />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Unable to load inventory balances");
  });

  it("creates and edits products", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockResolvedValue({
      data: { items: [{ id: "sku1", sku: "RICE-1", name: "Rice", category: "Food", unit: "bag", standard_cost: 10, selling_price: 15, reorder_point: 5, is_active: true }] },
    } as never);
    vi.mocked(api.post).mockResolvedValue({ data: {} } as never);
    vi.mocked(api.put).mockResolvedValue({ data: {} } as never);

    renderApp(<Products />);
    await screen.findByText("Rice");
    await user.click(screen.getByRole("button", { name: "New product" }));
    await user.type(screen.getByLabelText("SKU"), "OIL-1");
    await user.type(screen.getByLabelText("Name"), "Cooking Oil");
    await user.click(screen.getByRole("button", { name: "Create" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/api/v1/products", expect.objectContaining({
      sku: "OIL-1", name: "Cooking Oil",
    })));

    await user.click(screen.getByRole("button", { name: "Details" }));
    expect(screen.getByText("RICE-1 · Food")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Close" }));
    await user.click(screen.getByRole("button", { name: "Edit" }));
    await user.clear(screen.getByLabelText("Name"));
    await user.type(screen.getByLabelText("Name"), "Rice Premium");
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(api.put).toHaveBeenCalledWith("/api/v1/products/sku1", expect.objectContaining({
      sku: "RICE-1", name: "Rice Premium",
    })));
  });
});

describe("warehouse management", () => {
  it("creates and edits a warehouse", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockResolvedValue({
      data: [{ id: "w1", organization_id: "org1", code: "MAIN", name: "Main Warehouse", address: "Mumbai" }],
    } as never);
    vi.mocked(api.post).mockResolvedValue({ data: {} } as never);
    vi.mocked(api.put).mockResolvedValue({ data: {} } as never);

    renderApp(<Warehouses />);
    await screen.findByText("Main Warehouse");
    await user.click(screen.getByRole("button", { name: "New warehouse" }));
    await user.type(screen.getByLabelText("Code"), "WH-2");
    await user.type(screen.getByLabelText("Name"), "East Warehouse");
    await user.click(screen.getByRole("button", { name: "Create" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/api/v1/warehouses", {
      code: "WH-2", name: "East Warehouse", address: undefined,
    }));

    await user.click(screen.getByRole("button", { name: "Edit" }));
    await user.clear(screen.getByLabelText("Name"));
    await user.type(screen.getByLabelText("Name"), "Updated Main");
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(api.put).toHaveBeenCalledWith("/api/v1/warehouses/w1", {
      code: "MAIN", name: "Updated Main", address: "Mumbai",
    }));
  });
});

describe("administration", () => {
  it("creates a user and records role updates", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockResolvedValue({ data: [] } as never);
    vi.mocked(api.post).mockResolvedValue({ data: {} } as never);

    renderApp(<AdminUsers />);
    await user.click(await screen.findByRole("button", { name: /new user/i }));
    await user.type(screen.getByLabelText("Email"), "clerk@example.com");
    await user.type(screen.getByLabelText("Full name"), "Warehouse Clerk");
    await user.type(screen.getByLabelText(/Temporary password/), "A-secure-temp-password");
    await user.selectOptions(screen.getByLabelText("Role"), "warehouse_staff");
    await user.click(screen.getByRole("button", { name: "Create user" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/api/v1/users", {
      email: "clerk@example.com",
      full_name: "Warehouse Clerk",
      password: "A-secure-temp-password",
      role: "warehouse_staff",
    }));
  });

  it("shows scoped audit activity", async () => {
    vi.mocked(api.get).mockResolvedValue({ data: [{
      id: "audit-1", action: "user.create", entity_type: "User", entity_id: "user-1",
      actor_id: "owner-1", details: { role: "salesperson" }, created_at: "2026-01-01T10:00:00Z",
    }] } as never);

    renderApp(<Audit />);

    expect(await screen.findByText("User Create")).toBeInTheDocument();
    expect(screen.getByText("Role: salesperson")).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith("/api/v1/audit");
  });
});

describe("returns", () => {
  it("submits a quantity-limited sales return for inspection", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockImplementation(async (url) => {
      if (url === "/api/v1/invoices") return { data: [{
        id: "invoice-1", number: "SI-000001", party_id: "customer-1", outstanding: 0,
        items: [{ id: "invoice-line-1", product_id: "product-1", quantity: 3, unit_price: 150, tax_rate: 0 }],
      }] } as never;
      if (url === "/api/v1/products") return { data: { items: [
        { id: "product-1", sku: "RICE-1", name: "Rice" },
      ] } } as never;
      return { data: [] } as never;
    });
    vi.mocked(api.post).mockResolvedValue({ data: {} } as never);

    renderApp(<Returns kind="sales" />);
    await user.click(await screen.findByRole("button", { name: "Create return" }));
    await user.selectOptions(screen.getByLabelText("Posted source invoice"), "invoice-1");
    await user.type(await screen.findByLabelText("Return quantity Rice"), "1");
    await user.type(screen.getByLabelText("Return reason"), "Damaged packaging");
    await user.click(screen.getByRole("button", { name: "Submit for inspection" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/api/v1/returns/sales", {
      invoice_id: "invoice-1",
      reason: "Damaged packaging",
      items: [{ invoice_item_id: "invoice-line-1", quantity: 1 }],
    }));
  });

  it("can request a balanced reversal for a payment", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockResolvedValue({ data: [{
      id: "payment-1", number: "REC-000001", status: "posted", amount: 100,
      allocated_amount: 50, direction: "receipt", is_reversed: false,
    }] } as never);
    vi.mocked(api.post).mockResolvedValue({ data: {} } as never);

    renderApp(<Documents kind="payments" />);
    await user.click(await screen.findByRole("button", { name: "Reverse" }));
    await user.type(screen.getByLabelText("Reason"), "Duplicate receipt");
    await user.click(screen.getByRole("button", { name: "Post reversal" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/api/v1/payments/payment-1/reverse", {
      reason: "Duplicate receipt",
    }));
  });
});

describe("inventory operations", () => {
  it("submits a partial transfer receipt for selected lines", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockImplementation(async (url) => {
      if (url === "/api/v1/warehouses") return { data: [
        { id: "wh-1", code: "MAIN", name: "Main Warehouse" },
        { id: "wh-2", code: "EAST", name: "East Warehouse" },
      ] } as never;
      if (url === "/api/v1/products") return { data: { items: [
        { id: "product-1", sku: "RICE-1", name: "Rice" },
      ] } } as never;
      if (url === "/api/v1/inventory/transfers") return { data: [{
        id: "transfer-1", number: "TRF-000001", status: "in_transit",
        from_warehouse_id: "wh-1", to_warehouse_id: "wh-2",
        items: [{ id: "transfer-line-1", product_id: "product-1", quantity: 10, received_qty: 2 }],
      }] } as never;
      return { data: [] } as never;
    });
    vi.mocked(api.post).mockResolvedValue({ data: {} } as never);

    renderApp(<StockOperations />);
    expect(await screen.findByText("Rice × 2/10")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Receive" }));
    await user.type(await screen.findByLabelText("Receive Rice"), "3");
    await user.click(screen.getByRole("button", { name: "Post receipt" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith(
      "/api/v1/inventory/transfers/transfer-1/receive",
      { items: [{ transfer_item_id: "transfer-line-1", quantity: 3 }] },
    ));
  });

  it("creates multi-product transfers, adjustments, and physical counts", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockImplementation(async (url) => {
      if (url === "/api/v1/warehouses") return { data: [
        { id: "wh-1", code: "MAIN", name: "Main Warehouse" },
        { id: "wh-2", code: "EAST", name: "East Warehouse" },
      ] } as never;
      if (url === "/api/v1/products") return { data: { items: [
        { id: "product-1", sku: "RICE-1", name: "Rice" },
        { id: "product-2", sku: "OIL-1", name: "Oil" },
      ] } } as never;
      return { data: [] } as never;
    });
    vi.mocked(api.post).mockResolvedValue({ data: {} } as never);
    let resolveTransfer: (() => void) | undefined;
    vi.mocked(api.post).mockImplementationOnce(() => new Promise((resolve) => {
      resolveTransfer = () => resolve({ data: {} } as never);
    }) as never);

    renderApp(<StockOperations />);
    expect(await screen.findAllByRole("option", { name: "Main Warehouse" })).toHaveLength(2);
    await user.selectOptions(await screen.findByLabelText("From warehouse"), "wh-1");
    await user.selectOptions(screen.getByLabelText("To warehouse"), "wh-2");
    await user.selectOptions(screen.getAllByLabelText("Product")[0], "product-1");
    await user.type(screen.getAllByLabelText("Quantity")[0], "2");
    await user.click(screen.getByRole("button", { name: "Add product line" }));
    await user.selectOptions(screen.getAllByLabelText("Product")[1], "product-2");
    await user.type(screen.getAllByLabelText("Quantity")[1], "3");
    await user.click(screen.getByRole("button", { name: "Create transfer" }));
    expect(await screen.findByRole("button", { name: "Saving..." })).toBeDisabled();

    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/api/v1/inventory/transfers", {
      from_warehouse_id: "wh-1",
      to_warehouse_id: "wh-2",
      items: [{ product_id: "product-1", quantity: 2 }, { product_id: "product-2", quantity: 3 }],
    }));
    resolveTransfer?.();
    await screen.findByRole("button", { name: "Create transfer" });

    await user.click(screen.getByRole("tab", { name: "Stock adjustments" }));
    await user.type(screen.getByLabelText("Reason"), "Cycle count correction");
    await user.selectOptions(screen.getAllByLabelText("Product")[0], "product-1");
    await user.type(screen.getAllByLabelText("Physical quantity change")[0], "2");
    await user.click(screen.getByRole("button", { name: "Add product line" }));
    await user.selectOptions(screen.getAllByLabelText("Product")[1], "product-2");
    await user.type(screen.getAllByLabelText("Physical quantity change")[1], "-1");
    await user.click(screen.getByRole("button", { name: "Submit for approval" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/api/v1/inventory/adjustments", {
      warehouse_id: "wh-1",
      reason: "Cycle count correction",
      items: [
        { product_id: "product-1", quantity_delta: 2, blocked_delta: 0, disposition: "resalable", reason: null },
        { product_id: "product-2", quantity_delta: -1, blocked_delta: 0, disposition: "resalable", reason: null },
      ],
    }));

    await user.click(screen.getByRole("tab", { name: "Physical counts" }));
    await user.type(screen.getByLabelText("Count reason"), "Monthly warehouse count");
    await user.selectOptions(screen.getAllByLabelText("Product")[0], "product-1");
    await user.type(screen.getAllByLabelText("Counted physical quantity")[0], "12");
    await user.click(screen.getByRole("button", { name: "Add product line" }));
    await user.selectOptions(screen.getAllByLabelText("Product")[1], "product-2");
    await user.type(screen.getAllByLabelText("Counted physical quantity")[1], "7");
    await user.click(screen.getByRole("button", { name: "Create count" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/api/v1/inventory/counts", {
      warehouse_id: "wh-1",
      reason: "Monthly warehouse count",
      items: [{ product_id: "product-1", counted_qty: 12 }, { product_id: "product-2", counted_qty: 7 }],
    }));
  });
});

describe("expense management", () => {
  it("submits an expense to the approval workflow", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockImplementation(async (url) => {
      if (url === "/api/v1/accounts") return { data: [
        { id: "account-1", code: "GENERAL_EXPENSES", name: "General Expenses", account_type: "expense" },
      ] } as never;
      if (url === "/api/v1/expense-categories") return { data: [
        { id: "category-1", name: "General", account_id: "account-1" },
      ] } as never;
      return { data: [] } as never;
    });
    vi.mocked(api.post).mockResolvedValue({ data: {} } as never);

    renderApp(<Expenses />);
    await screen.findByRole("option", { name: "General" });
    await user.selectOptions(screen.getByLabelText("Category"), "category-1");
    await user.type(screen.getByLabelText("Description"), "Office supplies");
    await user.type(screen.getByLabelText("Amount (₹)"), "125.50");
    await user.click(screen.getByRole("button", { name: "Submit expense" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/api/v1/expenses", {
      category_id: "category-1",
      description: "Office supplies",
      amount: 125.5,
      expense_date: expect.any(String),
      method: "bank",
    }));
  });
});

describe("approval queue", () => {
  it("does not offer an approval to the submitting manager", async () => {
    vi.mocked(api.get).mockResolvedValue({ data: [{
      id: "expense-1", kind: "expense", number: "EXP-000001", amount: 125,
      created_at: "2026-01-01T10:00:00Z", status: "submitted", created_by: "user-1",
    }] } as never);

    renderApp(<Approvals role="sales_manager" userId="user-1" />);

    expect(await screen.findByText("EXP-000001")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve and post" })).not.toBeInTheDocument();
  });

  it("does not offer stock adjustment approval to its submitting inventory manager", async () => {
    vi.mocked(api.get).mockResolvedValue({ data: [{
      id: "adjustment-1", kind: "stock_adjustment", number: "ADJ-000001", amount: null,
      created_at: "2026-01-01T10:00:00Z", status: "submitted", created_by: "user-2",
    }] } as never);

    renderApp(<Approvals role="inventory_manager" userId="user-2" />);

    expect(await screen.findByText("ADJ-000001")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve and post" })).not.toBeInTheDocument();
  });

  it("posts an expense approval and refreshes the queue", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockResolvedValue({ data: [{
      id: "expense-1", kind: "expense", number: "EXP-000001", amount: 125,
      created_at: "2026-01-01T10:00:00Z", status: "submitted",
    }] } as never);
    vi.mocked(api.post).mockResolvedValue({ data: {} } as never);

    renderApp(<Approvals />);
    expect(await screen.findByText("EXP-000001")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Approve and post" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/api/v1/expenses/expense-1/approve"));
  });
});

describe("organization settings", () => {
  it("loads and saves company identity and timezone", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockResolvedValue({ data: {
      id: "org-1", name: "Old Company", gstin: null, timezone: "UTC",
    } } as never);
    vi.mocked(api.put).mockResolvedValue({ data: {} } as never);

    renderApp(<OrganizationSettings />);
    await screen.findByDisplayValue("Old Company");
    await user.clear(screen.getByLabelText("Company name"));
    await user.type(screen.getByLabelText("Company name"), "New Company");
    await user.type(screen.getByLabelText("GSTIN (optional)"), "27AAAAA0000A1Z5");
    await user.clear(screen.getByLabelText("Timezone"));
    await user.type(screen.getByLabelText("Timezone"), "Asia/Kolkata");
    await user.click(screen.getByRole("button", { name: "Save settings" }));

    await waitFor(() => expect(api.put).toHaveBeenCalledWith("/api/v1/organization", {
      name: "New Company", gstin: "27AAAAA0000A1Z5", timezone: "Asia/Kolkata",
    }));
    expect(await screen.findByRole("status")).toHaveTextContent("Organization settings saved.");
  });
});

describe("operations lists", () => {
  it("opens a printable transaction detail with audit history", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockImplementation(async (url) => {
      if (url.endsWith("/attachments")) return { data: [] } as never;
      if (url.startsWith("/api/v1/documents/")) return { data: {
        document: {
          id: "doc1", number: "PO-001", status: "approved", total: 250,
          items: [{ id: "line1", product_id: "product-1", quantity: 2, unit_price: 125, line_total: 250 }],
        },
        related: { goods_receipts: [{ number: "GRN-001", status: "posted" }] },
        audit: [{ action: "purchase_order.approve", created_at: "2026-01-01T10:00:00Z" }],
      } } as never;
      return { data: [{ id: "doc1", number: "PO-001", status: "approved", total: 250 }] } as never;
    });

    renderApp(<Documents kind="purchase" />);
    await user.click(await screen.findByRole("button", { name: "Details / Print" }));

    expect(await screen.findByText("GRN-001 · posted")).toBeInTheDocument();
    expect(screen.getByText("purchase order approve")).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith("/api/v1/documents/purchase/doc1");
    expect(screen.getByRole("button", { name: "Print or save PDF" })).toBeInTheDocument();
  });

  it.each([
    ["purchase", "/api/v1/purchase-orders", "Purchase"],
    ["sales", "/api/v1/sales-orders", "Sales"],
    ["deliveries", "/api/v1/deliveries", "Deliveries"],
    ["payments", "/api/v1/payments", "Payments"],
  ] as const)("loads the %s endpoint and displays its documents", async (kind, endpoint, title) => {
    vi.mocked(api.get).mockResolvedValue({
      data: [{ id: "doc1", number: "DOC-001", status: "draft", created_at: "2026-01-01T10:00:00Z" }],
    } as never);

    renderApp(<Documents kind={kind} />);

    expect(await screen.findByRole("heading", { name: title })).toBeInTheDocument();
    expect(await screen.findByText("DOC-001")).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith(endpoint);
  });

  it("hides payment creation, allocation, and reversal from delivery staff", async () => {
    vi.mocked(api.get).mockResolvedValue({ data: [{
      id: "payment-1", number: "REC-000001", status: "posted", amount: 100,
      allocated_amount: 25, direction: "receipt", is_reversed: false,
    }] } as never);

    renderApp(<Documents kind="payments" role="delivery_person" />);

    expect(await screen.findByText("REC-000001")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /new payment/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Allocate" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Reverse" })).not.toBeInTheDocument();
  });

  describe("finance reports", () => {
    it("renders journal-backed trial balance totals", async () => {
      vi.mocked(api.get).mockResolvedValue({
        data: {
          items: [{
            account_code: "BANK", account_name: "Bank", account_type: "asset",
            debit: 100, credit: 25, debit_balance: 75, credit_balance: 0,
          }],
          total_debits: 100,
          total_credits: 25,
        },
      } as never);

      renderApp(<Reports />);

      expect(await screen.findByText("BANK")).toBeInTheDocument();
      expect(screen.getByText("75")).toBeInTheDocument();
      expect(api.get).toHaveBeenCalledWith("/api/v1/reports/trial-balance", { params: { as_of: undefined } });
    });
  });

  it("shows an error when an operations list cannot load", async () => {
    vi.mocked(api.get).mockRejectedValue(new Error("network error"));
    renderApp(<Documents kind="payments" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Unable to load payments");
  });

  it("creates a purchase order with selected supplier, warehouse, and product lines", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockImplementation(async (url) => {
      if (url === "/api/v1/parties") return { data: { items: [
        { id: "supplier-1", code: "SUP-1", name: "North Foods", kind: "supplier" },
      ] } } as never;
      if (url === "/api/v1/products") return { data: { items: [
        { id: "product-1", sku: "RICE-1", name: "Rice", standard_cost: 100, selling_price: 130, tax_rate: 5 },
      ] } } as never;
      if (url === "/api/v1/warehouses") return { data: [
        { id: "warehouse-1", code: "MAIN", name: "Main warehouse" },
      ] } as never;
      return { data: [] } as never;
    });
    vi.mocked(api.post).mockResolvedValue({ data: {} } as never);

    renderApp(<Documents kind="purchase" />);
    await user.click(await screen.findByRole("button", { name: "New purchase order" }));
    await user.click(await screen.findByRole("combobox", { name: "Supplier" }));
    await user.type(screen.getByRole("combobox", { name: "Supplier" }), "North");
    await user.click(await screen.findByRole("option", { name: /North Foods/ }));
    await user.click(screen.getByRole("combobox", { name: "Warehouse" }));
    await user.type(screen.getByRole("combobox", { name: "Warehouse" }), "Main");
    await user.click(await screen.findByRole("option", { name: /Main warehouse/ }));
    await user.click(screen.getByRole("button", { name: "Add item" }));
    await user.click(screen.getByRole("combobox", { name: "Product 1" }));
    await user.type(screen.getByRole("combobox", { name: "Product 1" }), "Rice");
    await user.click(await screen.findByRole("option", { name: /RICE-1/ }));
    await user.clear(screen.getByRole("spinbutton", { name: "Quantity 1" }));
    await user.type(screen.getByRole("spinbutton", { name: "Quantity 1" }), "100");
    await user.click(screen.getByRole("button", { name: "Save draft" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/api/v1/purchase-orders", {
      party_id: "supplier-1",
      warehouse_id: "warehouse-1",
      items: [{ product_id: "product-1", quantity: 100, unit_price: 100, tax_rate: 5 }],
    }));
  });

  it("edits a draft purchase order through the order form", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockImplementation(async (url) => {
      if (url === "/api/v1/purchase-orders") return { data: [{
        id: "po-1", number: "PO-001", status: "draft", supplier_id: "supplier-1",
        warehouse_id: "warehouse-1",
        items: [{ id: "line-1", product_id: "product-1", quantity: 5, unit_price: 100, tax_rate: 5 }],
      }] } as never;
      if (url === "/api/v1/parties") return { data: { items: [
        { id: "supplier-1", code: "SUP-1", name: "North Foods", kind: "supplier" },
      ] } } as never;
      if (url === "/api/v1/products") return { data: { items: [
        { id: "product-1", sku: "RICE-1", name: "Rice", standard_cost: 100, selling_price: 130, tax_rate: 5 },
      ] } } as never;
      if (url === "/api/v1/warehouses") return { data: [
        { id: "warehouse-1", code: "MAIN", name: "Main warehouse" },
      ] } as never;
      return { data: [] } as never;
    });
    vi.mocked(api.put).mockResolvedValue({ data: {} } as never);

    renderApp(<Documents kind="purchase" />);
    await user.click(await screen.findByRole("button", { name: "Edit" }));
    await user.click(await screen.findByRole("button", { name: "Save changes" }));

    await waitFor(() => expect(api.put).toHaveBeenCalledWith("/api/v1/purchase-orders/po-1", {
      party_id: "supplier-1",
      warehouse_id: "warehouse-1",
      items: [{ product_id: "product-1", quantity: 5, unit_price: 100, tax_rate: 5 }],
    }));
  });

  it("posts a partial sales invoice using source-order item quantities", async () => {
    const user = userEvent.setup();
    vi.mocked(api.get).mockImplementation(async (url) => {
      if (url === "/api/v1/sales-orders") return { data: [{
        id: "so-1", number: "SO-001", status: "confirmed",
        items: [{ id: "so-line-1", product_id: "product-1", quantity: 10, unit_price: 130, tax_rate: 0 }],
      }] } as never;
      if (url === "/api/v1/invoices") return { data: [] } as never;
      return { data: [] } as never;
    });
    vi.mocked(api.post).mockResolvedValue({ data: {} } as never);

    renderApp(<Documents kind="sales-invoices" />);
    await user.click(await screen.findByRole("button", { name: "Post customer invoice" }));
    await user.click(await screen.findByRole("combobox", { name: "Confirmed sales order" }));
    await user.type(screen.getByRole("combobox", { name: "Confirmed sales order" }), "SO-001");
    await user.click(await screen.findByRole("option", { name: /SO-001/ }));
    await user.clear(await screen.findByRole("spinbutton", { name: "Invoice quantity 1" }));
    await user.type(screen.getByRole("spinbutton", { name: "Invoice quantity 1" }), "4");
    await user.click(screen.getByRole("button", { name: "Post invoice" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/api/v1/invoices/sales", expect.objectContaining({
      source_id: "so-1",
      items: [{ source_item_id: "so-line-1", quantity: 4 }],
    })));
  });
});
