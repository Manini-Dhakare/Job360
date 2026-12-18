"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { PromoShowcaseSection } from "@/components/landing/PromoShowcaseSection";
import { WhyJob360Section } from "@/components/landing/WhyJob360Section";
import { ChaosToClaritySection } from "@/components/landing/ChaosToClaritySection";
import { JourneyPathSection } from "@/components/landing/JourneyPathSection";
import {
  AnimatePresence,
  motion,
  MotionValue,
  useMotionValue,
  useMotionValueEvent,
  useReducedMotion,
  useScroll,
  useSpring,
  useTransform,
} from "framer-motion";
import { DitherTransition } from "@/components/ui/DitherTransition";
import { ScrollRevealText } from "@/components/ui/ScrollRevealText";
import { Tilt3DCard } from "@/components/ui/Tilt3DCard";
import { HowItWorksShowcase } from "@/components/landing/HowItWorksShowcase";
import { OdometerNumber } from "@/components/landing/OdometerNumber";
import { SpringTiltCard } from "@/components/landing/SpringTiltCard";
import { MovingDotsBackground } from "@/components/ui/MovingDotsBackground";
import {
  ArrowLeft,
  ArrowRight,
  Award,
  Bot,
  BrainCircuit,
  Briefcase,
  CheckCircle2,
  Compass,
  FileText,
  Kanban,
  Layers,
  Lock,
  MapPin,
  MessageSquare,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Target,
  UploadCloud,
} from "lucide-react";
import { FadeIn, StaggerContainer, StaggerItem } from "@/components/ui/MotionPrimitives";

interface LandingSectionsProps {
  hasSession: boolean;
  onProtectedNav: (path: string) => void;
}

const TRUST_PILLARS = [
  {
    icon: ShieldCheck,
    title: "Anti-Fabrication AI",
    desc: "Rewrites only your verified achievements into STAR bullets â€” never invents experience or metrics.",
  },
  {
    icon: Target,
    title: "Dual-Score Transparency",
    desc: "Separates Job Match % and ATS Compatibility % so you know why a role fits.",
  },
  {
    icon: Lock,
    title: "Human-Controlled Apply",
    desc: "No unauthorized bot submissions. Review your tailored resume and apply directly on company portals.",
  },
  {
    icon: Layers,
    title: "Atomic Credit Ledger",
    desc: "Start with 5 free credits. Credits are only deducted on successful AI generations.",
  },
];

const KANBAN_PREVIEW = [
  {
    stage: "Saved Jobs",
    color: "bg-slate-100 text-slate-700 border-slate-200",
    items: [
      { role: "Backend Engineer", company: "FinStack", match: "88%" },
      { role: "Full-Stack Developer", company: "CloudScale", match: "92%" },
      { role: "AI Product Engineer", company: "VectorOps", match: "90%" },
      { role: "Software Engineer", company: "Arcadia", match: "86%" },
    ],
  },
  {
    stage: "Applied",
    color: "bg-indigo-50 text-brand-indigo border-indigo-200",
    items: [
      { role: "Full-Stack Developer", company: "CloudScale", match: "92%" },
      { role: "Backend Engineer", company: "FinStack", match: "88%" },
      { role: "Software Engineer", company: "Arcadia", match: "89%" },
    ],
  },
  {
    stage: "Interview Scheduled",
    color: "bg-amber-50 text-amber-800 border-amber-200",
    items: [
      { role: "Full-Stack Developer", company: "CloudScale", match: "92%" },
      { role: "Backend Engineer", company: "FinStack", match: "88%" },
    ],
  },
  {
    stage: "Offer Received",
    color: "bg-emerald-50 text-emerald-700 border-emerald-200",
    items: [{ role: "Full-Stack Developer", company: "CloudScale", match: "94%" }],
  },
];

const HOW_IT_WORKS = [
  {
    step: "01",
    icon: UploadCloud,
    title: "Create Your Profile",
    desc: "Upload your resume and set your career preferences, including your skills, experience, and preferred job roles.",
  },
  {
    step: "02",
    icon: Compass,
    title: "Discover Your Ideal Jobs",
    desc: "Explore personalized job recommendations that match your skills, experience, and career goals.",
  },
  {
    step: "03",
    icon: SlidersHorizontal,
    title: "Customize Your Resume",
    desc: "Tailor your resume to specific job requirements with AI-powered suggestions and improve your resume match score.",
  },
  {
    step: "04",
    icon: Bot,
    title: "Connect & Get Referrals",
    desc: "Reach out to recruiters and industry professionals with AI-generated personalized messages, manage your contacts, and track referral opportunities.",
  },
  {
    step: "05",
    icon: Kanban,
    title: "Track Applications & Prepare",
    desc: "Manage your job applications, practice mock interviews, and prepare for your next career opportunity.",
  },
  {
    step: "06",
    icon: MessageSquare,
    title: "Get AI Career Guidance",
    desc: "Get personalized career advice, improve your skills, explore career roadmaps, and receive expert guidance from your AI-powered career assistant.",
  },
];

const FEATURES = [
  {
    icon: Compass,
    title: "Smart Job Search",
    desc: "Discover jobs across multiple job portals in one place. Find opportunities that match your skills, experience, and preferred location with personalized match scores and smart filters.",
    cta: "Explore Jobs",
    href: "/explore",
  },
  {
    icon: FileText,
    title: "AI Resume Builder",
    desc: "Create a professional, ATS-friendly resume with AI-powered content tailored to your skills, education, projects, and experience. Choose from multiple templates, customize your resume, and download it as a PDF.",
    cta: "Build Your Resume",
    href: "/resumes",
  },
  {
    icon: SlidersHorizontal,
    title: "AI Resume Customizer",
    desc: "Tailor your resume to specific job requirements with AI-powered recommendations. Compare your skills and experience against job descriptions, identify skill gaps, and improve your resume match score.",
    cta: "Customize Your Resume",
    href: "/customizer",
  },
  {
    icon: Bot,
    title: "AI Referral & Outreach",
    desc: "Connect with recruiters, hiring managers, and industry professionals through personalized AI-generated referral messages and emails. Manage your contacts, track responses, and stay organized with smart follow-up reminders.",
    cta: "Explore Referrals",
    href: "/agent",
  },
  {
    icon: MessageSquare,
    title: "AI Career Copilot",
    desc: "Get personalized career guidance from your AI-powered assistant. Improve your resume, prepare for interviews, explore career paths, and get answers to job-related questions - all in one place.",
    cta: "Chat with AI Copilot",
    href: "/coaching",
  },
  {
    icon: BrainCircuit,
    title: "Mock Interview Studio",
    desc: "Practice behavioral, technical, and coding questions with structured STAR evaluation.",
    cta: "Launch tool",
    href: "/interview",
  },
];

const PRICING_TIERS = [
  {
    name: "Free Starter",
    price: "$0",
    period: "on signup",
    desc: "Everything you need to explore jobs and test AI resume tailoring.",
    features: [
      "5 free AI credits on registration",
      "Explore feed & Dual-Score matching",
      "Kanban application tracker",
      "Resume parsing & profile builder",
    ],
    cta: "Start Free",
    highlighted: false,
  },
  {
    name: "Pro",
    price: "$19",
    period: "/ month",
    desc: "Built for active job seekers tailoring resumes across multiple roles.",
    features: [
      "50 AI credits every month",
      "2-Panel Resume Customizer & PDF export",
      "Autonomous Job-Hunter Agent",
      "AI Career Coaching & Interview Studio",
    ],
    cta: "Choose Pro",
    highlighted: true,
  },
  {
    name: "Unlimited",
    price: "$39",
    period: "/ month",
    desc: "For intensive searches, career transitions, and daily interview prep.",
    features: [
      "Unlimited AI customizations & prep",
      "Priority resume & match scoring",
      "Full Skill Assessments & badges",
      "Unlimited coaching sessions",
    ],
    cta: "Go Unlimited",
    highlighted: false,
  },
];

function TrackerStageCard({
  col,
  idx,
  smoothStage,
  prefersReduced,
  isActive,
  onSelect,
}: {
  col: (typeof KANBAN_PREVIEW)[number];
  idx: number;
  smoothStage: MotionValue<number>;
  prefersReduced: boolean;
  isActive: boolean;
  onSelect: () => void;
}) {
  const offset = useTransform(smoothStage, (virtual) => idx - virtual);
  const x = useTransform(offset, (o) => o * 340);
  const z = useTransform(offset, (o) => -Math.abs(o) * 160);
  const rotateY = useTransform(offset, (o) => o * -24);
  const scale = useTransform(offset, (o) =>
    Math.max(0.75, 1 - Math.abs(o) * 0.14)
  );
  const opacity = useTransform(offset, (o) => {
    const a = Math.abs(o);
    if (a > 1.35) return 0;
    if (a <= 0.6) return 1;
    return Math.max(0, 1 - (a - 0.6) * 1.1);
  });
  const zIndex = useTransform(offset, (o) => Math.round(10 - Math.abs(o) * 2));
  const filter = useTransform(offset, (o) => {
    const a = Math.abs(o);
    return a <= 0.35 ? "blur(0px)" : `blur(${Math.min(4, (a - 0.35) * 4).toFixed(1)}px)`;
  });

  return (
    <motion.div
      onClick={onSelect}
      style={
        prefersReduced
          ? { opacity: isActive ? 1 : 0.5 }
          : {
              x,
              z,
              rotateY,
              scale,
              opacity,
              zIndex,
              filter,
              transformStyle: "preserve-3d",
            }
      }
      className={`absolute w-[240px] sm:w-[340px] rounded-2xl bg-[#4F46E5]/95 backdrop-blur-xs border p-2.5 sm:p-5 space-y-1.5 sm:space-y-3.5 shadow-saas-lg cursor-pointer select-none ${
        isActive
          ? "border-indigo-400 ring-2 ring-indigo-300/60"
          : "border-indigo-500/80"
      }`}
    >
      {isActive && (
        <span
          aria-hidden="true"
          className="pointer-events-none absolute -inset-6 -z-10 rounded-3xl bg-indigo-500/25 blur-2xl"
        />
      )}
      <div className="flex items-center justify-between">
        <span className="text-sm font-bold text-white">
          Step {String(idx + 1).padStart(2, "0")} {col.stage}
        </span>
      </div>
      <div className="space-y-1 sm:space-y-2.5">
        {col.items.map((item) => (
          <motion.div
            layout
            key={item.role}
            transition={{ type: "spring", stiffness: 300, damping: 26 }}
            className="px-2.5 py-1 sm:p-3.5 rounded-xl bg-white border border-slate-200/80 shadow-2xs space-y-0 sm:space-y-1.5"
          >
            <p className="text-xs font-bold text-brand-slate">{item.role}</p>
            <div className="flex items-center justify-between text-[11px] text-brand-muted">
              <span>{item.company}</span>
              <span className="font-semibold text-emerald-700 tabular-nums">
                {item.match}
              </span>
            </div>
          </motion.div>
        ))}
      </div>
    </motion.div>
  );
}

export function LandingSections({
  hasSession,
  onProtectedNav,
}: LandingSectionsProps) {
  const router = useRouter();
  const prefersReduced = useReducedMotion();
  const [activeJobIdx, setActiveJobIdx] = useState(0);
  const [activeStageIdx, setActiveStageIdx] = useState(0);
  const [activeHowIdx, setActiveHowIdx] = useState(0);
  const trackerRef = useRef<HTMLElement>(null);
  const { scrollYProgress: trackerScroll } = useScroll({
    target: trackerRef,
    offset: ["start start", "end end"],
  });
  const virtualStage = useMotionValue(-1.4);
  const smoothStage = useSpring(virtualStage, {
    stiffness: 120,
    damping: 24,
    mass: 0.4,
  });

  useMotionValueEvent(trackerScroll, "change", (latest) => {
    if (prefersReduced) return;
    const virtual = -1.4 + latest * (KANBAN_PREVIEW.length + 0.4);
    virtualStage.set(virtual);
    const clamped = Math.min(
      KANBAN_PREVIEW.length - 1,
      Math.max(0, Math.round(virtual))
    );
    setActiveStageIdx((prev) => (prev === clamped ? prev : clamped));
  });

  const previewJobs = [
    {
      title: "Staff Backend Engineer (Python / FastAPI)",
      company: "DataPulse",
      location: "Remote â€¢ Full-time",
      salary: "$145k â€“ $180k",
      exp: "5+ yrs",
      match: 94,
      skills: ["Python", "FastAPI", "PostgreSQL", "Redis"],
      why: "Strong overlap in async Python APIs and PostgreSQL vector search.",
    },
    {
      title: "Senior Frontend Engineer (Next.js)",
      company: "Veloce Cloud",
      location: "San Francisco / Hybrid",
      salary: "$140k â€“ $170k",
      exp: "4+ yrs",
      match: 86,
      skills: ["React", "TypeScript", "Next.js", "Tailwind CSS"],
      why: "Matches React/TypeScript core; minor gap in GraphQL caching.",
    },
  ];
  const activeJob = previewJobs[activeJobIdx];

  return (
    <>
      {/* Our Services: Centered Intro + Sticky Stacking 3D Cards */}
      <section id="services" className="py-20 sm:py-28 bg-black">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 space-y-16">
          <motion.div
            initial="hidden"
            whileInView="visible"
            viewport={{ once: false, amount: 0.15 }}
            className="text-center max-w-4xl mx-auto"
          >
            <h2 className="text-2xl sm:text-3xl lg:text-4xl font-extrabold tracking-tight text-white leading-[1.35]">
              {[
                { text: "Get personalized job matches,", accent: false, dir: "left" },
                { text: "create tailored resumes,", accent: false, dir: "left" },
                { text: "simplify applications,", accent: false, dir: "right" },
                { text: "connect with professionals,", accent: false, dir: "right" },
                { text: "all in less than 5min.", accent: true, dir: "up" },
              ].map((line, i) => {
                const hiddenVariant = prefersReduced
                  ? { opacity: 1, x: 0, y: 0 }
                  : line.dir === "left"
                    ? { opacity: 0, x: -80 }
                    : line.dir === "right"
                      ? { opacity: 0, x: 80 }
                      : { opacity: 0, y: "100%" };

                return (
                  <span key={line.text} className="block overflow-hidden">
                    <motion.span
                      variants={{
                        hidden: hiddenVariant,
                        visible: {
                          opacity: 1,
                          x: 0,
                          y: "0%",
                          transition: {
                            duration: 1.1,
                            delay: i * 0.14,
                            ease: [0.16, 1, 0.3, 1],
                          },
                        },
                      }}
                      className={`block ${line.accent ? "text-brand-indigo" : ""}`}
                    >
                      {line.text}
                    </motion.span>
                  </span>
                );
              })}
            </h2>
          </motion.div>

          <div className="space-y-10 pb-10">
            {[
              {
                num: "01",
                title: "Find Jobs That Truly Match Your Profile",
                desc: "Discover opportunities aligned with your skills, experience, and career goals. Get AI-powered job match scores and understand why each role is right for you.",
                cta: "Discover My Matches",
                img: "/images/bookshelf/book-1.jpg",
                bg: "bg-indigo-950 text-white border-indigo-800/70",
                btn: "bg-white text-indigo-950 hover:bg-indigo-100",
                watermark: "text-white/5",
              },
              {
                num: "02",
                title: "Build a Resume Tailored to Specific Role",
                desc: "Create a professional, ATS-friendly resume with AI-powered recommendations that highlight your relevant skills, experience, and achievements for your target job.",
                cta: "Optimize My Resume",
                img: "/images/bookshelf/book-2.jpg",
                bg: "bg-[#E8DFAD] text-[#163020] border-[#d6cb92]",
                btn: "bg-[#163020] text-white hover:bg-[#1f422d]",
                watermark: "text-[#163020]/10",
              },
              {
                num: "03",
                title: "Build Connections That Open Doors",
                desc: "Create personalized referral messages, connect with recruiters and industry professionals, and manage your follow-ups with AI-powered outreach.",
                cta: "Get Connected",
                img: "/images/bookshelf/book-3.jpg",
                bg: "bg-indigo-600 text-white border-indigo-400/60",
                btn: "bg-neutral-950 text-white hover:bg-neutral-800",
                watermark: "text-white/10",
              },
              {
                num: "04",
                title: "Prepare Smarter. Interview with Confidence.",
                desc: "Practice personalized mock interviews and skill assessments based on your resume and target job description. Identify skill gaps, improve your knowledge, and prepare for your next interview with AI-powered guidance.",
                cta: "Start Preparing",
                img: "/images/bookshelf/book-4.jpg",
                bg: "bg-[#512D53] text-white border-[#6a3c6d]",
                btn: "bg-white text-[#512D53] hover:bg-slate-100",
                watermark: "text-white/10",
              },
            ].map((card, idx) => (
              <div
                key={card.num}
                className="sticky"
                style={{ top: `${88 + idx * 18}px`, zIndex: idx + 1 }}
              >
                <motion.div
                  initial={
                    prefersReduced
                      ? { opacity: 1 }
                      : {
                          opacity: 0.92,
                          y: 32,
                          rotateZ: idx % 2 === 0 ? -2 : 2,
                        }
                  }
                  whileInView={{ opacity: 1, y: 0, rotateZ: 0 }}
                  viewport={{ once: false, amount: 0.35 }}
                  transition={{ type: "spring", stiffness: 160, damping: 22 }}
                  className={`relative overflow-hidden rounded-3xl border shadow-[0_28px_60px_-15px_rgba(0,0,0,0.45)] p-7 sm:p-10 lg:p-12 grid grid-cols-1 lg:grid-cols-12 gap-8 items-center ${card.bg}`}
                >
                  <span
                    aria-hidden="true"
                    className={`pointer-events-none select-none absolute -bottom-6 right-6 text-[120px] sm:text-[170px] font-black leading-none ${card.watermark}`}
                  >
                    {card.num}
                  </span>

                  <div className="relative z-10 lg:col-span-6 space-y-5">
                    <span className="inline-block font-mono text-xs font-bold tracking-widest opacity-75">
                      SERVICE {card.num}
                    </span>
                    <h3 className="text-2xl sm:text-3xl font-extrabold tracking-tight leading-tight">
                      {card.title}
                    </h3>
                    <p className="text-sm sm:text-base opacity-85 leading-relaxed">
                      {card.desc}
                    </p>
                    <div className="hidden lg:block pt-1">
                      <button
                        type="button"
                        onClick={() => router.push("/login")}
                        className="group/btn relative overflow-hidden inline-flex items-center gap-3 p-1.5 pr-5 rounded-2xl bg-neutral-950 text-white text-sm font-semibold shadow-sm cursor-pointer"
                      >
                        <span className="absolute left-1.5 top-1.5 bottom-1.5 w-9 rounded-xl bg-[#C8F135] transition-all duration-500 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover/btn:w-[calc(100%-0.75rem)]" />
                        <span className="relative z-10 w-9 h-9 flex items-center justify-center shrink-0 text-neutral-950 transition-opacity duration-200 group-hover/btn:opacity-0">
                          <svg width="14" height="16" viewBox="0 0 14 16" fill="currentColor" aria-hidden="true">
                            <rect x="2" y="1" width="2" height="2" />
                            <rect x="4" y="3" width="2" height="2" />
                            <rect x="6" y="5" width="2" height="2" />
                            <rect x="8" y="7" width="2" height="2" />
                            <rect x="6" y="9" width="2" height="2" />
                            <rect x="4" y="11" width="2" height="2" />
                            <rect x="2" y="13" width="2" height="2" />
                          </svg>
                        </span>
                        <span className="relative z-10 transition-opacity duration-200 group-hover/btn:opacity-0">
                          {card.cta}
                        </span>
                        <span
                          aria-hidden="true"
                          className="pointer-events-none absolute inset-0 z-10 flex items-center justify-evenly px-4 text-neutral-950 opacity-0 transition-opacity duration-300 delay-100 group-hover/btn:opacity-100"
                        >
                          {[0, 1, 2, 3, 4].map((cIdx) => (
                            <svg
                              key={cIdx}
                              width="14"
                              height="16"
                              viewBox="0 0 14 16"
                              fill="currentColor"
                              className="animate-pulse"
                              style={{ animationDelay: `${cIdx * 120}ms` }}
                            >
                              <rect x="2" y="1" width="2" height="2" />
                              <rect x="4" y="3" width="2" height="2" />
                              <rect x="6" y="5" width="2" height="2" />
                              <rect x="8" y="7" width="2" height="2" />
                              <rect x="6" y="9" width="2" height="2" />
                              <rect x="4" y="11" width="2" height="2" />
                              <rect x="2" y="13" width="2" height="2" />
                            </svg>
                          ))}
                        </span>
                      </button>
                    </div>
                  </div>

                  <div className="relative z-10 lg:col-span-6">
                    <Tilt3DCard className="rounded-2xl overflow-hidden shadow-2xl border border-white/15 bg-white">
                      <img
                        src={card.img}
                        alt={card.title}
                        className="w-full h-auto block object-cover"
                      />
                    </Tilt3DCard>
                  </div>

                  <div className="relative z-10 lg:hidden pt-1">
                    <button
                      type="button"
                      onClick={() => router.push("/login")}
                      className="group/btn relative overflow-hidden inline-flex items-center gap-3 p-1.5 pr-5 rounded-2xl bg-neutral-950 text-white text-sm font-semibold shadow-sm cursor-pointer"
                    >
                      <span className="absolute left-1.5 top-1.5 bottom-1.5 w-9 rounded-xl bg-[#C8F135] transition-all duration-500 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover/btn:w-[calc(100%-0.75rem)]" />
                      <span className="relative z-10 w-9 h-9 flex items-center justify-center shrink-0 text-neutral-950 transition-opacity duration-200 group-hover/btn:opacity-0">
                        <svg width="14" height="16" viewBox="0 0 14 16" fill="currentColor" aria-hidden="true">
                          <rect x="2" y="1" width="2" height="2" />
                          <rect x="4" y="3" width="2" height="2" />
                          <rect x="6" y="5" width="2" height="2" />
                          <rect x="8" y="7" width="2" height="2" />
                          <rect x="6" y="9" width="2" height="2" />
                          <rect x="4" y="11" width="2" height="2" />
                          <rect x="2" y="13" width="2" height="2" />
                        </svg>
                      </span>
                      <span className="relative z-10 transition-opacity duration-200 group-hover/btn:opacity-0">
                        {card.cta}
                      </span>
                    </button>
                  </div>
                </motion.div>
              </div>
            ))}
          </div>
        </div>
      </section>

      <WhyJob360Section />

      <ChaosToClaritySection />

      <PromoShowcaseSection />

      {/* F. Smart Job Application Tracking Section */}
      <section
        ref={trackerRef}
        className="relative h-[105vh] lg:h-[220vh] bg-[#111113] text-white"
        style={{
          backgroundImage:
            "radial-gradient(rgba(255,255,255,0.16) 1px, transparent 1px)",
          backgroundSize: "24px 24px",
        }}
      >
        <div className="sticky top-0 h-[52vh] lg:h-screen overflow-hidden flex flex-col justify-between max-w-7xl mx-auto px-4 sm:px-6 py-6 sm:py-8 lg:py-12">
          {/* Top Bar */}
          <div className="relative z-20 flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-widest text-slate-400">
              Application Tracker
            </span>
            <div className="text-xs font-mono font-semibold text-slate-400 tabular-nums">
              {String(activeStageIdx + 1).padStart(2, "0")} /{" "}
              {String(KANBAN_PREVIEW.length).padStart(2, "0")}
            </div>
          </div>

          {/* Centered Background Heading */}
          <div className="pointer-events-none absolute inset-0 z-0 flex items-center justify-center px-4 sm:px-6">
            <h2 className="max-w-4xl text-center text-2xl sm:text-3xl lg:text-4xl font-extrabold tracking-tight text-white leading-snug">
              Discover, save, and track your job applications in one place,{" "}
              <span className="text-indigo-400">
                with a simple and organized view of every stage
              </span>{" "}
              - from finding your next opportunity to receiving a job offer.
            </h2>
          </div>

          {/* 3D Perspective Carousel Floating in Front */}
          <div
            className="relative z-10 flex-1 flex items-center justify-center"
            style={{ perspective: 1400 }}
          >
            {KANBAN_PREVIEW.map((col, idx) => (
              <TrackerStageCard
                key={col.stage}
                col={col}
                idx={idx}
                smoothStage={smoothStage}
                prefersReduced={Boolean(prefersReduced)}
                isActive={idx === activeStageIdx}
                onSelect={() => {
                  setActiveStageIdx(idx);
                  virtualStage.set(idx);
                }}
              />
            ))}
          </div>

          {/* Bottom Carousel Controls */}
          <div className="relative z-20 flex items-center justify-between pt-2">
            <div className="text-sm font-semibold text-white">
              Step {String(activeStageIdx + 1).padStart(2, "0")}{" "}
              {KANBAN_PREVIEW[activeStageIdx].stage}
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                aria-label="Previous stage"
                onClick={() => {
                  const next =
                    (activeStageIdx - 1 + KANBAN_PREVIEW.length) %
                    KANBAN_PREVIEW.length;
                  setActiveStageIdx(next);
                  virtualStage.set(next);
                }}
                className="w-10 h-10 rounded-full border border-slate-200 bg-white text-brand-slate flex items-center justify-center hover:bg-neutral-950 hover:text-white hover:border-neutral-950 transition cursor-pointer shadow-2xs"
              >
                <ArrowLeft className="w-4 h-4" />
              </button>
              <button
                type="button"
                aria-label="Next stage"
                onClick={() => {
                  const next = (activeStageIdx + 1) % KANBAN_PREVIEW.length;
                  setActiveStageIdx(next);
                  virtualStage.set(next);
                }}
                className="w-10 h-10 rounded-full border border-slate-200 bg-white text-brand-slate flex items-center justify-center hover:bg-neutral-950 hover:text-white hover:border-neutral-950 transition cursor-pointer shadow-2xs"
              >
                <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>
      </section>
      <DitherTransition toColor="#E2E8F0" className="rotate-180" />

      <JourneyPathSection />

      {/* G. Features Showcase */}
      <DitherTransition toColor="#111113" />
      <HowItWorksShowcase
        id="features"
        label="Features"
        steps={FEATURES.map((f, i) => ({
          step: String(i + 1).padStart(2, "0"),
          title: f.title,
          desc: f.desc,
          cta: f.cta,
          href: f.href,
        }))}
        onStepAction={onProtectedNav}
      />
      <DitherTransition toColor="#111113" className="rotate-180" />

      {/* Pricing Section */}
      <section id="pricing" className="py-20 sm:py-24 bg-black">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 space-y-12">
          <FadeIn className="max-w-6xl mx-auto flex flex-col md:flex-row md:items-end justify-between gap-6">
            <h2 className="text-3xl sm:text-4xl font-extrabold tracking-tight leading-[1.08]">
              <span className="block text-white">Choose.</span>
              <span className="block text-slate-400">Your pricing.</span>
            </h2>
            <p className="text-xs sm:text-sm text-slate-400 max-w-md md:pb-1 md:mr-16">
              Transparent pricing. Choose a plan that matches your goals, with
              the flexibility to find what works best for you.
            </p>
          </FadeIn>

          <StaggerContainer className="grid grid-cols-1 md:grid-cols-3 gap-6 max-w-5xl mx-auto">
            {PRICING_TIERS.map((tier, idx) => {
              const isLast = idx === PRICING_TIERS.length - 1;
              return (
              <StaggerItem key={tier.name} className="h-full">
                <SpringTiltCard
                  className={`h-full p-7 rounded-3xl border flex flex-col justify-between space-y-6 ${
                    tier.highlighted
                      ? "bg-neutral-950 text-white border-neutral-800 shadow-saas-lg"
                      : isLast
                        ? "bg-gradient-to-br from-blue-600 via-blue-700 to-indigo-800 text-white border-blue-500/40 shadow-saas-lg"
                        : "bg-gradient-to-br from-neutral-500 via-neutral-600 to-neutral-700 text-white border-neutral-500/40 shadow-saas-lg"
                  }`}
                >
                <div className="space-y-4">
                  <div className="flex items-center justify-between">
                    <h3 className="text-lg font-bold">{tier.name}</h3>
                    {tier.highlighted && (
                      <span className="px-2.5 py-0.5 rounded-full bg-brand-indigo text-white text-[11px] font-semibold">
                        Most Popular
                      </span>
                    )}
                  </div>
                  <div className="flex items-baseline gap-1.5">
                    <OdometerNumber
                      value={tier.price}
                      className="text-3xl font-extrabold tabular-nums"
                    />
                    <span
                      className={`text-xs ${
                        tier.highlighted
                          ? "text-slate-300"
                          : isLast
                            ? "text-blue-100"
                            : "text-neutral-200"
                      }`}
                    >
                      {tier.period}
                    </span>
                  </div>
                  <p
                    className={`text-xs leading-relaxed ${
                      tier.highlighted
                        ? "text-slate-300"
                        : isLast
                          ? "text-blue-100"
                          : "text-neutral-200"
                    }`}
                  >
                    {tier.desc}
                  </p>
                  <ul className="space-y-2.5 pt-2">
                    {tier.features.map((f) => (
                      <li key={f} className="flex items-center gap-2 text-xs">
                        <span
                          className={`w-4 h-4 rounded-full flex items-center justify-center shrink-0 ${
                            tier.highlighted
                              ? "bg-neutral-950 text-white border border-white/25"
                              : isLast
                                ? "bg-blue-700 text-white border border-white/25"
                                : "bg-neutral-600 text-white border border-white/25"
                          }`}
                          aria-hidden="true"
                        >
                          <svg
                            viewBox="0 0 12 12"
                            fill="none"
                            className="w-2.5 h-2.5"
                            stroke="currentColor"
                            strokeWidth="2.2"
                            strokeLinecap="round"
                            strokeLinejoin="round"
                          >
                            <path d="M2.5 6.2 4.8 8.5 9.5 3.5" />
                          </svg>
                        </span>
                        <span>{f}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <button
                  onClick={() =>
                    hasSession
                      ? router.push("/billing")
                      : router.push("/register")
                  }
                  className={`group relative overflow-hidden w-full py-2 pl-5 pr-2 rounded-full text-sm font-semibold flex items-center justify-between border transition-colors duration-300 cursor-pointer ${
                    tier.highlighted
                      ? "bg-neutral-900 text-white border-white/20 hover:border-blue-500"
                      : isLast
                        ? "bg-blue-800/80 text-white border-white/25 hover:border-white"
                        : "bg-neutral-700/80 text-white border-white/20 hover:border-black"
                  }`}
                >
                  <span
                    aria-hidden="true"
                    className={`absolute inset-0 origin-right scale-x-0 group-hover:scale-x-100 transition-transform duration-300 ease-out rounded-full ${
                      tier.highlighted
                        ? "bg-blue-600"
                        : isLast
                          ? "bg-white"
                          : "bg-black"
                    }`}
                  />
                  <span
                    className={`relative z-10 transition-colors duration-300 ${
                      isLast ? "group-hover:text-blue-700" : "group-hover:text-white"
                    }`}
                  >
                    {tier.cta}
                  </span>
                  <span
                    className={`relative z-10 w-8 h-8 rounded-full flex items-center justify-center transition-transform duration-300 group-hover:translate-x-0.5 ${
                      tier.highlighted
                        ? "bg-blue-600 text-white"
                        : isLast
                          ? "bg-white text-blue-700"
                          : "bg-black text-white"
                    }`}
                    aria-hidden="true"
                  >
                    <ArrowRight className="w-4 h-4" />
                  </span>
                </button>
                </SpringTiltCard>
              </StaggerItem>
              );
            })}
          </StaggerContainer>
        </div>
      </section>
      <DitherTransition toColor="#E2E8F0" className="rotate-180" />
    </>
  );
}

export function LandingFooter({
  onProtectedNav,
}: {
  onProtectedNav: (targetPath: string) => void;
}) {
  return (
    <footer className="bg-black text-white border-t border-white/10 pt-16 pb-10">
      <div className="max-w-7xl mx-auto px-4 sm:px-6">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-10 pb-12">
          {/* Brand Column */}
          <div className="lg:col-span-5 space-y-4">
            <Link href="/" className="inline-flex items-center gap-2.5">
              <span className="w-8 h-8 rounded-lg bg-brand-indigo text-white flex items-center justify-center font-black text-sm shadow-sm">
                J
              </span>
              <span className="text-lg font-extrabold tracking-tight text-white">
                Job<span className="text-indigo-400">360</span>
              </span>
            </Link>
            <p className="text-xs sm:text-sm text-slate-400 max-w-sm leading-relaxed">
              AI-powered job matching, tailored resumes, and interview prep — all
              in one place.
            </p>
            <div className="flex items-center gap-3 pt-1">
              <a
                href="https://linkedin.com"
                target="_blank"
                rel="noreferrer"
                aria-label="Job360 on LinkedIn"
                className="w-8 h-8 rounded-lg border border-white/10 bg-white/5 text-slate-400 hover:text-white hover:border-white/25 flex items-center justify-center transition-colors"
              >
                <svg className="w-4 h-4 fill-current" viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M19 3a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h14m-.5 15.5v-5.3a3.26 3.26 0 0 0-3.26-3.26c-.85 0-1.84.52-2.28 1.3v-1.11h-2.79v8.37h2.79v-4.93c0-.77.62-1.4 1.39-1.4a1.4 1.4 0 0 1 1.4 1.4v4.93h2.75M6.88 8.56a1.68 1.68 0 0 0 1.68-1.68c0-.93-.75-1.69-1.68-1.69a1.69 1.69 0 0 0-1.69 1.69c0 .93.76 1.68 1.69 1.68m1.39 9.94v-8.37H5.5v8.37h2.77z" />
                </svg>
              </a>
              <a
                href="https://github.com"
                target="_blank"
                rel="noreferrer"
                aria-label="Job360 on GitHub"
                className="w-8 h-8 rounded-lg border border-white/10 bg-white/5 text-slate-400 hover:text-white hover:border-white/25 flex items-center justify-center transition-colors"
              >
                <svg className="w-4 h-4 fill-current" viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M12 2A10 10 0 0 0 2 12c0 4.42 2.87 8.17 6.84 9.5.5.08.66-.23.66-.5v-1.69c-2.77.6-3.36-1.34-3.36-1.34-.46-1.16-1.11-1.47-1.11-1.47-.91-.62.07-.6.07-.6 1 .07 1.53 1.03 1.53 1.03.87 1.52 2.34 1.07 2.91.83.09-.65.35-1.09.63-1.34-2.22-.25-4.55-1.11-4.55-4.92 0-1.11.38-2 1.03-2.71-.1-.25-.45-1.29.1-2.64 0 0 .84-.27 2.75 1.02.79-.22 1.65-.33 2.5-.33.85 0 1.71.11 2.5.33 1.91-1.29 2.75-1.02 2.75-1.02.55 1.35.2 2.39.1 2.64.65.71 1.03 1.6 1.03 2.71 0 3.82-2.34 4.66-4.57 4.91.36.31.69.92.69 1.85V21c0 .27.16.59.67.5C19.14 20.16 22 16.42 22 12A10 10 0 0 0 12 2z" />
                </svg>
              </a>
              <a
                href="https://x.com"
                target="_blank"
                rel="noreferrer"
                aria-label="Job360 on X"
                className="w-8 h-8 rounded-lg border border-white/10 bg-white/5 text-slate-400 hover:text-white hover:border-white/25 flex items-center justify-center transition-colors"
              >
                <svg className="w-3.5 h-3.5 fill-current" viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z" />
                </svg>
              </a>
            </div>
          </div>

          {/* Product Column */}
          <div className="lg:col-span-2 space-y-3">
            <p className="text-xs font-bold uppercase tracking-wider text-white">
              Product
            </p>
            <ul className="space-y-2.5 text-xs text-slate-400">
              <li>
                <a href="#services" className="hover:text-white transition-colors">
                  Services
                </a>
              </li>
              <li>
                <a href="#preview" className="hover:text-white transition-colors">
                  Preview
                </a>
              </li>
              <li>
                <a href="#features" className="hover:text-white transition-colors">
                  Features
                </a>
              </li>
              <li>
                <a href="#how-it-works" className="hover:text-white transition-colors">
                  How It Works
                </a>
              </li>
              <li>
                <a href="#pricing" className="hover:text-white transition-colors">
                  Pricing
                </a>
              </li>
            </ul>
          </div>

          {/* Platform Column */}
          <div className="lg:col-span-3 space-y-3">
            <p className="text-xs font-bold uppercase tracking-wider text-white">
              Platform
            </p>
            <ul className="space-y-2.5 text-xs text-slate-400">
              <li>
                <button
                  type="button"
                  onClick={() => onProtectedNav("/explore")}
                  className="hover:text-white transition-colors cursor-pointer"
                >
                  Explore Jobs
                </button>
              </li>
              <li>
                <Link href="/register" className="hover:text-white transition-colors">
                  Resume Customizer
                </Link>
              </li>
              <li>
                <Link href="/register" className="hover:text-white transition-colors">
                  Mock Interviews
                </Link>
              </li>
              <li>
                <button
                  type="button"
                  onClick={() => onProtectedNav("/billing")}
                  className="hover:text-white transition-colors cursor-pointer"
                >
                  Billing Portal
                </button>
              </li>
            </ul>
          </div>

          {/* Company & Legal Column */}
          <div className="lg:col-span-2 space-y-3">
            <p className="text-xs font-bold uppercase tracking-wider text-white">
              Company &amp; Legal
            </p>
            <ul className="space-y-2.5 text-xs text-slate-400">
              <li>
                <a href="#top" className="hover:text-white transition-colors">
                  About
                </a>
              </li>
              <li>
                <a href="#pricing" className="hover:text-white transition-colors">
                  Privacy Policy
                </a>
              </li>
              <li>
                <a href="#pricing" className="hover:text-white transition-colors">
                  Terms of Service
                </a>
              </li>
              <li>
                <Link href="/register" className="hover:text-white transition-colors">
                  Contact
                </Link>
              </li>
            </ul>
          </div>
        </div>

        {/* Bottom Bar */}
        <div className="border-t border-white/10 pt-6 flex flex-col sm:flex-row items-center justify-between gap-4 text-xs text-slate-400">
          <p>© 2026 Job360. All rights reserved.</p>
          <div className="inline-flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-emerald-400" />
            <span>All systems operational</span>
          </div>
        </div>
      </div>
    </footer>
  );
}
