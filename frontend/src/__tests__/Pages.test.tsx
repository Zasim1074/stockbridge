import { describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { api } from "../api";
import Dashboard from "../pages/Dashboard";
import Documents from "../pages/Documents";
import Inventory from "../pages/Inventory";
import Parties from "../pages/Parties";
import Products from "../pages/Products";
import Warehouses from "../pages/Warehouses";
import { renderApp } from "../test/render";

vi.mock("../api", () => ({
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

describe("operations lists", () => {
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
});
