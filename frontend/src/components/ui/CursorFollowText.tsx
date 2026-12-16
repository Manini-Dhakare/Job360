"use client";

import React, { useEffect, useRef } from "react";
import { useReducedMotion } from "framer-motion";

interface CursorFollowTextProps {
  text: string;
  className?: string;
  maxTilt?: number;
  radius?: number;
}

/**
 * Renders text where each letter subtly rotates in 3D to follow the user's cursor.
 * Uses direct DOM transforms via requestAnimationFrame for smooth 60fps performance.
 */
export function CursorFollowText({
  text,
  className = "",
  maxTilt = 75,
  radius = 460,
}: CursorFollowTextProps) {
  const prefersReduced = useReducedMotion();
  const containerRef = useRef<HTMLSpanElement>(null);
  const letterRefs = useRef<(HTMLSpanElement | null)[]>([]);

  useEffect(() => {
    if (prefersReduced) return;

    let rafId: number | null = null;
    let mouseX = -9999;
    let mouseY = -9999;

    const updateLetters = () => {
      rafId = null;
      const letters = letterRefs.current;
      for (let i = 0; i < letters.length; i++) {
        const el = letters[i];
        if (!el) continue;

        if (mouseX < -9000) {
          el.style.transform = "perspective(260px) rotateX(0deg) rotateY(0deg) scale(1)";
          continue;
        }

        const rect = el.getBoundingClientRect();
        const cx = rect.left + rect.width / 2;
        const cy = rect.top + rect.height / 2;
        const dx = mouseX - cx;
        const dy = mouseY - cy;
        const dist = Math.hypot(dx, dy);

        if (dist < radius) {
          const strength = 1 - dist / radius;
          const rotateY = (dx / radius) * maxTilt * strength * 2.2;
          const rotateX = -(dy / radius) * maxTilt * strength * 2.2;
          const scale = 1 + 0.16 * strength;
          el.style.transform = `perspective(260px) rotateX(${rotateX.toFixed(2)}deg) rotateY(${rotateY.toFixed(2)}deg) scale(${scale.toFixed(3)})`;
        } else {
          el.style.transform = "perspective(260px) rotateX(0deg) rotateY(0deg) scale(1)";
        }
      }
    };

    const handlePointerMove = (e: PointerEvent) => {
      mouseX = e.clientX;
      mouseY = e.clientY;
      if (rafId === null) {
        rafId = requestAnimationFrame(updateLetters);
      }
    };

    const handlePointerLeave = () => {
      mouseX = -9999;
      mouseY = -9999;
      if (rafId === null) {
        rafId = requestAnimationFrame(updateLetters);
      }
    };

    window.addEventListener("pointermove", handlePointerMove, { passive: true });
    document.addEventListener("mouseleave", handlePointerLeave);

    return () => {
      window.removeEventListener("pointermove", handlePointerMove);
      document.removeEventListener("mouseleave", handlePointerLeave);
      if (rafId !== null) cancelAnimationFrame(rafId);
    };
  }, [prefersReduced, maxTilt, radius]);

  const words = text.split(" ");
  let letterIndex = 0;

  return (
    <span ref={containerRef} className={className}>
      {words.map((word, wIdx) => (
        <React.Fragment key={`${word}-${wIdx}`}>
          <span className="inline-block whitespace-nowrap">
            {word.split("").map((char) => {
              const idx = letterIndex++;
              return (
                <span
                  key={idx}
                  ref={(el) => {
                    letterRefs.current[idx] = el;
                  }}
                  className="inline-block transition-transform duration-75 ease-out will-change-transform"
                >
                  {char}
                </span>
              );
            })}
          </span>
          {wIdx < words.length - 1 ? " " : ""}
        </React.Fragment>
      ))}
    </span>
  );
}
