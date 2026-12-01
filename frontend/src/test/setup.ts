import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";

beforeEach(() => {
  localStorage.clear();
  window.grecaptcha = {
    ready: (callback) => callback(),
    render: () => 1,
    getResponse: () => "test-captcha-token",
    reset: () => undefined,
  };
});

afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
});
