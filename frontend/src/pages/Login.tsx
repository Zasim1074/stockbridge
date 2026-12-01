import { FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight, Boxes, PackageCheck, TrendingUp } from "lucide-react";
import { api, apiErrorMessage, setAccessToken } from "../services/apiClient";
import "../styles/Auth.css";
import StockBridgeLogo from "../components/StockBridgeLogo";

export default function Login({ onAuthenticated, notice = "" }: { onAuthenticated: () => void; notice?: string }) {
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    const captchaToken = window.grecaptcha?.getResponse() ?? "";
    if (!captchaToken) {
      setError("Complete the reCAPTCHA challenge to continue.");
      return;
    }
    setLoading(true);
    try {
      const { data } = await api.post("/api/v1/auth/login", { email, password, captcha_token: captchaToken });
      setAccessToken(data.access_token);
      onAuthenticated();
      navigate("/", { replace: true });
    } catch (requestError) {
      window.grecaptcha?.reset();
      setError(apiErrorMessage(requestError, "Invalid email or password"));
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="auth-page">
      <section className="auth-shell">
        <div className="auth-form-panel">
          <div className="auth-brand"><StockBridgeLogo /></div>
          <form className="auth-card" onSubmit={submit}>
            <div className="auth-heading">
              <span>Secure workspace</span>
              <h1>Welcome back</h1>
              <p>Sign in to manage inventory, orders, deliveries, and finance.</p>
            </div>
            {notice && <div className="form-error" role="alert">{notice}</div>}
            <label>Email address<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required /></label>
            <label>Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required /></label>
            <div className="captcha-wrap"><div className="g-recaptcha" data-sitekey={import.meta.env.VITE_RECAPTCHA_SITE_KEY} /></div>
            {error && <div className="form-error" role="alert">{error}</div>}
            <button className="primary auth-submit" disabled={loading}>
              {loading ? "Signing in..." : <>Sign in <ArrowRight size={17} /></>}
            </button>
            <p className="auth-support">Protected by Google reCAPTCHA</p>
          </form>
        </div>

        <aside className="auth-showcase" aria-label="StockBridge workspace preview">
          <div className="showcase-copy">
            <span>One connected operation</span>
            <h2>Move stock. Close orders. See the numbers.</h2>
            <p>StockBridge connects purchasing, inventory, sales, delivery, and accounting in one precise workspace.</p>
          </div>
          <div className="workspace-preview">
            <div className="preview-topbar"><span>Today’s overview</span><span>Live operations</span></div>
            <div className="preview-metrics">
              <article><PackageCheck size={18} /><span>Open orders</span><strong>18</strong><small>4 ready to dispatch</small></article>
              <article><Boxes size={18} /><span>Stock value</span><strong>₹8.4L</strong><small>Across 3 warehouses</small></article>
              <article><TrendingUp size={18} /><span>Receivables</span><strong>₹1.2L</strong><small>6 invoices due</small></article>
            </div>
            <div className="preview-chart">
              <div><strong>Sales performance</strong><span>Last 30 days</span></div>
              <svg viewBox="0 0 520 150" role="img" aria-label="Rising sales performance chart">
                <path className="chart-grid" d="M0 125H520M0 80H520M0 35H520" />
                <path className="chart-area" d="M0 125C55 120 75 106 120 110S190 85 235 92 300 30 350 55 430 64 520 20V150H0Z" />
                <path className="chart-line" d="M0 125C55 120 75 106 120 110S190 85 235 92 300 30 350 55 430 64 520 20" />
              </svg>
            </div>
          </div>
        </aside>
      </section>
    </main>
  );
}
