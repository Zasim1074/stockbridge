import axios, { type InternalAxiosRequestConfig } from "axios";
import { API_BASE_URL } from "../config/api";

export const api = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
});

let accessToken: string | null = null;
let refreshPromise: Promise<string> | null = null;

export function setAccessToken(token: string) {
  accessToken = token;
}

export function clearAccessToken() {
  accessToken = null;
}

export function refreshAccessToken(): Promise<string> {
  if (!refreshPromise) {
    refreshPromise = api.post("/api/v1/auth/refresh")
      .then(({ data }) => {
        setAccessToken(data.access_token);
        return data.access_token as string;
      })
      .catch((error: unknown) => {
        clearAccessToken();
        window.dispatchEvent(new Event("session-expired"));
        throw error;
      })
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

export function apiErrorMessage(error: unknown, fallback: string): string {
  if (!axios.isAxiosError(error)) return fallback;
  const detail: unknown = error.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail.flatMap((item) => {
      if (typeof item !== "object" || item === null || !("msg" in item)) return [];
      return typeof item.msg === "string" ? [item.msg] : [];
    });
    if (messages.length) return messages.join("; ");
  }
  if (typeof detail === "object" && detail !== null && "message" in detail && typeof detail.message === "string") {
    return detail.message;
  }
  return fallback;
}

api.interceptors.request.use((config) => {
  if (accessToken) config.headers.Authorization = `Bearer ${accessToken}`;
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error: unknown) => {
    if (!axios.isAxiosError(error) || error.response?.status !== 401 || !error.config) {
      return Promise.reject(error);
    }
    const request = error.config as InternalAxiosRequestConfig & { refreshAttempted?: boolean };
    const authRoute = ["/auth/login", "/auth/refresh", "/auth/logout"]
      .some((route) => request.url?.includes(route));
    if (authRoute || request.refreshAttempted) return Promise.reject(error);
    request.refreshAttempted = true;
    try {
      const token = await refreshAccessToken();
      request.headers.Authorization = `Bearer ${token}`;
      return await api.request(request);
    } catch {
      return Promise.reject(error);
    }
  },
);
