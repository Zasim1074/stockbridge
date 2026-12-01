import { Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { useState } from "react";
import { LayoutDashboard, Package, Users, ShoppingCart, Warehouse, ReceiptText, CreditCard, Truck, LogOut, Menu } from "lucide-react";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Parties from "./pages/Parties";
import Products from "./pages/Products";
import Inventory from "./pages/Inventory";
import Documents from "./pages/Documents";
import "./styles/App.css";

const navigation = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/parties", label: "Parties", icon: Users },
  { to: "/products", label: "Products", icon: Package },
  { to: "/purchases", label: "Purchases", icon: ShoppingCart },
  { to: "/inventory", label: "Inventory", icon: Warehouse },
  { to: "/sales", label: "Sales", icon: ReceiptText },
  { to: "/deliveries", label: "Deliveries", icon: Truck },
  { to: "/payments", label: "Payments", icon: CreditCard },
];

function Shell() {
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const logout = () => {
    localStorage.removeItem("access_token");
    navigate("/login");
  };
  return (
    <div className="app-shell">
      <aside className={open ? "sidebar open" : "sidebar"}>
        <button className="brand" onClick={() => navigate("/")}>Distribu<span>ERP</span></button>
        <nav>
          {navigation.map(({ to, label, icon: Icon }) => (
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
            <Route path="/purchases" element={<Documents kind="purchase" />} />
            <Route path="/sales" element={<Documents kind="sales" />} />
            <Route path="/deliveries" element={<Documents kind="deliveries" />} />
            <Route path="/payments" element={<Documents kind="payments" />} />
            <Route path="*" element={<Navigate to="/" />} />
          </Routes>
        </div>
      </main>
    </div>
  );
}

export default function App() {
  const authenticated = Boolean(localStorage.getItem("access_token"));
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/*" element={authenticated ? <Shell /> : <Navigate to="/login" replace />} />
    </Routes>
  );
}
