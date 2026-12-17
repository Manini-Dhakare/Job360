"use client";

import React, { useEffect, useRef, useState } from "react";
import { ArrowLeft, ArrowRight } from "lucide-react";
import { useMotionValueEvent, useReducedMotion, useScroll } from "framer-motion";

export interface HowItWorksStep {
  step: string;
  title: string;
  desc: string;
  cta?: string;
  href?: string;
}

interface HowItWorksShowcaseProps {
  id?: string;
  label?: string;
  steps: HowItWorksStep[];
  onStepAction?: (href: string) => void;
}

interface Particle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  size: number;
  alpha: number;
  seed: number;
}

/**
 * Draws one of the 4 step icons onto an offscreen canvas and samples
 * normalized (x, y) target coordinates in [-1, 1] for particle morphing.
 */
function sampleIconPoints(iconIndex: number, count: number): Array<[number, number]> {
  const size = 240;
  const off = document.createElement("canvas");
  off.width = size;
  off.height = size;
  const ctx = off.getContext("2d");
  if (!ctx) return Array.from({ length: count }, () => [0, 0]);

  ctx.clearRect(0, 0, size, size);
  ctx.strokeStyle = "#ffffff";
  ctx.fillStyle = "#ffffff";
  ctx.lineWidth = 14;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";

  const c = size / 2;

  if (iconIndex === 0) {
    // 01: Smart Job Search (Compass / Target)
    ctx.beginPath();
    ctx.arc(c, c, 74, 0, Math.PI * 2);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(c, c, 40, 0, Math.PI * 2);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(c, c, 12, 0, Math.PI * 2);
    ctx.fill();
  } else if (iconIndex === 1) {
    // 02: AI Resume Builder (Document)
    ctx.strokeRect(c - 54, c - 72, 108, 144);
    ctx.beginPath();
    ctx.moveTo(c - 30, c - 36);
    ctx.lineTo(c + 30, c - 36);
    ctx.moveTo(c - 30, c - 4);
    ctx.lineTo(c + 30, c - 4);
    ctx.moveTo(c - 30, c + 28);
    ctx.lineTo(c + 12, c + 28);
    ctx.stroke();
  } else if (iconIndex === 2) {
    // 03: AI Resume Customizer (Sliders)
    const ys = [c - 44, c, c + 44];
    const knobs = [c - 26, c + 30, c - 8];
    ys.forEach((y, i) => {
      ctx.beginPath();
      ctx.moveTo(c - 68, y);
      ctx.lineTo(c + 68, y);
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(knobs[i], y, 16, 0, Math.PI * 2);
      ctx.fill();
    });
  } else if (iconIndex === 3) {
    // 04: AI Referral & Outreach (Bot / Network)
    ctx.strokeRect(c - 56, c - 40, 112, 84);
    ctx.beginPath();
    ctx.moveTo(c, c - 40);
    ctx.lineTo(c, c - 68);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(c, c - 72, 10, 0, Math.PI * 2);
    ctx.fill();
    ctx.beginPath();
    ctx.arc(c - 24, c, 10, 0, Math.PI * 2);
    ctx.arc(c + 24, c, 10, 0, Math.PI * 2);
    ctx.fill();
  } else if (iconIndex === 4) {
    // 05: AI Career Copilot (Chat Bubble)
    ctx.strokeRect(c - 68, c - 52, 136, 92);
    ctx.beginPath();
    ctx.moveTo(c - 36, c + 40);
    ctx.lineTo(c - 52, c + 68);
    ctx.lineTo(c - 4, c + 40);
    ctx.stroke();
  } else {
    // 06: Mock Interview Studio (Code / Star Brackets)
    ctx.beginPath();
    ctx.moveTo(c - 34, c - 44);
    ctx.lineTo(c - 72, c);
    ctx.lineTo(c - 34, c + 44);
    ctx.moveTo(c + 34, c - 44);
    ctx.lineTo(c + 72, c);
    ctx.lineTo(c + 34, c + 44);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(c, c, 12, 0, Math.PI * 2);
    ctx.fill();
  }

  const img = ctx.getImageData(0, 0, size, size).data;
  const candidates: Array<[number, number]> = [];
  for (let y = 0; y < size; y += 2) {
    for (let x = 0; x < size; x += 2) {
      const a = img[(y * size + x) * 4 + 3];
      if (a > 80) {
        candidates.push([(x - c) / (size * 0.45), (y - c) / (size * 0.45)]);
      }
    }
  }

  if (candidates.length === 0) {
    return Array.from({ length: count }, () => [0, 0]);
  }

  const result: Array<[number, number]> = [];
  for (let i = 0; i < count; i++) {
    const pt = candidates[(i * 7919) % candidates.length];
    result.push([pt[0], pt[1]]);
  }
  return result;
}

/**
 * Maps linear scroll progress [0, 1] to a stepped curve [0, totalSteps - 1]
 * with a dwell/hold plateau at each integer step so every feature stays
 * crisp and readable before morphing to the next.
 */
function mapProgressWithDwell(progress: number, totalSteps: number): number {
  const clamped = Math.min(1, Math.max(0, progress));
  const raw = clamped * (totalSteps - 1);
  const idx = Math.floor(raw);
  const frac = raw - idx;
  const hold = 0.28; // hold at start & end of each transition
  if (frac < hold) return idx;
  if (frac > 1 - hold) return Math.min(totalSteps - 1, idx + 1);
  const t = (frac - hold) / (1 - 2 * hold);
  const smooth = t * t * (3 - 2 * t);
  return idx + smooth;
}

export function HowItWorksShowcase({
  id = "features",
  label = "Features",
  steps,
  onStepAction,
}: HowItWorksShowcaseProps) {
  const prefersReduced = useReducedMotion();
  const [isMobile, setIsMobile] = useState(false);

  useEffect(() => {
    const checkMobile = () => setIsMobile(window.innerWidth < 1024);
    checkMobile();
    window.addEventListener("resize", checkMobile);
    return () => window.removeEventListener("resize", checkMobile);
  }, []);
  const sectionRef = useRef<HTMLElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);

  const [progress, setProgress] = useState(0);
  const progressRef = useRef(0);

  const { scrollYProgress } = useScroll({
    target: sectionRef,
    offset: ["start start", "end end"],
  });

  useMotionValueEvent(scrollYProgress, "change", (latest) => {
    if (isMobile) return;
    progressRef.current = latest;
    setProgress(latest);
  });

  const totalSteps = steps.length;
  const virtualStep = mapProgressWithDwell(progress, totalSteps);
  const activeIdx = Math.min(
    totalSteps - 1,
    Math.max(0, Math.round(virtualStep))
  );

  const goToStep = (idx: number) => {
    const nextProgress = totalSteps > 1 ? idx / (totalSteps - 1) : 0;
    progressRef.current = nextProgress;
    setProgress(nextProgress);
  };

  useEffect(() => {
    if (prefersReduced) return;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const isMobile = window.innerWidth < 768;
    const PARTICLE_COUNT = isMobile ? 1600 : 3400;
    const targets = steps.map((_, i) => sampleIconPoints(i, PARTICLE_COUNT));

    const particles: Particle[] = Array.from(
      { length: PARTICLE_COUNT },
      (_, i) => ({
        x: (Math.random() - 0.5) * 200,
        y: (Math.random() - 0.5) * 200,
        vx: 0,
        vy: 0,
        size: 1.2 + Math.random() * 1.4,
        alpha: 0.45 + Math.random() * 0.55,
        seed: i * 0.6180339887,
      })
    );

    let width = 360;
    let height = 360;
    let dpr = Math.min(window.devicePixelRatio || 1, 2);

    const resize = () => {
      const rect = canvas.parentElement?.getBoundingClientRect();
      width = rect?.width || 360;
      height = rect?.height || 360;
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    resize();
    window.addEventListener("resize", resize);

    let rafId = 0;
    let time = 0;

    const render = () => {
      time += 0.025;
      ctx.clearRect(0, 0, width, height);

      const v = mapProgressWithDwell(progressRef.current, totalSteps);
      const fromIdx = Math.min(totalSteps - 1, Math.max(0, Math.floor(v)));
      const toIdx = Math.min(totalSteps - 1, fromIdx + 1);
      const t = v - fromIdx;
      const scatter = Math.sin(t * Math.PI);
      const scale = Math.min(width, height) * 0.34;
      const cx = width / 2;
      const cy = height / 2;

      const fromPts = targets[fromIdx];
      const toPts = targets[toIdx];

      for (let i = 0; i < PARTICLE_COUNT; i++) {
        const p = particles[i];
        const fp = fromPts[i];
        const tp = toPts[i];

        const baseTx = fp[0] + (tp[0] - fp[0]) * t;
        const baseTy = fp[1] + (tp[1] - fp[1]) * t;

        const swirlAngle = p.seed * 12 + time * 1.6;
        const swirlRadius = scatter * (0.45 + (p.seed % 1) * 0.75);
        const tx = cx + (baseTx + Math.cos(swirlAngle) * swirlRadius) * scale;
        const ty = cy + (baseTy + Math.sin(swirlAngle) * swirlRadius) * scale;

        p.x += (tx - p.x) * 0.14;
        p.y += (ty - p.y) * 0.14;

        ctx.fillStyle = `rgba(79, 70, 229, ${p.alpha.toFixed(2)})`;
        ctx.fillRect(p.x, p.y, p.size, p.size);
      }

      rafId = requestAnimationFrame(render);
    };

    rafId = requestAnimationFrame(render);
    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener("resize", resize);
    };
  }, [prefersReduced, steps, totalSteps]);

  // Dial rotation: each step is separated by 28 degrees
  const dialRotation = -virtualStep * 28;

  return (
    <section
      id={id}
      ref={sectionRef}
      className="relative h-auto lg:h-[420vh] bg-[#111113] text-white"
      style={{
        backgroundImage:
          "radial-gradient(rgba(255,255,255,0.16) 1px, transparent 1px)",
        backgroundSize: "24px 24px",
      }}
    >
      <div className="relative lg:sticky lg:top-0 h-auto lg:h-screen overflow-hidden flex flex-col justify-between max-w-7xl mx-auto px-4 sm:px-6 py-8 lg:py-12">
        {/* Top Bar */}
        <div className="relative z-20 flex items-center justify-between">
          <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-widest text-neutral-400">
            <span className="w-2 h-2 rounded-full bg-indigo-500" />
            {label}
          </div>
          <div className="text-xs font-mono font-semibold text-neutral-400 tabular-nums">
            {String(activeIdx + 1).padStart(2, "0")} /{" "}
            {String(totalSteps).padStart(2, "0")}
          </div>
        </div>

        {/* 3-Area Main Stage */}
        <div className="relative flex-1 grid grid-cols-1 md:grid-cols-12 items-center gap-8">
          {/* Left: Rotating Circular Step Dial */}
          <div className="hidden lg:flex lg:col-span-3 relative h-[420px] items-center">
            <div
              className="relative -left-44 w-[360px] h-[360px] rounded-full border border-neutral-800/90 flex items-center justify-center transition-transform duration-150 ease-out"
              style={{ transform: `rotate(${dialRotation}deg)` }}
            >
              {steps.map((s, idx) => {
                const angleDeg = idx * 28;
                const isActive = idx === activeIdx;
                return (
                  <button
                    key={s.step}
                    type="button"
                    onClick={() => goToStep(idx)}
                    style={{
                      transform: `rotate(${angleDeg}deg) translateX(180px) rotate(${-angleDeg - dialRotation}deg)`,
                    }}
                    className="absolute flex items-center gap-3 cursor-pointer group focus:outline-none"
                  >
                    <span
                      className={`w-2.5 h-2.5 rounded-full transition-all ${
                        isActive
                          ? "bg-indigo-500 shadow-[0_0_14px_rgba(99,102,241,0.95)] scale-125"
                          : "bg-neutral-700 group-hover:bg-neutral-500"
                      }`}
                    />
                    <span
                      className={`text-sm font-mono font-bold transition-colors ${
                        isActive
                          ? "text-white"
                          : "text-neutral-600 group-hover:text-neutral-300"
                      }`}
                    >
                      {s.step}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Center: Vertical Blur-In / Blur-Out Step Text */}
          <div className="md:col-span-6 lg:col-span-5 relative h-[260px] sm:h-[280px] lg:h-[320px] mt-6 lg:mt-0 flex items-center">
            {steps.map((s, idx) => {
              const dist = idx - virtualStep;
              const absDist = Math.abs(dist);
              const opacity = Math.max(0, 1 - absDist * 1.15);
              const blur = prefersReduced || isMobile ? 0 : Math.min(10, absDist * 8);
              const translateY = prefersReduced || isMobile ? 0 : dist * 95;

              return (
                <div
                  key={s.step}
                  style={{
                    opacity,
                    filter: `blur(${blur}px)`,
                    transform: `translateY(${translateY}px)`,
                    pointerEvents: absDist < 0.5 ? "auto" : "none",
                  }}
                  className="absolute inset-x-0 space-y-4 transition-[opacity] duration-75"
                >
                  <span className="inline-block text-xs font-mono font-bold tracking-widest text-indigo-400">
                    FEATURE {s.step}
                  </span>
                  <h3 className="text-3xl sm:text-4xl lg:text-5xl font-extrabold tracking-tight text-white leading-tight">
                    {s.title}
                  </h3>
                  <p className="text-sm sm:text-base text-neutral-300 leading-relaxed max-w-md">
                    {s.desc}
                  </p>
                  {s.cta && s.href && onStepAction && (
                    <button
                      type="button"
                      onClick={() => onStepAction(s.href!)}
                      className="inline-flex items-center gap-2 text-sm font-semibold text-indigo-400 hover:text-indigo-300 transition cursor-pointer pt-1"
                    >
                      {s.cta} →
                    </button>
                  )}
                </div>
              );
            })}
          </div>

          {/* Right: Morphing Particle Icon Canvas */}
          <div className="md:col-span-6 lg:col-span-4 relative h-[240px] sm:h-[280px] lg:h-[340px] flex items-center justify-center">
            {prefersReduced ? (
              <div className="w-32 h-32 rounded-3xl bg-indigo-500/10 border border-indigo-500/30 flex items-center justify-center text-3xl font-mono font-bold text-indigo-400">
                {steps[activeIdx].step}
              </div>
            ) : (
              <canvas ref={canvasRef} className="block w-full h-full scale-110 lg:scale-100" />
            )}
          </div>
        </div>

        {/* Bottom Bar: Mobile Dots & Desktop Arrows */}
        <div className="relative z-20 flex items-center justify-between pt-2">
          <div className="flex items-center gap-2 lg:hidden">
            {steps.map((s, idx) => (
              <span
                key={s.step}
                className={`h-1.5 rounded-full transition-all ${
                  idx === activeIdx ? "w-6 bg-indigo-500" : "w-1.5 bg-neutral-700"
                }`}
              />
            ))}
          </div>
          <div className="hidden lg:block text-xs font-mono text-neutral-500">
            FEATURE {steps[activeIdx]?.step}
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              aria-label="Previous feature"
              onClick={() => goToStep((activeIdx - 1 + totalSteps) % totalSteps)}
              className="w-10 h-10 rounded-full border border-neutral-800 bg-neutral-900 text-white flex items-center justify-center hover:bg-indigo-600 hover:border-indigo-500 transition cursor-pointer"
            >
              <ArrowLeft className="w-4 h-4" />
            </button>
            <button
              type="button"
              aria-label="Next feature"
              onClick={() => goToStep((activeIdx + 1) % totalSteps)}
              className="w-10 h-10 rounded-full border border-neutral-800 bg-neutral-900 text-white flex items-center justify-center hover:bg-indigo-600 hover:border-indigo-500 transition cursor-pointer"
            >
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
