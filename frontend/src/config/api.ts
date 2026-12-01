type ApiConfiguration = {
  baseUrl: string;
  error: string;
};

const localHosts = new Set(["localhost", "127.0.0.1", "0.0.0.0", "::1", "[::1]"]);
const developmentApiUrl = import.meta.env.DEV ? "http://localhost:8000" : "";
export const PRODUCTION_API_URL = "https://stockbridge-production-7ed3cc51.up.railway.app";

export function resolveApiConfiguration(
  configuredUrl: string | undefined,
  isProduction: boolean,
): ApiConfiguration {
  const value = configuredUrl?.trim();
  if (!value) {
    return isProduction
      ? { baseUrl: "", error: "Backend API is not configured. Set VITE_API_URL in the production frontend environment." }
      : { baseUrl: developmentApiUrl, error: "" };
  }

  let url: URL;
  try {
    url = new URL(value);
  } catch {
    return { baseUrl: "", error: "VITE_API_URL must be an absolute HTTP or HTTPS URL." };
  }

  if (!["http:", "https:"].includes(url.protocol) || url.username || url.password || url.search || url.hash) {
    return { baseUrl: "", error: "VITE_API_URL must be an HTTP(S) backend URL without credentials or query parameters." };
  }

  const hostname = url.hostname.toLowerCase();
  const isLocalHost = localHosts.has(hostname) || hostname.endsWith(".localhost");
  if (isProduction && (url.protocol !== "https:" || isLocalHost || url.origin !== PRODUCTION_API_URL || url.pathname !== "/")) {
    return { baseUrl: "", error: `VITE_API_URL must be ${PRODUCTION_API_URL} in production.` };
  }

  return { baseUrl: value.replace(/\/+$/, ""), error: "" };
}

const apiConfiguration = resolveApiConfiguration(import.meta.env.VITE_API_URL, import.meta.env.PROD);

export const API_BASE_URL = apiConfiguration.baseUrl;
export const API_CONFIGURATION_ERROR = apiConfiguration.error;
