/// <reference types="vite/client" />

interface Window {
  grecaptcha?: {
    getResponse(): string;
    reset(): void;
  };
}
