export function statusVariant(status: string): string {
  const value = status.toLowerCase().replaceAll(" ", "_");
  if (["approved", "completed", "complete", "posted", "active", "reconciled", "received"].includes(value)) return "success";
  if (["pending", "submitted", "awaiting_approval", "awaiting", "credit_hold"].includes(value)) return "warning";
  if (["rejected", "cancelled", "canceled", "overdue", "inactive", "failed", "reversed"].includes(value)) return "danger";
  if (["in_transit", "processing", "picked", "packed", "dispatched", "partial"].includes(value)) return "info";
  if (value === "draft") return "draft";
  return "";
}
