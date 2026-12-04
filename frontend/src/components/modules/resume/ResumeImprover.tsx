"use client";

import React from "react";
import Link from "next/link";
import {
  CheckCircle2,
  RefreshCw,
  Save,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { Badge, Card } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { EmptyState, Skeleton } from "@/components/ui/Feedback";
import {
  SuggestionCard,
  type SuggestionStatus,
} from "@/components/modules/resume/SuggestionCard";
import type { ResumeImprovementAnalysis, Suggestion } from "@/types/resume";

export interface ImprovementRecord {
  status: SuggestionStatus;
  appliedText?: string;
  previousValue?: string;
}

interface ResumeImproverProps {
  analysis: ResumeImprovementAnalysis | null;
  analyzing: boolean;
  records: Record<string, ImprovementRecord>;
  onReanalyze: () => void;
  onAccept: (suggestion: Suggestion, finalText: string) => void;
  onReject: (suggestionId: string) => void;
  onUndo: (suggestion: Suggestion) => void;
  onSave: () => void;
  onGoToEdit: () => void;
  saving: boolean;
  saveSuccess: boolean;
  isDirty: boolean;
  isMockMode: boolean;
  saveError?: string | null;
  isPaymentRequired?: boolean;
}

export function ResumeImprover({
  analysis,
  analyzing,
  records,
  onReanalyze,
  onAccept,
  onReject,
  onUndo,
  onSave,
  onGoToEdit,
  saving,
  saveSuccess,
  isDirty,
  isMockMode,
  saveError,
  isPaymentRequired,
}: ResumeImproverProps) {
  const suggestions = analysis?.suggestions || [];
  const summarySuggestions = suggestions.filter(
    (s) => s.section === "summary" || s.target_item_id === "summary"
  );
  const experienceSuggestions = suggestions.filter(
    (s) => s.section !== "summary" && s.target_item_id !== "summary"
  );

  const acceptedCount = suggestions.filter(
    (s) => records[s.id]?.status === "accepted"
  ).length;
  const rejectedCount = suggestions.filter(
    (s) => records[s.id]?.status === "rejected"
  ).length;

  return (
    <div className="space-y-5">
      {/* Honest Rule-Based Label & 0-Credit Notice */}
      <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200/90 text-xs text-slate-700 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start sm:items-center gap-2.5">
          <ShieldCheck className="w-4 h-4 text-brand-indigo shrink-0 mt-0.5 sm:mt-0" />
          <div>
            <p className="font-bold text-brand-slate">
              Rule-Based Resume Suggestions — No AI-generated claims
            </p>
            <p className="text-brand-muted mt-0.5">
              Deterministic wording, verb, and metric-placeholder checks. Your
              resume stays unchanged unless you click Accept.
            </p>
          </div>
        </div>
        <Badge variant="emerald" className="shrink-0">
          0 Credits Used
        </Badge>
      </div>

      {/* Action & Summary Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={onReanalyze}
            loading={analyzing}
          >
            <RefreshCw
              className={`w-3.5 h-3.5 ${analyzing ? "hidden" : ""}`}
            />
            Re-analyze Resume
          </Button>
          {isDirty && <Badge variant="amber">Unsaved changes</Badge>}
          {saveSuccess && !isDirty && (
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-700">
              <CheckCircle2 className="w-4 h-4" />
              {isMockMode
                ? "Saved locally & ATS Report refreshed"
                : "Saved & ATS Report refreshed"}
            </span>
          )}
        </div>

        <Button
          type="button"
          size="sm"
          onClick={onSave}
          loading={saving}
          disabled={!isDirty}
        >
          <Save className={`w-3.5 h-3.5 ${saving ? "hidden" : ""}`} />
          Save Accepted Changes
        </Button>
      </div>

      {isPaymentRequired && (
        <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-xs font-medium flex items-center justify-between gap-3">
          <span>Insufficient credits to save updates.</span>
          <Link
            href="/billing"
            className="font-bold text-brand-indigo underline underline-offset-2"
          >
            Go to Billing
          </Link>
        </div>
      )}

      {saveError && !isPaymentRequired && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs font-medium">
          {saveError}
        </div>
      )}

      {/* Improvement Summary Metrics */}
      {analysis && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <Card className="p-3.5 bg-slate-50/70">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-brand-muted">
              Suggestions
            </p>
            <p className="text-xl font-extrabold text-brand-slate tabular-nums mt-0.5">
              {suggestions.length}
            </p>
          </Card>
          <Card className="p-3.5 bg-slate-50/70">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-brand-muted">
              Weak Verbs
            </p>
            <p className="text-xl font-extrabold text-amber-700 tabular-nums mt-0.5">
              {analysis.weak_verb_count}
            </p>
          </Card>
          <Card className="p-3.5 bg-slate-50/70">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-brand-muted">
              Missing Metrics
            </p>
            <p className="text-xl font-extrabold text-brand-indigo tabular-nums mt-0.5">
              {analysis.missing_metric_count}
            </p>
          </Card>
          <Card className="p-3.5 bg-slate-50/70">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-brand-muted">
              Reviewed
            </p>
            <p className="text-xl font-extrabold text-emerald-700 tabular-nums mt-0.5">
              {acceptedCount} accepted
              {rejectedCount > 0 ? ` • ${rejectedCount} skipped` : ""}
            </p>
          </Card>
        </div>
      )}

      {/* Loading / Empty / Grouped Suggestion Lists */}
      {analyzing ? (
        <div className="space-y-3">
          <Skeleton className="h-36 rounded-2xl" />
          <Skeleton className="h-36 rounded-2xl" />
        </div>
      ) : suggestions.length === 0 ? (
        <EmptyState
          icon={<Sparkles className="w-5 h-5" />}
          title="No rule-based improvements flagged"
          description="Your existing summary and experience bullets already use clear action verbs and measurable metrics, or no summary/experience bullets are present yet."
          action={
            <Button type="button" variant="outline" size="sm" onClick={onGoToEdit}>
              Open Edit Tab
            </Button>
          }
          className="py-10"
        />
      ) : (
        <div className="space-y-6">
          {summarySuggestions.length > 0 && (
            <section className="space-y-3" aria-label="Professional Summary suggestions">
              <div className="flex items-center justify-between">
                <h4 className="text-sm font-bold text-brand-slate">
                  Professional Summary ({summarySuggestions.length})
                </h4>
              </div>
              <div className="space-y-3">
                {summarySuggestions.map((sug) => {
                  const rec = records[sug.id];
                  return (
                    <SuggestionCard
                      key={sug.id}
                      suggestion={sug}
                      status={rec?.status || "pending"}
                      appliedText={rec?.appliedText}
                      onAccept={onAccept}
                      onReject={onReject}
                      onUndo={onUndo}
                    />
                  );
                })}
              </div>
            </section>
          )}

          {experienceSuggestions.length > 0 && (
            <section className="space-y-3" aria-label="Experience Bullet suggestions">
              <div className="flex items-center justify-between">
                <h4 className="text-sm font-bold text-brand-slate">
                  Experience Descriptions ({experienceSuggestions.length})
                </h4>
              </div>
              <div className="space-y-3">
                {experienceSuggestions.map((sug) => {
                  const rec = records[sug.id];
                  return (
                    <SuggestionCard
                      key={sug.id}
                      suggestion={sug}
                      status={rec?.status || "pending"}
                      appliedText={rec?.appliedText}
                      onAccept={onAccept}
                      onReject={onReject}
                      onUndo={onUndo}
                    />
                  );
                })}
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
