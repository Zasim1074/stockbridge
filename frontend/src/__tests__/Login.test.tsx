import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import Login from "../pages/Login";

describe("Login reCAPTCHA", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("explicitly renders the widget after the Google API is ready", async () => {
    const renderCaptcha = vi.fn(() => 4);
    window.grecaptcha = {
      ready: (callback) => callback(),
      render: renderCaptcha,
      getResponse: () => "",
      reset: () => undefined,
    };
    vi.stubEnv("VITE_RECAPTCHA_SITE_KEY", "test-site-key");

    render(
      <MemoryRouter>
        <Login onAuthenticated={() => undefined} />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(renderCaptcha).toHaveBeenCalledWith(
        expect.any(HTMLDivElement),
        expect.objectContaining({ sitekey: "test-site-key" }),
      );
    });
  });

  it("explains when the environment has no reCAPTCHA site key", async () => {
    vi.stubEnv("VITE_RECAPTCHA_SITE_KEY", "");

    render(
      <MemoryRouter>
        <Login onAuthenticated={() => undefined} />
      </MemoryRouter>,
    );

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Google reCAPTCHA is not configured for this environment.",
    );
    expect(screen.getByText("Sample workspace preview")).toBeInTheDocument();
    expect(screen.getByText("Illustrative data")).toBeInTheDocument();
  });
});
