export type Party = {
  id: string;
  code: string;
  name: string;
  kind: "customer" | "supplier" | "both";
  email?: string;
  phone?: string;
  address?: string;
  gstin?: string;
  credit_limit: number;
  credit_days: number;
  is_active: boolean;
};

export type Product = {
  id: string;
  sku: string;
  name: string;
  category: string;
  unit: string;
  hsn_code?: string;
  tax_rate?: number;
  standard_cost: number;
  selling_price: number;
  reorder_point: number;
  is_active: boolean;
};

export type Warehouse = {
  id: string;
  organization_id: string;
  code: string;
  name: string;
  address?: string;
};

export type Invoice = {
  id: string;
  number: string;
  kind: "sales" | "purchase";
  party_id: string;
  source_id: string;
  total: number;
  outstanding: number;
  due_date: string;
  status: string;
  items: Array<{
    id: string;
    purchase_order_item_id?: string | null;
    sales_order_item_id?: string | null;
    product_id: string;
    quantity: number;
    unit_price: number;
    tax_rate: number;
    line_total: number;
  }>;
};
