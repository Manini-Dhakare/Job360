"use client";

import React, { useState } from "react";
import { motion } from "framer-motion";
import { ArrowRight, MapPin, Search } from "lucide-react";

interface UnderstandPreviewSectionProps {
  onProtectedNav: (path: string) => void;
}

export function UnderstandPreviewSection({
  onProtectedNav,
}: UnderstandPreviewSectionProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [searchLocation, setSearchLocation] = useState("");

  const handleHeroSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const params = new URLSearchParams();
    if (searchQuery.trim()) params.set("query", searchQuery.trim());
    if (searchLocation.trim()) params.set("location", searchLocation.trim());
    const qs = params.toString();
    onProtectedNav(qs ? `/explore?${qs}` : "/explore");
  };

  return (
    <section
      id="understand-preview"
      className="relative scroll-mt-16 min-h-[calc(100vh-4rem)] bg-black flex flex-col justify-center py-10 sm:py-14 px-4 sm:px-6 border-t border-white/10"
    >
      <div className="max-w-3xl w-full mx-auto space-y-8">
        <div className="text-center -mt-4">
          <h2 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-white">
            See how Job360 matches you in seconds
          </h2>
        </div>

        <motion.div
          initial={{ opacity: 0, y: 24, scale: 0.98 }}
          whileInView={{ opacity: 1, y: 0, scale: 1 }}
          viewport={{ once: false, amount: 0.2 }}
          transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
          className="w-full space-y-3"
        >
          {/* Interactive Job Search Bar */}
          <form
            onSubmit={handleHeroSearch}
            className="p-2 rounded-2xl bg-white border border-slate-200/90 shadow-2xl flex flex-col sm:flex-row items-stretch sm:items-center gap-2"
          >
            <div className="flex-1 flex items-center gap-2.5 px-3 py-2">
              <Search className="w-4 h-4 text-slate-400 shrink-0" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Job title or skill (e.g. React, Python)"
                className="w-full text-sm text-brand-slate placeholder:text-slate-400 focus:outline-none bg-transparent"
              />
            </div>
            <div className="hidden sm:block w-px h-7 bg-slate-200" />
            <div className="flex items-center gap-2 px-3 py-2 sm:w-44">
              <MapPin className="w-4 h-4 text-slate-400 shrink-0" />
              <input
                type="text"
                value={searchLocation}
                onChange={(e) => setSearchLocation(e.target.value)}
                placeholder="Location / Remote"
                className="w-full text-sm text-brand-slate placeholder:text-slate-400 focus:outline-none bg-transparent"
              />
            </div>
            <button
              type="submit"
              className="px-4 py-2.5 rounded-xl bg-brand-indigo hover:bg-indigo-700 text-white text-sm font-semibold transition inline-flex items-center justify-center gap-1.5 shrink-0 cursor-pointer"
            >
              Search
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>

          <div style={{ perspective: 1200 }}>
            <div className="rounded-3xl bg-white border border-slate-200/90 shadow-2xl p-5 sm:p-6 space-y-4 transition-transform duration-300 hover:[transform:rotateX(1.5deg)_rotateY(-1.5deg)]">
              <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-rose-400" />
                  <span className="w-2.5 h-2.5 rounded-full bg-amber-400" />
                  <span className="w-2.5 h-2.5 rounded-full bg-emerald-400" />
                  <span className="ml-2 text-xs font-semibold text-slate-500">
                    Illustrative Workspace Preview
                  </span>
                </div>
                <span className="px-2.5 py-0.5 rounded-full bg-indigo-50 text-brand-indigo text-[11px] font-semibold border border-indigo-100">
                  AI Match Analysis
                </span>
              </div>

              {/* Mock Recommended Job Card */}
              <div className="p-4 rounded-2xl border border-indigo-200/80 bg-indigo-50/30 space-y-3">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="text-sm font-bold text-brand-slate">
                      Senior Full-Stack Engineer
                    </p>
                    <p className="text-xs text-brand-muted mt-0.5">
                      CloudScale Labs &bull; Remote &bull; Full-time
                    </p>
                  </div>
                  <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs font-bold tabular-nums shrink-0">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                    92% Match
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-2 text-center">
                  <div className="p-2 rounded-xl bg-white border border-slate-200/80">
                    <p className="text-[10px] text-brand-muted font-medium">
                      Job Match
                    </p>
                    <p className="text-sm font-extrabold text-emerald-600 tabular-nums">
                      92%
                    </p>
                  </div>
                  <div className="p-2 rounded-xl bg-white border border-slate-200/80">
                    <p className="text-[10px] text-brand-muted font-medium">
                      ATS Score
                    </p>
                    <p className="text-sm font-extrabold text-amber-600 tabular-nums">
                      88%
                    </p>
                  </div>
                </div>
              </div>

              {/* Mock 2-Panel Skill Gap Preview */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200/70 space-y-2">
                  <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                    Verified on Resume
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {["TypeScript", "Next.js", "Python", "PostgreSQL"].map(
                      (skill) => (
                        <span
                          key={skill}
                          className="px-2 py-0.5 rounded-md bg-emerald-50 text-emerald-700 border border-emerald-200 text-[11px] font-medium"
                        >
                          {skill}
                        </span>
                      )
                    )}
                  </div>
                </div>
                <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200/70 space-y-2">
                  <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                    Confirm Skill Gaps
                  </p>
                  <div className="space-y-1.5 text-xs text-slate-700">
                    <div className="flex items-center gap-2">
                      <span className="w-3.5 h-3.5 rounded bg-brand-indigo text-white flex items-center justify-center text-[10px]">
                        &#10003;
                      </span>
                      <span>Redis Caching</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="w-3.5 h-3.5 rounded border border-slate-300 bg-white" />
                      <span className="text-slate-500">Docker Compose</span>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </motion.div>
      </div>
    </section>
  );
}
