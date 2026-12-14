"use client";

import React, { useRef } from "react";
import {
  motion,
  MotionValue,
  useReducedMotion,
  useScroll,
  useSpring,
  useTransform,
} from "framer-motion";
import { MovingDotsBackground } from "@/components/ui/MovingDotsBackground";

type StepKind =
  | "login"
  | "explore"
  | "resume"
  | "apply"
  | "insights"
  | "interview"
  | "crack";

const JOURNEY_STEPS: Array<{
  left: string;
  right: string;
  desc: string;
  kind: StepKind;
  threshold: number;
  xPct: number;
  yPct: number;
}> = [
  {
    left: "LOG",
    right: "IN",
    desc: "Sign in to your Job360 workspace in seconds.",
    kind: "login",
    threshold: 0.04,
    xPct: 74.5,
    yPct: 7.5,
  },
  {
    left: "EXPLORE",
    right: "JOBS",
    desc: "Discover roles matched to your skills and career goals.",
    kind: "explore",
    threshold: 0.16,
    xPct: 35.5,
    yPct: 18.0,
  },
  {
    left: "CUSTOMIZE",
    right: "RESUME",
    desc: "Create and tailor your resume to each job description.",
    kind: "resume",
    threshold: 0.3,
    xPct: 53.4,
    yPct: 37.8,
  },
  {
    left: "APPLY",
    right: "JOBS",
    desc: "Submit targeted applications effortlessly.",
    kind: "apply",
    threshold: 0.46,
    xPct: 78.0,
    yPct: 55.5,
  },
  {
    left: "INSIGHTS",
    right: "& REFERRALS",
    desc: "Get inputs, suggestions, and referrals from company professionals.",
    kind: "insights",
    threshold: 0.62,
    xPct: 40.2,
    yPct: 63.3,
  },
  {
    left: "PREPARE",
    right: "INTERVIEWS",
    desc: "Practice mock interviews tailored to the JD.",
    kind: "interview",
    threshold: 0.8,
    xPct: 68.0,
    yPct: 82.5,
  },
  {
    left: "CRACK",
    right: "THE JOB",
    desc: "Walk in confident and land your dream role.",
    kind: "crack",
    threshold: 0.9,
    xPct: 24.5,
    yPct: 91.5,
  },
];

function JourneyAnimatedIcon({
  kind,
  reducedMotion,
}: {
  kind: StepKind;
  reducedMotion: boolean;
}) {
  switch (kind) {
    case "login":
      return (
        <video
          src="/videos/login-icon.mp4"
          autoPlay
          loop={!reducedMotion}
          muted
          playsInline
          className="w-full h-full object-cover rounded-2xl"
        />
      );
    case "explore":
      return (
        <video
          src="/videos/explore-icon.mp4"
          autoPlay
          loop={!reducedMotion}
          muted
          playsInline
          className="w-full h-full object-contain bg-white rounded-2xl"
        />
      );
    case "resume":
      return (
        <video
          src="/videos/resume-icon.mp4"
          autoPlay
          loop={!reducedMotion}
          muted
          playsInline
          className="w-full h-full object-contain bg-white rounded-2xl"
        />
      );
    case "apply":
      return (
        <video
          src="/videos/apply-icon.mp4"
          autoPlay
          loop={!reducedMotion}
          muted
          playsInline
          className="w-full h-full object-contain bg-white rounded-2xl"
        />
      );
    case "insights":
      return (
        <video
          src="/videos/referrals-icon.mp4"
          autoPlay
          loop={!reducedMotion}
          muted
          playsInline
          className="w-full h-full object-contain bg-white rounded-2xl"
        />
      );
    case "interview":
      return (
        <video
          src="/videos/interview-icon.mp4"
          autoPlay
          loop={!reducedMotion}
          muted
          playsInline
          className="w-full h-full object-contain bg-white rounded-2xl"
        />
      );
    case "crack":
      return (
        <video
          src="/videos/crack-icon.mp4"
          autoPlay
          loop={!reducedMotion}
          muted
          playsInline
          className="w-full h-full object-contain bg-white rounded-2xl"
        />
      );
  }
}

// Exact serpentine ribbon path from two26.studio (viewBox 0 0 1616 2187)
const TWO26_PATH_D =
  "M1601 15C1241.24 56.6913 1025.14 308.977 1139.71 377.393C1191.45 408.29 1240.74 339.444 1181.39 282.059C1075.45 179.627 937.582 215.243 741.458 298.287C701.638 315.147 622.383 350.59 552.298 410.201C487.298 465.486 487.725 549.018 534.765 563.77C581.804 578.523 632.714 579.634 681.058 587.392C729.731 595.202 767.011 617.17 797.836 657.756C833.766 705.065 838.864 772.034 862.127 825.767C890.491 891.283 966.341 911.2 1033.5 915.638C1130.56 922.052 1195.74 891.215 1286.16 899.069C1347.7 904.414 1457.75 932.208 1466.92 1059.42C1477.81 1210.68 1340.4 1252.99 1221.76 1286.05C1118.2 1314.91 997.775 1397.54 862.127 1334.5C757.468 1285.86 666.411 1293.34 650.401 1384.21C634.391 1475.07 710.968 1532.13 837.283 1542.81C963.598 1553.5 1146.44 1534.93 1181.39 1676C1226.53 1858.21 954.075 1839.5 797.836 1839.5C661.891 1839.5 422.283 1807.72 385.5 1700C340.427 1568 635.939 1584.37 465.5 1917C414.516 2016.5 310 2165.31 15 2165.31";

function JourneyNode({
  step,
  progress,
  reducedMotion,
}: {
  step: (typeof JOURNEY_STEPS)[number];
  progress: MotionValue<number>;
  reducedMotion: boolean;
}) {
  const start = Math.max(0, step.threshold - 0.06);
  const end = Math.min(1, step.threshold + 0.05);

  const iconScale = useTransform(progress, [start, end], [0, 1]);
  const iconOpacity = useTransform(progress, [start, end], [0, 1]);
  const pillScale = useTransform(progress, [start + 0.01, end + 0.02], [0, 1]);
  const pillRotate = useTransform(
    progress,
    [start + 0.01, end + 0.02],
    [0, -5]
  );

  return (
    <div
      style={{
        left: `${step.xPct}%`,
        top: `${step.yPct}%`,
      }}
      className="md:absolute md:-translate-x-1/2 md:-translate-y-1/2 flex flex-col items-center md:block"
    >
      <div className="relative flex items-center justify-center">
        {/* Left word */}
        <span className="hidden md:block absolute right-full mr-5 top-1/2 -translate-y-1/2 whitespace-nowrap text-2xl sm:text-3xl lg:text-4xl font-black uppercase tracking-tight text-white">
          {step.left}
        </span>

        {/* Center icon badge expanding on the path */}
        <motion.span
          style={
            reducedMotion ? undefined : { scale: iconScale, opacity: iconOpacity }
          }
          className="w-24 h-24 rounded-2xl overflow-hidden bg-indigo-600 text-white shadow-lg shadow-indigo-600/35 border border-indigo-400/40 flex items-center justify-center shrink-0"
        >
          <JourneyAnimatedIcon kind={step.kind} reducedMotion={reducedMotion} />
        </motion.span>

        {/* Right word */}
        <span className="hidden md:block absolute left-full ml-5 top-1/2 -translate-y-1/2 whitespace-nowrap text-2xl sm:text-3xl lg:text-4xl font-black uppercase tracking-tight text-white leading-none">
          {step.right}
        </span>

        {/* Pill callout centered directly below the video/icon badge */}
        <motion.div
          style={
            reducedMotion
              ? { rotate: -5 }
              : { scale: pillScale, rotate: pillRotate, opacity: iconOpacity }
          }
          className="hidden md:block absolute top-full mt-3 left-1/2 -translate-x-1/2 w-56 lg:w-64 rounded-full bg-black border-[1.5px] border-white/80 antialiased [backface-visibility:hidden] px-4 py-2 text-xs font-medium text-[#6366F1] shadow-xl text-center"
        >
          {step.desc}
        </motion.div>
      </div>

      {/* Mobile fallback */}
      <div className="md:hidden mt-3 flex flex-col items-center text-center space-y-2">
        <div className="flex items-center gap-2">
          <span className="text-2xl font-black uppercase tracking-tight text-white">
            {step.left}
          </span>
          <span className="text-2xl font-black uppercase tracking-tight text-white">
            {step.right}
          </span>
        </div>
        <div className="inline-block max-w-xs rounded-full bg-black border-[1.5px] border-white/80 px-4 py-2 text-xs font-medium text-[#6366F1] shadow-xl -rotate-2">
          {step.desc}
        </div>
      </div>
    </div>
  );
}

/**
 * Scroll-driven winding SVG path and staggered node timeline using the
 * two26.studio serpentine path geometry on Job360's black & blue theme.
 */
export function JourneyPathSection() {
  const containerRef = useRef<HTMLDivElement>(null);
  const prefersReducedMotion = useReducedMotion() ?? false;

  const { scrollYProgress } = useScroll({
    target: containerRef,
    offset: ["start 80%", "end 80%"],
  });

  const smoothProgress = useSpring(scrollYProgress, {
    stiffness: 90,
    damping: 26,
    mass: 0.7,
  });

  return (
    <section
      id="how-it-works"
      ref={containerRef}
      className="relative py-24 sm:py-32 bg-black text-white overflow-hidden"
    >
      <MovingDotsBackground />
      <div className="max-w-7xl mx-auto px-4 sm:px-6 relative z-10">
        {/* Section Header */}
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-16 sm:mb-20">
          <span className="text-xs font-mono uppercase tracking-widest text-indigo-400 font-semibold">
            Your Career Journey
          </span>
          <h2 className="text-3xl sm:text-5xl font-black uppercase tracking-tight leading-none text-white">
            THIS IS OUR <span className="text-indigo-400">FLOW</span>
          </h2>
        </div>

        {/* Fixed-aspect-ratio container matching viewBox 1616x2187 */}
        <div className="relative md:aspect-[1616/2187] w-full">
          <svg
            viewBox="0 0 1616 2187"
            fill="none"
            aria-hidden="true"
            className="hidden md:block pointer-events-none absolute inset-0 w-full h-full overflow-visible"
          >
            {/* Faint background track */}
            <path
              d={TWO26_PATH_D}
              stroke="rgba(99, 102, 241, 0.2)"
              strokeWidth="16"
              strokeLinecap="round"
              strokeLinejoin="round"
            />

            {/* Vibrant scroll-scrubbed blue/indigo stroke */}
            <motion.path
              d={TWO26_PATH_D}
              stroke="#6366F1"
              strokeWidth="16"
              strokeLinecap="round"
              strokeLinejoin="round"
              style={prefersReducedMotion ? undefined : { pathLength: smoothProgress }}
            />
          </svg>

          {/* Waypoint Nodes */}
          <div className="relative z-10 space-y-14 md:space-y-0 md:h-full">
            {JOURNEY_STEPS.map((step, idx) => (
              <JourneyNode
                key={`${step.left}-${idx}`}
                step={step}
                progress={smoothProgress}
                reducedMotion={prefersReducedMotion}
              />
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
