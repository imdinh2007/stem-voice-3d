import { useEffect, useRef } from "react";
import type { ToastEvent } from "../types/scene";

interface Props {
  toasts: ToastEvent[];
  onDismiss: (id: string) => void;
}

function ToastItem({ toast, onDismiss }: { toast: ToastEvent; onDismiss: (id: string) => void }) {
  const ref = useRef<HTMLDivElement>(null);
  const timerRef = useRef<number | null>(null);
  const focusedRef = useRef(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (typeof (el as any).showPopover === "function") {
      try {
        (el as any).showPopover();
      } catch {
        // ignore if already open
      }
    }
    const scheduleDismiss = () => {
      if (timerRef.current) window.clearTimeout(timerRef.current);
      // Keep warnings slightly longer
      const ms = toast.level === "warning" || toast.level === "error" ? 7000 : 4200;
      timerRef.current = window.setTimeout(() => {
        if (!focusedRef.current) onDismiss(toast.id);
      }, ms);
    };
    scheduleDismiss();

    const onFocusIn = () => {
      focusedRef.current = true;
      if (timerRef.current) window.clearTimeout(timerRef.current);
    };
    const onFocusOut = () => {
      focusedRef.current = false;
      scheduleDismiss();
    };
    el.addEventListener("focusin", onFocusIn);
    el.addEventListener("focusout", onFocusOut);

    return () => {
      if (timerRef.current) window.clearTimeout(timerRef.current);
      el.removeEventListener("focusin", onFocusIn);
      el.removeEventListener("focusout", onFocusOut);
    };
  }, [toast.id, toast.level, onDismiss]);

  return (
    <div
      ref={ref}
      id={`toast-${toast.id}`}
      className={`toast-item ${toast.level}`}
      {...({ popover: "manual" } as any)}
    >
      <span>{toast.text}</span>
      <button
        type="button"
        className="toast-close"
        aria-label="Đóng thông báo"
        onClick={() => onDismiss(toast.id)}
      >
        ×
      </button>
    </div>
  );
}

export function ToastStack({ toasts, onDismiss }: Props) {
  const liveRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (toasts.length === 0) return;
    const latest = toasts[0];
    // Use ariaNotify when supported, with live-region fallback
    if (typeof (document as any).ariaNotify === "function") {
      try {
        (document as any).ariaNotify(latest.text);
        return;
      } catch {
        // fallback below
      }
    }
    if (liveRef.current) {
      liveRef.current.textContent = latest.text;
    }
  }, [toasts]);

  return (
    <>
      <p className="inclusively-hidden">Thông báo trạng thái</p>
      <div ref={liveRef} className="inclusively-hidden" aria-live="polite" />
      <div role="region" aria-label="Thông báo" className="toast-region">
        {toasts.map((t) => (
          <ToastItem key={t.id} toast={t} onDismiss={onDismiss} />
        ))}
      </div>
    </>
  );
}
