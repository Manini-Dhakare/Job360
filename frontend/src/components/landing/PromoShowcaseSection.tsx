"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  AnimatePresence,
  motion,
  useMotionValueEvent,
  useReducedMotion,
  useScroll,
  useSpring,
  useTransform,
} from "framer-motion";
import { ArrowDown, ArrowRight, Check, MapPin, Search } from "lucide-react";

const PROMO_WORDS = ["beautiful", "amazing", "smarter", "new", "wonderful"];

/**
 * Scroll-linked 3D dimensional showcase section (`#preview`).
 * - Top state: Rotating 3-line statement on the left + 3D-angled stacked cards on the right.
 * - Scrolled state: Crossfades to the value proposition on the left and straightens
 *   the interactive Workspace Preview card (with live search & skill-gap toggles) on the right.
 */
export function PromoShowcaseSection() {
  const containerRef = useRef<HTMLDivElement>(null);
  const [index, setIndex] = useState(0);
  const [redisChecked, setRedisChecked] = useState(true);
  const [dockerChecked, setDockerChecked] = useState(false);
  const [jobQuery, setJobQuery] = useState("");
  const [locationQuery, setLocationQuery] = useState("");
  const [activeTitle, setActiveTitle] = useState("Senior Full-Stack Engineer");
  const [activeLocation, setActiveLocation] = useState("Remote");
  const [showHeading, setShowHeading] = useState(false);
  const [isMobile, setIsMobile] = useState(false);
  const prefersReducedMotion = useReducedMotion() ?? false;

  useEffect(() => {
    const checkMobile = () => setIsMobile(window.innerWidth < 1024);
    checkMobile();
    window.addEventListener("resize", checkMobile);
    return () => window.removeEventListener("resize", checkMobile);
  }, []);

  useEffect(() => {
    if (prefersReducedMotion) return;
    const interval = setInterval(() => {
      setIndex((prev) => (prev + 1) % PROMO_WORDS.length);
    }, 2200);
    const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    if (jobQuery.trim()) {
      setActiveTitle(jobQuery.trim());
    }
    if (locationQuery.trim()) {
      setActiveLocation(locationQuery.trim());
    }
  };

  return () => clearInterval(interval);
  }, [prefersReducedMotion]);

  const { scrollYProgress } = useScroll({
    target: containerRef,
    offset: ["start start", "end end"],
  });

  const smoothProgress = useSpring(scrollYProgress, {
    stiffness: 180,
    damping: 26,
    mass: 0.6,
  });

  // Left side crossfade: Hero (0 -> 0.35) to Detail (0.45 -> 0.8)
  const heroOpacity = useTransform(smoothProgress, [0, 0.35], [1, 0]);
  const heroY = useTransform(smoothProgress, [0, 0.35], [0, -24]);
  const detailOpacity = useTransform(smoothProgress, [0.4, 0.75], [0, 1]);
  const detailY = useTransform(smoothProgress, [0.4, 0.75], [24, 0]);

  // Front card 3D -> flat active transition
  const frontRotateY = useTransform(smoothProgress, [0, 0.75], [-22, 0]);
  const frontRotateX = useTransform(smoothProgress, [0, 0.75], [6, 0]);
  const frontX = useTransform(smoothProgress, [0, 0.75], [-100, 0]);
  const frontScale = useTransform(smoothProgress, [0, 0.75], [0.92, 1]);

  // Back cards slide out & fade away as user scrolls
  const backCardsOpacity = useTransform(smoothProgress, [0, 0.5], [1, 0]);
  const midCardX = useTransform(smoothProgress, [0, 0.5], [-10, 160]);
  const backCardX = useTransform(smoothProgress, [0, 0.5], [55, 240]);

  // Heading above active card fades in
  const cardHeadingOpacity = useTransform(smoothProgress, [0.45, 0.8], [0, 1]);

  useMotionValueEvent(smoothProgress, "change", (latest) => {
    setShowHeading(latest >= 0.45);
  });

  const matchScore = 88 + (redisChecked ? 4 : 0) + (dockerChecked ? 4 : 0);
  const atsScore = 84 + (redisChecked ? 4 : 0) + (dockerChecked ? 5 : 0);

  const scrollToDetail = () => {
    if (!containerRef.current) return;
    const rect = containerRef.current.getBoundingClientRect();
    const targetY =
      window.scrollY + rect.top + containerRef.current.offsetHeight - window.innerHeight;
    window.scrollTo({
      top: targetY,
      behavior: prefersReducedMotion ? "auto" : "smooth",
    });
  };

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    if (jobQuery.trim()) {
      setActiveTitle(jobQuery.trim());
    }
    if (locationQuery.trim()) {
      setActiveLocation(locationQuery.trim());
    }
  };

  return (
    <section
      id="preview"
      ref={containerRef}
      className="relative h-auto lg:h-[220vh] bg-black text-white"
    >
      {/* Mobile / Tablet (< lg): Clean vertical flow without sticky scroll-pinning */}
      <div className="lg:hidden max-w-2xl mx-auto px-4 sm:px-6 py-10 space-y-6 text-center">
        <h2 className="text-2xl sm:text-3xl font-semibold tracking-tight text-white flex flex-wrap items-baseline justify-center gap-x-2">
          <span>JOB360 is something</span>
          <span className="relative inline-block overflow-hidden h-[1.2em] align-bottom">
            {prefersReducedMotion ? (
              <span className="inline-block font-bold text-blue-400">
                {PROMO_WORDS[0]}
              </span>
            ) : (
              <AnimatePresence mode="wait">
                <motion.span
                  key={PROMO_WORDS[index]}
                  initial={{ y: "100%", opacity: 0 }}
                  animate={{ y: "0%", opacity: 1 }}
                  exit={{ y: "-100%", opacity: 0 }}
                  transition={{
                    duration: 0.45,
                    ease: [0.22, 1, 0.36, 1],
                  }}
                  className="inline-block font-bold text-blue-400"
                >
                  {PROMO_WORDS[index]}
                </motion.span>
              </AnimatePresence>
            )}
          </span>
        </h2>

        <div className="space-y-3 text-left">
          <h3 className="text-base sm:text-lg font-extrabold tracking-tight text-white text-center">
            See how Job360 matches you in seconds
          </h3>

          {/* Search Box */}
          <form
            onSubmit={handleSearch}
            className="flex items-center justify-between gap-2 rounded-2xl bg-white border border-slate-200 shadow-lg px-3 py-2"
          >
            <div className="flex items-center gap-2 flex-1 min-w-0">
              <Search className="w-4 h-4 text-slate-400 shrink-0" />
              <input
                type="text"
                value={jobQuery}
                onChange={(e) => setJobQuery(e.target.value)}
                placeholder="Job title or skill (e.g. React, Python)"
                aria-label="Job title or skill"
                className="w-full text-xs text-slate-800 placeholder:text-slate-400 focus:outline-none bg-transparent"
              />
            </div>
            <button
              type="submit"
              className="px-3 py-1.5 rounded-xl bg-brand-indigo hover:bg-indigo-700 text-white text-xs font-semibold transition shrink-0 cursor-pointer"
            >
              Search →
            </button>
          </form>

          {/* Flat Workspace Preview Card */}
          <div className="rounded-2xl bg-white border border-slate-200 shadow-xl p-4 space-y-3 text-slate-900">
            <div className="flex items-center justify-between border-b border-slate-100 pb-2.5">
              <span className="text-xs font-medium text-slate-500">
                Illustrative Workspace Preview
              </span>
              <span className="px-2.5 py-0.5 rounded-full bg-indigo-50 text-indigo-700 text-[11px] font-semibold">
                AI Match Analysis
              </span>
            </div>
            <div className="flex items-start justify-between gap-2">
              <div>
                <h4 className="text-sm font-bold text-slate-900">{activeTitle}</h4>
                <p className="text-xs text-slate-500 mt-0.5">
                  CloudScale Labs • {activeLocation} • Full-time
                </p>
              </div>
              <span className="px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 text-xs font-bold shrink-0">
                • {matchScore}% Match
              </span>
            </div>
            <div className="grid grid-cols-2 gap-2.5">
              <div className="rounded-xl bg-slate-50 p-2.5 text-center">
                <p className="text-[11px] text-slate-500">Job Match</p>
                <p className="text-xl font-extrabold text-emerald-600 mt-0.5 tabular-nums">
                  {matchScore}%
                </p>
              </div>
              <div className="rounded-xl bg-slate-50 p-2.5 text-center">
                <p className="text-[11px] text-slate-500">ATS Score</p>
                <p className="text-xl font-extrabold text-amber-600 mt-0.5 tabular-nums">
                  {atsScore}%
                </p>
              </div>
            </div>
          </div>
        </div>

        <p className="text-lg sm:text-xl font-bold tracking-tight text-white leading-snug pt-2">
          No more stressful job searching.
          <br />
          Gain knowledge,
          <br />
          Log in to Job360.
          <br />
          <span className="text-blue-400">
            — it&apos;s our responsibility to place you.
          </span>
        </p>
      </div>

      {/* Desktop (lg+): Original sticky 3D scroll-pinning showcase */}
      <div className="hidden lg:flex sticky top-0 h-screen items-center overflow-hidden">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 w-full">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 sm:gap-8 lg:gap-12 items-center">
            {/* LEFT COLUMN: Crossfades between Hero 3-line text and Detail 3-line text */}
            <div className="lg:col-span-5 relative min-h-[180px] sm:min-h-[240px] lg:min-h-[260px] flex items-center">
              {/* State 1: JOB360 / is something / [word] + button */}
              <motion.div
                style={
                  prefersReducedMotion
                    ? undefined
                    : { opacity: heroOpacity, y: heroY }
                }
                className="w-full space-y-7 text-center lg:text-left flex flex-col items-center lg:items-start"
              >
                <h2 className="text-4xl sm:text-5xl lg:text-6xl font-semibold tracking-tight leading-[1.12] text-white">
                  <span className="block">JOB360</span>
                  <span className="block">is something</span>
                  <span className="relative block overflow-hidden h-[1.18em]">
                    {prefersReducedMotion ? (
                      <span className="block font-bold text-blue-400">
                        {PROMO_WORDS[0]}
                      </span>
                    ) : (
                      <AnimatePresence mode="wait">
                        <motion.span
                          key={PROMO_WORDS[index]}
                          initial={{ y: "100%", opacity: 0 }}
                          animate={{ y: "0%", opacity: 1 }}
                          exit={{ y: "-100%", opacity: 0 }}
                          transition={{
                            duration: 0.45,
                            ease: [0.22, 1, 0.36, 1],
                          }}
                          className="block font-bold text-blue-400"
                        >
                          {PROMO_WORDS[index]}
                        </motion.span>
                      </AnimatePresence>
                    )}
                  </span>
                </h2>

                <button
                  type="button"
                  onClick={scrollToDetail}
                  className="inline-flex items-center gap-3 px-6 py-3.5 rounded-xl bg-white hover:bg-neutral-100 text-neutral-900 text-sm font-semibold shadow-lg transition cursor-pointer"
                >
                  <span>Understand preview</span>
                  <ArrowDown className="w-4 h-4" />
                </button>
              </motion.div>

              {/* State 2: 3-line detail text */}
              <motion.div
                style={
                  prefersReducedMotion
                    ? { opacity: 0 }
                    : { opacity: detailOpacity, y: detailY }
                }
                className="absolute inset-0 flex items-center pointer-events-none"
              >
                <p className="text-2xl sm:text-3xl font-bold tracking-tight text-white leading-snug">
                  No more stressful job searching.
                  <br />
                  Gain knowledge,
                  <br />
                  Log in to Job360.
                  <br />
                  <span className="text-blue-400">
                    — it&apos;s our responsibility to place you.
                  </span>
                </p>
              </motion.div>
            </div>

            {/* RIGHT COLUMN: 3D Stacked Cards -> Straightened Active Preview */}
            <div
              className="lg:col-span-7 relative flex flex-col justify-center mt-0 sm:mt-6 lg:mt-12"
              style={{ perspective: "1200px" }}
            >
              {/* Heading above active card */}
              <motion.h3
                style={
                  prefersReducedMotion
                    ? { opacity: 1 }
                    : { opacity: cardHeadingOpacity }
                }
                className="text-lg sm:text-xl font-extrabold tracking-tight text-white mb-3 text-center flex flex-wrap justify-center gap-x-1.5"
              >
                {"See how Job360 matches you in seconds"
                  .split(" ")
                  .map((word, idx) => (
                    <motion.span
                      key={`${word}-${idx}`}
                      initial={
                        prefersReducedMotion ? false : { opacity: 0, y: 14 }
                      }
                      animate={
                        prefersReducedMotion || showHeading
                          ? { opacity: 1, y: 0 }
                          : { opacity: 0, y: 14 }
                      }
                      transition={{
                        duration: 0.4,
                        delay: idx * 0.06,
                        ease: [0.22, 1, 0.36, 1],
                      }}
                      className="inline-block"
                    >
                      {word}
                    </motion.span>
                  ))}
              </motion.h3>

              <div className="relative flex items-center justify-center">
                {/* Back Card (3rd): Application Tracker */}
                <motion.div
                  style={
                    prefersReducedMotion
                      ? { display: "none" }
                      : {
                          opacity: backCardsOpacity,
                          x: backCardX,
                          y: -14,
                          scale: 0.84,
                          rotateY: -22,
                          rotateX: 6,
                        }
                  }
                  className="hidden sm:block absolute w-full max-w-2xl rounded-2xl bg-slate-50 border border-slate-200/90 shadow-xl p-5 select-none pointer-events-none"
                >
                  <div className="flex items-center justify-between border-b border-slate-200 pb-3 mb-4">
                    <span className="text-xs font-semibold text-slate-500">
                      Application Tracker
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700 text-[10px] font-semibold">
                      Active
                    </span>
                  </div>
                  <div className="space-y-2.5 text-xs text-slate-600">
                    <div className="p-2.5 rounded-lg bg-white border border-slate-200/80 flex justify-between">
                      <span className="font-medium">Stripe • Frontend</span>
                      <span className="text-emerald-600 font-semibold">
                        Interview
                      </span>
                    </div>
                    <div className="p-2.5 rounded-lg bg-white border border-slate-200/80 flex justify-between">
                      <span className="font-medium">Vercel • Full-Stack</span>
                      <span className="text-blue-600 font-semibold">
                        Applied
                      </span>
                    </div>
                  </div>
                </motion.div>

                {/* Middle Card (2nd): AI Resume Customizer */}
                <motion.div
                  style={
                    prefersReducedMotion
                      ? { display: "none" }
                      : {
                          opacity: backCardsOpacity,
                          x: midCardX,
                          y: -6,
                          scale: 0.92,
                          rotateY: -22,
                          rotateX: 6,
                        }
                  }
                  className="hidden sm:block absolute w-full max-w-2xl rounded-2xl bg-white border border-slate-200 shadow-2xl p-5 select-none pointer-events-none"
                >
                  <div className="flex items-center justify-between border-b border-slate-100 pb-3 mb-4">
                    <span className="text-xs font-semibold text-slate-500">
                      AI Resume Customizer
                    </span>
                    <span className="px-2.5 py-0.5 rounded-full bg-indigo-50 text-indigo-600 text-[10px] font-semibold">
                      ATS Ready
                    </span>
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div className="p-3 rounded-xl bg-slate-50 border border-slate-100 text-center">
                      <div className="text-[11px] text-slate-500">
                        ATS Score
                      </div>
                      <div className="text-xl font-extrabold text-amber-600">
                        88%
                      </div>
                    </div>
                    <div className="p-3 rounded-xl bg-slate-50 border border-slate-100 text-center">
                      <div className="text-[11px] text-slate-500">Keywords</div>
                      <div className="text-xl font-extrabold text-emerald-600">
                        14/15
                      </div>
                    </div>
                  </div>
                </motion.div>

                {/* Front Card (1st): Full Workspace Preview including Search Box */}
                <motion.div
                  style={
                    prefersReducedMotion
                      ? undefined
                      : {
                          rotateY: isMobile ? 0 : frontRotateY,
                          rotateX: isMobile ? 0 : frontRotateX,
                          x: isMobile ? 0 : frontX,
                          scale: isMobile ? 0.76 : frontScale,
                        }
                  }
                  className="relative z-10 w-full max-w-2xl space-y-3 will-change-transform origin-top"
                >
                  {/* Search Box */}
                  <form
                    onSubmit={handleSearch}
                    className="flex items-center justify-between gap-2 rounded-2xl bg-white border border-slate-200 shadow-lg px-3 py-2"
                  >
                    <div className="flex items-center gap-2 flex-1 min-w-0">
                      <Search className="w-3.5 h-3.5 shrink-0 text-slate-400" />
                      <input
                        type="text"
                        value={jobQuery}
                        onChange={(e) => setJobQuery(e.target.value)}
                        placeholder="Job title or skill (e.g. React, Python)"
                        aria-label="Job title or skill"
                        className="w-full bg-transparent text-xs text-slate-800 placeholder:text-slate-400 focus:outline-none"
                      />
                    </div>
                    <div className="hidden sm:flex items-center gap-1.5 border-l border-slate-200 pl-3 w-40">
                      <MapPin className="w-3.5 h-3.5 shrink-0 text-slate-400" />
                      <input
                        type="text"
                        value={locationQuery}
                        onChange={(e) => setLocationQuery(e.target.value)}
                        placeholder="Location / Remote"
                        aria-label="Location or Remote"
                        className="w-full bg-transparent text-xs text-slate-800 placeholder:text-slate-400 focus:outline-none"
                      />
                    </div>
                    <button
                      type="submit"
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold shrink-0 transition cursor-pointer"
                    >
                      <span>Search</span>
                      <ArrowRight className="w-3 h-3" />
                    </button>
                  </form>

                  {/* Workspace Preview Card */}
                  <div className="rounded-3xl bg-white border border-slate-200 shadow-[0_25px_60px_-15px_rgba(15,23,42,0.22)] p-5 sm:p-6 space-y-4">
                    <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                      <div className="flex items-center gap-1.5">
                        <span className="w-2.5 h-2.5 rounded-full bg-rose-400" />
                        <span className="w-2.5 h-2.5 rounded-full bg-amber-400" />
                        <span className="w-2.5 h-2.5 rounded-full bg-emerald-400" />
                        <span className="ml-2 text-xs font-medium text-slate-500">
                          Illustrative Workspace Preview
                        </span>
                      </div>
                      <span className="px-2.5 py-0.5 rounded-full bg-indigo-50 text-indigo-600 text-[10px] font-semibold">
                        AI Match Analysis
                      </span>
                    </div>

                    <div className="flex items-start justify-between">
                      <div>
                        <h4 className="text-sm sm:text-base font-bold text-slate-900">
                          {activeTitle}
                        </h4>
                        <p className="text-xs text-slate-500">
                          CloudScale Labs • {activeLocation} • Full-time
                        </p>
                      </div>
                      <span className="px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 text-xs font-semibold tabular-nums">
                        • {matchScore}% Match
                      </span>
                    </div>

                    <div className="grid grid-cols-2 gap-3">
                      <div className="p-3 rounded-xl bg-slate-50 border border-slate-100 text-center">
                        <div className="text-[11px] text-slate-500">
                          Job Match
                        </div>
                        <div className="text-lg font-extrabold text-emerald-600 tabular-nums">
                          {matchScore}%
                        </div>
                      </div>
                      <div className="p-3 rounded-xl bg-slate-50 border border-slate-100 text-center">
                        <div className="text-[11px] text-slate-500">
                          ATS Score
                        </div>
                        <div className="text-lg font-extrabold text-amber-600 tabular-nums">
                          {atsScore}%
                        </div>
                      </div>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div className="p-3 rounded-xl bg-slate-50 border border-slate-100 space-y-2">
                        <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                          Verified on Resume
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {["TypeScript", "Next.js", "Python", "PostgreSQL"].map(
                            (skill) => (
                              <span
                                key={skill}
                                className="px-2 py-0.5 rounded-md bg-emerald-50 text-emerald-700 text-[11px] font-medium"
                              >
                                {skill}
                              </span>
                            )
                          )}
                        </div>
                      </div>

                      <div className="p-3 rounded-xl bg-slate-50 border border-slate-100 space-y-2">
                        <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                          Confirm Skill Gaps
                        </div>
                        <div className="space-y-1.5">
                          <button
                            type="button"
                            onClick={() => setRedisChecked((v) => !v)}
                            className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer"
                          >
                            <span
                              className={`w-4 h-4 rounded flex items-center justify-center border transition ${
                                redisChecked
                                  ? "bg-indigo-600 border-indigo-600 text-white"
                                  : "bg-white border-slate-300"
                              }`}
                            >
                              {redisChecked && <Check className="w-3 h-3" />}
                            </span>
                            <span>Redis Caching</span>
                          </button>

                          <button
                            type="button"
                            onClick={() => setDockerChecked((v) => !v)}
                            className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer"
                          >
                            <span
                              className={`w-4 h-4 rounded flex items-center justify-center border transition ${
                                dockerChecked
                                  ? "bg-indigo-600 border-indigo-600 text-white"
                                  : "bg-white border-slate-300"
                              }`}
                            >
                              {dockerChecked && <Check className="w-3 h-3" />}
                            </span>
                            <span>Docker Compose</span>
                          </button>
                        </div>
                      </div>
                    </div>
                  </div>
                </motion.div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
