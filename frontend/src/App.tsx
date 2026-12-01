import { Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { lazy, Suspense, useEffect, useState, type ReactNode } from "react";
import { LayoutDashboard, Package, Users, ShoppingCart, Warehouse, ReceiptText, CreditCard, Truck, Menu, Building2, ClipboardList, BarChart3, Shield, ScrollText, RotateCcw, Boxes, Wallet, CheckCheck, Bell, LifeBuoy, ChevronUp } from "lucide-react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, clearAccessToken, refreshAccessToken, sessionErrorMessage } from "./services/apiClient";
import Login from "./pages/Login";
import { queryKeys } from "./config/queryKeys";
import StockBridgeLogo from "./components/StockBridgeLogo";
import ProfileManagement from "./components/ProfileManagement";
import "./styles/App.css";

const Dashboard = lazy(() => import("./pages/Dashboard"));
const Parties = lazy(() => import("./pages/Parties"));
const Products = lazy(() => import("./pages/Products"));
const Inventory = lazy(() => import("./pages/Inventory"));
const Documents = lazy(() => import("./pages/Documents"));
const Warehouses = lazy(() => import("./pages/Warehouses"));
const Reports = lazy(() => import("./pages/Reports"));
const AdminUsers = lazy(() => import("./pages/Users"));
const Audit = lazy(() => import("./pages/Audit"));
const Returns = lazy(() => import("./pages/Returns"));
const StockOperations = lazy(() => import("./pages/StockOperations"));
const Expenses = lazy(() => import("./pages/Expenses"));
const Approvals = lazy(() => import("./pages/Approvals"));
const Support = lazy(() => import("./pages/Support"));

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
  { to: "/support", label: "Support", icon: LifeBuoy },
];

function Shell({ onSignOut }: { onSignOut: (notice?: string) => void }) {
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [profileMenu, setProfileMenu] = useState<"sidebar" | "topbar" | null>(null);
  const [notifications, setNotifications] = useState(() => localStorage.getItem("stockbridge-notifications") !== "off");
  const currentUser = useQuery({
    queryKey: queryKeys.currentUser,
    queryFn: async () => (await api.get("/api/v1/auth/me")).data as { role: string; full_name: string; email: string },
  });
  const items = currentUser.data?.role === "owner"
    ? [...navigation, { to: "/users", label: "Users", icon: Shield }, { to: "/audit", label: "Audit log", icon: ScrollText }]
    : navigation;
  const activeItem = items.find((item) => item.to === location.pathname) ?? navigation[0];
  const logout = async () => {
    setProfileMenu(null);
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
  const goTo = (path: string) => { setProfileMenu(null); setOpen(false); navigate(path); };
  const toggleNotifications = () => setNotifications((enabled) => {
    localStorage.setItem("stockbridge-notifications", enabled ? "off" : "on");
    return !enabled;
  });
  const profile = currentUser.data;
  if (currentUser.isLoading) return <div className="loading" role="status">Loading your workspace...</div>;
  if (currentUser.isError || !profile) return <div className="workspace-error" role="alert"><strong>Unable to load your account.</strong><span>Check your connection and try again.</span><button className="primary" onClick={() => void currentUser.refetch()}>Try again</button></div>;
  const ownerOnly = (element: ReactNode) => profile.role === "owner" ? element : <Navigate to="/" replace />;
  return (
    <div className="app-shell">
      {open && <button className="sidebar-dismiss" aria-label="Close navigation" onClick={() => setOpen(false)} />}
      <aside className={open ? "sidebar open" : "sidebar"}>
        <button className="brand" onClick={() => navigate("/")} aria-label="StockBridge dashboard"><StockBridgeLogo /></button>
        <div className="sidebar-org"><span>Workspace</span><strong>Distributor Operations</strong></div>
        <nav>
          {items.map(({ to, label, icon: Icon }) => (
            <button key={to} className={`nav-item ${location.pathname === to ? "active" : ""}`} aria-current={location.pathname === to ? "page" : undefined} onClick={() => { navigate(to); setOpen(false); }}>
              <Icon size={18} /><span>{label}</span>
            </button>
          ))}
        </nav>
        <div className="sidebar-footer">
          <button className="sidebar-user" aria-label="Open profile menu" aria-expanded={profileMenu === "sidebar"} onClick={() => setProfileMenu(profileMenu === "sidebar" ? null : "sidebar")}><span>{(profile?.full_name ?? "Demo Owner").slice(0, 1)}</span><div><strong>{profile?.full_name ?? "Demo Owner"}</strong><small>{profile?.role?.replaceAll("_", " ") ?? "Owner"}</small></div><ChevronUp size={16} /></button>
        </div>
      </aside>
      <main className="main">
        <header className="topbar">
          <button className="icon-button" onClick={() => setOpen(!open)} aria-label="Toggle navigation"><Menu /></button>
          <div className="topbar-title"><span>StockBridge /</span><strong>{activeItem.label}</strong></div>
          <div className="topbar-actions"><button aria-label="Notification settings" onClick={() => setProfileMenu("topbar")}><Bell size={18} /></button><button className="topbar-profile" aria-label="Open profile menu" aria-expanded={profileMenu === "topbar"} onClick={() => setProfileMenu(profileMenu === "topbar" ? null : "topbar")}><span className="topbar-avatar">{(profile.full_name ?? "User").slice(0, 1)}</span></button></div>
        </header>
        <div className="content">
          <Suspense fallback={<div className="loading" role="status">Loading page...</div>}>
          <Routes>
            <Route path="/" element={<Dashboard role={currentUser.data?.role ?? "owner"} />} />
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
            <Route path="/users" element={ownerOnly(<AdminUsers />)} />
            <Route path="/audit" element={ownerOnly(<Audit />)} />
            <Route path="/support" element={<Support role={currentUser.data?.role ?? "customer"} />} />
            <Route path="*" element={<Navigate to="/" />} />
          </Routes>
          </Suspense>
        </div>
      </main>
      {profileMenu && <><button className="profile-menu-dismiss" aria-label="Close profile menu" onClick={() => setProfileMenu(null)} /><ProfileManagement anchor={profileMenu} user={profile} notifications={notifications} onNotificationsChange={toggleNotifications} onSupport={() => goTo("/support")} onSignOut={() => void logout()} onClose={() => setProfileMenu(null)} /></>}
    </div>
  );
}

export default function App() {
  const [authenticated, setAuthenticated] = useState(false);
  const [checkingSession, setCheckingSession] = useState(true);
  const [authNotice, setAuthNotice] = useState("");
  useEffect(() => {
    let active = true;
    const onExpired = (event: Event) => {
      if (active) {
        setAuthenticated(false);
        setAuthNotice(event instanceof CustomEvent ? event.detail || "Your session expired. Please sign in again." : "Your session expired. Please sign in again.");
      }
    };
    window.addEventListener("session-expired", onExpired);
    refreshAccessToken()
      .then(() => { if (active) setAuthenticated(true); })
      .catch((error: unknown) => {
        if (active) {
          clearAccessToken();
          setAuthenticated(false);
          setAuthNotice(sessionErrorMessage(error));
        }
      })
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
