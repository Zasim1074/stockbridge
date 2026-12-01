import { Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { useEffect, useState } from "react";
import { LayoutDashboard, Package, Users, ShoppingCart, Warehouse, ReceiptText, CreditCard, Truck, LogOut, Menu, Building2, ClipboardList, BarChart3, Shield, ScrollText, KeyRound, RotateCcw, Boxes, Wallet, CheckCheck } from "lucide-react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, clearAccessToken, refreshAccessToken } from "./services/apiClient";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Parties from "./pages/Parties";
import Products from "./pages/Products";
import Inventory from "./pages/Inventory";
import Documents from "./pages/Documents";
import Warehouses from "./pages/Warehouses";
import Reports from "./pages/Reports";
import AdminUsers from "./pages/Users";
import Audit from "./pages/Audit";
import Account from "./pages/Account";
import Returns from "./pages/Returns";
import StockOperations from "./pages/StockOperations";
import Expenses from "./pages/Expenses";
import Approvals from "./pages/Approvals";
import { queryKeys } from "./config/queryKeys";
import StockBridgeLogo from "./components/StockBridgeLogo";
import "./styles/App.css";

const navigation = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/parties", label: "Parties", icon: Users },
  { to: "/products", label: "Products", icon: Package },
  { to: "/purchases", label: "Purchases", icon: ShoppingCart },
  { to: "/goods-receipts", label: "Goods receipts", icon: ClipboardList },
  { to: "/purchase-invoices", label: "Supplier invoices", icon: ReceiptText },
  { to: "/inventory", label: "Inventory", icon: Warehouse },
  { to: "/inventory-operations", label: "Stock operations", icon: Boxes },
  { to: "/warehouses", label: "Warehouses", icon: Building2 },
  { to: "/sales", label: "Sales", icon: ReceiptText },
  { to: "/sales-invoices", label: "Customer invoices", icon: ReceiptText },
  { to: "/deliveries", label: "Deliveries", icon: Truck },
  { to: "/payments", label: "Payments", icon: CreditCard },
  { to: "/expenses", label: "Expenses", icon: Wallet },
  { to: "/approvals", label: "Approvals", icon: CheckCheck },
  { to: "/reports", label: "Reports", icon: BarChart3 },
  { to: "/sales-returns", label: "Sales returns", icon: RotateCcw },
  { to: "/purchase-returns", label: "Purchase returns", icon: RotateCcw },
  { to: "/account", label: "Account security", icon: KeyRound },
];

function Shell({ onSignOut }: { onSignOut: (notice?: string) => void }) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const currentUser = useQuery({
    queryKey: queryKeys.currentUser,
    queryFn: async () => (await api.get("/api/v1/auth/me")).data as { role: string },
  });
  const items = currentUser.data?.role === "owner"
    ? [...navigation, { to: "/users", label: "Users", icon: Shield }, { to: "/audit", label: "Audit log", icon: ScrollText }]
    : navigation;
  const logout = async () => {
    let signOutWarning = "";
    try {
      await api.post("/api/v1/auth/logout");
    } catch {
      signOutWarning = "Could not confirm server sign-out. Retry after reconnecting to the server.";
    }
    clearAccessToken();
    queryClient.clear();
    onSignOut(signOutWarning);
    navigate("/login");
  };
  return (
    <div className="app-shell">
      <aside className={open ? "sidebar open" : "sidebar"}>
        <button className="brand" onClick={() => navigate("/")} aria-label="StockBridge dashboard"><StockBridgeLogo /></button>
        <nav>
          {items.map(({ to, label, icon: Icon }) => (
            <button key={to} className="nav-item" onClick={() => { navigate(to); setOpen(false); }}>
              <Icon size={18} /><span>{label}</span>
            </button>
          ))}
        </nav>
        <button className="logout" onClick={logout}><LogOut size={18} /><span>Sign out</span></button>
      </aside>
      <main className="main">
        <header className="topbar">
          <button className="icon-button" onClick={() => setOpen(!open)} aria-label="Toggle navigation"><Menu /></button>
          <div className="org-name">Distributor Workspace</div>
        </header>
        <div className="content">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/parties" element={<Parties />} />
            <Route path="/products" element={<Products />} />
            <Route path="/inventory" element={<Inventory />} />
            <Route path="/inventory-operations" element={<StockOperations />} />
            <Route path="/warehouses" element={<Warehouses />} />
            <Route path="/purchases" element={<Documents kind="purchase" />} />
            <Route path="/goods-receipts" element={<Documents kind="goods-receipts" />} />
            <Route path="/purchase-invoices" element={<Documents kind="purchase-invoices" />} />
            <Route path="/sales" element={<Documents kind="sales" />} />
            <Route path="/sales-invoices" element={<Documents kind="sales-invoices" />} />
            <Route path="/deliveries" element={<Documents kind="deliveries" />} />
            <Route path="/payments" element={<Documents kind="payments" />} />
            <Route path="/expenses" element={<Expenses />} />
            <Route path="/approvals" element={<Approvals />} />
            <Route path="/reports" element={<Reports />} />
            <Route path="/sales-returns" element={<Returns kind="sales" />} />
            <Route path="/purchase-returns" element={<Returns kind="purchase" />} />
            <Route path="/users" element={<AdminUsers />} />
            <Route path="/audit" element={<Audit />} />
            <Route path="/account" element={<Account />} />
            <Route path="*" element={<Navigate to="/" />} />
          </Routes>
        </div>
      </main>
    </div>
  );
}

export default function App() {
  const [authenticated, setAuthenticated] = useState(false);
  const [checkingSession, setCheckingSession] = useState(true);
  const [authNotice, setAuthNotice] = useState("");
  useEffect(() => {
    let active = true;
    const onExpired = () => {
      if (active) setAuthenticated(false);
    };
    window.addEventListener("session-expired", onExpired);
    refreshAccessToken()
      .then(() => { if (active) setAuthenticated(true); })
      .catch(() => { if (active) setAuthenticated(false); })
      .finally(() => { if (active) setCheckingSession(false); });
    return () => {
      active = false;
      window.removeEventListener("session-expired", onExpired);
    };
  }, []);
  if (checkingSession) return <div className="loading" role="status">Checking your session...</div>;
  return (
    <Routes>
      <Route path="/login" element={authenticated ? <Navigate to="/" replace /> : <Login notice={authNotice} onAuthenticated={() => { setAuthNotice(""); setAuthenticated(true); }} />} />
      <Route path="/*" element={authenticated ? <Shell onSignOut={(notice) => { setAuthNotice(notice ?? ""); setAuthenticated(false); }} /> : <Navigate to="/login" replace />} />
    </Routes>
  );
}
