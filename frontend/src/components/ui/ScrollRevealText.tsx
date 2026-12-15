"use client";

import React, { useRef } from "react";
import { motion, useScroll, useTransform, useReducedMotion } from "framer-motion";

interface ScrollRevealTextProps {
  text: string;
  highlightWords?: string[];
  highlightClassName?: string;
  className?: string;
}

function RevealWord({
  word,
  progress,
  range,
  isHighlighted,
  highlightClassName,
}: {
  word: string;
  progress: ReturnType<typeof useScroll>["scrollYProgress"];
  range: [number, number];
  isHighlighted: boolean;
  highlightClassName: string;
}) {
  const opacity = useTransform(progress, range, [0.25, 1]);
  return (
    <motion.span
      style={{ opacity }}
      className={isHighlighted ? highlightClassName : "text-white"}
    >
      {word}{" "}
    </motion.span>
  );
}

/**
 * Reveals text word-by-word from dimmed to bright as the user scrolls.
 */
export function ScrollRevealText({
  text,
  highlightWords = [],
  highlightClassName = "text-indigo-400 font-semibold",
  className = "",
}: ScrollRevealTextProps) {
  const prefersReduced = useReducedMotion();
  const containerRef = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({
    target: containerRef,
    offset: ["start 0.85", "end 0.45"],
  });

  const words = text.split(" ");
  const highlightSet = new Set(highlightWords.map((w) => w.toLowerCase()));

  if (prefersReduced) {
    return (
      <div className={className}>
        {words.map((word, i) => {
          const clean = word.replace(/[.,—!?]/g, "").toLowerCase();
          return (
            <span
              key={i}
              className={highlightSet.has(clean) ? highlightClassName : "text-white"}
            >
              {word}{" "}
            </span>
          );
        })}
      </div>
    );
  }

  return (
    <div ref={containerRef} className={className}>
      {words.map((word, i) => {
        const start = i / words.length;
        const end = Math.min(1, start + 1 / words.length);
        const clean = word.replace(/[.,—!?]/g, "").toLowerCase();
        return (
          <RevealWord
            key={i}
            word={word}
            progress={scrollYProgress}
            range={[start, end]}
            isHighlighted={highlightSet.has(clean)}
            highlightClassName={highlightClassName}
          />
        );
      })}
    </div>
  );
}
