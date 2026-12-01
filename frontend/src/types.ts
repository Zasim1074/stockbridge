export type Party = {
  id: string;
  code: string;
  name: string;
  kind: "customer" | "supplier" | "both";
  phone?: string;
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
  standard_cost: number;
  selling_price: number;
  reorder_point: number;
  is_active: boolean;
};
