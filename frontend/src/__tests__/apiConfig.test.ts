import { AxiosError, type AxiosResponse } from "axios";
import { describe, expect, it } from "vitest";
import { PRODUCTION_API_URL, resolveApiConfiguration } from "../config/api";
import { api, apiErrorMessage, sessionErrorMessage } from "../services/apiClient";

describe("production API configuration", () => {
  it("uses the configured Railway origin for production", () => {
    expect(resolveApiConfiguration(`${PRODUCTION_API_URL}/`, true)).toEqual({
      baseUrl: PRODUCTION_API_URL,
      error: "",
    });
  });

  it("uses the canonical Railway endpoint when production configuration is missing", () => {
    expect(resolveApiConfiguration(undefined, true)).toEqual({
      baseUrl: PRODUCTION_API_URL,
      error: "",
    });
  });

  it("rejects local or mismatched production URLs", () => {
    expect(resolveApiConfiguration("http://localhost:8000", true).baseUrl).toBe("");
    expect(resolveApiConfiguration("http://localhost:8000", true).error).toContain(PRODUCTION_API_URL);
  });

  it("uses localhost only for unconfigured development", () => {
    expect(resolveApiConfiguration(undefined, false)).toEqual({
      baseUrl: "http://localhost:8000",
      error: "",
    });
  });

  it("sets a bounded request timeout and reports network and timeout failures", () => {
    expect(api.defaults.timeout).toBe(15_000);
    expect(api.defaults.withCredentials).toBe(true);

    const timeout = new AxiosError("timeout", "ECONNABORTED");
    const network = new AxiosError("Network Error", "ERR_NETWORK");
    expect(apiErrorMessage(timeout, "fallback")).toContain("too long");
    expect(apiErrorMessage(network, "fallback")).toContain("CORS");
  });

  it("maps expired refresh sessions to a sign-in notice", () => {
    const response = {
      status: 401,
      data: { detail: "Session expired" },
    } as AxiosResponse;
    const expired = new AxiosError("Unauthorized", "ERR_BAD_REQUEST", undefined, undefined, response);
    expect(apiErrorMessage(expired, "fallback")).toBe("Session expired");
    expect(sessionErrorMessage(expired)).toBe("Your session expired. Please sign in again.");
  });
});
