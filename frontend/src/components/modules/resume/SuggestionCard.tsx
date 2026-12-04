"use client";

import React, { useEffect, useState } from "react";
import { Check, Pencil, RotateCcw, X } from "lucide-react";
import { Badge } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import type { Suggestion, SuggestionType } from "@/types/resume";

export type SuggestionStatus = "pending" | "accepted" | "rejected";

interface SuggestionCardProps {
  suggestion: Suggestion;
  status: SuggestionStatus;
  appliedText?: string;
  onAccept: (suggestion: Suggestion, finalText: string) => void;
  onReject: (suggestionId: string) => void;
  onUndo: (suggestion: Suggestion) => void;
}

const TYPE_LABEL: Record<
  SuggestionType,
  { label: string; variant: "indigo" | "amber" | "emerald" | "rose" | "slate" }
> = {
  add_metric: { label: "Add Metric", variant: "amber" },
  rewrite: { label: "Rewrite Bullet", variant: "indigo" },
  summary: { label: "Summary", variant: "indigo" },
  add_skill: { label: "Add Verified Skill", variant: "emerald" },
  remove: { label: "Remove", variant: "rose" },
};

const PLACEHOLDER_REGEX = /<YOUR_METRIC>|<YOUR_SCALE>|\[ADD_METRIC[^\]]*\]/i;

export function SuggestionCard({
  suggestion,
  status,
  appliedText,
  onAccept,
  onReject,
  onUndo,
}: SuggestionCardProps) {
  const [editing, setEditing] = useState(false);
  const [draftText, setDraftText] = useState(suggestion.suggested);
  const [metricValue, setMetricValue] = useState("");
  const [scaleValue, setScaleValue] = useState("");
  const [metricError, setMetricError] = useState<string | null>(null);

  useEffect(() => {
    setDraftText(suggestion.suggested);
    setMetricValue("");
    setScaleValue("");
    setMetricError(null);
    setEditing(false);
  }, [suggestion.id, suggestion.suggested]);

  const needsMetric =
    Boolean(suggestion.requires_user_metric) ||
    suggestion.type === "add_metric";

  const hasMetricPlaceholder = /<YOUR_METRIC>|\[ADD_METRIC[^\]]*\]/i.test(
    draftText
  );
  const hasScalePlaceholder = /<YOUR_SCALE>/i.test(draftText);

  const meta = TYPE_LABEL[suggestion.type];

  const buildMetricText = () => {
    let result = draftText;
    const trimmedMetric = metricValue.trim();
    const trimmedScale = scaleValue.trim();

    if (trimmedMetric) {
      if (hasMetricPlaceholder) {
        result = result
          .replace(/<YOUR_METRIC>/gi, trimmedMetric)
          .replace(/\[ADD_METRIC[^\]]*\]/gi, trimmedMetric);
      } else if (!hasScalePlaceholder) {
        result = `${result.replace(/\.$/, "")} (${trimmedMetric}).`;
      }
    }

    if (trimmedScale && hasScalePlaceholder) {
      result = result.replace(/<YOUR_SCALE>/gi, trimmedScale);
    }

    return result;
  };

  const previewText = needsMetric ? buildMetricText() : draftText;

  const handleAcceptClick = () => {
    setMetricError(null);
    const candidate = needsMetric ? buildMetricText() : draftText;

    if (needsMetric && PLACEHOLDER_REGEX.test(candidate)) {
      setMetricError(
        hasScalePlaceholder
          ? "Please enter genuine values for both metric and scale (or replace all placeholders) before accepting."
          : "Please enter your genuine metric or replace the placeholders before accepting."
      );
      return;
    }

    if (
      needsMetric &&
      !metricValue.trim() &&
      !scaleValue.trim() &&
      candidate === suggestion.suggested
    ) {
      setMetricError(
        "Enter a real metric from your experience before accepting this suggestion."
      );
      return;
    }

    setEditing(false);
    onAccept(suggestion, candidate);
  };

  return (
    <div
      className={`p-4 rounded-2xl border space-y-3 transition ${
        status === "accepted"
          ? "border-emerald-200 bg-emerald-50/40"
          : status === "rejected"
          ? "border-slate-200 bg-slate-50/60 opacity-75"
          : "border-slate-200 bg-white"
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={meta.variant}>{meta.label}</Badge>
          {needsMetric && status === "pending" && (
            <Badge variant="amber">Metric Input Required</Badge>
          )}
          {status === "accepted" && <Badge variant="emerald">Accepted</Badge>}
          {status === "rejected" && <Badge variant="slate">Rejected</Badge>}
        </div>

        {status !== "pending" && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => onUndo(suggestion)}
          >
            <RotateCcw className="w-3.5 h-3.5" />
            Undo
          </Button>
        )}
      </div>

      <div className="space-y-1">
        <p className="text-xs text-brand-muted leading-relaxed">
          <strong className="text-brand-slate">Why:</strong>{" "}
          {suggestion.rationale}
        </p>
        {suggestion.change_summary && (
          <p className="text-xs text-slate-600 leading-relaxed">
            <strong className="text-brand-slate">What changed:</strong>{" "}
            {suggestion.change_summary}
          </p>
        )}
      </div>

      {/* Side-by-side Original vs Suggested Diff */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div className="p-3 rounded-xl bg-rose-50/50 border border-rose-200/70 space-y-1">
          <p className="text-[11px] font-bold uppercase tracking-wider text-rose-700">
            Original
          </p>
          <p className="text-xs text-slate-700 leading-relaxed whitespace-pre-line">
            {suggestion.original || "(No matching source text)"}
          </p>
        </div>

        <div className="p-3 rounded-xl bg-emerald-50/50 border border-emerald-200/70 space-y-1.5">
          <p className="text-[11px] font-bold uppercase tracking-wider text-emerald-700">
            {status === "accepted" ? "Applied" : "Suggested"}
          </p>
          {editing ? (
            <textarea
              rows={3}
              value={draftText}
              onChange={(e) => {
                setMetricError(null);
                setDraftText(e.target.value);
              }}
              aria-label="Edit suggested text"
              className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-brand-slate leading-relaxed focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
            />
          ) : (
            <p className="text-xs text-slate-800 leading-relaxed whitespace-pre-line">
              {status === "accepted" && appliedText ? appliedText : previewText}
            </p>
          )}
        </div>
      </div>

      {/* Required Genuine Metric & Scale Inputs */}
      {status === "pending" && needsMetric && (
        <div className="space-y-2">
          <div
            className={`grid grid-cols-1 ${
              hasScalePlaceholder ? "sm:grid-cols-2" : ""
            } gap-2.5`}
          >
            <div className="space-y-1">
              <label
                htmlFor={`metric-input-${suggestion.id}`}
                className="block text-xs font-semibold text-amber-800"
              >
                {hasScalePlaceholder
                  ? "Your genuine metric (<YOUR_METRIC>):"
                  : "Enter your genuine metric (required):"}
              </label>
              <input
                id={`metric-input-${suggestion.id}`}
                type="text"
                value={metricValue}
                onChange={(e) => {
                  setMetricError(null);
                  setMetricValue(e.target.value);
                }}
                placeholder="e.g., 35% faster load time"
                className="w-full rounded-xl border border-amber-300 bg-amber-50/40 px-3 py-2 text-xs text-brand-slate focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
              />
            </div>

            {hasScalePlaceholder && (
              <div className="space-y-1">
                <label
                  htmlFor={`scale-input-${suggestion.id}`}
                  className="block text-xs font-semibold text-amber-800"
                >
                  Your genuine scale (&lt;YOUR_SCALE&gt;):
                </label>
                <input
                  id={`scale-input-${suggestion.id}`}
                  type="text"
                  value={scaleValue}
                  onChange={(e) => {
                    setMetricError(null);
                    setScaleValue(e.target.value);
                  }}
                  placeholder="e.g., 12,000 daily requests"
                  className="w-full rounded-xl border border-amber-300 bg-amber-50/40 px-3 py-2 text-xs text-brand-slate focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
                />
              </div>
            )}
          </div>

          {metricError && (
            <p className="text-xs font-medium text-rose-600">{metricError}</p>
          )}
        </div>
      )}

      {/* Actions */}
      {status === "pending" && (
        <div className="flex flex-wrap items-center gap-2 pt-1">
          <Button type="button" size="sm" onClick={handleAcceptClick}>
            <Check className="w-3.5 h-3.5" />
            Accept
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => setEditing((prev) => !prev)}
          >
            <Pencil className="w-3.5 h-3.5" />
            {editing ? "Done Editing" : "Edit"}
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => onReject(suggestion.id)}
            className="text-rose-600 hover:bg-rose-50 hover:text-rose-700"
          >
            <X className="w-3.5 h-3.5" />
            Reject
          </Button>
        </div>
      )}
    </div>
  );
}
