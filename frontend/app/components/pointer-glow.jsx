"use client";

import { useEffect } from "react";

export default function PointerGlow() {
  useEffect(() => {
    const pointerQuery = window.matchMedia(
      "(pointer: fine) and (prefers-reduced-motion: no-preference)"
    );
    if (!pointerQuery.matches) return undefined;

    const root = document.documentElement;
    let frameId = 0;

    function updatePointer(event) {
      if (frameId) window.cancelAnimationFrame(frameId);
      frameId = window.requestAnimationFrame(() => {
        root.style.setProperty("--pointer-x", `${event.clientX}px`);
        root.style.setProperty("--pointer-y", `${event.clientY}px`);
        root.dataset.pointerActive = "true";
        frameId = 0;
      });
    }

    function hidePointerGlow() {
      root.dataset.pointerActive = "false";
    }

    window.addEventListener("pointermove", updatePointer, { passive: true });
    window.addEventListener("blur", hidePointerGlow);
    root.addEventListener("pointerleave", hidePointerGlow);

    return () => {
      window.removeEventListener("pointermove", updatePointer);
      window.removeEventListener("blur", hidePointerGlow);
      root.removeEventListener("pointerleave", hidePointerGlow);
      if (frameId) window.cancelAnimationFrame(frameId);
      root.style.removeProperty("--pointer-x");
      root.style.removeProperty("--pointer-y");
      delete root.dataset.pointerActive;
    };
  }, []);

  return <div className="pointer-glow" aria-hidden="true" />;
}
