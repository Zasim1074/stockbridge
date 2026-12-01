import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useState } from "react";
import { api } from "../api";
import type { Product } from "../types";

export default function Products() {
  const [search, setSearch] = useState("");
  const { data, isLoading } = useQuery({
    queryKey: ["products", search],
    queryFn: async () => (await api.get("/api/v1/products", { params: { search } })).data,
  });
  return (
    <>
      <div className="page-heading"><div><p>Catalog</p><h1>Products</h1></div></div>
      <section className="panel"><div className="toolbar"><div className="search"><Search size={16} /><input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search products" /></div></div>
        {isLoading ? <div className="loading">Loading...</div> : <div className="table-wrap"><table><thead><tr><th>SKU</th><th>Product</th><th>Category</th><th>Unit</th><th>Cost</th><th>Selling price</th><th>Reorder point</th></tr></thead>
          <tbody>{data.items.map((product: Product) => <tr key={product.id}><td>{product.sku}</td><td><strong>{product.name}</strong></td><td>{product.category}</td><td>{product.unit}</td><td>₹{product.standard_cost}</td><td>₹{product.selling_price}</td><td>{product.reorder_point}</td></tr>)}</tbody>
        </table></div>}
      </section>
    </>
  );
}
