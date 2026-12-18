import React from "react";
import { cn } from "@/lib/utils";

interface MatchScorePillProps {
  score?: number;
  className?: string;
}

/**
 * AI Match Score Pill component
 * Color tiers: Green >=70%, Amber 40-69%, Slate <40%
 */
export function MatchScorePill({ score = 0, className }: MatchScorePillProps) {
  const clamped = Math.min(100, Math.max(0, score));
  const radius = 5.5;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (clamped / 100) * circumference;

  let colorStyles = "bg-slate-100 text-slate-600 border-slate-200";
  let strokeColor = "stroke-slate-400";
  let trackColor = "stroke-slate-200";

  if (score >= 70) {
    colorStyles = "bg-emerald-50 text-emerald-700 border-emerald-200 font-semibold";
    strokeColor = "stroke-emerald-500";
    trackColor = "stroke-emerald-200/80";
  } else if (score >= 40) {
    colorStyles = "bg-amber-50 text-amber-800 border-amber-200 font-semibold";
    strokeColor = "stroke-amber-500";
    trackColor = "stroke-amber-200/80";
  }

  return (
    <div
      className={cn(
        "inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs border tracking-tight tabular-nums",
        colorStyles,
        className
      )}
    >
      <svg className="w-3.5 h-3.5 -rotate-90 shrink-0" viewBox="0 0 16 16" aria-hidden="true">
        <circle
          cx="8"
          cy="8"
          r={radius}
          fill="none"
          strokeWidth="2.2"
          className={trackColor}
        />
        <circle
          cx="8"
          cy="8"
          r={radius}
          fill="none"
          strokeWidth="2.2"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          className={strokeColor}
        />
      </svg>
      <span>
        <span className="font-bold">{Math.round(score)}%</span> Match
      </span>
    </div>
  );
}
