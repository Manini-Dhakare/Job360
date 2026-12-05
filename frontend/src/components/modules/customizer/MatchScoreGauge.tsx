"use client";

import React, { useId } from "react";
import { Info } from "lucide-react";
import { getScoreTier } from "./types";

interface MatchScoreGaugeProps {
  score: number; // 0 - 10 scale
  size?: "sm" | "md";
  delta?: number;
  tooltipText?: string;
}

/**
 * Semi-circular match score dial styled to match Job360's Indigo -> Emerald palette.
 */
export function MatchScoreGauge({
  score,
  size = "md",
  delta,
  tooltipText = "Calculated from matched ATS keywords, role alignment, and semantic resume fit.",
}: MatchScoreGaugeProps) {
  const gradId = useId();
  const clamped = Math.max(0, Math.min(10, score));
  const tier = getScoreTier(clamped);

  const width = size === "sm" ? 136 : 168;
  const height = size === "sm" ? 84 : 100;
  const cx = width / 2;
  const cy = height - 16;
  const radius = size === "sm" ? 50 : 62;
  const strokeWidth = size === "sm" ? 10 : 12;

  const angle = Math.PI * (1 - clamped / 10);
  const dotX = cx + radius * Math.cos(angle);
  const dotY = cy - radius * Math.sin(angle);

  const startX = cx - radius;
  const endX = cx + radius;

  const tierColors =
    tier.label === "Excellent"
      ? "bg-emerald-50 border-emerald-200 text-emerald-800"
      : tier.label === "Good"
      ? "bg-indigo-50 border-indigo-200 text-brand-indigo"
      : "bg-amber-50 border-amber-200 text-amber-800";

  return (
    <div className="flex flex-col items-center select-none">
      <div className="relative" style={{ width, height }}>
        <svg
          width={width}
          height={height}
          viewBox={`0 0 ${width} ${height}`}
          className="overflow-visible"
          aria-label={`Match score ${clamped.toFixed(1)} out of 10`}
        >
          <defs>
            <linearGradient id={gradId} x1="0%" y1="50%" x2="100%" y2="50%">
              <stop offset="0%" stopColor="#F59E0B" />
              <stop offset="48%" stopColor="#4F46E5" />
              <stop offset="100%" stopColor="#10B981" />
            </linearGradient>
          </defs>

          <path
            d={`M ${startX} ${cy} A ${radius} ${radius} 0 0 1 ${endX} ${cy}`}
            fill="none"
            stroke="#E2E8F0"
            strokeWidth={strokeWidth}
            strokeLinecap="round"
          />

          <path
            d={`M ${startX} ${cy} A ${radius} ${radius} 0 0 1 ${endX} ${cy}`}
            fill="none"
            stroke={`url(#${gradId})`}
            strokeWidth={strokeWidth}
            strokeLinecap="round"
          />

          <circle
            cx={dotX}
            cy={dotY}
            r={size === "sm" ? 6 : 7}
            fill="#FFFFFF"
            stroke="#4F46E5"
            strokeWidth={2.5}
            className="transition-all duration-500 ease-out"
          />
        </svg>

        <div
          className="absolute inset-x-0 flex flex-col items-center justify-end pointer-events-none"
          style={{ bottom: 6 }}
        >
          <span
            className={`font-extrabold tracking-tight text-brand-slate tabular-nums leading-none ${
              size === "sm" ? "text-2xl" : "text-3xl"
            }`}
          >
            {clamped.toFixed(1)}
          </span>
        </div>
      </div>

      <div className="mt-1 flex items-center gap-1.5">
        <div
          className={`inline-flex items-center gap-1.5 px-3 py-0.5 rounded-full border text-xs font-semibold ${tierColors}`}
        >
          <span>{tier.label}</span>
          <span title={tooltipText} className="opacity-75 cursor-help inline-flex">
            <Info className="w-3.5 h-3.5" />
          </span>
        </div>
        {typeof delta === "number" && delta > 0 && (
          <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[11px] font-bold tabular-nums">
            +{delta.toFixed(1)}
          </span>
        )}
      </div>
    </div>
  );
}
