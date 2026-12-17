"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { motion } from "framer-motion";
import { ArrowRight, Menu, X } from "lucide-react";

interface LandingNavbarProps {
  hasSession: boolean;
}

const NAV_LINKS = [
  { href: "#top", label: "Home" },
  { href: "#services", label: "Services" },
  { href: "#preview", label: "Preview" },
  { href: "#how-it-works", label: "How It Works" },
  { href: "#features", label: "Features" },
  { href: "#pricing", label: "Pricing" },
];

export function LandingNavbar({ hasSession }: LandingNavbarProps) {
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [activeHref, setActiveHref] = useState<string>("#top");
  const [hoveredHref, setHoveredHref] = useState<string | null>(null);

  useEffect(() => {
    const ids = NAV_LINKS.map((l) => l.href.slice(1));
    const onScroll = () => {
      let current = "#top";
      for (const id of ids) {
        const el = document.getElementById(id);
        if (el && el.getBoundingClientRect().top <= 120) {
          current = `#${id}`;
        }
      }
      setActiveHref((prev) => (prev === current ? prev : current));
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const indicatorHref = hoveredHref ?? activeHref;
<<<<<<< HEAD
=======
  const lwdUrl = process.env.NEXT_PUBLIC_LWD_URL || "http://localhost:5173";
>>>>>>> 8feb77d146ce4091b1cca016e7e2fd9e0407058a

  return (
    <header className="w-full bg-black sticky top-0 z-40 overflow-hidden after:content-[''] after:pointer-events-none after:absolute after:inset-y-0 after:left-0 after:w-1/3 after:-translate-x-[180%] after:skew-x-[-22deg] after:bg-[linear-gradient(90deg,transparent_0%,rgba(255,255,255,0.06)_25%,rgba(226,232,240,0.22)_50%,rgba(255,255,255,0.06)_75%,transparent_100%)] hover:after:translate-x-[420%] hover:after:transition-transform hover:after:duration-[2500ms] hover:after:ease-[cubic-bezier(0.22,1,0.36,1)]">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
        <Link
          href="#top"
          onClick={(e) => {
            e.preventDefault();
            window.scrollTo({ top: 0, behavior: "smooth" });
          }}
          className="flex items-center gap-2 shrink-0"
        >
          <span className="w-8 h-8 rounded-lg bg-brand-indigo text-white flex items-center justify-center font-black text-sm shadow-sm">
            J
          </span>
          <span className="text-lg font-extrabold tracking-tight text-white">
            Job<span className="text-indigo-400">360</span>
          </span>
        </Link>

        <nav
          className="hidden lg:flex items-center justify-center gap-7 text-sm font-medium flex-1"
          onMouseLeave={() => setHoveredHref(null)}
        >
          {NAV_LINKS.map((item) => {
            const isHighlighted = indicatorHref === item.href;
            return (
              <a
                key={item.href}
                href={item.href}
                onClick={(e) => {
                  setActiveHref(item.href);
                  if (item.href === "#top") {
                    e.preventDefault();
                    window.scrollTo({ top: 0, behavior: "smooth" });
                  }
                }}
                onMouseEnter={() => setHoveredHref(item.href)}
                className={`group/link relative py-2 transition-colors duration-200 ${
                  hoveredHref !== null && hoveredHref !== item.href
                    ? "text-zinc-500"
                    : isHighlighted
                      ? "text-white font-semibold"
                      : "text-zinc-300 hover:text-white"
                }`}
              >
                <span className="relative block overflow-hidden leading-tight">
                  <span className="block transition-transform duration-300 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover/link:-translate-y-full">
                    {item.label}
                  </span>
                  <span
                    aria-hidden="true"
                    className="absolute inset-0 block translate-y-full transition-transform duration-300 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover/link:translate-y-0"
                  >
                    {item.label}
                  </span>
                </span>
                {isHighlighted && (
                  <motion.span
                    layoutId="navbar-glow-indicator"
                    transition={{ type: "spring", stiffness: 380, damping: 32 }}
                    className="absolute left-0 right-0 -bottom-0.5 h-[2.5px] rounded-full bg-gradient-to-r from-indigo-500 via-brand-indigo to-violet-500 shadow-[0_0_12px_rgba(79,70,229,0.65)]"
                  >
                    <span className="absolute inset-0 rounded-full bg-indigo-500/45 blur-[5px]" />
                  </motion.span>
                )}
              </a>
            );
          })}
        </nav>

        <div className="hidden md:flex items-center gap-3 shrink-0 ml-auto mr-3 lg:ml-0 lg:mr-0">
          {hasSession ? (
            <button
              onClick={() => router.push("/explore")}
              className="group relative overflow-hidden inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-brand-indigo text-white text-sm font-semibold border border-indigo-950 shadow-[0_4px_0_0_#312e81] hover:-translate-y-[1px] hover:shadow-[0_5px_0_0_#312e81] active:translate-y-[3px] active:shadow-[0_1px_0_0_#312e81] transition-all duration-150 cursor-pointer"
            >
              <span className="pointer-events-none absolute inset-y-0 left-5 w-4 -skew-x-12 bg-white/25" />
              <span className="pointer-events-none absolute inset-y-0 left-10 w-1.5 -skew-x-12 bg-white/20" />
              <span className="relative z-10 inline-flex items-center gap-2">
                Open Workspace
                <ArrowRight className="w-4 h-4" />
              </span>
            </button>
          ) : (
            <>
              <Link
                href="/login"
                className="group relative overflow-hidden inline-flex items-center px-4 py-2 rounded-lg bg-white text-brand-slate text-sm font-semibold border border-slate-800 shadow-[0_4px_0_0_#334155] hover:-translate-y-[1px] hover:shadow-[0_5px_0_0_#334155] active:translate-y-[3px] active:shadow-[0_1px_0_0_#334155] transition-all duration-150"
              >
                <span className="pointer-events-none absolute inset-y-0 left-3 w-3 -skew-x-12 bg-slate-200/70" />
                <span className="pointer-events-none absolute inset-y-0 left-7 w-1 -skew-x-12 bg-slate-200/50" />
                <span className="relative z-10">Log In</span>
              </Link>
              <Link
                href="/register"
                className="group relative overflow-hidden inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-brand-indigo text-white text-sm font-semibold border border-indigo-950 shadow-[0_4px_0_0_#312e81] hover:-translate-y-[1px] hover:shadow-[0_5px_0_0_#312e81] active:translate-y-[3px] active:shadow-[0_1px_0_0_#312e81] transition-all duration-150"
              >
                <span className="pointer-events-none absolute inset-y-0 left-5 w-4 -skew-x-12 bg-white/25" />
                <span className="pointer-events-none absolute inset-y-0 left-10 w-1.5 -skew-x-12 bg-white/20" />
                <span className="relative z-10 inline-flex items-center gap-1.5">
                  Get Started
                  <ArrowRight className="w-4 h-4" />
                </span>
              </Link>
            </>
          )}
        </div>

        <button
          type="button"
          onClick={() => setMobileOpen((v) => !v)}
          className="lg:hidden inline-flex items-center justify-center w-9 h-9 rounded-xl border border-slate-200 text-slate-600 hover:bg-slate-50 transition"
          aria-label={mobileOpen ? "Close menu" : "Open menu"}
        >
          {mobileOpen ? <X className="w-4 h-4" /> : <Menu className="w-4 h-4" />}
        </button>
      </div>

      {mobileOpen && (
        <div className="lg:hidden border-t border-slate-100 bg-white px-4 py-4 space-y-3 shadow-lg">
          <nav className="flex flex-col space-y-1">
            {NAV_LINKS.map((item) => (
              <a
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className="px-3 py-2 rounded-xl text-sm font-medium text-slate-700 hover:bg-indigo-50 hover:text-brand-indigo transition"
              >
                {item.label}
              </a>
            ))}
          </nav>
          <div className="pt-2 border-t border-slate-100 flex flex-col gap-2">
            <Link
              href="/login"
              onClick={() => setMobileOpen(false)}
              className="w-full text-center px-4 py-2.5 rounded-xl border border-slate-200 bg-white text-sm font-semibold text-brand-slate"
            >
              Student Login
            </Link>
            <a
              href={`${lwdUrl}/login`}
              onClick={() => setMobileOpen(false)}
              className="w-full text-center px-4 py-2.5 rounded-xl border border-slate-200 bg-white text-sm font-semibold text-brand-slate"
            >
              Employer Login
            </a>
            <Link
              href="/admin/login"
              onClick={() => setMobileOpen(false)}
              className="w-full text-center px-4 py-2.5 rounded-xl border border-slate-700 bg-slate-900 text-sm font-semibold text-slate-200"
            >
              Master Login
            </Link>
            {hasSession ? (
              <button
                onClick={() => {
                  setMobileOpen(false);
                  router.push("/explore");
                }}
                className="w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-brand-indigo text-white text-sm font-semibold"
              >
                Open Workspace
                <ArrowRight className="w-4 h-4" />
              </button>
            ) : (
              <Link
                href="/register"
                onClick={() => setMobileOpen(false)}
                className="w-full inline-flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-xl bg-brand-indigo text-white text-sm font-semibold"
              >
                Get Started Free
                <ArrowRight className="w-4 h-4" />
              </Link>
            )}
          </div>
        </div>
      )}
    </header>
  );
}
