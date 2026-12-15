
"use client";

import React, { useEffect, useRef } from "react";
import { useReducedMotion } from "framer-motion";

interface Particle {
  u: number;
  v: number;
}

/**
 * Interactive 3D particle-dot mesh rendered on canvas.
 * Gently rotates in 3D space and ripples in response to cursor movement.
 */
export function ParticleDotMesh({
  className = "",
}: {
  className?: string;
}) {
  const prefersReduced = useReducedMotion();
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const COLS = 34;
    const ROWS = 24;
    const particles: Particle[] = [];

    for (let i = 0; i < COLS; i++) {
      for (let j = 0; j < ROWS; j++) {
        particles.push({
          u: (i / (COLS - 1)) * 2 - 1,
          v: (j / (ROWS - 1)) * 2 - 1,
        });
      }
    }

    let width = 520;
    let height = 340;
    let dpr = Math.min(window.devicePixelRatio || 1, 2);

    const resize = () => {
      const rect = canvas.getBoundingClientRect();

      if (rect.width === 0 || rect.height === 0) return;

      width = rect.width;
      height = rect.height;
      dpr = Math.min(window.devicePixelRatio || 1, 2);

      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);

      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    resize();
    window.addEventListener("resize", resize);

    let mouseX = -9999;
    let mouseY = -9999;

    const handlePointerMove = (e: PointerEvent) => {
      const rect = canvas.getBoundingClientRect();

      mouseX = e.clientX - rect.left;
      mouseY = e.clientY - rect.top;
    };

    const handlePointerLeave = () => {
      mouseX = -9999;
      mouseY = -9999;
    };

    window.addEventListener("pointermove", handlePointerMove, {
      passive: true,
    });

    document.addEventListener("mouseleave", handlePointerLeave);

    let time = 0;
    let rafId = 0;

    const render = () => {
      if (!prefersReduced) {
        time += 0.014;
      }

      ctx.clearRect(0, 0, width, height);

      const cx = width * 0.52;
      const cy = height * 0.5;
      const scale = Math.min(width, height) * 0.44;

      const rotY = Math.sin(time * 0.5) * 0.35 + 0.3;
      const rotX = Math.cos(time * 0.4) * 0.22 + 0.25;

      const cosY = Math.cos(rotY);
      const sinY = Math.sin(rotY);
      const cosX = Math.cos(rotX);
      const sinX = Math.sin(rotX);

      for (let i = 0; i < particles.length; i++) {
        const { u, v } = particles[i];

        // Flowing 3D ribbon/wave surface
        const wave =
          Math.sin(u * 2.8 + time) * 0.28 +
          Math.cos(v * 2.4 - time * 0.8) * 0.22;

        const x0 = u * 1.25;

        const y0 =
          v * 0.9 +
          Math.sin(u * 1.8 + time * 0.6) * 0.14;

        const z0 = wave;

        // Rotate Y then X
        const x1 = x0 * cosY - z0 * sinY;
        const z1 = x0 * sinY + z0 * cosY;

        const y2 = y0 * cosX - z1 * sinX;
        const z2 = y0 * sinX + z1 * cosX;

        const perspective = 2.6 / (2.6 - z2);

        let sx = cx + x1 * scale * perspective;
        let sy = cy + y2 * scale * perspective;

        // Cursor repulsion/ripple
        if (mouseX > -9000) {
          const dx = sx - mouseX;
          const dy = sy - mouseY;

          const dist = Math.hypot(dx, dy);
          const radius = 110;

          if (dist < radius && dist > 0.001) {
            const force =
              Math.pow(1 - dist / radius, 2) * 18;

            sx += (dx / dist) * force;
            sy += (dy / dist) * force;
          }
        }

        const depthNorm = Math.max(
          0,
          Math.min(1, (z2 + 1.2) / 2.4)
        );

        const dotSize = 1.1 + depthNorm * 1.5;
        const alpha = 0.18 + depthNorm * 0.5;

        ctx.fillStyle = `rgba(79, 70, 229, ${alpha.toFixed(2)})`;

        ctx.beginPath();
        ctx.arc(sx, sy, dotSize, 0, Math.PI * 2);
        ctx.fill();
      }

      if (!prefersReduced) {
        rafId = requestAnimationFrame(render);
      }
    };

    render();

    return () => {
      cancelAnimationFrame(rafId);

      window.removeEventListener("resize", resize);

      window.removeEventListener(
        "pointermove",
        handlePointerMove
      );

      document.removeEventListener(
        "mouseleave",
        handlePointerLeave
      );
    };
  }, [prefersReduced]);

  return (
    <canvas
      ref={canvasRef}
      className={`w-full h-full block cursor-crosshair ${className}`}
    />
  );
}
