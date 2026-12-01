import { useQuery } from "@tanstack/react-query";
import { api } from "../services/apiClient";

export default function Inventory() {
  const { data = [], isLoading, error } = useQuery({
    queryKey: ["inventory"],
    queryFn: async () => (await api.get("/api/v1/inventory/balances")).data,
  });
  return (
    <>
      <div className="page-heading"><div><p>Stock control</p><h1>Inventory</h1></div></div>
      <section className="panel">{isLoading ? <div className="loading">Loading...</div> : error ? <div className="error-box" role="alert">Unable to load inventory balances.</div> : <div className="table-wrap"><table><thead><tr><th>SKU</th><th>Product</th><th>Warehouse</th><th>Physical</th><th>Reserved</th><th>Blocked</th><th>Available</th><th>Average cost</th><th>Value</th></tr></thead>
        <tbody>{data.map((row: Record<string, string | number>) => <tr key={String(row.id)}><td>{row.sku}</td><td><strong>{row.product}</strong></td><td>{row.warehouse}</td><td>{row.physical}</td><td>{row.reserved}</td><td>{row.blocked}</td><td>{Number(row.available) <= Number(row.reorder_point) ? <span className="badge danger">{row.available}</span> : row.available}</td><td>₹{row.average_cost}</td><td>₹{row.value}</td></tr>)}</tbody>
      </table></div>}</section>
    </>
  );
}
