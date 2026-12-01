export default function StockBridgeLogo({ compact = false }: { compact?: boolean }) {
  return (
    <span className="stockbridge-logo" aria-label="StockBridge">
      <svg viewBox="0 0 40 40" aria-hidden="true">
        <path d="M7 27V17m26 10V17M4 27h32M9 17c4-8 18-8 22 0M13 27v-4m7 4v-7m7 7v-4" />
      </svg>
      {!compact && <span className="stockbridge-wordmark">Stock<span>Bridge</span></span>}
    </span>
  );
}
