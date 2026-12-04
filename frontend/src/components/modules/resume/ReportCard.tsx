"use client";

import React from "react";
import Link from "next/link";
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Info,
  Sparkles,
  XCircle,
} from "lucide-react";
import { Badge, Card } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Feedback";
import type {
  ReportCard as ReportCardData,
  ReportIssueSeverity,
  ResumeSectionKey,
} from "@/types/resume";

interface ReportCardProps {
  report?: ReportCardData;
  loading: boolean;
  error?: string | null;
  isPaymentRequired?: boolean;
  hasUnsavedChanges?: boolean;
  onFixInEditor?: (targetSection?: ResumeSectionKey | "contact") => void;
}

const SEVERITY_META: Record<
  ReportIssueSeverity,
  {
    label: string;
    badge: "rose" | "amber" | "slate";
    icon: React.ReactNode;
    container: string;
  }
> = {
  high: {
    label: "High Priority",
    badge: "rose",
    icon: <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />,
    container: "bg-rose-50/70 border-rose-200/80 text-rose-900",
  },
  medium: {
    label: "Medium Priority",
    badge: "amber",
    icon: <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />,
    container: "bg-amber-50/70 border-amber-200/80 text-amber-900",
  },
  low: {
    label: "Suggestions",
    badge: "slate",
    icon: <Info className="w-4 h-4 text-slate-600 shrink-0 mt-0.5" />,
    container: "bg-slate-50 border-slate-200 text-slate-800",
  },
};

function ScoreRing({ score }: { score: number }) {
  const clamped = Math.max(0, Math.min(100, score));
  const radius = 38;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (clamped / 100) * circumference;

  const strokeColor =
    clamped >= 80 ? "#10B981" : clamped >= 60 ? "#4F46E5" : "#F59E0B";

  return (
    <div className="relative w-24 h-24 shrink-0 flex items-center justify-center">
      <svg
        className="w-24 h-24 -rotate-90"
        viewBox="0 0 96 96"
        aria-label={`Overall readiness score ${clamped} out of 100`}
      >
        <circle
          cx="48"
          cy="48"
          r={radius}
          fill="none"
          stroke="#E2E8F0"
          strokeWidth="8"
        />
        <circle
          cx="48"
          cy="48"
          r={radius}
          fill="none"
          stroke={strokeColor}
          strokeWidth="8"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          className="transition-all duration-500"
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-xl font-extrabold text-brand-slate tabular-nums">
          {clamped}
        </span>
        <span className="text-[10px] font-semibold uppercase tracking-wider text-brand-muted">
          Overall
        </span>
      </div>
    </div>
  );
}

export function ReportCard({
  report,
  loading,
  error,
  isPaymentRequired,
  hasUnsavedChanges = false,
  onFixInEditor,
}: ReportCardProps) {
  if (loading) {
    return (
      <div className="space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <Skeleton className="h-28 rounded-2xl" />
          <Skeleton className="h-28 md:col-span-2 rounded-2xl" />
        </div>
        <Skeleton className="h-36 rounded-2xl" />
        <Skeleton className="h-44 rounded-2xl" />
      </div>
    );
  }

  if (isPaymentRequired) {
    return (
      <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 text-amber-900 text-sm flex flex-wrap items-center justify-between gap-3">
        <span>
          Your credits are exhausted for resume analysis. Upgrade or add credits to continue.
        </span>
        <Link
          href="/billing"
          className="text-xs font-bold text-brand-indigo underline underline-offset-2"
        >
          Go to Billing
        </Link>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-4 rounded-2xl bg-rose-50 border border-rose-200 text-rose-700 text-sm font-medium">
        {error}
      </div>
    );
  }

  if (!report) return null;

  const checks = [
    { label: "Standard Headings", ok: report.checks?.standard_headings },
    { label: "Skills Section", ok: report.checks?.skills_section },
    { label: "Contact Email", ok: report.checks?.contact_email },
    { label: "Chronology Dates", ok: report.checks?.chronology_dates },
  ];

  const severities: ReportIssueSeverity[] = ["high", "medium", "low"];
  const hasBackendParser = report.data_sources?.backend_parser ?? true;
  const weakBullets = report.weak_bullets || [];
  const categories = report.categories || [];
  const formattingChecks = report.formatting_checks || [];
  const recommendations = report.recommendations || [];

  return (
    <div className="space-y-6">
      {/* Data Source & Unsaved Notice */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200/80 bg-slate-50/70 px-3.5 py-2.5 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={hasBackendParser ? "emerald" : "slate"}>
            {hasBackendParser
              ? "Backend Parser ATS Score"
              : "Backend ATS Unavailable"}
          </Badge>
          {report.data_sources?.local_diagnostics && (
            <Badge variant="indigo">
              {report.data_sources.live_analysis_endpoint
                ? "Live Analysis Endpoint"
                : "Deterministic Local Diagnostics"}
            </Badge>
          )}
        </div>
        {hasUnsavedChanges && (
          <div className="flex items-center gap-2 text-amber-800 font-medium">
            <span>Unsaved edits in Editor — save to refresh report.</span>
            {onFixInEditor && (
              <button
                type="button"
                onClick={() => onFixInEditor()}
                className="font-bold text-brand-indigo underline underline-offset-2"
              >
                Go to Edit
              </button>
            )}
          </div>
        )}
      </div>

      {/* Score & ATS Checks */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card className="p-5 flex items-center gap-4 bg-slate-50/70">
          <ScoreRing score={report.overall_score} />
          <div className="space-y-1 min-w-0">
            <p className="text-[11px] font-bold uppercase tracking-wider text-brand-muted">
              Backend ATS Score
            </p>
            <p className="text-2xl font-extrabold text-brand-indigo tabular-nums">
              {hasBackendParser ? `${report.ats_score}%` : "N/A"}
            </p>
            {typeof report.word_count === "number" && (
              <p className="text-xs text-brand-muted tabular-nums">
                {report.word_count} words parsed
              </p>
            )}
          </div>
        </Card>

        <Card className="p-5 md:col-span-2">
          <h4 className="text-xs font-bold uppercase tracking-wider text-brand-muted mb-3">
            Parser Diagnostic Checks
          </h4>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            {checks.map((item) => (
              <div
                key={item.label}
                className="flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200/80 text-xs"
              >
                <span className="font-semibold text-brand-slate">
                  {item.label}
                </span>
                {item.ok ? (
                  <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                    <CheckCircle2 className="w-3.5 h-3.5" /> Pass
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 font-semibold text-amber-700">
                    <XCircle className="w-3.5 h-3.5" /> Missing
                  </span>
                )}
              </div>
            ))}
          </div>
        </Card>
      </div>

      {/* Category Breakdown */}
      {categories.length > 0 && (
        <Card className="p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h4 className="text-sm font-bold text-brand-slate">
              Score Breakdown by Category
            </h4>
            <span className="text-[11px] text-brand-muted">
              Overall score is the unweighted average of these 4 categories
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {categories.map((cat) => {
              const pct = Math.max(
                0,
                Math.min(100, Math.round((cat.score / cat.max_score) * 100))
              );
              const barColor =
                pct >= 80
                  ? "bg-emerald-500"
                  : pct >= 60
                  ? "bg-brand-indigo"
                  : "bg-amber-500";
              return (
                <div
                  key={cat.id}
                  className="p-3.5 rounded-xl border border-slate-200/80 bg-slate-50/50 space-y-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-brand-slate">
                      {cat.label}
                    </span>
                    <div className="flex items-center gap-1.5">
                      <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                        {cat.source === "backend" ? "Parser" : "Local"}
                      </span>
                      <span className="text-xs font-extrabold text-brand-slate tabular-nums">
                        {cat.score}/{cat.max_score}
                      </span>
                    </div>
                  </div>
                  <div className="h-1.5 w-full rounded-full bg-slate-200 overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-all duration-300 ${barColor}`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                  <p className="text-[11px] text-brand-muted leading-relaxed">
                    {cat.detail}
                  </p>
                </div>
              );
            })}
          </div>
        </Card>
      )}

      {/* Formatting & Structure Checks */}
      {formattingChecks.length > 0 && (
        <div className="space-y-2.5">
          <h4 className="text-sm font-bold text-brand-slate">
            Formatting &amp; Readability Checks
          </h4>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            {formattingChecks.map((chk) => (
              <div
                key={chk.id}
                className="flex items-start gap-2.5 p-3 rounded-xl border border-slate-200/80 bg-white text-xs"
              >
                {chk.passed ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                ) : (
                  <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                )}
                <div className="space-y-0.5">
                  <p className="font-semibold text-brand-slate">{chk.label}</p>
                  <p className="text-[11px] text-brand-muted leading-relaxed">
                    {chk.detail}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Sections Found / Missing */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div className="p-4 rounded-2xl border border-slate-200/80 bg-white">
          <h4 className="text-xs font-bold uppercase tracking-wider text-emerald-700 mb-2.5">
            Sections Found ({report.sections_found.length})
          </h4>
          <div className="flex flex-wrap gap-1.5">
            {report.sections_found.length === 0 ? (
              <span className="text-xs text-brand-muted">None detected</span>
            ) : (
              report.sections_found.map((sec) => (
                <Badge key={sec} variant="emerald">
                  {sec}
                </Badge>
              ))
            )}
          </div>
        </div>

        <div className="p-4 rounded-2xl border border-slate-200/80 bg-white">
          <h4 className="text-xs font-bold uppercase tracking-wider text-amber-700 mb-2.5">
            Sections Missing ({report.sections_missing.length})
          </h4>
          <div className="flex flex-wrap gap-1.5">
            {report.sections_missing.length === 0 ? (
              <span className="text-xs text-emerald-700 font-medium">
                All sections present
              </span>
            ) : (
              report.sections_missing.map((sec) => (
                <Badge key={sec} variant="amber">
                  {sec}
                </Badge>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Weak Bullet Detection */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h4 className="text-sm font-bold text-brand-slate">
            Weak Bullet Detection ({weakBullets.length})
          </h4>
          {onFixInEditor && weakBullets.length > 0 && (
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => onFixInEditor("experience")}
            >
              Fix in Editor
              <ArrowRight className="w-3.5 h-3.5" />
            </Button>
          )}
        </div>

        {weakBullets.length === 0 ? (
          <p className="text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-xl p-3.5 font-medium">
            {report.sections_found.includes("Experience")
              ? "No weak bullets flagged — your experience bullets include clear action verbs and metrics."
              : "Add experience bullets in the Edit tab to evaluate impact and metrics."}
          </p>
        ) : (
          <div className="space-y-2.5">
            {weakBullets.map((wb) => (
              <div
                key={wb.id}
                className="p-3.5 rounded-xl border border-amber-200/80 bg-amber-50/40 space-y-1.5"
              >
                <p className="text-xs font-semibold text-brand-slate leading-relaxed">
                  &ldquo;{wb.text}&rdquo;
                </p>
                <ul className="list-disc pl-4 space-y-0.5 text-[11px] text-amber-900">
                  {wb.reasons.map((reason, i) => (
                    <li key={i}>{reason}</li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Issues grouped by severity */}
      <div className="space-y-3">
        <h4 className="text-sm font-bold text-brand-slate">
          Diagnostic Issues ({report.issues.length})
        </h4>
        {report.issues.length === 0 ? (
          <p className="text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-xl p-3.5 font-medium">
            No critical issues detected in this resume.
          </p>
        ) : (
          <div className="space-y-3">
            {severities.map((sev) => {
              const items = report.issues.filter((i) => i.severity === sev);
              if (items.length === 0) return null;
              const meta = SEVERITY_META[sev];
              return (
                <div key={sev} className="space-y-2">
                  <div className="flex items-center gap-2">
                    <Badge variant={meta.badge}>{meta.label}</Badge>
                    <span className="text-xs text-brand-muted tabular-nums">
                      {items.length}
                    </span>
                  </div>
                  <div className="space-y-2">
                    {items.map((issue) => (
                      <div
                        key={issue.id}
                        className={`flex items-start justify-between gap-3 p-3 rounded-xl border text-xs leading-relaxed ${meta.container}`}
                      >
                        <div className="flex items-start gap-2.5">
                          {meta.icon}
                          <span>{issue.message}</span>
                        </div>
                        {onFixInEditor && issue.target_section && (
                          <button
                            type="button"
                            onClick={() => onFixInEditor(issue.target_section)}
                            className="shrink-0 font-bold text-brand-indigo hover:underline whitespace-nowrap"
                          >
                            Fix in Editor
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Actionable Recommendations */}
      {recommendations.length > 0 && (
        <div className="space-y-3">
          <h4 className="text-sm font-bold text-brand-slate flex items-center gap-1.5">
            <Sparkles className="w-4 h-4 text-brand-indigo" />
            Actionable Recommendations
          </h4>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {recommendations.map((rec) => (
              <div
                key={rec.id}
                className="p-3.5 rounded-xl border border-slate-200/80 bg-white flex flex-col justify-between gap-2.5"
              >
                <div className="space-y-1">
                  <p className="text-xs font-bold text-brand-slate">
                    {rec.title}
                  </p>
                  <p className="text-[11px] text-brand-muted leading-relaxed">
                    {rec.description}
                  </p>
                </div>
                {onFixInEditor && (
                  <div className="flex justify-end">
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      onClick={() => onFixInEditor(rec.target_section)}
                    >
                      Fix in Editor
                      <ArrowRight className="w-3.5 h-3.5" />
                    </Button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Detected Skills */}
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2 mb-2.5">
          <h4 className="text-sm font-bold text-brand-slate">
            Detected &amp; Verified Skills ({report.skills.length})
          </h4>
          <Link
            href="/customizer"
            className="text-xs font-semibold text-brand-indigo hover:underline"
          >
            Compare skills against a target job &rarr;
          </Link>
        </div>
        <div className="flex flex-wrap gap-2">
          {report.skills.length === 0 ? (
            <span className="text-xs text-brand-muted">
              No skills detected yet. Add verified skills in the Edit tab.
            </span>
          ) : (
            report.skills.map((skill) => (
              <span
                key={skill}
                className="px-3 py-1 rounded-full text-xs font-medium bg-slate-100 text-brand-slate border border-slate-200/80"
              >
                {skill}
              </span>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
