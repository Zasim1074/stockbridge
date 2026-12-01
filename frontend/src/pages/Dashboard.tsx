import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { BarChart3, IndianRupee, Package, ReceiptText, ShoppingCart, Sparkles, TrendingUp, Users } from "lucide-react";
import { api } from "../services/apiClient";
import "../styles/App.css";

type DashboardData = {
  sales: number; purchases: number; gross_margin: number; inventory_value: number;
  receivables: number; payables: number; cash_in: number; cash_out: number;
  low_stock: number; pending_orders: number;
  recent: Array<{ action: string; entity: string; at: string }>;
};

const money = (value: number) => new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(value);
const financialRoles = new Set(["owner", "accountant"]);
const salesRoles = new Set(["sales_manager", "salesperson"]);
const purchaseRoles = new Set(["purchase_manager"]);
const inventoryRoles = new Set(["inventory_manager", "warehouse_staff"]);

function roleSummary(role: string, data: DashboardData) {
  const summaries: Record<string, { eyebrow: string; title: string; description: string; facts: Array<{ label: string; value: string }> }> = {
    owner: { eyebrow: "Executive summary", title: "Business at a glance", description: "A concise view of profitability, cash movement, and operational attention.", facts: [
      { label: "Gross margin", value: money(data.gross_margin) }, { label: "Net cash movement", value: money(data.cash_in - data.cash_out) }, { label: "Low-stock items", value: String(data.low_stock) },
    ] },
    accountant: { eyebrow: "Finance summary", title: "Cash and margin position", description: "Current financial movements requiring reconciliation and follow-up.", facts: [
      { label: "Gross margin", value: money(data.gross_margin) }, { label: "Cash received", value: money(data.cash_in) }, { label: "Cash paid", value: money(data.cash_out) },
    ] },
    sales_manager: { eyebrow: "Sales summary", title: "Revenue and collections", description: "Sales performance, outstanding collections, and orders in progress.", facts: [
      { label: "Sales booked", value: money(data.sales) }, { label: "To collect", value: money(data.receivables) }, { label: "Pending orders", value: String(data.pending_orders) },
    ] },
    salesperson: { eyebrow: "Sales summary", title: "Your commercial focus", description: "Keep customer orders moving and follow up on outstanding collections.", facts: [
      { label: "Sales booked", value: money(data.sales) }, { label: "To collect", value: money(data.receivables) }, { label: "Pending orders", value: String(data.pending_orders) },
    ] },
    purchase_manager: { eyebrow: "Purchasing summary", title: "Supply commitments", description: "Monitor purchasing volume, supplier exposure, and open orders.", facts: [
      { label: "Purchases", value: money(data.purchases) }, { label: "Supplier dues", value: money(data.payables) }, { label: "Pending orders", value: String(data.pending_orders) },
    ] },
    inventory_manager: { eyebrow: "Inventory summary", title: "Stock health", description: "Inventory value and stock exceptions that need operational attention.", facts: [
      { label: "Inventory value", value: money(data.inventory_value) }, { label: "Below reorder point", value: String(data.low_stock) }, { label: "Pending orders", value: String(data.pending_orders) },
    ] },
    warehouse_staff: { eyebrow: "Warehouse summary", title: "Today’s stock priorities", description: "Focus on stock exceptions and orders waiting for warehouse action.", facts: [
      { label: "Items below reorder point", value: String(data.low_stock) }, { label: "Pending orders", value: String(data.pending_orders) }, { label: "Recent updates", value: String(data.recent?.length ?? 0) },
    ] },
    delivery_person: { eyebrow: "Delivery summary", title: "Orders requiring movement", description: "Prioritize pending fulfilment work and review the latest operational updates.", facts: [
      { label: "Pending orders", value: String(data.pending_orders) }, { label: "Recent updates", value: String(data.recent?.length ?? 0) },
    ] },
    customer: { eyebrow: "Account summary", title: "Your order overview", description: "A simple view of orders currently being processed.", facts: [
      { label: "Pending orders", value: String(data.pending_orders) },
    ] },
  };
  return summaries[role] ?? summaries.customer;
}

export default function Dashboard({ role = "owner" }: { role?: string }) {
  const { data, isLoading, error } = useQuery<DashboardData>({
    queryKey: ["dashboard"],
    queryFn: async () => (await api.get("/api/v1/dashboard")).data,
  });
  if (isLoading) return <div className="loading">Loading dashboard...</div>;
  if (error || !data) return <div className="error-box">Unable to load dashboard data.</div>;

  const allCards = [
    { key: "sales", label: "Sales", value: money(data.sales), icon: TrendingUp, tone: "green" },
    { key: "purchases", label: "Purchases", value: money(data.purchases), icon: ShoppingCart, tone: "blue" },
    { key: "receivables", label: "Receivables", value: money(data.receivables), icon: Users, tone: "purple" },
    { key: "payables", label: "Payables", value: money(data.payables), icon: IndianRupee, tone: "orange" },
    { key: "inventory", label: "Inventory value", value: money(data.inventory_value), icon: Package, tone: "cyan" },
    { key: "pending", label: "Pending orders", value: data.pending_orders, icon: ReceiptText, tone: "pink" },
  ];
  const visibleKeys = financialRoles.has(role) ? ["sales", "purchases", "receivables", "payables", "inventory", "pending"]
    : salesRoles.has(role) ? ["sales", "receivables", "pending"]
      : purchaseRoles.has(role) ? ["purchases", "payables", "pending"]
        : inventoryRoles.has(role) ? ["inventory", "pending"]
          : ["pending"];
  const cards = allCards.filter((card) => visibleKeys.includes(card.key));

  const moneyChart = financialRoles.has(role) ? [
    { name: "Sales", value: data.sales }, { name: "Purchases", value: data.purchases },
    { name: "Receivables", value: data.receivables }, { name: "Payables", value: data.payables },
  ] : salesRoles.has(role) ? [
    { name: "Sales", value: data.sales }, { name: "Receivables", value: data.receivables },
  ] : purchaseRoles.has(role) ? [
    { name: "Purchases", value: data.purchases }, { name: "Payables", value: data.payables },
  ] : null;
  const countChart = inventoryRoles.has(role) ? [
    { name: "Low stock", value: data.low_stock }, { name: "Pending orders", value: data.pending_orders },
  ] : null;
  const chartData = moneyChart ?? countChart;
  const summary = roleSummary(role, data);

  return (
    <>
      <div className="page-heading"><div><p>Overview</p><h1>Dashboard</h1></div></div>
      <section className="dashboard-summary" aria-labelledby="dashboard-summary-title">
        <div className="summary-copy"><span><Sparkles size={14} />{summary.eyebrow}</span><h2 id="dashboard-summary-title">{summary.title}</h2><p>{summary.description}</p></div>
        <dl className="summary-facts">{summary.facts.map((fact) => <div key={fact.label}><dt>{fact.label}</dt><dd>{fact.value}</dd></div>)}</dl>
      </section>
      <section className="metric-grid">
        {cards.map(({ key, label, value, icon: Icon, tone }) => (
          <article className="metric-card" key={key}>
            <div className={`metric-icon ${tone}`}><Icon size={20} /></div>
            <div><span>{label}</span><strong>{value}</strong></div>
          </article>
        ))}
      </section>
      <div className={`dashboard-grid ${chartData ? "" : "single"}`}>
        {chartData && <section className="panel chart-panel" aria-labelledby="role-chart-title">
          <div className="panel-heading"><div><span>Role-based overview</span><h2 id="role-chart-title">{moneyChart ? "Financial position" : "Stock attention"}</h2></div><BarChart3 size={19} /></div>
          <div className="role-chart" role="img" aria-label={`${moneyChart ? "Financial" : "Operational"} comparison chart`}>
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={chartData} margin={{ top: 18, right: 18, left: moneyChart ? 18 : 0, bottom: 2 }}>
                <CartesianGrid stroke="var(--color-border)" vertical={false} />
                <XAxis dataKey="name" tick={{ fill: "var(--color-body)", fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis tickFormatter={(value) => moneyChart ? `₹${Number(value).toLocaleString("en-IN", { notation: "compact" })}` : String(value)} tick={{ fill: "var(--color-muted)", fontSize: 11 }} axisLine={false} tickLine={false} width={moneyChart ? 72 : 36} />
                <Tooltip formatter={(value) => moneyChart ? money(Number(value)) : Number(value)} cursor={{ fill: "var(--color-primary-subtle)" }} />
                <Bar dataKey="value" name={moneyChart ? "Amount" : "Count"} fill="var(--color-primary)" radius={[6, 6, 0, 0]} maxBarSize={54} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>}
        <section className="panel">
          <div className="panel-heading"><div><span>Recent activity</span><h2>Audit trail</h2></div><BarChart3 size={19} /></div>
          <div className="activity-list">
            {data.recent?.length ? data.recent.map((item, index) => (
              <div className="activity" key={`${item.action}-${index}`}><div className="activity-dot" /><div><strong>{item.action.replaceAll("_", " ")}</strong><span>{item.entity}</span></div><time>{new Date(item.at).toLocaleString()}</time></div>
            )) : <p className="empty">No recent activity</p>}
          </div>
        </section>
      </div>
    </>
  );
}
