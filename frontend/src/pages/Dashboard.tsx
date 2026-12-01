import { useQuery } from "@tanstack/react-query";
import { BarChart3, IndianRupee, Package, ReceiptText, ShoppingCart, TrendingUp, Users } from "lucide-react";
import { api } from "../services/apiClient";
import "../styles/App.css";

const money = (value: number) => new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(value);

export default function Dashboard() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["dashboard"],
    queryFn: async () => (await api.get("/api/v1/dashboard")).data,
  });
  if (isLoading) return <div className="loading">Loading dashboard...</div>;
  if (error) return <div className="error-box">Unable to load dashboard data.</div>;

  const cards = [
    { label: "Sales", value: money(data.sales), icon: TrendingUp, tone: "green" },
    { label: "Purchases", value: money(data.purchases), icon: ShoppingCart, tone: "blue" },
    { label: "Receivables", value: money(data.receivables), icon: Users, tone: "purple" },
    { label: "Payables", value: money(data.payables), icon: IndianRupee, tone: "orange" },
    { label: "Inventory value", value: money(data.inventory_value), icon: Package, tone: "cyan" },
    { label: "Pending orders", value: data.pending_orders, icon: ReceiptText, tone: "pink" },
  ];
  return (
    <>
      <div className="page-heading"><div><p>Overview</p><h1>Dashboard</h1></div></div>
      <section className="metric-grid">
        {cards.map(({ label, value, icon: Icon, tone }) => (
          <article className="metric-card" key={label}>
            <div className={`metric-icon ${tone}`}><Icon size={20} /></div>
            <div><span>{label}</span><strong>{value}</strong></div>
          </article>
        ))}
      </section>
      <section className="panel">
        <div className="panel-heading"><div><span>Recent activity</span><h2>Audit trail</h2></div><BarChart3 size={20} /></div>
        <div className="activity-list">
          {data.recent?.length ? data.recent.map((item: { action: string; entity: string; at: string }, index: number) => (
            <div className="activity" key={index}><div className="activity-dot" /><div><strong>{item.action.replaceAll("_", " ")}</strong><span>{item.entity}</span></div><time>{new Date(item.at).toLocaleString()}</time></div>
          )) : <p className="empty">No recent activity</p>}
        </div>
      </section>
    </>
  );
}
