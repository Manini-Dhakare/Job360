"use client";

import React, { useEffect, useRef } from "react";
import { useReducedMotion } from "framer-motion";

interface DotCell {
  x: number;
  y: number;
  alpha: number;
  decay: number;
  dark: boolean;
}

/**
 * Full-screen non-intrusive canvas overlay that renders a subtle
 * dithered halftone dot trail following the user's cursor.
 */
export function PixelCursorTrail() {
  const prefersReduced = useReducedMotion();
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    if (prefersReduced) return;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const CELL = 6;
    const BRUSH_RADIUS = 42;
    const cells = new Map<string, DotCell>();

    let width = window.innerWidth;
    let height = window.innerHeight;
    let dpr = Math.min(window.devicePixelRatio || 1, 2);

    const resize = () => {
      width = window.innerWidth;
      height = window.innerHeight;
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    resize();
    window.addEventListener("resize", resize);

    let lastX: number | null = null;
    let lastY: number | null = null;

    const stamp = (cx: number, cy: number, dark: boolean) => {
      const startCol = Math.floor((cx - BRUSH_RADIUS) / CELL);
      const endCol = Math.ceil((cx + BRUSH_RADIUS) / CELL);
      const startRow = Math.floor((cy - BRUSH_RADIUS) / CELL);
      const endRow = Math.ceil((cy + BRUSH_RADIUS) / CELL);

      for (let col = startCol; col <= endCol; col++) {
        for (let row = startRow; row <= endRow; row++) {
          const px = col * CELL;
          const py = row * CELL;
          const dist = Math.hypot(px - cx, py - cy);
          if (dist > BRUSH_RADIUS) continue;

          // Dithered falloff: denser near center, sparser at edges
          const falloff = 1 - dist / BRUSH_RADIUS;
          if (Math.random() > falloff * 0.85) continue;

          const key = `${col},${row}`;
          const existing = cells.get(key);
          const nextAlpha = Math.min(0.35, (existing?.alpha ?? 0) + falloff * 0.25);
          cells.set(key, {
            x: px,
            y: py,
            alpha: nextAlpha,
            decay: 0.014 + Math.random() * 0.01,
            dark,
          });
        }
      }
    };

    const shouldSkipTarget = (target: EventTarget | null): boolean => {
      if (!(target instanceof Element)) return false;
      return Boolean(
        target.closest(
          'header, nav, button, a, input, textarea, select, label, h1, h2, h3, h4, h5, h6, p, [role="button"]'
        )
      );
    };

    const handlePointerMove = (e: PointerEvent) => {
      if (shouldSkipTarget(e.target)) {
        lastX = null;
        lastY = null;
        return;
      }

      const x = e.clientX;
      const y = e.clientY;

      const isDark =
        e.target instanceof Element && Boolean(e.target.closest("#discovery"));

      if (lastX !== null && lastY !== null) {
        const dist = Math.hypot(x - lastX, y - lastY);
        const steps = Math.min(Math.ceil(dist / 8), 12);
        for (let i = 1; i <= steps; i++) {
          const t = i / steps;
          stamp(lastX + (x - lastX) * t, lastY + (y - lastY) * t, isDark);
        }
      } else {
        stamp(x, y, isDark);
      }

      lastX = x;
      lastY = y;
    };

    const handlePointerLeave = () => {
      lastX = null;
      lastY = null;
    };

    window.addEventListener("pointermove", handlePointerMove, { passive: true });
    document.addEventListener("mouseleave", handlePointerLeave);

    let rafId = 0;
    const render = () => {
      ctx.clearRect(0, 0, width, height);

      cells.forEach((cell, key) => {
        cell.alpha -= cell.decay;
        if (cell.alpha <= 0.01) {
          cells.delete(key);
          return;
        }
        ctx.fillStyle = cell.dark
          ? `rgba(129, 140, 248, ${cell.alpha.toFixed(3)})`
          : `rgba(15, 23, 42, ${cell.alpha.toFixed(3)})`;
        ctx.fillRect(cell.x, cell.y, 3, 3);
      });

      rafId = requestAnimationFrame(render);
    };

    rafId = requestAnimationFrame(render);

    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointermove", handlePointerMove);
      document.removeEventListener("mouseleave", handlePointerLeave);
    };
  }, [prefersReduced]);

  if (prefersReduced) return null;

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 z-50"
    />
  );
}
