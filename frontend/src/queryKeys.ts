export const queryKeys = {
  parties: ["parties"] as const,
  products: ["products"] as const,
  warehouses: ["warehouses"] as const,
  purchaseOrders: ["purchase-orders"] as const,
  salesOrders: ["sales-orders"] as const,
  receipts: ["goods-receipts"] as const,
  deliveries: ["deliveries"] as const,
  payments: ["payments"] as const,
  invoices: (kind?: string) => ["invoices", kind] as const,
  inventory: ["inventory"] as const,
  dashboard: ["dashboard"] as const,
};
