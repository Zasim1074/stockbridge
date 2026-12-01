/// <reference types="vite/client" />

interface Window {
  grecaptcha?: {
    ready(callback: () => void): void;
    render(
      container: HTMLElement,
      parameters: {
        sitekey: string;
        callback: () => void;
        "expired-callback": () => void;
        "error-callback": () => void;
      },
    ): number;
    getResponse(widgetId?: number): string;
    reset(widgetId?: number): void;
  };
}
