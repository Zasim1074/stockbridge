import { FormEvent, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight, Boxes, PackageCheck, TrendingUp } from "lucide-react";
import { api, apiErrorMessage, setAccessToken } from "../services/apiClient";
import "../styles/Auth.css";
import StockBridgeLogo from "../components/StockBridgeLogo";

const recaptchaScriptId = "stockbridge-recaptcha-api";
const renderedWidgets = new WeakMap<HTMLElement, number>();

function loadRecaptchaApi(): Promise<void> {
  if (window.grecaptcha?.ready) return Promise.resolve();

  let script = document.getElementById(recaptchaScriptId) as HTMLScriptElement | null;
  if (script?.dataset.loaded === "true") {
    return Promise.reject(new Error("Google reCAPTCHA did not initialize."));
  }
  if (!script) {
    script = document.createElement("script");
    script.id = recaptchaScriptId;
    script.src = "https://www.google.com/recaptcha/api.js?render=explicit";
    script.async = true;
    script.defer = true;
  }
  const captchaScript = script;

  return new Promise((resolve, reject) => {
    const cleanup = () => {
      captchaScript.removeEventListener("load", onLoad);
      captchaScript.removeEventListener("error", onError);
      window.clearTimeout(timeout);
    };
    const onLoad = () => {
      cleanup();
      captchaScript.dataset.loaded = "true";
      if (window.grecaptcha?.ready) resolve();
      else reject(new Error("Google reCAPTCHA did not initialize."));
    };
    const onError = () => {
      cleanup();
      captchaScript.remove();
      reject(new Error("Google reCAPTCHA could not be loaded."));
    };
    const timeout = window.setTimeout(() => {
      cleanup();
      reject(new Error("Google reCAPTCHA request timed out."));
    }, 10000);

    captchaScript.addEventListener("load", onLoad, { once: true });
    captchaScript.addEventListener("error", onError, { once: true });
    if (!captchaScript.isConnected) document.head.appendChild(captchaScript);
  });
}

export default function Login({ onAuthenticated, notice = "" }: { onAuthenticated: () => void; notice?: string }) {
  const navigate = useNavigate();
  const captchaContainer = useRef<HTMLDivElement>(null);
  const captchaWidgetId = useRef<number | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [captchaStatus, setCaptchaStatus] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const siteKey = import.meta.env.VITE_RECAPTCHA_SITE_KEY?.trim();
    if (!siteKey || /replace-with|configure-in-vercel/i.test(siteKey)) {
      setCaptchaStatus("Google reCAPTCHA is not configured for this environment.");
      return;
    }

    let active = true;
    let readyTimeout: number | undefined;
    loadRecaptchaApi()
      .then(() => {
        const recaptcha = window.grecaptcha;
        if (!recaptcha) throw new Error("Google reCAPTCHA did not initialize.");
        readyTimeout = window.setTimeout(() => {
          if (active && captchaWidgetId.current === null) {
            setCaptchaStatus("Google reCAPTCHA did not finish loading. Check your connection or privacy settings, then reload.");
          }
        }, 10000);
        recaptcha.ready(() => {
          if (readyTimeout !== undefined) window.clearTimeout(readyTimeout);
          readyTimeout = undefined;
          const container = captchaContainer.current;
          if (!active || !container) return;
          if (!recaptcha.render) {
            setCaptchaStatus("Google reCAPTCHA did not finish loading. Reload and try again.");
            return;
          }
          try {
            const existingWidget = renderedWidgets.get(container);
            const widgetId = existingWidget ?? recaptcha.render(container, {
              sitekey: siteKey,
              callback: () => {
                setCaptchaStatus("");
                setError("");
              },
              "expired-callback": () => setError("reCAPTCHA expired. Complete the challenge again."),
              "error-callback": () => setCaptchaStatus("Google reCAPTCHA could not verify this browser. Reload and try again."),
            });
            renderedWidgets.set(container, widgetId);
            captchaWidgetId.current = widgetId;
            setCaptchaStatus("");
          } catch {
            setCaptchaStatus("Google reCAPTCHA could not be displayed. Reload and try again.");
          }
        });
      })
      .catch(() => {
        if (readyTimeout !== undefined) window.clearTimeout(readyTimeout);
        if (active) setCaptchaStatus("Google reCAPTCHA could not load. Check your connection or privacy settings, then reload.");
      });

    return () => {
      active = false;
      if (readyTimeout !== undefined) window.clearTimeout(readyTimeout);
    };
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    const captchaToken = window.grecaptcha?.getResponse(captchaWidgetId.current ?? undefined) ?? "";
    if (!captchaToken) {
      setError(captchaStatus || "Complete the reCAPTCHA challenge to continue.");
      return;
    }
    setLoading(true);
    try {
      const { data } = await api.post("/api/v1/auth/login", { email, password, captcha_token: captchaToken });
      setAccessToken(data.access_token);
      onAuthenticated();
      navigate("/", { replace: true });
    } catch (requestError) {
      window.grecaptcha?.reset(captchaWidgetId.current ?? undefined);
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
            <div className="captcha-wrap" ref={captchaContainer} />
            {captchaStatus && <div className="form-error" role="alert">{captchaStatus}</div>}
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
            <div className="preview-topbar"><span>Sample workspace preview</span><span>Illustrative data</span></div>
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
