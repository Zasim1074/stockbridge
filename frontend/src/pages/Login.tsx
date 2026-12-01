import { FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, apiErrorMessage, setAccessToken } from "../services/apiClient";
import "../styles/Auth.css";
import StockBridgeLogo from "../components/StockBridgeLogo";

export default function Login({ onAuthenticated, notice = "" }: { onAuthenticated: () => void; notice?: string }) {
  const navigate = useNavigate();
  const [email, setEmail] = useState("owner@stockbridge.test");
  const [password, setPassword] = useState("Owner@123");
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
      <form className="auth-card" onSubmit={submit}>
        <div className="auth-brand"><StockBridgeLogo /></div>
        <h1>Welcome back</h1>
        <p>Sign in to your trading workspace</p>
        {notice && <div className="form-error" role="alert">{notice}</div>}
        <label>Email<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required /></label>
        <label>Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required /></label>
        <div className="g-recaptcha" data-sitekey={import.meta.env.VITE_RECAPTCHA_SITE_KEY} />
        {error && <div className="form-error">{error}</div>}
        <button className="primary" disabled={loading}>{loading ? "Signing in..." : "Sign in"}</button>
      </form>
    </main>
  );
}
