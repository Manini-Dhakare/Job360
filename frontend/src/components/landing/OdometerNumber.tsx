"use client";

import React, { useEffect, useRef, useState } from "react";
import { useInView, useReducedMotion } from "framer-motion";

interface OdometerNumberProps {
  value: string | number;
  className?: string;
  staggerMs?: number;
  durationMs?: number;
}

const DIGITS = ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9"];

/**
 * Single vertical digit reel (0–9) that rolls smoothly using GPU-accelerated
 * translate3d transforms. Falls back to static text when reduced motion is enabled.
 */
function OdometerDigit({
  digit,
  active,
  delayMs,
  durationMs,
  reducedMotion,
}: {
  digit: number;
  active: boolean;
  delayMs: number;
  durationMs: number;
  reducedMotion: boolean;
}) {
  const targetDigit = active ? digit : 0;

  if (reducedMotion) {
    return (
      <span className="inline-block tabular-nums" aria-hidden="true">
        {digit}
      </span>
    );
  }

  return (
    <span
      className="relative inline-block overflow-hidden align-bottom tabular-nums"
      style={{ height: "1.1em", lineHeight: "1.1em", width: "0.62em" }}
      aria-hidden="true"
    >
      <span
        className="flex flex-col items-center will-change-transform"
        style={{
          transform: `translate3d(0, -${targetDigit * 10}%, 0)`,
          transitionProperty: "transform",
          transitionDuration: `${durationMs}ms`,
          transitionTimingFunction: "cubic-bezier(0.22, 1, 0.36, 1)",
          transitionDelay: `${delayMs}ms`,
        }}
      >
        {DIGITS.map((d) => (
          <span
            key={d}
            className="block text-center select-none"
            style={{ height: "1.1em", lineHeight: "1.1em" }}
          >
            {d}
          </span>
        ))}
      </span>
    </span>
  );
}

/**
 * Odometer-style animated number counter.
 * Splits numeric strings (currency, percentages, decimals) into independent
 * rolling digit reels and replays whenever the element enters the viewport.
 */
export function OdometerNumber({
  value,
  className = "",
  staggerMs = 60,
  durationMs = 900,
}: OdometerNumberProps) {
  const ref = useRef<HTMLSpanElement>(null);
  const isInView = useInView(ref, { once: false, amount: 0.3 });
  const prefersReducedMotion = useReducedMotion() ?? false;
  const [hasEntered, setHasEntered] = useState(false);

  useEffect(() => {
    if (isInView) {
      // Slight frame delay so initial 0 -> target transition is always painted
      const id = requestAnimationFrame(() => setHasEntered(true));
      return () => cancelAnimationFrame(id);
    } else {
      setHasEntered(false);
    }
  }, [isInView]);

  const str = String(value);
  let digitIndex = 0;

  return (
    <span
      ref={ref}
      className={`inline-flex items-baseline tabular-nums ${className}`}
      aria-label={str}
    >
      {str.split("").map((char, idx) => {
        if (char >= "0" && char <= "9") {
          const currentDigitIdx = digitIndex++;
          return (
            <OdometerDigit
              key={`${idx}-digit`}
              digit={Number(char)}
              active={hasEntered}
              delayMs={currentDigitIdx * staggerMs}
              durationMs={durationMs}
              reducedMotion={prefersReducedMotion}
            />
          );
        }
        return (
          <span key={`${idx}-char`} aria-hidden="true">
            {char}
          </span>
        );
      })}
    </span>
  );
}
