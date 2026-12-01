import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api } from "../services/apiClient";
import type { Product } from "../types";

export default function Products({ role = "owner" }: { role?: string }) {
  const [search, setSearch] = useState("");
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<Product | null>(null);
  const [selected, setSelected] = useState<Product | null>(null);
  const queryClient = useQueryClient();
  const canManage = role === "owner" || role === "inventory_manager";
  const { data, isLoading, error } = useQuery({
    queryKey: ["products", search],
    queryFn: async () => (await api.get("/api/v1/products", { params: { search } })).data,
  });
  const save = useMutation({
    mutationFn: ({ id, product }: { id?: string; product: Partial<Product> }) =>
      id ? api.put(`/api/v1/products/${id}`, product) : api.post("/api/v1/products", product),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["products"] });
      setCreating(false);
      setEditing(null);
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    save.mutate({
      id: editing?.id,
      product: {
        sku: String(form.get("sku")), name: String(form.get("name")),
        category: String(form.get("category")), unit: String(form.get("unit")),
        hsn_code: String(form.get("hsn_code") ?? "") || undefined,
        tax_rate: Number(form.get("tax_rate")), standard_cost: Number(form.get("standard_cost")),
        selling_price: Number(form.get("selling_price")), reorder_point: Number(form.get("reorder_point")),
      },
    });
  }
  return (
    <>
      <div className="page-heading"><div><p>Catalog</p><h1>Products</h1></div>
        {canManage && <button className="primary" onClick={() => { setEditing(null); setCreating(true); }}><Plus size={17} />New product</button>}
      </div>
      <section className="panel"><div className="toolbar"><div className="search"><Search size={16} /><input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search products" /></div></div>
        {isLoading ? <div className="loading">Loading...</div> : error ? <div className="error-box" role="alert">Unable to load products.</div> : <div className="table-wrap"><table><thead><tr><th>SKU</th><th>Product</th><th>Category</th><th>Unit</th><th>Cost</th><th>Selling price</th><th>Reorder point</th><th>Actions</th></tr></thead>
          <tbody>{data.items.map((product: Product) => <tr key={product.id}><td>{product.sku}</td><td><strong>{product.name}</strong></td><td>{product.category}</td><td>{product.unit}</td><td>₹{product.standard_cost}</td><td>₹{product.selling_price}</td><td>{product.reorder_point}</td>
            <td className="row-actions"><button onClick={() => setSelected(product)}>Details</button>{canManage && <button onClick={() => { setCreating(false); setEditing(product); }}>Edit</button>}</td></tr>)}</tbody>
        </table></div>}
      </section>
      {(creating || editing) && <div className="modal-backdrop" onMouseDown={() => { setCreating(false); setEditing(null); }}>
        <form className="modal" onSubmit={submit} onMouseDown={(event) => event.stopPropagation()}>
          <h2>{editing ? "Edit product" : "Create product"}</h2>
          <label>SKU<input name="sku" required defaultValue={editing?.sku} /></label>
          <label>Name<input name="name" required defaultValue={editing?.name} /></label>
          <label>Category<input name="category" required defaultValue={editing?.category ?? "General"} /></label>
          <label>Unit<input name="unit" required defaultValue={editing?.unit ?? "piece"} /></label>
          <label>HSN code<input name="hsn_code" defaultValue={editing?.hsn_code} /></label>
          <label>Tax rate (%)<input name="tax_rate" type="number" min="0" step="0.01" defaultValue={editing?.tax_rate ?? 0} /></label>
          <label>Standard cost<input name="standard_cost" type="number" min="0" step="0.01" defaultValue={editing?.standard_cost ?? 0} /></label>
          <label>Selling price<input name="selling_price" type="number" min="0" step="0.01" defaultValue={editing?.selling_price ?? 0} /></label>
          <label>Reorder point<input name="reorder_point" type="number" min="0" step="0.01" defaultValue={editing?.reorder_point ?? 0} /></label>
          {save.isError && <div className="form-error" role="alert">Unable to save product. Check the details and try again.</div>}
          <div className="modal-actions"><button type="button" onClick={() => { setCreating(false); setEditing(null); }}>Cancel</button>
            <button className="primary" disabled={save.isPending}>{save.isPending ? "Saving..." : editing ? "Save changes" : "Create"}</button></div>
        </form>
      </div>}
      {selected && <div className="modal-backdrop" onMouseDown={() => setSelected(null)}><section className="modal" onMouseDown={(event) => event.stopPropagation()}>
        <h2>{selected.name}</h2><p>{selected.sku} · {selected.category}</p>
        <dl className="detail-list"><dt>Unit</dt><dd>{selected.unit}</dd><dt>HSN code</dt><dd>{selected.hsn_code || "-"}</dd>
          <dt>Tax</dt><dd>{selected.tax_rate ?? 0}%</dd><dt>Cost</dt><dd>₹{selected.standard_cost}</dd>
          <dt>Selling price</dt><dd>₹{selected.selling_price}</dd><dt>Reorder point</dt><dd>{selected.reorder_point}</dd>
        </dl><div className="modal-actions"><button onClick={() => setSelected(null)}>Close</button></div>
      </section></div>}
    </>
  );
}
