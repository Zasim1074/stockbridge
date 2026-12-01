import { Plus, Trash2 } from "lucide-react";
import type { Invoice } from "../types";
import SearchableSelect from "./SearchableSelect";

export type AllocationRow = { invoice_id: string; amount: number };

export default function PaymentAllocationTable({ invoices, rows, onChange }: {
  invoices: Invoice[];
  rows: AllocationRow[];
  onChange: (rows: AllocationRow[]) => void;
}) {
  return (
    <div className="allocation-table">
      <div className="line-items-heading"><strong>Invoice allocation (optional)</strong>
        <button type="button" onClick={() => onChange([...rows, { invoice_id: "", amount: 0 }])}><Plus size={15} />Add allocation</button>
      </div>
      {rows.map((row, index) => <div className="line-item allocation-row" key={index}>
        <SearchableSelect label={`Invoice ${index + 1}`}
          options={invoices.filter((invoice) => !rows.some((other, otherIndex) => otherIndex !== index && other.invoice_id === invoice.id))
            .map((invoice) => ({ value: invoice.id, label: `${invoice.number} · due ₹${invoice.outstanding}` }))}
          value={row.invoice_id}
          onChange={(invoice_id) => onChange(rows.map((item, current) => current === index ? { ...item, invoice_id } : item))}
        />
        <label>Allocate<input aria-label={`Allocation amount ${index + 1}`} type="number" min="0.01" step="0.01" value={row.amount}
          onChange={(event) => onChange(rows.map((item, current) => current === index ? { ...item, amount: Number(event.target.value) } : item))} /></label>
        <button type="button" aria-label={`Remove allocation ${index + 1}`} onClick={() => onChange(rows.filter((_, current) => current !== index))}><Trash2 size={16} /></button>
      </div>)}
      {!rows.length && <p className="empty">The unallocated amount will be tracked as an advance.</p>}
    </div>
  );
}
