import { Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { lazy, Suspense, useEffect, useState, type ReactNode } from "react";
import { LayoutDashboard, Package, Users, ShoppingCart, Warehouse, ReceiptText, CreditCard, Truck, Menu, Building2, ClipboardList, BarChart3, Shield, ScrollText, RotateCcw, Boxes, Wallet, CheckCheck, LifeBuoy, ChevronUp, Settings } from "lucide-react";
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
const OrganizationSettings = lazy(() => import("./pages/OrganizationSettings"));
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

const pageRoles: Record<string, readonly string[]> = {
  "/": ["purchase_manager", "inventory_manager", "sales_manager", "accountant", "warehouse_staff", "delivery_person", "salesperson"],
  "/parties": ["sales_manager", "salesperson", "purchase_manager", "accountant"],
  "/products": ["purchase_manager", "inventory_manager", "sales_manager", "salesperson", "warehouse_staff"],
  "/purchases": ["purchase_manager"],
  "/goods-receipts": ["purchase_manager", "inventory_manager"],
  "/purchase-invoices": ["purchase_manager", "accountant"],
  "/inventory": ["inventory_manager", "warehouse_staff"],
  "/inventory-operations": ["inventory_manager", "warehouse_staff"],
  "/warehouses": ["inventory_manager", "warehouse_staff"],
  "/sales": ["sales_manager", "salesperson"],
  "/sales-invoices": ["sales_manager", "accountant"],
  "/deliveries": ["sales_manager", "warehouse_staff", "delivery_person", "accountant"],
  "/payments": ["accountant", "delivery_person"],
  "/expenses": ["accountant", "purchase_manager", "sales_manager"],
  "/approvals": ["accountant", "purchase_manager", "sales_manager", "inventory_manager"],
  "/reports": ["accountant"],
  "/sales-returns": ["sales_manager", "inventory_manager", "accountant"],
  "/purchase-returns": ["purchase_manager", "inventory_manager", "accountant"],
  "/support": ["customer", "purchase_manager", "inventory_manager", "sales_manager", "accountant", "warehouse_staff", "delivery_person", "salesperson"],
};

function Shell({ onSignOut }: { onSignOut: (notice?: string) => void }) {
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [profileMenu, setProfileMenu] = useState(false);
  const currentUser = useQuery({
    queryKey: queryKeys.currentUser,
    queryFn: async () => (await api.get("/api/v1/auth/me")).data as { id: string; role: string; full_name: string; email: string },
  });
  const logout = async () => {
    setProfileMenu(false);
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
  const goTo = (path: string) => { setProfileMenu(false); setOpen(false); navigate(path); };
  const profile = currentUser.data;
  if (currentUser.isLoading) return <div className="loading" role="status">Loading your workspace...</div>;
  if (currentUser.isError || !profile) return <div className="workspace-error" role="alert"><strong>Unable to load your account.</strong><span>Check your connection and try again.</span><button className="primary" onClick={() => void currentUser.refetch()}>Try again</button></div>;
  const canAccess = (path: string) => profile.role === "owner" || (pageRoles[path]?.includes(profile.role) ?? false);
  const items = [
    ...navigation.filter(({ to }) => canAccess(to)),
    ...(profile.role === "owner" ? [
      { to: "/organization", label: "Organization settings", icon: Settings },
      { to: "/users", label: "Users", icon: Shield },
      { to: "/audit", label: "Audit log", icon: ScrollText },
    ] : []),
  ];
  const authorizedPage = (path: string, element: ReactNode) => canAccess(path)
    ? element
    : <Navigate to={profile.role === "customer" ? "/support" : "/"} replace />;
  const ownerOnly = (element: ReactNode) => profile.role === "owner" ? element : <Navigate to="/" replace />;
  return (
    <div className="app-shell">
      {open && <button className="sidebar-dismiss" aria-label="Close navigation" onClick={() => setOpen(false)} />}
      <button className="mobile-nav-toggle" aria-label="Toggle navigation" aria-expanded={open} onClick={() => setOpen(!open)}><Menu size={20} /></button>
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
          <button className="sidebar-user" aria-label="Open profile menu" aria-expanded={profileMenu} onClick={() => setProfileMenu(!profileMenu)}><span>{(profile?.full_name ?? "Demo Owner").slice(0, 1)}</span><div><strong>{profile?.full_name ?? "Demo Owner"}</strong><small>{profile?.role?.replaceAll("_", " ") ?? "Owner"}</small></div><ChevronUp size={16} /></button>
        </div>
      </aside>
      <main className="main">
        <div className="content">
          <Suspense fallback={<div className="loading" role="status">Loading page...</div>}>
          <Routes>
            <Route path="/" element={authorizedPage("/", <Dashboard role={profile.role} />)} />
            <Route path="/parties" element={authorizedPage("/parties", <Parties role={profile.role} />)} />
            <Route path="/products" element={authorizedPage("/products", <Products role={profile.role} />)} />
            <Route path="/inventory" element={authorizedPage("/inventory", <Inventory />)} />
            <Route path="/inventory-operations" element={authorizedPage("/inventory-operations", <StockOperations role={profile.role} userId={profile.id} />)} />
            <Route path="/warehouses" element={authorizedPage("/warehouses", <Warehouses role={profile.role} />)} />
            <Route path="/purchases" element={authorizedPage("/purchases", <Documents kind="purchase" role={profile.role} />)} />
            <Route path="/goods-receipts" element={authorizedPage("/goods-receipts", <Documents kind="goods-receipts" role={profile.role} />)} />
            <Route path="/purchase-invoices" element={authorizedPage("/purchase-invoices", <Documents kind="purchase-invoices" role={profile.role} />)} />
            <Route path="/sales" element={authorizedPage("/sales", <Documents kind="sales" role={profile.role} />)} />
            <Route path="/sales-invoices" element={authorizedPage("/sales-invoices", <Documents kind="sales-invoices" role={profile.role} />)} />
            <Route path="/deliveries" element={authorizedPage("/deliveries", <Documents kind="deliveries" role={profile.role} />)} />
            <Route path="/payments" element={authorizedPage("/payments", <Documents kind="payments" role={profile.role} />)} />
            <Route path="/expenses" element={authorizedPage("/expenses", <Expenses role={profile.role} userId={profile.id} />)} />
            <Route path="/approvals" element={authorizedPage("/approvals", <Approvals role={profile.role} userId={profile.id} />)} />
            <Route path="/reports" element={authorizedPage("/reports", <Reports />)} />
            <Route path="/sales-returns" element={authorizedPage("/sales-returns", <Returns kind="sales" role={profile.role} userId={profile.id} />)} />
            <Route path="/purchase-returns" element={authorizedPage("/purchase-returns", <Returns kind="purchase" role={profile.role} userId={profile.id} />)} />
            <Route path="/users" element={ownerOnly(<AdminUsers />)} />
            <Route path="/organization" element={ownerOnly(<OrganizationSettings />)} />
            <Route path="/audit" element={ownerOnly(<Audit />)} />
            <Route path="/support" element={authorizedPage("/support", <Support role={profile.role} />)} />
            <Route path="*" element={<Navigate to="/" />} />
          </Routes>
          </Suspense>
        </div>
      </main>
      {profileMenu && <><button className="profile-menu-dismiss" aria-label="Close profile menu" onClick={() => setProfileMenu(false)} /><ProfileManagement user={profile} onSupport={() => goTo("/support")} onSignOut={() => void logout()} onClose={() => setProfileMenu(false)} /></>}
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
