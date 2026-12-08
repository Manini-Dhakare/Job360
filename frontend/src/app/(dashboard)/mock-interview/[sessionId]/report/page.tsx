"use client";

import React, { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  Award,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Code2,
  RotateCcw,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { apiClient } from "@/lib/api-client";
import { Card } from "@/components/ui/Card";
import { Skeleton } from "@/components/ui/Feedback";
import { MockSessionDetail } from "@/components/modules/mock-interview/types";

function scoreColor(score: number) {
  if (score >= 78) return "text-emerald-700 bg-emerald-50 border-emerald-200";
  if (score >= 58) return "text-amber-800 bg-amber-50 border-amber-200";
  return "text-rose-700 bg-rose-50 border-rose-200";
}

export default function MockInterviewReportPage() {
  const params = useParams<{ sessionId: string }>();
  const router = useRouter();
  const sessionId = params?.sessionId || "";

  const [session, setSession] = useState<MockSessionDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedQids, setExpandedQids] = useState<Record<string, boolean>>({});

  useEffect(() => {
    if (!sessionId) return;
    const loadReport = async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await apiClient.get(
          `/mock-interview/sessions/${encodeURIComponent(sessionId)}`
        );
        let data: MockSessionDetail = res.data?.data;
        if (data && data.status !== "completed") {
          const compRes = await apiClient.post(
            `/mock-interview/sessions/${encodeURIComponent(sessionId)}/complete`,
            { ended_early: true }
          );
          data = compRes.data?.data || data;
        }
        setSession(data);
        if (data?.review_items?.[0]?.question_id) {
          setExpandedQids({ [data.review_items[0].question_id]: true });
        }
      } catch (err: any) {
        setError(err?.response?.data?.detail || "Could not load scorecard report.");
      } finally {
        setLoading(false);
      }
    };
    loadReport();
  }, [sessionId]);

  if (loading) {
    return (
      <div className="space-y-5">
        <Skeleton className="h-36 w-full rounded-3xl" />
        <Skeleton className="h-56 w-full rounded-2xl" />
        <Skeleton className="h-80 w-full rounded-2xl" />
      </div>
    );
  }

  if (!session || !session.scores) {
    return (
      <Card className="p-8 text-center space-y-4">
        <p className="text-sm font-bold text-rose-600">
          {error || "Scorecard unavailable"}
        </p>
        <button
          type="button"
          onClick={() => router.push("/mock-interview")}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-brand-indigo text-white text-xs font-bold cursor-pointer"
        >
          <ArrowLeft className="w-4 h-4" />
          Back to Mock Interview Studio
        </button>
      </Card>
    );
  }

  const { overall_score, performance_tier, dimensions } = session.scores;
  const dimensionList = [
    { key: "role_alignment", label: "Role / JD Alignment", item: dimensions.role_alignment },
    {
      key: "technical_knowledge",
      label: "Technical / Domain Knowledge",
      item: dimensions.technical_knowledge,
    },
    {
      key: "communication_clarity",
      label: "Communication & Clarity",
      item: dimensions.communication_clarity,
    },
    { key: "problem_solving", label: "Problem Solving", item: dimensions.problem_solving },
  ];

  return (
    <div className="space-y-6 pb-10">
      {/* Top Scorecard Summary Banner */}
      <Card className="p-6 sm:p-8 bg-gradient-to-r from-indigo-50/70 via-white to-emerald-50/50 border-indigo-200/80">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div className="space-y-2.5">
            <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-indigo-100 text-brand-indigo text-xs font-bold">
              <Award className="w-3.5 h-3.5" />
              Student Performance Scorecard
            </div>
            <h1 className="text-2xl sm:text-3xl font-extrabold text-brand-slate tracking-tight">
              {session.title}
            </h1>
            <div className="flex flex-wrap items-center gap-2 text-xs text-brand-muted">
              <span className="px-2.5 py-0.5 rounded-lg bg-white border border-slate-200 font-semibold text-brand-slate">
                {session.interview_format === "voice_ai" ? "Voice AI" : "Standard Text"}
              </span>
              <span className="px-2.5 py-0.5 rounded-lg bg-white border border-slate-200 font-semibold text-brand-slate">
                {session.industry}
              </span>
              <span className="px-2.5 py-0.5 rounded-lg bg-white border border-slate-200 font-semibold text-brand-slate">
                {session.answered_count}/{session.question_count} Questions Answered
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-2.5 pt-2">
              <button
                type="button"
                onClick={() =>
                  router.push(
                    `/mock-interview?replaySessionId=${encodeURIComponent(session.session_id)}`
                  )
                }
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-brand-indigo hover:bg-indigo-700 text-white text-xs font-bold shadow-xs transition cursor-pointer"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                Practice Again (Same JD)
              </button>
              <button
                type="button"
                onClick={() => router.push("/mock-interview")}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-brand-slate text-xs font-bold transition cursor-pointer"
              >
                <ArrowLeft className="w-3.5 h-3.5" />
                Back to Mock Interview Studio
              </button>
            </div>
          </div>

          <div className="flex items-center gap-4 bg-white rounded-3xl border border-slate-200/90 px-6 py-5 shadow-xs shrink-0 self-start md:self-center">
            <div className="text-center">
              <p className="text-[11px] font-bold uppercase tracking-wider text-brand-muted">
                Overall Score
              </p>
              <p className="text-4xl font-extrabold text-brand-slate tabular-nums mt-0.5">
                {overall_score}
                <span className="text-base font-bold text-brand-muted">/100</span>
              </p>
              <span
                className={`inline-block mt-1.5 px-3 py-0.5 rounded-full border text-xs font-bold ${scoreColor(
                  overall_score
                )}`}
              >
                {performance_tier}
              </span>
            </div>
          </div>
        </div>
      </Card>

      {/* Multi-Dimensional Breakdown */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {dimensionList.map(({ key, label, item }) => (
          <Card key={key} className="p-5 space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-brand-muted">
                {label}
              </h3>
              <span className="text-lg font-extrabold text-brand-slate tabular-nums">
                {item.score}%
              </span>
            </div>
            <div className="w-full h-2 rounded-full bg-slate-100 overflow-hidden">
              <div
                className="h-full rounded-full bg-gradient-to-r from-brand-indigo to-brand-emerald"
                style={{ width: `${item.score}%` }}
              />
            </div>
            <p className="text-xs text-slate-600 leading-relaxed">{item.reason}</p>
          </Card>
        ))}
      </div>

      {/* Top Strengths & Areas to Improve */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <Card className="p-6 space-y-3 bg-emerald-50/40 border-emerald-200/80">
          <h2 className="text-sm font-bold text-emerald-900 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-brand-emerald" />
            Top Strengths
          </h2>
          <ul className="space-y-2 text-xs sm:text-sm text-emerald-950 list-disc pl-5">
            {session.strengths.map((s, i) => (
              <li key={i} className="leading-relaxed">
                {s}
              </li>
            ))}
          </ul>
        </Card>

        <Card className="p-6 space-y-3 bg-amber-50/40 border-amber-200/80">
          <h2 className="text-sm font-bold text-amber-900 flex items-center gap-2">
            <TrendingUp className="w-4 h-4 text-amber-600" />
            Key Areas to Improve
          </h2>
          <ul className="space-y-2 text-xs sm:text-sm text-amber-950 list-disc pl-5">
            {session.improvements.map((imp, i) => (
              <li key={i} className="leading-relaxed">
                {imp}
              </li>
            ))}
          </ul>
        </Card>
      </div>

      {/* Question-by-Question Review Accordion */}
      <Card className="p-6 space-y-4">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div>
            <h2 className="text-base font-bold text-brand-slate">
              Question-by-Question Review
            </h2>
            <p className="text-xs text-brand-muted">
              Inspect your responses, targeted feedback, and suggested ideal answers to
              level up
            </p>
          </div>
        </div>

        <div className="space-y-3">
          {session.review_items.map((item) => {
            const expanded = Boolean(expandedQids[item.question_id]);
            return (
              <div
                key={item.question_id}
                className="rounded-2xl border border-slate-200/90 overflow-hidden bg-white"
              >
                <button
                  type="button"
                  onClick={() =>
                    setExpandedQids((prev) => ({
                      ...prev,
                      [item.question_id]: !prev[item.question_id],
                    }))
                  }
                  className="w-full px-5 py-4 flex items-center justify-between gap-4 text-left hover:bg-slate-50/80 transition cursor-pointer"
                >
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-extrabold text-brand-indigo">
                        Q{item.index}
                      </span>
                      <span className="px-2 py-0.5 rounded-full bg-slate-100 text-[10px] font-bold uppercase text-slate-700">
                        {item.round.replace("_", " ")}
                      </span>
                      {item.is_followup && (
                        <span className="px-2 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-[10px] font-bold text-emerald-800">
                          Follow-Up
                        </span>
                      )}
                      <span className="text-[11px] font-medium text-brand-muted">
                        {item.topic}
                      </span>
                    </div>
                    <p className="text-sm font-bold text-brand-slate line-clamp-2">
                      {item.question_text}
                    </p>
                  </div>

                  <div className="flex items-center gap-3 shrink-0">
                    {item.answered && item.score != null ? (
                      <span
                        className={`px-3 py-1 rounded-full border text-xs font-extrabold tabular-nums ${scoreColor(
                          item.score
                        )}`}
                      >
                        {item.score}/100
                      </span>
                    ) : (
                      <span className="px-3 py-1 rounded-full bg-slate-100 text-slate-500 text-xs font-semibold">
                        Unanswered
                      </span>
                    )}
                    {expanded ? (
                      <ChevronUp className="w-4 h-4 text-slate-400" />
                    ) : (
                      <ChevronDown className="w-4 h-4 text-slate-400" />
                    )}
                  </div>
                </button>

                {expanded && (
                  <div className="px-5 pb-5 pt-2 border-t border-slate-100 space-y-4 bg-slate-50/40 text-xs sm:text-sm">
                    <div className="space-y-1">
                      <p className="text-[11px] font-bold uppercase tracking-wider text-brand-muted">
                        Your Answer
                      </p>
                      <p className="p-3.5 rounded-xl bg-white border border-slate-200/80 text-slate-700 whitespace-pre-line leading-relaxed">
                        {item.answer_text || "No response submitted for this question."}
                      </p>
                    </div>

                    {item.code_submission && (
                      <div className="space-y-1.5">
                        <p className="text-[11px] font-bold uppercase tracking-wider text-violet-800 flex items-center gap-1">
                          <Code2 className="w-3.5 h-3.5" />
                          Submitted Code ({item.code_language})
                        </p>
                        <pre className="p-3.5 rounded-xl bg-slate-950 text-slate-100 font-mono text-xs overflow-x-auto">
                          {item.code_submission}
                        </pre>
                      </div>
                    )}

                    {item.feedback && (
                      <div className="p-3.5 rounded-xl bg-indigo-50/70 border border-indigo-200/80 space-y-1">
                        <p className="text-[11px] font-bold uppercase tracking-wider text-brand-indigo flex items-center gap-1">
                          <AlertTriangle className="w-3.5 h-3.5" />
                          Targeted Feedback
                        </p>
                        <p className="text-slate-700 leading-relaxed">{item.feedback}</p>
                      </div>
                    )}

                    {item.suggested_ideal_answer && (
                      <div className="p-3.5 rounded-xl bg-emerald-50/70 border border-emerald-200/80 space-y-1">
                        <p className="text-[11px] font-bold uppercase tracking-wider text-emerald-800 flex items-center gap-1">
                          <Sparkles className="w-3.5 h-3.5" />
                          Suggested Ideal Answer
                        </p>
                        <p className="text-emerald-950 leading-relaxed">
                          {item.suggested_ideal_answer}
                        </p>
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </Card>
    </div>
  );
}
