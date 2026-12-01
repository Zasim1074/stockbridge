import type { ReactNode } from "react";

export default function Modal({ title, onClose, children, wide = false }: {
  title: string;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
}) {
  return (
    <div className="modal-backdrop" onMouseDown={onClose}>
      <section className={wide ? "modal modal-wide" : "modal"} role="dialog" aria-modal="true" aria-label={title} onMouseDown={(event) => event.stopPropagation()}>
        <div className="modal-title"><h2>{title}</h2><button type="button" aria-label="Close dialog" onClick={onClose}>×</button></div>
        {children}
      </section>
    </div>
  );
}
