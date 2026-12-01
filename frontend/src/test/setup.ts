import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach } from "vitest";

beforeEach(() => {
  localStorage.clear();
  window.grecaptcha = { getResponse: () => "test-captcha-token", reset: () => undefined };
});

afterEach(() => {
  cleanup();
});
