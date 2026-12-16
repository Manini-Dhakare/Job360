"use client";

import React, { useRef } from "react";
import { StarfieldBackground } from "@/components/ui/StarfieldBackground";
import {
  motion,
  useReducedMotion,
  useScroll,
  useSpring,
  useTransform,
} from "framer-motion";

const PORTALS = [
  { name: "LinkedIn", x: "18%", y: "22%", delay: 0.05 },
  { name: "Dice", x: "7%", y: "26%", delay: 0.08 },
  { name: "Naukri", x: "48%", y: "16%", delay: 0.1 },
  { name: "Indeed", x: "76%", y: "24%", delay: 0.15 },
  { name: "Glassdoor", x: "13%", y: "43%", delay: 0.2 },
  { name: "ZipRecruiter", x: "6%", y: "60%", delay: 0.22 },
  { name: "Monster", x: "32%", y: "40%", delay: 0.25 },
  { name: "Hirist", x: "52%", y: "36%", delay: 0.3 },
  { name: "Wellfound", x: "68%", y: "42%", delay: 0.35 },
  { name: "Google Jobs", x: "86%", y: "48%", delay: 0.4 },
  { name: "foundit", x: "23%", y: "67%", delay: 0.45 },
  { name: "TimesJobs", x: "9%", y: "80%", delay: 0.48 },
  { name: "Instahyre", x: "38%", y: "58%", delay: 0.5 },
  { name: "Shine", x: "58%", y: "56%", delay: 0.55 },
  { name: "Internshala", x: "78%", y: "64%", delay: 0.6 },
  { name: "Cutshort", x: "28%", y: "80%", delay: 0.65 },
  { name: "Apna", x: "48%", y: "76%", delay: 0.7 },
  { name: "Unstop", x: "66%", y: "80%", delay: 0.75 },
];

export function ChaosToClaritySection() {
  const containerRef = useRef<HTMLDivElement>(null);
  const prefersReduced = useReducedMotion();

  const { scrollYProgress } = useScroll({
    target: containerRef,
    offset: ["start start", "end end"],
  });

  const smoothProgress = useSpring(scrollYProgress, {
    stiffness: 160,
    damping: 26,
    mass: 0.6,
  });

  const page1Opacity = useTransform(smoothProgress, [0, 0.42], [1, 0]);
  const page1Scale = useTransform(smoothProgress, [0, 0.45], [1, 0.92]);
  const page1Y = useTransform(smoothProgress, [0, 0.45], [0, -24]);

  const page2Opacity = useTransform(smoothProgress, [0.45, 0.8], [0, 1]);
  const page2Scale = useTransform(smoothProgress, [0.45, 0.8], [0.92, 1]);
  const page2Y = useTransform(smoothProgress, [0.45, 0.8], [24, 0]);

  return (
    <section
      ref={containerRef}
      className="relative h-[220vh] bg-black text-white"
    >
      <div className="sticky top-0 h-screen flex items-center justify-center overflow-hidden">
        <StarfieldBackground />

        <div className="relative max-w-5xl mx-auto px-4 sm:px-6 w-full h-full flex items-center justify-center">
          {/* PAGE 1: Chaos Portals + Too many portals. Too much stress. */}
          <motion.div
            style={
              prefersReduced
                ? undefined
                : { opacity: page1Opacity, scale: page1Scale, y: page1Y }
            }
            className="absolute inset-0 flex flex-col items-center justify-center px-4 sm:px-6"
          >
            <div className="relative w-full max-w-4xl h-[260px] sm:h-[320px]">
              {PORTALS.map((portal, idx) => (
                <motion.div
                  key={portal.name}
                  initial={prefersReduced ? false : { opacity: 0, scale: 0.85, y: 12 }}
                  whileInView={{
                    opacity: 1,
                    scale: 1,
                    y: prefersReduced ? 0 : [0, idx % 2 === 0 ? -6 : 6, 0],
                    x: prefersReduced ? 0 : [0, idx % 3 === 0 ? 5 : -5, 0],
                  }}
                  viewport={{ once: false, amount: 0.2 }}
                  transition={{
                    opacity: { duration: 0.7, delay: idx * 0.09 },
                    scale: { duration: 0.7, delay: idx * 0.09 },
                    y: { duration: 3.5 + (idx % 4) * 0.6, repeat: Infinity, ease: "easeInOut" },
                    x: { duration: 4 + (idx % 3) * 0.7, repeat: Infinity, ease: "easeInOut" },
                  }}
                  style={{ left: portal.x, top: portal.y }}
                  className="absolute -translate-x-1/2 -translate-y-1/2"
                >
                  <span className="relative inline-block text-sm sm:text-xl font-bold text-white whitespace-nowrap select-none">
                    {portal.name}
                    <motion.span
                      initial={prefersReduced ? false : { scaleX: 0 }}
                      whileInView={{ scaleX: 1 }}
                      viewport={{ once: false, amount: 0.2 }}
                      transition={{ duration: 0.45, delay: 0.4 + idx * 0.09, ease: "easeOut" }}
                      className="absolute left-[-6%] right-[-6%] top-1/2 h-[2px] bg-indigo-500 origin-left -rotate-2 shadow-[0_0_8px_rgba(99,102,241,0.8)]"
                    />
                  </span>
                </motion.div>
              ))}
            </div>

            <motion.div
              initial={prefersReduced ? false : { opacity: 0, y: 18 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: false, amount: 0.2 }}
              transition={{ duration: 0.8, delay: 1.0, ease: [0.22, 1, 0.36, 1] }}
              className="mt-4 text-center max-w-xl"
            >
              <h3 className="text-2xl sm:text-4xl font-extrabold tracking-tight text-white leading-tight">
                <span className="block">Too many portals.</span>
                <span className="block">Repetitive Applications.</span>
                <span className="block text-indigo-400">Too much confusion, stress.</span>
              </h3>
            </motion.div>
          </motion.div>

          {/* PAGE 2: Left text + Right video & From chaos to clarity. */}
          <motion.div
            style={
              prefersReduced
                ? { opacity: 1 }
                : { opacity: page2Opacity, scale: page2Scale, y: page2Y }
            }
            className="absolute inset-0 flex items-center justify-center px-4 sm:px-6"
          >
            <div className="w-full max-w-5xl grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-12 items-center">
              {/* Left Side */}
              <div className="lg:col-span-6 flex flex-col items-center lg:items-start text-center lg:text-left">
                <span className="text-5xl sm:text-6xl lg:text-7xl font-black tracking-tight bg-gradient-to-r from-white via-indigo-200 to-indigo-400 bg-clip-text text-transparent drop-shadow-[0_0_30px_rgba(99,102,241,0.45)]">
                  JOB360
                </span>
                <span className="mt-2 text-[11px] sm:text-xs font-mono tracking-[0.28em] text-indigo-300/80 uppercase">
                  One Search. One Destination.
                </span>

                <h3 className="mt-6 text-3xl sm:text-4xl lg:text-5xl font-extrabold tracking-tight text-white leading-tight">
                  <span className="block">All Jobs.</span>
                  <span className="block">One Platform.</span>
                  <span className="block text-indigo-400">In seconds.</span>
                </h3>
              </div>

              {/* Right Side */}
              <div className="lg:col-span-6 flex flex-col items-center">
                <div className="w-full rounded-2xl overflow-hidden shadow-2xl border border-white/10 bg-black">
                  <video
                    src="/videos/clarity-right.mp4"
                    autoPlay
                    loop
                    muted
                    playsInline
                    className="w-full h-auto block"
                  />
                </div>
                <p className="mt-4 text-2xl sm:text-3xl font-extrabold tracking-wide text-indigo-300">
                  From chaos <span className="text-white">to clarity.</span>
                </p>
              </div>
            </div>
          </motion.div>
        </div>
      </div>
    </section>
  );
}
