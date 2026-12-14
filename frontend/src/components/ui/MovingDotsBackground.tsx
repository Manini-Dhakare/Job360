"use client";

import React, { useEffect, useRef } from "react";
import { useReducedMotion } from "framer-motion";

interface StarDot {
  x: number;
  y: number;
  vx: number;
  vy: number;
  r: number;
  alpha: number;
  color: string;
}

export function MovingDotsBackground() {
  const prefersReduced = useReducedMotion();
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let width = 800;
    let height = 500;
    let dpr = Math.min(window.devicePixelRatio || 1, 2);

    const resize = () => {
      const rect = canvas.parentElement?.getBoundingClientRect();
      width = rect?.width || 800;
      height = rect?.height || 500;
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    resize();
    window.addEventListener("resize", resize);

    const palette = ["255, 255, 255", "226, 232, 240", "250, 204, 21"];
    const count = 160;
    const dots: StarDot[] = Array.from({ length: count }, (_, i) => ({
      x: Math.random() * width,
      y: Math.random() * height,
      vx: (Math.random() - 0.5) * 0.22,
      vy: -0.08 - Math.random() * 0.22,
      r: 0.6 + Math.random() * 1.1,
      alpha: 0.2 + Math.random() * 0.65,
      color: i % 9 === 0 ? palette[2] : i % 2 === 0 ? palette[0] : palette[1],
    }));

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

    window.addEventListener("pointermove", handlePointerMove, { passive: true });
    document.addEventListener("mouseleave", handlePointerLeave);

    let rafId = 0;
    const render = () => {
      ctx.clearRect(0, 0, width, height);
      for (const d of dots) {
        if (!prefersReduced) {
          d.x += d.vx;
          d.y += d.vy;
          if (d.y < -4) d.y = height + 4;
          if (d.x < -4) d.x = width + 4;
          if (d.x > width + 4) d.x = -4;
        }

        let drawX = d.x;
        let drawY = d.y;
        if (!prefersReduced && mouseX > -9000) {
          const dx = d.x - mouseX;
          const dy = d.y - mouseY;
          const dist = Math.hypot(dx, dy);
          const radius = 95;
          if (dist < radius && dist > 0.001) {
            const force = Math.pow(1 - dist / radius, 2) * 18;
            drawX += (dx / dist) * force;
            drawY += (dy / dist) * force;
          }
        }

        ctx.fillStyle = `rgba(${d.color}, ${d.alpha.toFixed(2)})`;
        ctx.beginPath();
        ctx.arc(drawX, drawY, d.r, 0, Math.PI * 2);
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
      window.removeEventListener("pointermove", handlePointerMove);
      document.removeEventListener("mouseleave", handlePointerLeave);
    };
  }, [prefersReduced]);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 w-full h-full"
    />
  );
}
