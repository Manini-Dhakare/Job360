"use client";

import React from "react";
import Link from "next/link";
import { CheckCircle2 } from "lucide-react";
import { Badge } from "@/components/ui/Card";
import { Skeleton } from "@/components/ui/Feedback";
import type { Comparison, ComparisonLevel } from "@/types/resume";

interface ComparisonPanelProps {
  comparison?: Comparison;
  loading: boolean;
  error?: string | null;
  isPaymentRequired?: boolean;
  confirmedSkills: string[];
  onToggleSkill: (skill: string) => void;
}

const LEVEL_BADGE: Record<
  ComparisonLevel,
  { label: string; variant: "emerald" | "amber" | "rose" }
> = {
  strong: { label: "Strong", variant: "emerald" },
  partial: { label: "Partial", variant: "amber" },
  weak: { label: "Weak", variant: "rose" },
};

export function ComparisonPanel({
  comparison,
  loading,
  error,
  isPaymentRequired,
  confirmedSkills,
  onToggleSkill,
}: ComparisonPanelProps) {
  if (loading) {
    return (
      <div className="space-y-3">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <Skeleton className="h-24 rounded-xl" />
          <Skeleton className="h-24 rounded-xl" />
          <Skeleton className="h-24 rounded-xl" />
          <Skeleton className="h-24 rounded-xl" />
        </div>
        <Skeleton className="h-20 rounded-xl" />
      </div>
    );
  }

  if (isPaymentRequired) {
    return (
      <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-xs font-medium flex flex-wrap items-center justify-between gap-2">
        <span>Credits required to run job comparison.</span>
        <Link
          href="/billing"
          className="font-bold text-brand-indigo underline underline-offset-2"
        >
          Go to Billing
        </Link>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs font-medium">
        {error}
      </div>
    );
  }

  if (!comparison) {
    return (
      <p className="text-xs text-brand-muted">
        Select a target job or paste a job description to see section-by-section comparison.
      </p>
    );
  }

  return (
    <div className="space-y-5">
      {/* Section Match Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {comparison.sections.map((sec) => {
          const meta = LEVEL_BADGE[sec.level];
          return (
            <div
              key={sec.name}
              className="p-3.5 rounded-xl border border-slate-200/90 bg-slate-50/60 space-y-1.5"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-bold text-brand-slate">
                  {sec.name}
                </span>
                <Badge variant={meta.variant}>{meta.label}</Badge>
              </div>
              <p className="text-xs text-slate-600 leading-relaxed">
                {sec.feedback}
              </p>
            </div>
          );
        })}
      </div>

      {/* Matched Skills */}
      <div className="space-y-2">
        <p className="text-xs font-bold text-brand-slate">
          Matched Skills ({comparison.matched_skills.length})
        </p>
        {comparison.matched_skills.length === 0 ? (
          <p className="text-xs text-brand-muted">
            No overlapping skills detected yet.
          </p>
        ) : (
          <div className="flex flex-wrap gap-1.5">
            {comparison.matched_skills.map((skill) => (
              <span
                key={skill}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium bg-emerald-50 text-emerald-800 border border-emerald-200"
              >
                <CheckCircle2 className="w-3 h-3" />
                {skill}
              </span>
            ))}
          </div>
        )}
      </div>

      {/* Missing Skills Confirmation */}
      <div className="space-y-2.5">
        <div className="flex items-center justify-between gap-2">
          <p className="text-xs font-bold text-brand-slate">
            Missing Skills ({comparison.missing_skills.length})
          </p>
          <span className="text-[11px] text-brand-muted tabular-nums">
            {confirmedSkills.length} confirmed
          </span>
        </div>
        <p className="text-xs text-brand-muted">
          Only check skills you genuinely possess. Unchecked skills will never be added.
        </p>

        {comparison.missing_skills.length === 0 ? (
          <p className="text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 p-3 rounded-xl font-medium">
            No missing skills detected for this role!
          </p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            {comparison.missing_skills.map((skill) => {
              const checked = confirmedSkills.includes(skill);
              return (
                <label
                  key={skill}
                  className={`flex items-center gap-2.5 p-3 rounded-xl border text-xs font-semibold cursor-pointer transition ${
                    checked
                      ? "bg-indigo-50 border-brand-indigo text-brand-indigo"
                      : "bg-slate-50/70 border-slate-200 text-brand-slate hover:bg-slate-50"
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => onToggleSkill(skill)}
                    className="rounded border-slate-300 text-brand-indigo focus:ring-brand-indigo"
                  />
                  <span>I have {skill}</span>
                </label>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
