"use client";

import { useEffect, useRef } from "react";

import { usePathname } from "next/navigation";

const emojis = ["🎧", "💡", "📝", "✨", "📚"];
const letters = ["a", "b", "c", "d", "अ", "आ", "इ", "ई", "क", "ख", "ग", "घ"];

export default function PointerGlow() {
  const isAbout = usePathname() === "/about";
  const trailRef = useRef(null);

  useEffect(() => {
    const pointerQuery = window.matchMedia("(pointer: fine) and (prefers-reduced-motion: no-preference)");
    if (!pointerQuery.matches) return undefined;

    const trail = trailRef.current;
    const symbols = isAbout ? emojis : letters;
    let lastX = 0;
    let lastY = 0;
    let letterIndex = 0;

    function addLetter(event) {
      const deltaX = event.clientX - lastX;
      const deltaY = event.clientY - lastY;
      if (Math.hypot(deltaX, deltaY) < 36) return;

      lastX = event.clientX;
      lastY = event.clientY;

      const letter = document.createElement("span");
      letter.className = "cursor-letter";
      letter.textContent = symbols[letterIndex % symbols.length];
      letter.style.left = `${event.clientX + 8}px`;
      letter.style.top = `${event.clientY + 10}px`;
      letter.style.setProperty("--letter-drift", `${(letterIndex % 3 - 1) * 13}px`);
      trail.appendChild(letter);
      letterIndex += 1;
      letter.addEventListener("animationend", () => letter.remove(), { once: true });
    }

    window.addEventListener("pointermove", addLetter, { passive: true });
    return () => {
      window.removeEventListener("pointermove", addLetter);
      trail.replaceChildren();
    };
  }, [isAbout]);

  return <div className="cursor-letter-trail" ref={trailRef} aria-hidden="true" />;
}
