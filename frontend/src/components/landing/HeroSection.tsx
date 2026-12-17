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
      className="relative lg:sticky lg:top-0 z-0 overflow-x-clip lg:min-h-[calc(100vh-4rem)] bg-black flex flex-col justify-start lg:justify-center pt-10 sm:pt-12 pb-4 lg:py-12"
    >
      <motion.div
        style={{ opacity: overlayOpacity }}
        className="pointer-events-none absolute inset-0 bg-black z-30"
      />
      <StarfieldBackground />
      <div className="absolute -top-24 left-1/2 -translate-x-1/2 w-[720px] h-[360px] rounded-full bg-indigo-500/10 blur-3xl pointer-events-none" />

      <div className="relative max-w-7xl w-full mx-auto px-4 sm:px-6 pt-4 pb-2 lg:py-0 lg:flex-1 flex flex-col justify-start lg:justify-center">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 lg:gap-10 items-center lg:flex-1">
          {/* Left Copy & CTAs */}
          <div className="lg:col-span-6 flex flex-col justify-center gap-4 sm:gap-6 text-left mt-0 lg:-mt-24">
            <h1 className="w-full lg:max-w-xl font-sans text-lg sm:text-3xl md:text-4xl lg:text-[32px] font-semibold tracking-[-0.02em] leading-[1.28] text-white antialiased">
              <span className="text-indigo-500">
                Find the right job faster with AI-powered job matching,
              </span>{" "}
              personalized resumes, interview preparation, and smarter career guidance — all in one place.
            </h1>
            {/* Primary & Secondary CTAs */}
            <div className="mt-1 sm:mt-6 flex items-center justify-start gap-2 sm:gap-3.5">
              <a
                href="#features"
                className="group relative overflow-hidden inline-flex items-center justify-center gap-1.5 sm:gap-4 pl-3 pr-1 py-1 sm:pl-5 sm:pr-2 sm:py-2 rounded-full bg-neutral-700/80 text-white border border-white/20 hover:border-black font-semibold text-[11px] sm:text-sm whitespace-nowrap transition-colors duration-300"
              >
                <span
                  aria-hidden="true"
                  className="absolute inset-0 origin-right scale-x-0 group-hover:scale-x-100 transition-transform duration-300 ease-out rounded-full bg-black"
                />
                <span className="relative z-10 transition-colors duration-300 group-hover:text-white">
                  Explore Features
                </span>
                <span className="relative z-10 w-6 h-6 sm:w-8 sm:h-8 rounded-full bg-black text-white flex items-center justify-center shrink-0 transition-transform duration-300 group-hover:translate-x-0.5">
                  <ArrowRight className="w-3 h-3 sm:w-4 sm:h-4" />
                </span>
              </a>
              <button
                type="button"
                onClick={scrollToPreview}
                className="group relative overflow-hidden inline-flex items-center justify-center gap-1.5 sm:gap-3 pl-3 pr-1 py-1 sm:pl-5 sm:pr-1.5 sm:py-1.5 rounded-full bg-brand-indigo text-white border-2 border-brand-indigo font-semibold text-[11px] sm:text-sm whitespace-nowrap transition-colors duration-300 shadow-md shadow-indigo-500/20 cursor-pointer"
              >
                <span
                  aria-hidden="true"
                  className="absolute inset-0 origin-right scale-x-0 group-hover:scale-x-100 transition-transform duration-300 ease-out rounded-full bg-white"
                />
                <span className="relative z-10 transition-colors duration-300 group-hover:text-brand-indigo">
                  Understand Preview
                </span>
                <span className="relative z-10 w-6 h-6 sm:w-9 sm:h-9 rounded-full bg-white text-brand-indigo flex items-center justify-center shrink-0 transition-transform duration-300 group-hover:translate-x-0.5">
                  <ArrowRight className="w-3 h-3 sm:w-4 sm:h-4" />
                </span>
              </button>
            </div>
          </div>

          {/* Right: Interactive 3D Solar System */}
          <div className="lg:col-span-6 relative space-y-2 sm:space-y-5 -mt-2 lg:mt-0">
            <div className="relative min-h-[280px] sm:min-h-[420px] lg:min-h-[360px] w-full flex items-center justify-center overflow-hidden">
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
