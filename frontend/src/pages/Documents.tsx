import { useQuery } from "@tanstack/react-query";
import { api } from "../api";

export default function Documents({ kind }: { kind: "purchase" | "sales" | "deliveries" | "payments" }) {
  const endpoints: Record<typeof kind, string> = {
    purchase: "/api/v1/purchase-orders",
    sales: "/api/v1/sales-orders",
    deliveries: "/api/v1/deliveries",
    payments: "/api/v1/payments",
  };
  const { data = [], isLoading } = useQuery({
    queryKey: [kind],
    queryFn: async () => (await api.get(endpoints[kind])).data,
  });
  const title = kind.charAt(0).toUpperCase() + kind.slice(1);
  return (
    <>
      <div className="page-heading"><div><p>Operations</p><h1>{title}</h1></div></div>
      <section className="panel">{isLoading ? <div className="loading">Loading...</div> : <div className="table-wrap"><table><thead><tr><th>Number</th><th>Status</th><th>Created</th></tr></thead>
        <tbody>{(Array.isArray(data) ? data : data.items ?? []).map((row: { id: string; number: string; status: string; created_at?: string }) => <tr key={row.id}><td><strong>{row.number}</strong></td><td><span className="badge">{row.status}</span></td><td>{row.created_at ? new Date(row.created_at).toLocaleString() : "-"}</td></tr>)}</tbody>
      </table></div>}</section>
    </>
  );
}
