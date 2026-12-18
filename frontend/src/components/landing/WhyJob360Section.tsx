"use client";

import React from "react";
import { motion, useReducedMotion } from "framer-motion";
import {
  Check,
  X,
} from "lucide-react";

const CHAOS_TABS = [
  { name: "LinkedIn", color: "bg-sky-500/20 border-sky-400/40 text-sky-300", x: -38, y: -22, r: -6 },
  { name: "Naukri", color: "bg-blue-500/20 border-blue-400/40 text-blue-300", x: 34, y: -26, r: 5 },
  { name: "Indeed", color: "bg-indigo-500/20 border-indigo-400/40 text-indigo-300", x: -46, y: 12, r: -4 },
  { name: "Glassdoor", color: "bg-emerald-500/20 border-emerald-400/40 text-emerald-300", x: 42, y: 10, r: 7 },
  { name: "Wellfound", color: "bg-rose-500/20 border-rose-400/40 text-rose-300", x: -12, y: 34, r: -3 },
  { name: "Monster", color: "bg-purple-500/20 border-purple-400/40 text-purple-300", x: 18, y: -4, r: 4 },
];

const UNIFIED_JOBS = [
  { role: "AI / ML Engineer", company: "CloudScale • Remote", match: "94% Match" },
  { role: "Senior Full-Stack Engineer", company: "FinStack • Hybrid", match: "92% Match" },
  { role: "Product Engineer", company: "VectorOps • Remote", match: "90% Match" },
];

const WITHOUT_POINTS = [
  "Multiple job portals",
  "Repetitive searches",
  "Duplicate job listings",
  "Missed opportunities",
  "Hours of searching",
];

const WITH_POINTS = [
  "One platform",
  "Unified job discovery",
  "Smart filters",
  "Centralized job listings",
  "Results within seconds",
];

export function WhyJob360Section() {
  const prefersReduced = useReducedMotion();

  return (
    <section
      id="why-job360"
      className="relative bg-[#09090D] text-white py-12 sm:py-16 lg:min-h-screen lg:flex lg:items-center overflow-hidden"
      style={{
        backgroundImage:
          "radial-gradient(rgba(255,255,255,0.08) 1px, transparent 1px)",
        backgroundSize: "24px 24px",
      }}
    >
      {/* Subtle ambient glow */}
      <div className="pointer-events-none absolute -top-24 left-1/4 w-96 h-96 rounded-full bg-rose-500/10 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-24 right-1/4 w-96 h-96 rounded-full bg-indigo-500/15 blur-3xl" />

      <div className="relative max-w-6xl mx-auto px-4 sm:px-6 w-full">
        {/* Section Heading */}
        <div className="text-center max-w-2xl mx-auto mb-8 sm:mb-10">
          <h2 className="text-3xl sm:text-4xl lg:text-5xl font-extrabold tracking-tight text-white">
            Why <span className="text-indigo-400">Job360</span>
          </h2>
        </div>

        {/* Two Cards Side-by-Side */}
        <div
          className="grid grid-cols-1 lg:grid-cols-2 gap-6 lg:gap-8 items-stretch"
          style={{ perspective: "1200px" }}
        >
          {/* LEFT CARD: Without JOB360 */}
          <motion.div
            initial={prefersReduced ? false : { opacity: 0, y: 24, rotateY: 6, rotateX: 2 }}
            whileInView={{ opacity: 1, y: 0, rotateY: 4, rotateX: 1.5 }}
            viewport={{ once: true, amount: 0.25 }}
            transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
            whileHover={prefersReduced ? undefined : { y: -8, rotateX: 0, rotateY: 0, scale: 1.02 }}
            style={{ transformStyle: "preserve-3d" }}
            className="group relative rounded-2xl bg-gradient-to-b from-zinc-600/90 to-zinc-800/95 p-6 sm:p-8 flex flex-col justify-between shadow-[0_25px_60px_-15px_rgba(0,0,0,0.85)]"
          >
            {/* Video Visual */}
            <div
              style={{ transform: "translateZ(24px)" }}
              className="relative h-64 sm:h-72 rounded-xl bg-[#0B0C14] overflow-hidden mb-6 shadow-2xl"
            >
              <video
                src="/videos/without-job360.mp4"
                autoPlay
                loop
                muted
                playsInline
                className="w-full h-full object-cover"
              />
            </div>

            {/* Card Copy */}
            <div>
              <h3 className="text-xl sm:text-2xl font-bold text-white mb-3">
                Without JOB360
              </h3>
              <ul className="space-y-2 text-sm text-neutral-300">
                {WITHOUT_POINTS.map((point) => (
                  <li key={point} className="flex items-center gap-2.5">
                    <img
                      src="/icons/point-right.png"
                      alt=""
                      className="w-4 h-4 shrink-0 object-contain"
                    />
                    <span>{point}</span>
                  </li>
                ))}
              </ul>
            </div>
          </motion.div>

          {/* RIGHT CARD: With JOB360 */}
          <motion.div
            initial={prefersReduced ? false : { opacity: 0, y: 24, rotateY: -6, rotateX: 2 }}
            whileInView={{ opacity: 1, y: 0, rotateY: -4, rotateX: 1.5 }}
            viewport={{ once: true, amount: 0.25 }}
            transition={{ duration: 0.5, delay: 0.1, ease: [0.22, 1, 0.36, 1] }}
            whileHover={prefersReduced ? undefined : { y: -8, rotateX: 0, rotateY: 0, scale: 1.02 }}
            style={{ transformStyle: "preserve-3d" }}
            className="group relative rounded-2xl bg-gradient-to-b from-blue-600 to-indigo-700 p-6 sm:p-8 flex flex-col justify-between shadow-[0_25px_60px_-15px_rgba(59,130,246,0.45)]"
          >
            {/* Video Visual */}
            <div
              style={{ transform: "translateZ(24px)" }}
              className="relative h-64 sm:h-72 rounded-xl bg-[#0B0C14] overflow-hidden mb-6 shadow-2xl"
            >
              <video
                src="/videos/with-job360.mp4"
                autoPlay
                loop
                muted
                playsInline
                className="w-full h-full object-cover"
              />
            </div>

            {/* Card Copy */}
            <div>
              <h3 className="text-xl sm:text-2xl font-bold text-white mb-3">
                With <span className="text-indigo-400">JOB360</span>
              </h3>
              <ul className="space-y-2 text-sm text-neutral-200">
                {WITH_POINTS.map((point) => (
                  <li key={point} className="flex items-center gap-2.5">
                    <img
                      src="/icons/point-right-orange.png"
                      alt=""
                      className="w-4 h-4 shrink-0 object-contain"
                    />
                    <span>{point}</span>
                  </li>
                ))}
              </ul>
            </div>
          </motion.div>
        </div>
      </div>
    </section>
  );
}
