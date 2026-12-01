import { Plus, Trash2 } from "lucide-react";
import type { Product } from "../types";
import SearchableSelect from "./SearchableSelect";

export type OrderLine = {
  product_id: string;
  quantity: number;
  unit_price: number;
  tax_rate: number;
};

export default function LineItemsEditor({ products, lines, onChange, priceMode }: {
  products: Product[];
  lines: OrderLine[];
  onChange: (lines: OrderLine[]) => void;
  priceMode: "purchase" | "sales";
}) {
  function update(index: number, patch: Partial<OrderLine>) {
    onChange(lines.map((line, current) => current === index ? { ...line, ...patch } : line));
  }
  function selectProduct(index: number, productId: string) {
    const product = products.find((item) => item.id === productId);
    update(index, {
      product_id: productId,
      unit_price: product ? Number(priceMode === "purchase" ? product.standard_cost : product.selling_price) : 0,
      tax_rate: Number(product?.tax_rate ?? 0),
    });
  }
  return (
    <div className="line-items">
      <div className="line-items-heading"><strong>Items</strong><button type="button" onClick={() => onChange([...lines, { product_id: "", quantity: 1, unit_price: 0, tax_rate: 0 }])}><Plus size={15} />Add item</button></div>
      {lines.map((line, index) => <div className="line-item" key={index}>
        <SearchableSelect label={`Product ${index + 1}`} options={products.map((product) => ({ value: product.id, label: `${product.sku} · ${product.name}` }))} value={line.product_id} onChange={(value) => selectProduct(index, value)} />
        <label>Quantity<input aria-label={`Quantity ${index + 1}`} type="number" min="0.0001" step="any" value={line.quantity} onChange={(event) => update(index, { quantity: Number(event.target.value) })} /></label>
        <label>Unit price<input aria-label={`Unit price ${index + 1}`} type="number" min="0" step="0.01" value={line.unit_price} onChange={(event) => update(index, { unit_price: Number(event.target.value) })} /></label>
        <label>Tax %<input aria-label={`Tax rate ${index + 1}`} type="number" min="0" step="0.01" value={line.tax_rate} onChange={(event) => update(index, { tax_rate: Number(event.target.value) })} /></label>
        <button type="button" aria-label={`Remove item ${index + 1}`} onClick={() => onChange(lines.filter((_, current) => current !== index))}><Trash2 size={16} /></button>
      </div>)}
      {!lines.length && <p className="empty">Add at least one product line.</p>}
    </div>
  );
}
