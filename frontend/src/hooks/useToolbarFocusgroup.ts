import { useEffect } from "react";
import type { RefObject } from "react";

/**
 * Installs a roving-tabindex keyboard navigation fallback on a `role="toolbar"` container
 * ONLY when native HTML `focusgroup` is unsupported by the browser.
 */
export function useToolbarFocusgroup(barRef: RefObject<HTMLElement | null>) {
  useEffect(() => {
    const bar = barRef.current;
    if (!bar) return;
    if ("focusGroup" in HTMLElement.prototype) return;

    const getItems = () =>
      Array.from(bar.querySelectorAll<HTMLButtonElement>('button[type="button"]'));

    const items = getItems();
    items.forEach((b, i) => {
      b.tabIndex = i === 0 ? 0 : -1;
    });

    const onFocusIn = (e: FocusEvent) => {
      const target = e.target as HTMLElement;
      const current = getItems();
      if (target instanceof HTMLButtonElement && current.includes(target)) {
        current.forEach((b) => {
          b.tabIndex = b === target ? 0 : -1;
        });
      }
    };

    const onKeyDown = (e: KeyboardEvent) => {
      const current = getItems();
      const idx = current.indexOf(document.activeElement as HTMLButtonElement);
      if (idx === -1) return;

      const vertical = bar.getAttribute("aria-orientation") === "vertical";
      const rtl = getComputedStyle(bar).direction === "rtl";
      const steps: Record<string, number> = vertical
        ? { ArrowDown: 1, ArrowUp: -1 }
        : { ArrowRight: rtl ? -1 : 1, ArrowLeft: rtl ? 1 : -1 };

      if (e.key in steps) {
        e.preventDefault();
        const next = (idx + steps[e.key] + current.length) % current.length;
        current[next].focus();
      } else if (e.key === "Home") {
        e.preventDefault();
        current[0].focus();
      } else if (e.key === "End") {
        e.preventDefault();
        current[current.length - 1].focus();
      }
    };

    bar.addEventListener("focusin", onFocusIn);
    bar.addEventListener("keydown", onKeyDown);
    return () => {
      bar.removeEventListener("focusin", onFocusIn);
      bar.removeEventListener("keydown", onKeyDown);
    };
  }, [barRef]);
}
