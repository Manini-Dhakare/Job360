"use client";

import React, { useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { ScrollRevealText } from "@/components/ui/ScrollRevealText";

interface FaqItem {
  question: string;
  answer: string;
}

const FAQ_ITEMS: FaqItem[] = [
  {
    question: "How does the AI-powered job search function?",
    answer:
      "Start by selecting your target role, setting your preferences, and uploading your resume. The platform evaluates your skills, experience, seniority level, and industry background against open job criteria to surface relevant openings. Before applying, you can inspect the Match Score and breakdown of how well you align with each role. Keep in mind that a match score is a guide to help you gauge fit—it does not guarantee an interview or job offer.",
  },
  {
    question: "What sets an AI job finder apart from traditional keyword search?",
    answer:
      "Traditional keyword search only pulls up postings matching a specific title or phrase. An AI job finder goes further by analyzing your resume and preferences to recommend roles suited to your background. You can filter results by location, remote flexibility, employment type, and pay, and inspect the specific skills and experience driving each recommendation.",
  },
  {
    question: "How does this compare to conventional job platforms like LinkedIn?",
    answer:
      "Unlike LinkedIn or Indeed—where you're largely navigating the process on your own—this platform actively supports you throughout your search. Think of it as having a seasoned career coach guiding you toward your next role. Built-in automation streamlines each stage of your job hunt, saving hours of effort and adapting the workflow to your goals.",
  },
  {
    question: "Do you share user data or personal information?",
    answer:
      "No—your privacy is a top priority. We never share your personal details with third parties without your permission. Your data is used exclusively to power AI job recommendations, resume customization, and tailored features inside the platform.",
  },
  {
    question: "What does it cost to use the platform?",
    answer:
      "Yes, core access across the platform is free so every job seeker has a fair shot at stronger search results. Because certain compute-heavy features—such as resume tailoring—carry higher operating costs, they come with daily usage limits. If you need higher or continuous volume, an optional paid plan unlocks unlimited access.",
  },
  {
    question: "How are open roles sourced for the platform?",
    answer:
      "Most listings are pulled directly from the career pages of hundreds of thousands of employers, giving you broad access to open positions. We also bring together fresh postings from major job boards in one place so you don't have to bounce across dozens of sites. New listings are regularly screened to filter out fake or low-trust posts, keeping your search reliable.",
  },
  {
    question: "Which locations and work arrangements are supported?",
    answer:
      "Coverage is currently centered on the United States, with dedicated filters and options for remote work as well as H-1B visa sponsorship. We are steadily expanding into additional regions and will keep users posted as new markets open up.",
  },
  {
    question: "Need extra help or want to reach out?",
    answer:
      "Reach out anytime with questions, support requests, or feedback, and thank you for being part of the journey with us.",
  },
];

export function FaqSection() {
  const [openIndex, setOpenIndex] = useState<number | null>(0);
  const shouldReduceMotion = useReducedMotion();

  const toggleItem = (idx: number) => {
    setOpenIndex((prev) => (prev === idx ? null : idx));
  };

  return (
    <section
      id="faq"
      className="relative bg-black text-white py-20 sm:py-28 px-4 sm:px-6 overflow-hidden"
      style={{
        backgroundImage:
          "linear-gradient(180deg, #000000 0%, #070a08 50%, #000000 100%)",
      }}
    >
      {/* Subtle linear top divider */}
      <div className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-lime-400/30 to-transparent pointer-events-none" />

      <div className="max-w-4xl mx-auto">
        {/* Section Header */}
        <div className="text-center mb-12 sm:mb-16">
          <h2 className="text-3xl sm:text-4xl lg:text-[42px] font-bold tracking-tight leading-tight">
            <ScrollRevealText
              text="common questions, honest answers"
              highlightWords={["honest", "answers"]}
              highlightClassName="text-lime-400 font-bold"
            />
          </h2>
        </div>

        {/* 3D Accordion Stack */}
        <div className="space-y-4" style={{ perspective: "1100px" }}>
          {FAQ_ITEMS.map((item, idx) => {
            const isOpen = openIndex === idx;
            const panelId = `faq-panel-${idx}`;

            return (
              <motion.div
                key={item.question}
                whileHover={
                  shouldReduceMotion
                    ? undefined
                    : {
                        y: -2,
                        rotateX: 1.2,
                        transition: { type: "spring", stiffness: 320, damping: 24 },
                      }
                }
                className={`relative rounded-xl backdrop-blur-md transition-colors duration-300 ${
                  isOpen
                    ? "bg-zinc-900/85 border border-lime-400/50 shadow-[0_14px_38px_-12px_rgba(163,230,53,0.22),0_4px_16px_rgba(0,0,0,0.85)]"
                    : "bg-zinc-900/55 border border-white/10 hover:border-white/20 shadow-[0_8px_24px_-8px_rgba(0,0,0,0.8)]"
                }`}
                style={{ transformStyle: "preserve-3d" }}
              >
                {/* Thin animated lime-green accent line on expanded card */}
                {isOpen && (
                  <motion.div
                    layoutId="faq-active-accent"
                    transition={
                      shouldReduceMotion
                        ? { duration: 0 }
                        : { type: "spring", stiffness: 380, damping: 32 }
                    }
                    className="absolute left-0 top-3 bottom-3 w-[3px] bg-gradient-to-b from-lime-300 via-lime-400 to-lime-500 rounded-r-sm"
                  />
                )}

                <button
                  type="button"
                  onClick={() => toggleItem(idx)}
                  aria-expanded={isOpen}
                  aria-controls={panelId}
                  className="w-full flex items-center justify-between gap-4 px-5 sm:px-7 py-5 text-left cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-lime-400/60 rounded-xl"
                >
                  <span className="flex items-start gap-3.5">
                    <span
                      className={`text-xs font-mono pt-1 transition-colors duration-200 ${
                        isOpen ? "text-lime-400" : "text-zinc-500"
                      }`}
                    >
                      {String(idx + 1).padStart(2, "0")}
                    </span>
                    <span
                      className={`text-base sm:text-lg font-bold tracking-tight transition-colors duration-200 ${
                        isOpen ? "text-white" : "text-zinc-100"
                      }`}
                    >
                      {item.question}
                    </span>
                  </span>

                  {/* Animated Plus-to-Minus Icon */}
                  <span
                    aria-hidden="true"
                    className={`relative w-5 h-5 shrink-0 flex items-center justify-center transition-colors duration-200 ${
                      isOpen ? "text-lime-400" : "text-zinc-400"
                    }`}
                  >
                    <span className="absolute w-3.5 h-[2px] bg-current rounded-sm" />
                    <motion.span
                      animate={{
                        rotate: isOpen ? 90 : 0,
                        opacity: isOpen ? 0 : 1,
                        scaleY: isOpen ? 0.2 : 1,
                      }}
                      transition={
                        shouldReduceMotion
                          ? { duration: 0 }
                          : { type: "spring", stiffness: 360, damping: 26 }
                      }
                      className="absolute w-[2px] h-3.5 bg-current rounded-sm"
                    />
                  </span>
                </button>

                <AnimatePresence initial={false}>
                  {isOpen && (
                    <motion.div
                      id={panelId}
                      initial={
                        shouldReduceMotion
                          ? { opacity: 1, height: "auto" }
                          : { opacity: 0, height: 0 }
                      }
                      animate={{ opacity: 1, height: "auto" }}
                      exit={
                        shouldReduceMotion
                          ? { opacity: 0, height: 0 }
                          : { opacity: 0, height: 0 }
                      }
                      transition={
                        shouldReduceMotion
                          ? { duration: 0 }
                          : { type: "spring", stiffness: 280, damping: 30 }
                      }
                      className="overflow-hidden"
                    >
                      <motion.div
                        initial={shouldReduceMotion ? undefined : { opacity: 0, y: 6 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={shouldReduceMotion ? undefined : { opacity: 0, y: -4 }}
                        transition={
                          shouldReduceMotion
                            ? { duration: 0 }
                            : { duration: 0.22, delay: 0.05 }
                        }
                        className="px-5 sm:px-7 pb-6 pl-12 sm:pl-14"
                      >
                        <p className="text-sm sm:text-[15px] leading-relaxed text-zinc-300">
                          {item.answer}
                        </p>
                      </motion.div>
                    </motion.div>
                  )}
                </AnimatePresence>
              </motion.div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
