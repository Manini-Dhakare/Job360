"use client";

import React from "react";
import { motion, useScroll, useTransform } from "framer-motion";
import { SolarSystem3D } from "@/components/ui/SolarSystem3D";
import { StarfieldBackground } from "@/components/ui/StarfieldBackground";
import { ArrowRight } from "lucide-react";

interface HeroSectionProps {
  hasSession: boolean;
  onProtectedNav: (path: string) => void;
}

export function HeroSection({ hasSession, onProtectedNav }: HeroSectionProps) {
  const { scrollY } = useScroll();
  const overlayOpacity = useTransform(scrollY, [0, 600], [0, 0.75]);

  const scrollToPreview = () => {
    document
      .getElementById("preview")
      ?.scrollIntoView({ behavior: "smooth" });
  };

  return (
    <section
      id="top"
      className="sticky top-0 z-0 overflow-x-clip min-h-[calc(100vh-4rem)] bg-black flex flex-col justify-center py-10 sm:py-12"
    >
      <motion.div
        style={{ opacity: overlayOpacity }}
        className="pointer-events-none absolute inset-0 bg-black z-30"
      />
      <StarfieldBackground />
      <div className="absolute -top-24 left-1/2 -translate-x-1/2 w-[720px] h-[360px] rounded-full bg-indigo-500/10 blur-3xl pointer-events-none" />

      <div className="relative max-w-7xl w-full mx-auto px-4 sm:px-6 flex-1 flex flex-col justify-center">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-10 items-center flex-1">
          {/* Left Copy & CTAs */}
          <div className="lg:col-span-6 flex flex-col justify-center gap-6 text-center lg:text-left -mt-16 sm:-mt-24">
            <h1 className="max-w-xl mx-auto lg:mx-0 font-sans text-xl sm:text-2xl lg:text-[32px] font-semibold tracking-[-0.02em] leading-[1.28] text-white antialiased">
              <span className="text-indigo-500">
                Find the right job faster with AI-powered job matching,
              </span>{" "}
              personalized resumes, interview preparation, and smarter career guidance — all in one place.
            </h1>
            {/* Primary & Secondary CTAs */}
            <div className="mt-4 sm:mt-6 flex flex-wrap items-center justify-center lg:justify-start gap-3.5">
              <a
                href="#features"
                className="group relative overflow-hidden inline-flex items-center gap-4 pl-5 pr-2 py-2 rounded-full bg-neutral-700/80 text-white border border-white/20 hover:border-black font-semibold text-sm transition-colors duration-300"
              >
                <span
                  aria-hidden="true"
                  className="absolute inset-0 origin-right scale-x-0 group-hover:scale-x-100 transition-transform duration-300 ease-out rounded-full bg-black"
                />
                <span className="relative z-10 transition-colors duration-300 group-hover:text-white">
                  Explore Features
                </span>
                <span className="relative z-10 w-8 h-8 rounded-full bg-black text-white flex items-center justify-center shrink-0 transition-transform duration-300 group-hover:translate-x-0.5">
                  <ArrowRight className="w-4 h-4" />
                </span>
              </a>
              <button
                type="button"
                onClick={scrollToPreview}
                className="group relative overflow-hidden inline-flex items-center gap-3 pl-5 pr-1.5 py-1.5 rounded-full bg-brand-indigo text-white border-2 border-brand-indigo font-semibold text-sm transition-colors duration-300 shadow-md shadow-indigo-500/20 cursor-pointer"
              >
                <span
                  aria-hidden="true"
                  className="absolute inset-0 origin-right scale-x-0 group-hover:scale-x-100 transition-transform duration-300 ease-out rounded-full bg-white"
                />
                <span className="relative z-10 transition-colors duration-300 group-hover:text-brand-indigo">
                  Understand Preview
                </span>
                <span className="relative z-10 w-9 h-9 rounded-full bg-white text-brand-indigo flex items-center justify-center shrink-0 transition-transform duration-300 group-hover:translate-x-0.5">
                  <ArrowRight className="w-4 h-4" />
                </span>
              </button>
            </div>
          </div>

          {/* Right: Interactive 3D Solar System */}
          <div className="lg:col-span-6 relative space-y-5">
            <div className="relative min-h-[360px] w-full flex items-center justify-center">
              <div className="w-full">
                <SolarSystem3D />
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
