"use client";

import React, { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AnimatePresence,
  motion,
  useMotionValueEvent,
  useReducedMotion,
  useScroll,
} from "framer-motion";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Briefcase,
  CheckCircle2,
  FileText,
  Mic,
  Sparkles,
  Target,
  Users,
} from "lucide-react";
import { Tilt3DCard } from "@/components/ui/Tilt3DCard";

interface SpreadData {
  id: string;
  title: string;
  desc: string;
  cta: string;
  renderPreview: () => React.ReactNode;
}

const SPREADS: SpreadData[] = [
  {
    id: "matches",
    title: "Find Jobs That Truly Match Your Profile",
    desc: "Discover opportunities aligned with your skills, experience, and career goals. Get AI-powered job match scores and understand why each role is right for you.",
    cta: "Discover My Matches",
    renderPreview: () => (
      <Tilt3DCard className="w-full max-w-md rounded-2xl bg-white border border-emerald-200/80 shadow-[0_20px_45px_-12px_rgba(16,185,129,0.22)] p-4 sm:p-5 space-y-3.5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="w-7 h-7 rounded-lg bg-emerald-600 text-white flex items-center justify-center text-xs font-bold">
              ⇄
            </span>
            <span className="text-sm font-bold text-brand-slate">
              Change Job Role
            </span>
          </div>
          <span className="px-2.5 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700 text-[11px] font-bold">
            ✓ Data Engineer
          </span>
        </div>

        <div className="grid grid-cols-2 gap-2 text-xs">
          <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/80">
            <p className="text-[10px] text-slate-400">Current Role</p>
            <p className="font-semibold text-slate-700">Data Analyst</p>
          </div>
          <div className="p-2.5 rounded-xl bg-emerald-50/60 border border-emerald-300">
            <p className="text-[10px] text-emerald-600">Target Role</p>
            <p className="font-semibold text-emerald-800">Data Engineer</p>
          </div>
        </div>

        <div className="flex items-center gap-4 p-3 rounded-xl bg-slate-50/80 border border-slate-100">
          <div className="w-16 h-16 rounded-full border-4 border-emerald-500 flex flex-col items-center justify-center shrink-0 bg-white">
            <span className="text-base font-extrabold text-brand-slate leading-none">
              95%
            </span>
            <span className="text-[9px] text-slate-500">Match</span>
          </div>
          <div>
            <p className="text-xs font-bold text-emerald-700 flex items-center gap-1">
              <Sparkles className="w-3.5 h-3.5" /> Great Match!
            </p>
            <p className="text-[11px] text-slate-600 mt-0.5">
              Your skills align well with Data Engineer roles.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-3 gap-2 text-center">
          {[
            { label: "Skills", val: "95%" },
            { label: "Experience", val: "93%" },
            { label: "Job Fit", val: "96%" },
          ].map((m) => (
            <div
              key={m.label}
              className="p-2 rounded-xl bg-white border border-slate-200/80 shadow-2xs"
            >
              <p className="text-xs font-extrabold text-brand-slate">{m.val}</p>
              <p className="text-[10px] text-slate-500">{m.label}</p>
            </div>
          ))}
        </div>
      </Tilt3DCard>
    ),
  },
  {
    id: "resume",
    title: "Build a Resume Tailored to Specific Role",
    desc: "Create a professional, ATS-friendly resume with AI-powered recommendations that highlight your relevant skills, experience, and achievements for your target job.",
    cta: "Optimize My Resume",
    renderPreview: () => (
      <Tilt3DCard className="w-full max-w-md rounded-2xl bg-white border border-emerald-200/80 shadow-[0_20px_45px_-12px_rgba(16,185,129,0.22)] p-4 sm:p-5 space-y-3.5">
        <div className="flex items-start justify-between gap-3">
          <div className="border-l-4 border-emerald-500 pl-3">
            <h4 className="text-base font-extrabold text-brand-slate">
              Rohan Mehta
            </h4>
            <p className="text-xs text-slate-500">Data Engineer</p>
          </div>
          <div className="flex items-center gap-2 px-2.5 py-1.5 rounded-xl bg-emerald-50 border border-emerald-200">
            <span className="text-sm font-extrabold text-emerald-700">94%</span>
            <div className="text-left">
              <p className="text-[10px] font-bold text-slate-700 leading-none">
                ATS Score
              </p>
              <span className="text-[9px] font-semibold text-emerald-600">
                Excellent
              </span>
            </div>
          </div>
        </div>

        <div className="p-3 rounded-xl bg-emerald-50/50 border border-emerald-100 space-y-1">
          <p className="text-[11px] font-bold text-brand-slate flex items-center gap-1.5">
            <FileText className="w-3.5 h-3.5 text-emerald-600" />
            Professional Summary
          </p>
          <p className="text-[11px] text-slate-600 leading-relaxed">
            Data Engineer with 4+ years building scalable data pipelines,
            optimizing ETL workflows, and enabling cloud analytics.
          </p>
        </div>

        <div className="grid grid-cols-2 gap-2.5">
          <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/70 space-y-1.5">
            <p className="text-[11px] font-bold text-brand-slate">Skills</p>
            <div className="flex flex-wrap gap-1">
              {["Python", "SQL", "Spark", "Airflow", "AWS"].map((s) => (
                <span
                  key={s}
                  className="px-1.5 py-0.5 rounded bg-emerald-100/80 text-emerald-800 text-[10px] font-medium"
                >
                  {s}
                </span>
              ))}
            </div>
          </div>
          <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/70 space-y-1.5">
            <p className="text-[11px] font-bold text-brand-slate flex items-center gap-1">
              <Briefcase className="w-3 h-3 text-emerald-600" /> Experience
            </p>
            <div className="text-[10px] text-slate-600 space-y-1">
              <p className="font-semibold text-slate-800">Data Engineer</p>
              <p className="text-slate-400">TechGrowth • 2022–Present</p>
            </div>
          </div>
        </div>
      </Tilt3DCard>
    ),
  },
  {
    id: "connections",
    title: "Build Connections That Open Doors",
    desc: "Create personalized referral messages, connect with recruiters and industry professionals, and manage your follow-ups with AI-powered outreach.",
    cta: "Get Connected",
    renderPreview: () => (
      <Tilt3DCard className="w-full max-w-md rounded-2xl bg-white border border-emerald-200/80 shadow-[0_20px_45px_-12px_rgba(16,185,129,0.22)] p-4 sm:p-5 space-y-3">
        <div className="flex items-center gap-2 pb-1">
          <span className="w-7 h-7 rounded-full bg-emerald-600 text-white flex items-center justify-center">
            <Users className="w-3.5 h-3.5" />
          </span>
          <span className="text-sm font-bold text-brand-slate">
            3 Relevant Connections Found
          </span>
        </div>

        {[
          {
            initials: "RK",
            name: "Rohit Kumar",
            role: "Engineering Manager • ABC Tech",
            tag: "1st Connection",
          },
          {
            initials: "AS",
            name: "Ananya Sharma",
            role: "Talent Acquisition Lead • NextGen",
            tag: "Alumni",
          },
          {
            initials: "VP",
            name: "Vikram Prasad",
            role: "Senior Software Engineer • CloudScale",
            tag: "Same Domain",
          },
        ].map((person) => (
          <div
            key={person.name}
            className="flex items-center justify-between gap-2 p-2.5 rounded-xl bg-slate-50 border border-slate-200/80"
          >
            <div className="flex items-center gap-2.5 min-w-0">
              <span className="w-8 h-8 rounded-lg bg-emerald-100 text-emerald-800 font-bold text-xs flex items-center justify-center shrink-0">
                {person.initials}
              </span>
              <div className="min-w-0">
                <p className="text-xs font-bold text-brand-slate truncate">
                  {person.name}
                </p>
                <p className="text-[10px] text-slate-500 truncate">
                  {person.role}
                </p>
              </div>
            </div>
            <div className="flex flex-col items-end gap-1 shrink-0">
              <span className="px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 text-[9px] font-semibold">
                {person.tag}
              </span>
              <span className="px-2.5 py-1 rounded-lg bg-slate-900 text-white text-[10px] font-semibold">
                + Connect
              </span>
            </div>
          </div>
        ))}
      </Tilt3DCard>
    ),
  },
  {
    id: "interview",
    title: "Prepare Smarter. Interview with Confidence.",
    desc: "Practice personalized mock interviews and skill assessments based on your resume and target job description. Identify skill gaps, improve your knowledge, and prepare for your next interview with AI-powered guidance.",
    cta: "Start Preparing",
    renderPreview: () => (
      <Tilt3DCard className="w-full max-w-md rounded-2xl bg-white border border-emerald-200/80 shadow-[0_20px_45px_-12px_rgba(16,185,129,0.22)] p-4 sm:p-5 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-emerald-600" />
            <span className="text-sm font-bold text-brand-slate">
              AI Mock Interview
            </span>
          </div>
          <span className="px-2 py-0.5 rounded-md bg-emerald-50 border border-emerald-200 text-emerald-700 text-[10px] font-semibold">
            Resume + JD
          </span>
        </div>

        <div className="p-3 rounded-xl bg-slate-50 border border-slate-200/80 space-y-2">
          <div className="flex items-center justify-between text-[10px] text-slate-500">
            <span>Question 1 of 15</span>
            <span>24:30</span>
          </div>
          <p className="text-xs font-semibold text-brand-slate">
            Explain the difference between classification and regression with
            examples.
          </p>
          <div className="flex items-center gap-2 pt-1">
            <span className="w-6 h-6 rounded-full bg-emerald-600 text-white flex items-center justify-center">
              <Mic className="w-3 h-3" />
            </span>
            <span className="text-[11px] text-emerald-700 font-medium">
              Answering...
            </span>
          </div>
        </div>

        <div className="flex items-center gap-3 p-3 rounded-xl bg-emerald-50/50 border border-emerald-100">
          <div className="w-12 h-12 rounded-full border-4 border-emerald-500 flex flex-col items-center justify-center shrink-0 bg-white">
            <span className="text-xs font-extrabold text-brand-slate">85%</span>
          </div>
          <div className="space-y-1 text-[10px] text-slate-700">
            <p className="flex items-center gap-1 font-semibold text-emerald-700">
              <CheckCircle2 className="w-3 h-3" /> Clear &amp; structured answer
            </p>
            <p className="flex items-center gap-1">
              <CheckCircle2 className="w-3 h-3 text-emerald-600" /> Relevant
              examples provided
            </p>
          </div>
        </div>
      </Tilt3DCard>
    ),
  },
];

export function ServicesBookSection() {
  const router = useRouter();
  const prefersReduced = useReducedMotion();
  const sectionRef = useRef<HTMLElement>(null);
  // 0 = closed cover, 1..4 = open spreads
  const [activePage, setActivePage] = useState(0);

  const { scrollYProgress } = useScroll({
    target: sectionRef,
    offset: ["start start", "end end"],
  });

  useMotionValueEvent(scrollYProgress, "change", (latest) => {
    if (prefersReduced) return;
    const totalStates = SPREADS.length + 1; // 5 states: 0..4
    const idx = Math.min(
      totalStates - 1,
      Math.max(0, Math.floor(latest * totalStates))
    );
    setActivePage((prev) => (prev === idx ? prev : idx));
  });

  const isOpen = activePage > 0;
  const currentSpread = isOpen ? SPREADS[activePage - 1] : null;

  return (
    <section
      ref={sectionRef}
      className="relative h-[340vh] bg-white text-brand-slate"
    >
      <div className="sticky top-0 h-screen overflow-hidden flex flex-col justify-between max-w-7xl mx-auto px-4 sm:px-6 py-8 sm:py-12">
        {/* Top Bar */}
        <div className="flex items-center justify-between text-xs font-mono text-slate-500">
          <span className="inline-flex items-center gap-2 uppercase tracking-widest">
            <BookOpen className="w-3.5 h-3.5 text-brand-indigo" />
            Our Services
          </span>
          <span className="tabular-nums">
            {String(activePage).padStart(2, "0")} /{" "}
            {String(SPREADS.length).padStart(2, "0")}
          </span>
        </div>

        {/* Main Book Stage */}
        <div
          className="relative flex-1 flex items-center justify-center"
          style={{ perspective: 1800 }}
        >
          {!isOpen ? (
            /* Closed Book State: Left Copy + Right Book Cover */
            <motion.div
              key="closed-book"
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.4 }}
              className="w-full grid grid-cols-1 lg:grid-cols-12 gap-10 items-center"
            >
              <div className="lg:col-span-6 space-y-5">
                <h2 className="text-xl sm:text-2xl lg:text-[28px] font-extrabold tracking-tight text-brand-slate leading-relaxed">
                  Get personalized job matches, create tailored resumes,
                  <br />
                  simplify applications,
                  <br />
                  connect with industry professionals,
                  <br />
                  <span className="text-brand-indigo">all in less than 5min.</span>
                </h2>
                <p className="text-xs font-mono uppercase tracking-widest text-slate-500">
                  Scroll or click the book to explore →
                </p>
              </div>

              <div className="lg:col-span-6 flex justify-center lg:justify-start lg:pl-6">
                <motion.button
                  type="button"
                  onClick={() => setActivePage(1)}
                  whileHover={prefersReduced ? undefined : { rotateY: -8, scale: 1.02 }}
                  transition={{ type: "spring", stiffness: 220, damping: 20 }}
                  style={{ transformStyle: "preserve-3d" }}
                  className="relative w-[300px] sm:w-[340px] h-[400px] sm:h-[430px] rounded-r-2xl rounded-l-md bg-gradient-to-br from-neutral-900 via-neutral-900 to-indigo-950 border border-neutral-800 shadow-[0_30px_60px_-15px_rgba(0,0,0,0.85)] p-7 flex flex-col justify-between text-left cursor-pointer group"
                >
                  {/* Spine */}
                  <div className="absolute left-0 top-0 bottom-0 w-3 rounded-l-md bg-gradient-to-r from-neutral-800 to-neutral-900 border-r border-neutral-700/60" />
                  {/* Page edges */}
                  <div className="absolute right-1 top-2 bottom-2 w-1.5 rounded-r bg-neutral-200/80" />

                  <div className="pl-3 space-y-2">
                    <span className="text-[11px] font-mono uppercase tracking-widest text-indigo-400">
                      Job360 Suite
                    </span>
                    <h3 className="text-3xl font-extrabold tracking-tight text-white">
                      Our Services
                    </h3>
                  </div>

                  <div className="pl-3 my-auto flex items-center justify-center">
                    <div className="w-36 h-36 rounded-3xl bg-indigo-500/15 border border-indigo-400/30 flex items-center justify-center shadow-[0_0_40px_rgba(99,102,241,0.25)] group-hover:scale-105 transition-transform">
                      <Target className="w-16 h-16 text-indigo-400" />
                    </div>
                  </div>

                  <div className="pl-3 flex items-center justify-between text-xs text-neutral-400">
                    <span>4 Core Tools</span>
                    <span className="text-indigo-400 font-semibold group-hover:translate-x-1 transition-transform">
                      Open Book →
                    </span>
                  </div>
                </motion.button>
              </div>
            </motion.div>
          ) : (
            /* Open 2-Page Book Spread */
            <div className="relative w-full max-w-5xl rounded-2xl bg-slate-100 text-brand-slate shadow-[0_35px_70px_-15px_rgba(0,0,0,0.85)] overflow-hidden grid grid-cols-1 lg:grid-cols-2 min-h-[430px] sm:min-h-[470px]">
              {/* Center Spine Shadow */}
              <div
                aria-hidden="true"
                className="hidden lg:block pointer-events-none absolute inset-y-0 left-1/2 -translate-x-1/2 w-8 bg-gradient-to-r from-black/5 via-black/15 to-black/5 z-20"
              />

              {/* Left Page: Text & CTA */}
              <AnimatePresence mode="wait">
                <motion.div
                  key={`left-${currentSpread?.id}`}
                  initial={
                    prefersReduced
                      ? { opacity: 0 }
                      : { rotateY: 25, opacity: 0 }
                  }
                  animate={{ rotateY: 0, opacity: 1 }}
                  exit={
                    prefersReduced
                      ? { opacity: 0 }
                      : { rotateY: -25, opacity: 0 }
                  }
                  transition={{ duration: 0.4, ease: [0.22, 1, 0.36, 1] }}
                  style={{ transformOrigin: "right center" }}
                  className="p-7 sm:p-10 bg-white flex flex-col justify-center space-y-5 border-b lg:border-b-0 lg:border-r border-slate-200"
                >
                  <span className="text-xs font-mono font-bold uppercase tracking-widest text-brand-indigo">
                    Service 0{activePage}
                  </span>
                  <h3 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-brand-slate leading-tight">
                    {currentSpread?.title}
                  </h3>
                  <p className="text-sm text-brand-muted leading-relaxed">
                    {currentSpread?.desc}
                  </p>
                  <div className="pt-2">
                    <button
                      type="button"
                      onClick={() => router.push("/login")}
                      className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-neutral-950 text-white text-sm font-semibold hover:bg-brand-indigo transition cursor-pointer shadow-sm"
                    >
                      {currentSpread?.cta}
                      <ArrowRight className="w-4 h-4" />
                    </button>
                  </div>
                </motion.div>
              </AnimatePresence>

              {/* Right Page: 3D UI Preview */}
              <AnimatePresence mode="wait">
                <motion.div
                  key={`right-${currentSpread?.id}`}
                  initial={
                    prefersReduced
                      ? { opacity: 0 }
                      : { rotateY: -35, opacity: 0 }
                  }
                  animate={{ rotateY: 0, opacity: 1 }}
                  exit={
                    prefersReduced
                      ? { opacity: 0 }
                      : { rotateY: 35, opacity: 0 }
                  }
                  transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
                  style={{ transformOrigin: "left center" }}
                  className="p-6 sm:p-8 bg-gradient-to-br from-emerald-50/70 via-white to-slate-50 flex items-center justify-center"
                >
                  {currentSpread?.renderPreview()}
                </motion.div>
              </AnimatePresence>
            </div>
          )}
        </div>

        {/* Bottom Controls */}
        <div className="flex items-center justify-between pt-2">
          <span className="text-xs text-slate-500">
            {isOpen ? currentSpread?.title : "Our Services"}
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              aria-label="Previous page"
              onClick={() =>
                setActivePage((prev) => (prev - 1 + (SPREADS.length + 1)) % (SPREADS.length + 1))
              }
              className="w-10 h-10 rounded-full border border-slate-200 bg-white text-brand-slate flex items-center justify-center hover:bg-neutral-950 hover:text-white hover:border-neutral-950 transition cursor-pointer shadow-2xs"
            >
              <ArrowLeft className="w-4 h-4" />
            </button>
            <button
              type="button"
              aria-label="Next page"
              onClick={() =>
                setActivePage((prev) => (prev + 1) % (SPREADS.length + 1))
              }
              className="w-10 h-10 rounded-full border border-slate-200 bg-white text-brand-slate flex items-center justify-center hover:bg-neutral-950 hover:text-white hover:border-neutral-950 transition cursor-pointer shadow-2xs"
            >
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
