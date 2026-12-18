"use client";

import React, { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertCircle,
  ArrowLeft,
  Award,
  BrainCircuit,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  Clock,
  Eye,
  HelpCircle,
  Layers,
  ListChecks,
  MessageSquare,
  Play,
  RotateCcw,
  Sparkles,
  Timer,
  Trash2,
  XCircle,
} from "lucide-react";
import { apiClient } from "@/lib/api-client";
import { PageHeader, Skeleton } from "@/components/ui/Feedback";
import { Badge, Card } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";

type DifficultyLevel = "easy" | "medium" | "hard";
type SourceChoice = "bank" | "ai";
type QuizPhase = "setup" | "active" | "review";
type StreamKey = "it" | "core" | "business" | "custom";

interface QuizQuestion {
  id: string;
  topic?: string;
  question: string;
  options: string[];
}

interface Quiz {
  quiz_id: string;
  stream?: "it" | "core" | "business";
  session_id?: string | null;
  title: string;
  skill: string;
  description?: string;
  question_count?: number;
  pass_threshold?: number;
  difficulty?: DifficultyLevel;
  timer_minutes?: number;
  source?: string;
  notice?: string | null;
  questions: QuizQuestion[];
  questions_by_difficulty?: Partial<Record<DifficultyLevel, QuizQuestion[]>>;
}

interface ReviewItem {
  id: string;
  topic: string;
  question: string;
  options: string[];
  selected_index: number | null;
  correct_index: number;
  is_correct: boolean;
  explanation: string;
}

interface TopicStat {
  topic: string;
  correct: number;
  total: number;
  percent: number;
  status: "strong" | "developing" | "weak";
}

interface TopicBreakdown {
  topics: TopicStat[];
  strong_topics: string[];
  weak_topics: string[];
  summary: string;
}

interface SubmitResult {
  attempt_id: string;
  quiz_id: string;
  title: string;
  skill: string;
  score: number;
  correct: number;
  total: number;
  passed: boolean;
  badge: string | null;
  difficulty?: DifficultyLevel;
  timer_minutes?: number;
  time_spent_seconds?: number | null;
  source?: string;
  submitted_at: string | null;
  topic_breakdown?: TopicBreakdown;
  review: ReviewItem[];
}

interface EarnedBadge {
  quiz_id: string;
  skill: string;
  badge: string;
  best_score: number;
  attempts_count: number;
  earned_at: string | null;
}

interface AttemptSummary {
  attempt_id: string;
  quiz_id: string;
  title: string;
  skill: string;
  score: number;
  correct: number;
  total: number;
  passed: boolean;
  badge: string | null;
  difficulty?: DifficultyLevel;
  timer_minutes?: number;
  time_spent_seconds?: number | null;
  source?: string;
  submitted_at: string | null;
}

interface RecommendedQuiz {
  kind: "track" | "custom";
  quiz_id: string;
  title: string;
  skill: string;
  custom_skill: string | null;
  reason: string;
  verified: boolean;
  best_score: number | null;
}

interface RecommendationsData {
  has_resume: boolean;
  resume_title: string | null;
  target_role: string | null;
  domain_type: "tech" | "core" | "non_tech" | "none";
  default_stream?: StreamKey;
  extracted_skills: string[];
  recommendations: RecommendedQuiz[];
}

const ACTIVE_DRAFT_STORAGE_KEY = "job360_active_assessment_v1";
const HISTORY_PAGE_SIZE = 15;
const BUSINESS_QUIZ_IDS = new Set([
  "hr",
  "finance",
  "marketing",
  "sales",
  "operations",
  "aptitude",
]);

interface ActiveQuizDraft {
  activeQuiz: Quiz;
  activeStream: StreamKey;
  answers: Record<string, number>;
  currentIdx: number;
  viewMode: "step" | "all";
  startedAtMs: number;
  deadlineMs: number | null;
}

function shuffleQuestions<T>(items: T[]): T[] {
  const copy = [...items];
  for (let i = copy.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1));
    [copy[i], copy[j]] = [copy[j], copy[i]];
  }
  return copy;
}

function saveActiveDraft(draft: ActiveQuizDraft): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(ACTIVE_DRAFT_STORAGE_KEY, JSON.stringify(draft));
  } catch {
    // Ignore storage quota errors silently
  }
}

function loadActiveDraft(): ActiveQuizDraft | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(ACTIVE_DRAFT_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as ActiveQuizDraft;
    if (!parsed?.activeQuiz || !Array.isArray(parsed.activeQuiz.questions) || parsed.activeQuiz.questions.length === 0) {
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

function clearActiveDraft(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(ACTIVE_DRAFT_STORAGE_KEY);
  } catch {
    // Ignore storage errors
  }
}

const CUSTOM_SKILL_PRESETS = [
  "Mechanical CAD & HVAC",
  "Embedded C & VLSI",
  "HR Talent Acquisition",
  "Financial Modeling",
  "Clinical Staff Nurse",
  "Python FastAPI",
];

const STREAM_TABS: { key: StreamKey; label: string }[] = [
  { key: "it", label: "IT & Software" },
  { key: "core", label: "Core Engineering" },
  { key: "business", label: "Business & Aptitude" },
  { key: "custom", label: "Any Role / Paste JD" },
];

const TIMER_OPTIONS = [
  { label: "No Timer", minutes: 0 },
  { label: "15 Min", minutes: 15 },
  { label: "20 Min", minutes: 20 },
];

const DIFFICULTY_OPTIONS: { label: string; value: DifficultyLevel; hint: string }[] = [
  { label: "Easy", value: "easy", hint: "Core fundamentals & syntax" },
  { label: "Medium", value: "medium", hint: "Realistic interview scenarios" },
  { label: "Hard", value: "hard", hint: "Edge cases, concurrency & architecture" },
];

function renderInlineCode(text: string): React.ReactNode[] {
  const parts = (text || "").split(/(`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code
          key={idx}
          className="px-1.5 py-0.5 mx-0.5 rounded bg-slate-100 text-brand-indigo font-mono text-[12px]"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

function formatDateLabel(iso: string | null): string {
  if (!iso) return "";
  try {
    return new Date(iso).toLocaleDateString(undefined, {
      month: "short",
      day: "numeric",
      year: "numeric",
    });
  } catch {
    return "";
  }
}

function formatClock(totalSeconds: number): string {
  const safe = Math.max(0, totalSeconds);
  const mins = Math.floor(safe / 60);
  const secs = safe % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

function AssessmentsContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const trackParam = searchParams.get("track");
  const customParam = searchParams.get("custom");

  const [quizzes, setQuizzes] = useState<Quiz[]>([]);
  const [activeStream, setActiveStream] = useState<StreamKey>("it");
  const [activeQuiz, setActiveQuiz] = useState<Quiz | null>(null);
  const [customMode, setCustomMode] = useState(false);
  const [phase, setPhase] = useState<QuizPhase>("setup");
  const [recs, setRecs] = useState<RecommendationsData | null>(null);

  // Pre-quiz setup selections (never mutate active quiz or start timer until Start Assessment)
  const [selectedDifficulty, setSelectedDifficulty] = useState<DifficultyLevel>("medium");
  const [selectedTimerMinutes, setSelectedTimerMinutes] = useState<number>(0);
  const [sourceChoice, setSourceChoice] = useState<SourceChoice>("bank");

  // Running quiz state
  const [secondsLeft, setSecondsLeft] = useState<number | null>(null);
  const [viewMode, setViewMode] = useState<"step" | "all">("step");
  const [currentIdx, setCurrentIdx] = useState(0);

  // Custom Skill / JD inputs
  const [customSkill, setCustomSkill] = useState("");
  const [customJd, setCustomJd] = useState("");
  const [startingQuiz, setStartingQuiz] = useState(false);

  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [result, setResult] = useState<SubmitResult | null>(null);
  const [badges, setBadges] = useState<EarnedBadge[]>([]);
  const [attempts, setAttempts] = useState<AttemptSummary[]>([]);
  const [totalAttempts, setTotalAttempts] = useState<number | null>(null);
  const [hasMoreAttempts, setHasMoreAttempts] = useState(false);
  const [historyLimit, setHistoryLimit] = useState(HISTORY_PAGE_SIZE);
  const [loadingMoreHistory, setLoadingMoreHistory] = useState(false);
  const [showHistory, setShowHistory] = useState(false);

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [loadingReviewId, setLoadingReviewId] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [confirmExitActive, setConfirmExitActive] = useState(false);
  const [restoredDraftNotice, setRestoredDraftNotice] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const startedAtRef = useRef<number>(Date.now());
  const deadlineAtRef = useRef<number | null>(null);
  const autoSubmittedRef = useRef<boolean>(false);
  const answersRef = useRef<Record<string, number>>({});
  answersRef.current = answers;

  const loadHistory = async (requestedLimit?: number) => {
    const effectiveLimit = requestedLimit ?? historyLimit;
    try {
      const [histRes, recRes] = await Promise.all([
        apiClient.get("/assessments/history", {
          params: { limit: effectiveLimit, offset: 0 },
        }),
        apiClient.get("/assessments/recommendations").catch(() => null),
      ]);
      const data = histRes.data?.data;
      if (data) {
        setBadges(Array.isArray(data.badges) ? data.badges : []);
        const nextAttempts = Array.isArray(data.attempts) ? data.attempts : [];
        setAttempts(nextAttempts);
        setTotalAttempts(
          typeof data.total_attempts === "number" ? data.total_attempts : nextAttempts.length
        );
        setHasMoreAttempts(Boolean(data.has_more));
      }
      const recData = recRes?.data?.data;
      if (recData) {
        setRecs(recData);
      }
    } catch {
      // Keep UI usable even if history fetch fails silently
    }
  };

  const handleLoadMoreHistory = async () => {
    if (loadingMoreHistory || !hasMoreAttempts) return;
    const nextLimit = historyLimit + HISTORY_PAGE_SIZE;
    setLoadingMoreHistory(true);
    try {
      setHistoryLimit(nextLimit);
      await loadHistory(nextLimit);
    } finally {
      setLoadingMoreHistory(false);
    }
  };

  useEffect(() => {
    let active = true;
    const loadAll = async () => {
      try {
        const [quizRes, histRes, recRes] = await Promise.all([
          apiClient.get("/assessments/quizzes"),
          apiClient
            .get("/assessments/history", { params: { limit: HISTORY_PAGE_SIZE, offset: 0 } })
            .catch(() => null),
          apiClient.get("/assessments/recommendations").catch(() => null),
        ]);
        if (!active) return;
        const list: Quiz[] = quizRes.data?.data || [];
        setQuizzes(list);
        const histData = histRes?.data?.data;
        if (histData) {
          setBadges(Array.isArray(histData.badges) ? histData.badges : []);
          const nextAttempts = Array.isArray(histData.attempts) ? histData.attempts : [];
          setAttempts(nextAttempts);
          setTotalAttempts(
            typeof histData.total_attempts === "number" ? histData.total_attempts : nextAttempts.length
          );
          setHasMoreAttempts(Boolean(histData.has_more));
        }
        const recData: RecommendationsData | undefined = recRes?.data?.data;
        if (recData) {
          setRecs(recData);
        }

        const savedDraft = !customParam && !trackParam ? loadActiveDraft() : null;
        if (savedDraft) {
          setActiveStream(savedDraft.activeStream || "it");
          setActiveQuiz(savedDraft.activeQuiz);
          setCustomMode(false);
          setAnswers(savedDraft.answers || {});
          setCurrentIdx(savedDraft.currentIdx || 0);
          setViewMode(savedDraft.viewMode === "all" ? "all" : "step");
          startedAtRef.current = savedDraft.startedAtMs || Date.now();
          deadlineAtRef.current = savedDraft.deadlineMs ?? null;
          autoSubmittedRef.current = false;
          if (savedDraft.deadlineMs !== null && savedDraft.deadlineMs !== undefined) {
            const rem = Math.max(0, Math.ceil((savedDraft.deadlineMs - Date.now()) / 1000));
            setSecondsLeft(rem);
          } else {
            setSecondsLeft(null);
          }
          setRestoredDraftNotice("Resumed your in-progress quiz after page reload.");
          setPhase("active");
          return;
        }

        if (customParam && customParam.trim()) {
          setCustomSkill(customParam.trim());
          setActiveStream("custom");
          setCustomMode(true);
          if (list.length > 0) setActiveQuiz(list[0]);
        } else if (trackParam && list.length > 0) {
          const matched = list.find(
            (q) => q.quiz_id.toLowerCase() === trackParam.trim().toLowerCase()
          );
          if (matched) {
            setActiveStream((matched.stream as StreamKey) || "it");
            setActiveQuiz(matched);
          } else {
            setActiveQuiz(list[0]);
          }
        } else if (recData?.default_stream && list.length > 0) {
          const targetStream = recData.default_stream;
          if (targetStream === "custom") {
            const firstCustom = recData.recommendations?.find((r) => r.kind === "custom");
            if (firstCustom) {
              setCustomSkill(firstCustom.custom_skill || firstCustom.skill || firstCustom.title);
            }
            setActiveStream("custom");
            setCustomMode(true);
            setActiveQuiz(list[0]);
          } else {
            setActiveStream(targetStream);
            const firstRecTrack = recData.recommendations?.find((r) => r.kind === "track");
            const recMatch = firstRecTrack
              ? list.find((q) => q.quiz_id === firstRecTrack.quiz_id)
              : undefined;
            const streamFirst = list.find((q) => (q.stream || "it") === targetStream);
            setActiveQuiz(recMatch || streamFirst || list[0]);
          }
        } else if (list.length > 0) {
          setActiveQuiz(list[0]);
        }
      } catch {
        if (active) setErrorMsg("Unable to load skill assessments right now.");
      } finally {
        if (active) setLoading(false);
      }
    };
    loadAll();
    return () => {
      active = false;
    };
  }, [customParam, trackParam]);

  const badgeByQuizId = useMemo(() => {
    const map: Record<string, EarnedBadge> = {};
    for (const b of badges) {
      map[b.quiz_id] = b;
    }
    return map;
  }, [badges]);

  const handleLaunchRecommendation = (rec: RecommendedQuiz) => {
    if (rec.kind === "track") {
      const matched = quizzes.find((q) => q.quiz_id === rec.quiz_id);
      if (matched) {
        setActiveStream((matched.stream as StreamKey) || "it");
        handleSelectTrackTab(matched);
        return;
      }
    }
    setActiveStream("custom");
    setCustomMode(true);
    setCustomSkill(rec.custom_skill || rec.skill || rec.title);
    enterSetupState();
  };

  const handleSelectStreamTab = (streamKey: StreamKey) => {
    setActiveStream(streamKey);
    if (streamKey === "custom") {
      setCustomMode(true);
      enterSetupState();
      return;
    }
    setCustomMode(false);
    const firstInStream = quizzes.find((q) => (q.stream || "it") === streamKey);
    if (firstInStream) {
      setActiveQuiz(firstInStream);
    }
    enterSetupState();
  };

  const handleOpenCopilotForWeakTopics = (resData: SubmitResult) => {
    const weakList = resData.topic_breakdown?.weak_topics || [];
    const developing = (resData.topic_breakdown?.topics || [])
      .filter((t) => t.status === "developing")
      .map((t) => `${t.topic} (${t.correct}/${t.total})`);
    const focusTopics = (weakList.length > 0 ? weakList : developing).slice(0, 5);
    const extraCount = Math.max(0, (weakList.length > 0 ? weakList.length : developing.length) - 5);
    const topicPhrase =
      focusTopics.length > 0
        ? `focusing first on these weak topics: ${focusTopics.join(", ")}${
            extraCount > 0 ? ` (+${extraCount} more)` : ""
          }`
        : `to raise my score above 60%+`;
    const prompt = `I scored ${resData.score}% on my ${resData.skill} job skill assessment. Please give me a focused career-prep revision plan with practical examples and interview practice questions, ${topicPhrase}.`;
    router.push(`/coaching?prompt=${encodeURIComponent(prompt)}`);
  };

  const handleOpenMockInterview = (resData: SubmitResult) => {
    const matchedTrack = quizzes.find((q) => q.quiz_id === resData.quiz_id);
    const isBusinessOrCustom =
      resData.quiz_id.startsWith("custom-") ||
      BUSINESS_QUIZ_IDS.has(resData.quiz_id) ||
      matchedTrack?.stream === "business";
    const interviewType = isBusinessOrCustom ? "BEHAVIORAL" : "TECHNICAL";
    const weakNames = (resData.topic_breakdown?.topics || [])
      .filter((t) => t.status !== "strong")
      .map((t) => t.topic)
      .slice(0, 3);
    const focus = weakNames.length > 0
      ? `${resData.skill}: ${weakNames.join(", ")}`
      : resData.skill;
    router.push(
      `/interview?type=${encodeURIComponent(interviewType)}&focus=${encodeURIComponent(focus)}`
    );
  };

  const enterSetupState = useCallback(() => {
    clearActiveDraft();
    deadlineAtRef.current = null;
    setConfirmExitActive(false);
    setRestoredDraftNotice(null);
    setPhase("setup");
    setAnswers({});
    setResult(null);
    setErrorMsg(null);
    setCurrentIdx(0);
    setSecondsLeft(null);
    autoSubmittedRef.current = false;
  }, []);

  const beginActiveRun = useCallback((quizToRun: Quiz, timerMins: number) => {
    const nowMs = Date.now();
    clearActiveDraft();
    setConfirmExitActive(false);
    setRestoredDraftNotice(null);
    setActiveQuiz(quizToRun);
    setCustomMode(false);
    setAnswers({});
    setResult(null);
    setErrorMsg(null);
    setCurrentIdx(0);
    startedAtRef.current = nowMs;
    deadlineAtRef.current = timerMins > 0 ? nowMs + timerMins * 60_000 : null;
    autoSubmittedRef.current = false;
    setSecondsLeft(timerMins > 0 ? timerMins * 60 : null);
    setPhase("active");
  }, []);

  const handleSelectTrackTab = (quiz: Quiz) => {
    setCustomMode(false);
    setActiveQuiz(quiz);
    enterSetupState();
  };

  const handleSelectDifficulty = (diff: DifficultyLevel) => {
    setSelectedDifficulty(diff);
  };

  const handleStartCuratedAssessment = async () => {
    if (!activeQuiz || startingQuiz) return;
    setErrorMsg(null);

    const catalogMatch = quizzes.find((q) => q.quiz_id === activeQuiz.quiz_id);
    const needsAiCall = sourceChoice === "ai";

    if (!needsAiCall && catalogMatch) {
      const bankQuestions =
        catalogMatch.questions_by_difficulty?.[selectedDifficulty] ||
        catalogMatch.questions;
      beginActiveRun(
        {
          ...catalogMatch,
          questions: bankQuestions,
          difficulty: selectedDifficulty,
          timer_minutes: selectedTimerMinutes,
          source: "bank",
          notice: null,
        },
        selectedTimerMinutes
      );
      return;
    }

    setStartingQuiz(true);
    try {
      const res = await apiClient.post("/assessments/generate", {
        quiz_id: catalogMatch ? catalogMatch.quiz_id : activeQuiz.quiz_id,
        difficulty: selectedDifficulty,
        timer_minutes: selectedTimerMinutes,
        prefer_fresh_ai: true,
      });
      const generated: Quiz | undefined = res.data?.data;
      if (generated && Array.isArray(generated.questions) && generated.questions.length > 0) {
        beginActiveRun(generated, generated.timer_minutes ?? selectedTimerMinutes);
      }
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { error?: { message?: string }; detail?: string } } })
          ?.response?.data?.error?.message ||
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        "Could not generate quiz questions right now. Please try again.";
      setErrorMsg(detail);
    } finally {
      setStartingQuiz(false);
    }
  };

  const handleStartCustomAssessment = async () => {
    if (startingQuiz) return;
    if (!customSkill.trim() && !customJd.trim()) {
      setErrorMsg("Enter a skill or role (JD is optional) to generate your quiz.");
      return;
    }
    setErrorMsg(null);
    setStartingQuiz(true);
    try {
      const res = await apiClient.post("/assessments/generate", {
        custom_skill: customSkill.trim() || undefined,
        job_description: customJd.trim() || undefined,
        difficulty: selectedDifficulty,
        timer_minutes: selectedTimerMinutes,
        prefer_fresh_ai: true,
      });
      const generated: Quiz | undefined = res.data?.data;
      if (generated && Array.isArray(generated.questions) && generated.questions.length > 0) {
        beginActiveRun(generated, generated.timer_minutes ?? selectedTimerMinutes);
      }
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { error?: { message?: string }; detail?: string } } })
          ?.response?.data?.error?.message ||
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        "Live AI quiz generation is temporarily busy. Please try again shortly.";
      setErrorMsg(detail);
    } finally {
      setStartingQuiz(false);
    }
  };

  const handleSubmit = useCallback(async () => {
    if (!activeQuiz || submitting) return;
    setErrorMsg(null);
    setSubmitting(true);
    const elapsedSec = Math.max(
      0,
      Math.round((Date.now() - startedAtRef.current) / 1000)
    );
    try {
      const res = await apiClient.post("/assessments/submit", {
        quiz_id: activeQuiz.quiz_id,
        session_id: activeQuiz.session_id || undefined,
        answers: answersRef.current,
        difficulty: activeQuiz.difficulty || selectedDifficulty,
        timer_minutes: activeQuiz.timer_minutes ?? selectedTimerMinutes,
        time_spent_seconds: elapsedSec,
      });
      const submitted: SubmitResult = res.data?.data;
      clearActiveDraft();
      deadlineAtRef.current = null;
      setRestoredDraftNotice(null);
      setResult(submitted);
      setSecondsLeft(null);
      setPhase("review");
      await loadHistory();
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { error?: { message?: string }; detail?: string } } })
          ?.response?.data?.error?.message ||
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        "Failed to submit assessment. Please try again.";
      setErrorMsg(detail);
    } finally {
      setSubmitting(false);
    }
  }, [activeQuiz, selectedDifficulty, selectedTimerMinutes, submitting]);

  // Persist active quiz answers & deadline across accidental refreshes, and warn before closing tab
  useEffect(() => {
    if (phase !== "active" || customMode || !activeQuiz || result) return;
    saveActiveDraft({
      activeQuiz,
      activeStream,
      answers,
      currentIdx,
      viewMode,
      startedAtMs: startedAtRef.current,
      deadlineMs: deadlineAtRef.current,
    });
  }, [phase, customMode, activeQuiz, activeStream, answers, currentIdx, viewMode, result]);

  useEffect(() => {
    if (phase !== "active" || customMode || result || typeof window === "undefined") return;
    const handleBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", handleBeforeUnload);
    return () => window.removeEventListener("beforeunload", handleBeforeUnload);
  }, [phase, customMode, result]);

  // Countdown tick runs ONLY while quiz is actively running
  useEffect(() => {
    if (phase !== "active" || secondsLeft === null || customMode || !activeQuiz) return;
    if (secondsLeft <= 0) {
      if (!autoSubmittedRef.current && !submitting) {
        autoSubmittedRef.current = true;
        handleSubmit();
      }
      return;
    }
    const id = window.setInterval(() => {
      setSecondsLeft((prev) => {
        if (prev === null) return null;
        if (deadlineAtRef.current !== null) {
          return Math.max(0, Math.ceil((deadlineAtRef.current - Date.now()) / 1000));
        }
        return prev > 0 ? prev - 1 : 0;
      });
    }, 1000);
    return () => window.clearInterval(id);
  }, [phase, secondsLeft, customMode, activeQuiz, submitting, handleSubmit]);

  const handleInspectAttempt = async (attemptId: string) => {
    if (loadingReviewId) return;
    setErrorMsg(null);
    setLoadingReviewId(attemptId);
    try {
      const res = await apiClient.get(`/assessments/attempts/${attemptId}`);
      const detail: SubmitResult | undefined = res.data?.data;
      if (detail) {
        setCustomMode(false);
        const matchedQuiz = quizzes.find((q) => q.quiz_id === detail.quiz_id);
        if (matchedQuiz) {
          setActiveStream((matchedQuiz.stream as StreamKey) || "it");
          const levelKey = detail.difficulty || "medium";
          setActiveQuiz({
            ...matchedQuiz,
            questions:
              matchedQuiz.questions_by_difficulty?.[levelKey] ||
              matchedQuiz.questions,
            difficulty: levelKey,
            source: detail.source || "bank",
          });
        } else {
          setActiveQuiz({
            quiz_id: detail.quiz_id,
            title: detail.title,
            skill: detail.skill,
            difficulty: detail.difficulty || "medium",
            source: detail.source || "ai",
            questions: (detail.review || []).map((item) => ({
              id: item.id,
              topic: item.topic,
              question: item.question,
              options: item.options,
            })),
          });
        }
        const restoredAnswers: Record<string, number> = {};
        for (const item of detail.review || []) {
          if (item.selected_index !== null && item.selected_index !== undefined) {
            restoredAnswers[item.id] = item.selected_index;
          }
        }
        setAnswers(restoredAnswers);
        setResult(detail);
        setSecondsLeft(null);
        setPhase("review");
      }
    } catch {
      setErrorMsg("Unable to load attempt review.");
    } finally {
      setLoadingReviewId(null);
    }
  };

  const handleDeleteAttempt = async (attemptId: string) => {
    if (deletingId) return;
    setErrorMsg(null);
    setDeletingId(attemptId);
    try {
      const res = await apiClient.delete(`/assessments/attempts/${attemptId}`);
      const data = res.data?.data;
      if (data) {
        setBadges(Array.isArray(data.badges) ? data.badges : []);
        setAttempts(Array.isArray(data.attempts) ? data.attempts : []);
      }
      if (result?.attempt_id === attemptId) {
        enterSetupState();
      }
      setConfirmDeleteId(null);
      await loadHistory();
    } catch {
      setErrorMsg("Unable to delete attempt right now.");
    } finally {
      setDeletingId(null);
    }
  };

  const handleRetakeFromReview = async () => {
    if (!activeQuiz || startingQuiz) return;
    const catalogMatch = quizzes.find((q) => q.quiz_id === activeQuiz.quiz_id);
    if (catalogMatch) {
      const levelKey = activeQuiz.difficulty || selectedDifficulty;
      const bankPool =
        catalogMatch.questions_by_difficulty?.[levelKey] || catalogMatch.questions;
      beginActiveRun(
        {
          ...catalogMatch,
          questions: shuffleQuestions(bankPool),
          session_id: undefined,
          difficulty: levelKey,
          timer_minutes: activeQuiz.timer_minutes ?? selectedTimerMinutes,
          source: "bank",
          notice: null,
        },
        activeQuiz.timer_minutes ?? selectedTimerMinutes
      );
      return;
    }
    await handleRegenerateFromReview();
  };

  const handleRegenerateFromReview = async () => {
    if (!activeQuiz || startingQuiz) return;
    if (activeQuiz.quiz_id.startsWith("custom-")) {
      setErrorMsg(null);
      setStartingQuiz(true);
      try {
        const res = await apiClient.post("/assessments/generate", {
          custom_skill: activeQuiz.skill || customSkill.trim() || undefined,
          job_description: customJd.trim() || undefined,
          difficulty: activeQuiz.difficulty || selectedDifficulty,
          timer_minutes: selectedTimerMinutes,
          prefer_fresh_ai: true,
        });
        const generated: Quiz | undefined = res.data?.data;
        if (generated && generated.questions?.length > 0) {
          beginActiveRun(generated, generated.timer_minutes ?? selectedTimerMinutes);
        }
      } catch (err: unknown) {
        const detail =
          (err as { response?: { data?: { error?: { message?: string }; detail?: string } } })
            ?.response?.data?.error?.message ||
          (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
          "Could not generate a fresh quiz right now. Please try again.";
        setErrorMsg(detail);
      } finally {
        setStartingQuiz(false);
      }
      return;
    }

    setSourceChoice("ai");
    setErrorMsg(null);
    setStartingQuiz(true);
    try {
      const res = await apiClient.post("/assessments/generate", {
        quiz_id: activeQuiz.quiz_id,
        difficulty: selectedDifficulty,
        timer_minutes: selectedTimerMinutes,
        prefer_fresh_ai: true,
      });
      const generated: Quiz | undefined = res.data?.data;
      if (generated && generated.questions?.length > 0) {
        beginActiveRun(generated, generated.timer_minutes ?? selectedTimerMinutes);
      }
    } catch {
      setErrorMsg("Could not generate a fresh AI set right now.");
    } finally {
      setStartingQuiz(false);
    }
  };

  const totalQuestions = activeQuiz?.questions.length || 0;
  const answeredCount = activeQuiz
    ? activeQuiz.questions.filter((q) => answers[q.id] !== undefined).length
    : 0;

  const safeIdx = Math.min(currentIdx, Math.max(0, totalQuestions - 1));
  const currentQuestion = activeQuiz?.questions[safeIdx];

  const renderQuestionBlock = (item: QuizQuestion, idx: number) => (
    <div key={item.id} className="space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="text-sm font-bold text-brand-slate leading-relaxed">
          {idx + 1}. {renderInlineCode(item.question)}
        </p>
        {item.topic && (
          <span className="px-2 py-0.5 rounded-md bg-slate-100 text-xs font-medium text-slate-600 shrink-0">
            {item.topic}
          </span>
        )}
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        {item.options.map((opt, optIdx) => (
          <label
            key={optIdx}
            className={`p-3.5 rounded-xl border text-xs font-medium cursor-pointer flex items-start gap-2.5 transition ${
              answers[item.id] === optIdx
                ? "bg-indigo-50 border-brand-indigo text-brand-indigo font-semibold"
                : "bg-slate-50/70 border-slate-200 text-brand-slate hover:bg-slate-50"
            }`}
          >
            <input
              type="radio"
              name={item.id}
              checked={answers[item.id] === optIdx}
              onChange={() =>
                setAnswers((prev) => ({ ...prev, [item.id]: optIdx }))
              }
              className="accent-brand-indigo mt-0.5 shrink-0"
            />
            <span className="leading-relaxed">{renderInlineCode(opt)}</span>
          </label>
        ))}
      </div>
    </div>
  );

  return (
    <div className="space-y-6 max-w-4xl">
      <PageHeader
        title="Skill Assessments & Badges"
        badge={<Badge variant="emerald">60%+ Pass Threshold</Badge>}
        description="Configure difficulty and optional timer before starting, pass with 60%+ to earn Verified Skill Badges, and review detailed topic breakdowns."
      />

      {loading ? (
        <Skeleton className="h-80 w-full rounded-2xl" />
      ) : (
        <>
          {/* Step 2: My Verified Badges & Attempt History Strip */}
          <Card
            className={
              badges.length === 0 && attempts.length === 0
                ? "px-4 py-3"
                : "p-5 space-y-4"
            }
          >
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <Award className="w-5 h-5 text-emerald-600" />
                <div>
                  <h2 className="text-sm font-bold text-slate-900">
                    My Verified Badges &amp; History
                  </h2>
                  <p className="text-xs text-slate-500">
                    {badges.length > 0
                      ? `${badges.length} verified badge${badges.length > 1 ? "s" : ""} earned • ${totalAttempts ?? attempts.length} saved attempt${(totalAttempts ?? attempts.length) !== 1 ? "s" : ""}`
                      : "Pass any track with 60%+ to earn your first Verified Skill Badge."}
                  </p>
                </div>
              </div>

              {attempts.length > 0 && (
                <button
                  type="button"
                  onClick={() => setShowHistory((v) => !v)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition cursor-pointer"
                >
                  <Clock className="w-3.5 h-3.5 text-brand-indigo" />
                  <span>
                    {showHistory
                      ? "Hide History"
                      : `Attempt History (${totalAttempts ?? attempts.length})`}
                  </span>
                  {showHistory ? (
                    <ChevronUp className="w-3.5 h-3.5" />
                  ) : (
                    <ChevronDown className="w-3.5 h-3.5" />
                  )}
                </button>
              )}
            </div>

            {badges.length > 0 && (
              <div className="flex flex-wrap gap-2.5">
                {badges.map((b) => (
                  <div
                    key={b.quiz_id}
                    className="inline-flex items-center gap-2 px-3 py-2 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-900"
                  >
                    <Award className="w-4 h-4 text-emerald-600 shrink-0" />
                    <div className="leading-tight">
                      <p className="text-xs font-bold">{b.badge}</p>
                      <p className="text-xs text-emerald-700 tabular-nums">
                        Best: {b.best_score}%
                        {b.earned_at ? ` • ${formatDateLabel(b.earned_at)}` : ""}
                      </p>
                    </div>
                  </div>
                ))}
                {hasMoreAttempts && (
                  <div className="pt-1 flex justify-center">
                    <button
                      type="button"
                      disabled={loadingMoreHistory}
                      onClick={handleLoadMoreHistory}
                      className="px-3.5 py-1.5 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-brand-indigo hover:bg-indigo-50 transition cursor-pointer disabled:opacity-50"
                    >
                      {loadingMoreHistory
                        ? "Loading older attempts..."
                        : `Show More Attempts (${attempts.length} of ${totalAttempts ?? attempts.length})`}
                    </button>
                  </div>
                )}
              </div>
            )}

            {showHistory && attempts.length > 0 && (
              <div className="pt-2 border-t border-slate-100 space-y-2 max-h-60 overflow-y-auto">
                {attempts.map((att) => (
                  <div
                    key={att.attempt_id}
                    className="flex flex-wrap items-center justify-between gap-3 px-3 py-2 rounded-xl bg-slate-50 border border-slate-200/70 text-xs"
                  >
                    <div className="flex flex-wrap items-center gap-2 min-w-0">
                      <span
                        className={`inline-flex items-center px-2 py-0.5 rounded-full font-semibold ${
                          att.passed
                            ? "bg-emerald-100 text-emerald-800"
                            : "bg-amber-100 text-amber-800"
                        }`}
                      >
                        {att.passed ? "Passed" : "Needs 60%+"}
                      </span>
                      <span className="font-semibold text-slate-900 truncate">
                        {att.title}
                      </span>
                      {att.difficulty && (
                        <span className="px-2 py-0.5 rounded bg-white border border-slate-200 text-slate-600 capitalize">
                          {att.difficulty}
                        </span>
                      )}
                      {att.source && (
                        <span className="px-2 py-0.5 rounded bg-white border border-slate-200 text-slate-500 hidden sm:inline">
                          {att.source === "ai" ? "Fresh AI" : "Curated"}
                        </span>
                      )}
                      <span className="text-slate-600 tabular-nums">
                        {att.score}% ({att.correct}/{att.total})
                      </span>
                      {att.time_spent_seconds !== null && att.time_spent_seconds !== undefined && (
                        <span className="text-slate-400 tabular-nums hidden md:inline">
                          • {formatClock(att.time_spent_seconds)}
                        </span>
                      )}
                      {att.submitted_at && (
                        <span className="text-slate-400 hidden sm:inline">
                          • {formatDateLabel(att.submitted_at)}
                        </span>
                      )}
                    </div>

                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        disabled={loadingReviewId === att.attempt_id || deletingId === att.attempt_id}
                        onClick={() => handleInspectAttempt(att.attempt_id)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-slate-200 text-brand-indigo font-semibold hover:bg-indigo-50 transition cursor-pointer disabled:opacity-50"
                      >
                        <Eye className="w-3.5 h-3.5" />
                        <span>
                          {loadingReviewId === att.attempt_id ? "Loading..." : "View Review"}
                        </span>
                      </button>

                      {confirmDeleteId === att.attempt_id ? (
                        <div className="inline-flex items-center gap-1">
                          <button
                            type="button"
                            disabled={deletingId === att.attempt_id}
                            onClick={() => handleDeleteAttempt(att.attempt_id)}
                            title={
                              att.passed
                                ? "Confirm deleting this passed attempt (updates badge)"
                                : "Confirm delete"
                            }
                            className="px-2.5 py-1 rounded-lg bg-rose-600 text-white font-semibold hover:bg-rose-700 transition cursor-pointer disabled:opacity-50"
                          >
                            {deletingId === att.attempt_id
                              ? "Deleting..."
                              : att.passed
                                ? "Delete & Update Badge"
                                : "Confirm"}
                          </button>
                          <button
                            type="button"
                            disabled={deletingId === att.attempt_id}
                            onClick={() => setConfirmDeleteId(null)}
                            className="px-2 py-1 rounded-lg bg-white border border-slate-200 text-slate-600 font-semibold hover:bg-slate-100 transition cursor-pointer"
                          >
                            Cancel
                          </button>
                        </div>
                      ) : (
                        <button
                          type="button"
                          disabled={deletingId === att.attempt_id}
                          onClick={() => setConfirmDeleteId(att.attempt_id)}
                          aria-label={`Delete ${att.title} attempt`}
                          title="Delete attempt from history"
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-slate-200 text-rose-600 font-semibold hover:bg-rose-50 hover:border-rose-200 transition cursor-pointer disabled:opacity-50"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                          <span>Delete</span>
                        </button>
                      )}
                    </div>
                  </div>
                ))}
                {hasMoreAttempts && (
                  <div className="pt-1 flex justify-center">
                    <button
                      type="button"
                      disabled={loadingMoreHistory}
                      onClick={handleLoadMoreHistory}
                      className="px-3.5 py-1.5 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-brand-indigo hover:bg-indigo-50 transition cursor-pointer disabled:opacity-50"
                    >
                      {loadingMoreHistory
                        ? "Loading older attempts..."
                        : `Show More Attempts (${attempts.length} of ${totalAttempts ?? attempts.length})`}
                    </button>
                  </div>
                )}
              </div>
            )}
          </Card>

          {/* Step 6: Recommended for You (Resume & Goal Based — IT & Non-IT) */}
          {recs && (
            <Card className="p-5 space-y-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-sm font-bold text-slate-900">
                      Recommended for You
                    </h2>
                    {recs.domain_type === "core" && (
                      <span className="px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 text-xs font-semibold">
                        Core Engineering Matched
                      </span>
                    )}
                    {recs.domain_type === "non_tech" && (
                      <span className="px-2 py-0.5 rounded-full bg-indigo-50 text-brand-indigo text-xs font-semibold">
                        Business / Non-IT Matched
                      </span>
                    )}
                    {recs.domain_type === "tech" && (
                      <span className="px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 text-xs font-semibold">
                        IT &amp; Software Matched
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-500 mt-0.5">
                    {recs.has_resume
                      ? `Tailored from ${recs.resume_title || "your primary resume"}${
                          recs.target_role ? ` • Goal: ${recs.target_role}` : ""
                        }`
                      : recs.target_role
                        ? `Matched to your target role: ${recs.target_role}`
                        : "Upload your resume in Resume Studio to unlock personalized IT or Non-IT quiz recommendations."}
                  </p>
                </div>
                {!recs.has_resume && (
                  <Link
                    href="/resumes"
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-indigo-50 text-brand-indigo text-xs font-semibold hover:bg-indigo-100/80 transition"
                  >
                    Upload Resume →
                  </Link>
                )}
              </div>

              {recs.recommendations.length > 0 && (
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                  {recs.recommendations.map((rec) => (
                    <div
                      key={`${rec.kind}-${rec.quiz_id}`}
                      className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/60 flex flex-col justify-between gap-3"
                    >
                      <div className="space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-sm font-bold text-slate-900 truncate">
                            {rec.title}
                          </span>
                          {rec.verified ? (
                            <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-xs font-semibold shrink-0">
                              ✓ {rec.best_score}%
                            </span>
                          ) : (
                            <span className="px-2 py-0.5 rounded-full bg-white border border-slate-200 text-slate-600 text-xs font-medium shrink-0">
                              {rec.kind === "custom" ? "AI Quiz" : "Track"}
                            </span>
                          )}
                        </div>
                        <p className="text-xs text-slate-600 leading-relaxed">
                          {rec.reason}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => {
                          handleLaunchRecommendation(rec);
                          window.scrollTo({ top: 520, behavior: "smooth" });
                        }}
                        className="w-full py-2 px-3 rounded-lg bg-brand-indigo text-white text-xs font-semibold hover:bg-indigo-700 transition cursor-pointer"
                      >
                        {rec.verified
                          ? "Retake / Improve →"
                          : rec.kind === "custom"
                            ? "Prepare Custom Quiz →"
                            : "Select & Start →"}
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          )}

          {/* 4-Stream Selector + Stream Track Pills */}
          <div className="space-y-3">
            <div className="flex items-center gap-2 overflow-x-auto whitespace-nowrap pb-1">
              {STREAM_TABS.map((tab) => {
                const count =
                  tab.key === "custom"
                    ? null
                    : quizzes.filter((q) => (q.stream || "it") === tab.key).length;
                const isSelected = activeStream === tab.key;
                return (
                  <button
                    key={tab.key}
                    type="button"
                    onClick={() => handleSelectStreamTab(tab.key)}
                    className={`px-3.5 py-2 rounded-xl text-xs sm:text-sm font-semibold border transition cursor-pointer inline-flex items-center gap-1.5 ${
                      isSelected
                        ? "bg-brand-indigo text-white border-brand-indigo shadow-sm"
                        : "bg-white text-slate-700 border-slate-200 hover:bg-slate-50"
                    }`}
                  >
                    {tab.key === "custom" && <Sparkles className="w-3.5 h-3.5" />}
                    <span>{tab.label}</span>
                    {count !== null && (
                      <span
                        className={`px-1.5 py-0.5 rounded-md text-xs tabular-nums ${
                          isSelected
                            ? "bg-white/20 text-white"
                            : "bg-slate-100 text-slate-600"
                        }`}
                      >
                        {count}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>

            {activeStream !== "custom" && (
              <div className="flex flex-wrap gap-2">
                {quizzes
                  .filter((q) => (q.stream || "it") === activeStream)
                  .map((q) => {
                    const isSelected = !customMode && activeQuiz?.quiz_id === q.quiz_id;
                    const isVerified = Boolean(badgeByQuizId[q.quiz_id]);
                    return (
                      <button
                        key={q.quiz_id}
                        type="button"
                        onClick={() => handleSelectTrackTab(q)}
                        className={`px-3.5 py-2 rounded-xl text-sm font-semibold border transition cursor-pointer inline-flex items-center gap-1.5 ${
                          isSelected
                            ? "bg-brand-indigo text-white border-brand-indigo shadow-sm"
                            : "bg-white text-brand-slate border-slate-200 hover:bg-slate-50"
                        }`}
                      >
                        <span>{q.title}</span>
                        {isVerified && (
                          <CheckCircle2
                            className={`w-3.5 h-3.5 ${
                              isSelected ? "text-emerald-200" : "text-emerald-600"
                            }`}
                          />
                        )}
                      </button>
                    );
                  })}
              </div>
            )}
          </div>

          {errorMsg && (
            <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-xs font-medium text-rose-700">
              {errorMsg}
            </div>
          )}

          {/* Custom Skill / Optional JD Builder (Pre-Start Setup) */}
          {customMode ? (
            <Card className="p-6 space-y-5">
              <div>
                <h3 className="text-base font-bold text-slate-900">
                  Custom Skill, Role or Job Description Quiz
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  Works for any IT or Non-IT skill/role. Type any skill or role—pasting a JD is optional—then choose Difficulty &amp; Timer before starting.
                </p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="space-y-2">
                  <label className="block text-xs font-semibold text-slate-700">
                    Target Skill or Role (IT or Non-IT)
                  </label>
                  <input
                    type="text"
                    value={customSkill}
                    onChange={(e) => setCustomSkill(e.target.value)}
                    placeholder="e.g., Product Manager, HR Talent Acquisition, Data Analyst..."
                    className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-white text-xs text-slate-900 focus:outline-none focus:ring-2 focus:ring-brand-indigo/30 focus:border-brand-indigo"
                  />
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {CUSTOM_SKILL_PRESETS.map((preset) => (
                      <button
                        key={preset}
                        type="button"
                        onClick={() => setCustomSkill(preset)}
                        className="px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200/70 text-xs font-medium text-slate-700 transition cursor-pointer"
                      >
                        {preset}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="space-y-2">
                  <label className="block text-xs font-semibold text-slate-700">
                    Job Description (Optional)
                  </label>
                  <textarea
                    rows={4}
                    maxLength={6000}
                    value={customJd}
                    onChange={(e) => setCustomJd(e.target.value)}
                    placeholder="Optional: paste JD requirements to tailor questions even closer to a specific role..."
                    className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-white text-xs text-slate-900 focus:outline-none focus:ring-2 focus:ring-brand-indigo/30 focus:border-brand-indigo"
                  />
                  <div className="flex items-center justify-between text-xs">
                    <span
                      className={
                        customJd.length > 4500 ? "text-amber-700 font-medium" : "text-slate-400"
                      }
                    >
                      {customJd.length.toLocaleString()} / 4,500 chars used for AI tailoring
                      {customJd.length > 4500 ? " (extra text at the end will be trimmed)" : ""}
                    </span>
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-3 border-t border-slate-100">
                <div className="space-y-1.5">
                  <span className="block text-xs font-semibold text-slate-600">
                    1. Difficulty Level
                  </span>
                  <div className="flex flex-wrap gap-2">
                    {DIFFICULTY_OPTIONS.map((opt) => (
                      <button
                        key={opt.value}
                        type="button"
                        onClick={() => setSelectedDifficulty(opt.value)}
                        className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition cursor-pointer ${
                          selectedDifficulty === opt.value
                            ? "bg-brand-indigo text-white border-brand-indigo"
                            : "bg-white text-slate-700 border-slate-200 hover:bg-slate-50"
                        }`}
                      >
                        {opt.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="space-y-1.5">
                  <span className="block text-xs font-semibold text-slate-600">
                    2. Optional Timer (starts only after clicking Start)
                  </span>
                  <div className="flex flex-wrap gap-2">
                    {TIMER_OPTIONS.map((opt) => (
                      <button
                        key={opt.minutes}
                        type="button"
                        onClick={() => setSelectedTimerMinutes(opt.minutes)}
                        className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition cursor-pointer ${
                          selectedTimerMinutes === opt.minutes
                            ? "bg-brand-indigo text-white border-brand-indigo"
                            : "bg-white text-slate-700 border-slate-200 hover:bg-slate-50"
                        }`}
                      >
                        {opt.label}
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-100">
                <span className="text-xs text-slate-500">
                  Ready: <strong className="text-slate-700 capitalize">{selectedDifficulty}</strong> •{" "}
                  {selectedTimerMinutes > 0
                    ? `⏱ ${selectedTimerMinutes}:00 countdown (starts when quiz opens)`
                    : "Untimed practice"}
                </span>
                <Button
                  type="button"
                  onClick={handleStartCustomAssessment}
                  loading={startingQuiz}
                  disabled={startingQuiz}
                >
                  <Play className="w-4 h-4" />
                  Start Assessment
                </Button>
              </div>
            </Card>
          ) : (
            activeQuiz && (
              <Card className="p-6 space-y-6">
                {/* ALTERNATIVE A — PRE-START SETUP CARD FOR TRACK QUIZZES */}
                {phase === "setup" && (
                  <div className="space-y-5">
                    <div className="flex flex-wrap items-start justify-between gap-3 pb-4 border-b border-slate-100">
                      <div>
                        <h3 className="text-base font-bold text-slate-900">
                          {activeQuiz.title} Assessment
                        </h3>
                        {activeQuiz.description && (
                          <p className="text-xs text-slate-500 mt-0.5">
                            {activeQuiz.description}
                          </p>
                        )}
                      </div>
                      <span className="px-2.5 py-1 rounded-full bg-slate-100 text-xs font-semibold text-slate-700">
                        {activeQuiz.question_count || activeQuiz.questions.length} Questions • 60%+ to Pass
                      </span>
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                      {/* Difficulty */}
                      <div className="p-4 rounded-xl border border-slate-200/80 bg-slate-50/70 space-y-2.5">
                        <span className="block text-xs font-bold text-slate-800">
                          1. Difficulty Level
                        </span>
                        <div className="flex flex-wrap gap-2">
                          {DIFFICULTY_OPTIONS.map((opt) => (
                            <button
                              key={opt.value}
                              type="button"
                              onClick={() => handleSelectDifficulty(opt.value)}
                              className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition cursor-pointer ${
                                selectedDifficulty === opt.value
                                  ? "bg-brand-indigo text-white border-brand-indigo"
                                  : "bg-white text-slate-700 border-slate-200 hover:bg-slate-100"
                              }`}
                            >
                              {opt.label}
                            </button>
                          ))}
                        </div>
                        <p className="text-xs text-slate-500">
                          {DIFFICULTY_OPTIONS.find((d) => d.value === selectedDifficulty)?.hint}
                        </p>
                      </div>

                      {/* Question Set Source */}
                      <div className="p-4 rounded-xl border border-slate-200/80 bg-slate-50/70 space-y-2.5">
                        <span className="block text-xs font-bold text-slate-800">
                          2. Question Set
                        </span>
                        <div className="flex flex-wrap gap-2">
                          <button
                            type="button"
                            onClick={() => setSourceChoice("bank")}
                            className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition cursor-pointer ${
                              sourceChoice === "bank"
                                ? "bg-brand-indigo text-white border-brand-indigo"
                                : "bg-white text-slate-700 border-slate-200 hover:bg-slate-100"
                            }`}
                          >
                            Curated Bank
                          </button>
                          <button
                            type="button"
                            onClick={() => setSourceChoice("ai")}
                            className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold border transition cursor-pointer ${
                              sourceChoice === "ai"
                                ? "bg-brand-indigo text-white border-brand-indigo"
                                : "bg-white text-slate-700 border-slate-200 hover:bg-slate-100"
                            }`}
                          >
                            <Sparkles className="w-3 h-3" />
                            Fresh AI Set
                          </button>
                        </div>
                        <p className="text-xs text-slate-500">
                          {sourceChoice === "ai"
                            ? "Generates 15 brand-new AI questions tailored to your chosen level."
                            : `Loads 15 curated ${selectedDifficulty}-level questions immediately.`}
                        </p>
                      </div>

                      {/* Optional Countdown Timer */}
                      <div className="p-4 rounded-xl border border-slate-200/80 bg-slate-50/70 space-y-2.5">
                        <span className="block text-xs font-bold text-slate-800">
                          3. Optional Timer
                        </span>
                        <div className="flex flex-wrap gap-2">
                          {TIMER_OPTIONS.map((opt) => (
                            <button
                              key={opt.minutes}
                              type="button"
                              onClick={() => setSelectedTimerMinutes(opt.minutes)}
                              className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition cursor-pointer ${
                                selectedTimerMinutes === opt.minutes
                                  ? "bg-brand-indigo text-white border-brand-indigo"
                                  : "bg-white text-slate-700 border-slate-200 hover:bg-slate-100"
                              }`}
                            >
                              {opt.label}
                            </button>
                          ))}
                        </div>
                        <p className="text-xs text-slate-500">
                          {selectedTimerMinutes > 0
                            ? `⏱ ${selectedTimerMinutes}:00 ready — countdown starts only when you click Start.`
                            : "Untimed practice (15 Min Easy / 20 Min Medium–Hard recommended)."}
                        </p>
                      </div>
                    </div>

                    <div className="pt-2 border-t border-slate-100 flex flex-wrap items-center justify-between gap-3">
                      <span className="text-xs text-slate-600">
                        Config: <strong className="capitalize">{selectedDifficulty}</strong> •{" "}
                        {sourceChoice === "ai" ? "Fresh AI questions" : "Curated bank"} •{" "}
                        {selectedTimerMinutes > 0 ? `${selectedTimerMinutes} min timed` : "No timer"}
                      </span>
                      <Button
                        type="button"
                        onClick={handleStartCuratedAssessment}
                        loading={startingQuiz}
                        disabled={startingQuiz}
                      >
                        <Play className="w-4 h-4" />
                        Start Assessment
                      </Button>
                    </div>
                  </div>
                )}

                {/* ACTIVE RUNNING QUIZ PHASE */}
                {phase === "active" && !result && (
                  <>
                    <div className="flex flex-wrap items-start justify-between gap-3 pb-4 border-b border-slate-100">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <h3 className="text-base font-bold text-slate-900">
                            {activeQuiz.title} Assessment
                          </h3>
                          {activeQuiz.difficulty && (
                            <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 text-xs font-semibold capitalize">
                              {activeQuiz.difficulty}
                            </span>
                          )}
                          {activeQuiz.source === "ai" && (
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-indigo-50 text-brand-indigo text-xs font-semibold">
                              <Sparkles className="w-3 h-3" />
                              Fresh AI Set
                            </span>
                          )}
                        </div>
                        {activeQuiz.description && (
                          <p className="text-xs text-slate-500 mt-0.5">
                            {activeQuiz.description}
                          </p>
                        )}
                      </div>

                      <div className="flex flex-wrap items-center gap-2 text-xs font-semibold">
                        {viewMode === "step" && totalQuestions > 0 && (
                          <span className="px-2.5 py-1 rounded-full bg-indigo-50 text-brand-indigo tabular-nums">
                            Question {safeIdx + 1} of {totalQuestions}
                          </span>
                        )}
                        <span className="px-2.5 py-1 rounded-full bg-slate-100 text-slate-700 tabular-nums">
                          Answered: {answeredCount} / {totalQuestions}
                        </span>
                        {secondsLeft !== null && (
                          <span
                            className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full tabular-nums ${
                              secondsLeft <= 120
                                ? "bg-rose-100 text-rose-800"
                                : "bg-amber-100 text-amber-800"
                            }`}
                          >
                            <Timer className="w-3.5 h-3.5" />
                            {formatClock(secondsLeft)} left
                          </span>
                        )}
                      </div>
                    </div>

                    {restoredDraftNotice && (
                      <div className="p-3 rounded-xl bg-indigo-50/70 border border-indigo-200 text-xs text-indigo-900 flex items-center justify-between gap-2">
                        <span>{restoredDraftNotice}</span>
                        <button
                          type="button"
                          onClick={() => setRestoredDraftNotice(null)}
                          className="text-xs font-semibold text-brand-indigo hover:underline cursor-pointer"
                        >
                          Dismiss
                        </button>
                      </div>
                    )}

                    {activeQuiz.notice && (
                      <div className="p-3 rounded-xl bg-amber-50/70 border border-amber-200 text-xs text-amber-900">
                        {activeQuiz.notice}
                      </div>
                    )}

                    {/* Active Controls: Exit/Change Level + View Toggle + Progress Dots */}
                    <div className="space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        {confirmExitActive ? (
                          <div className="inline-flex flex-wrap items-center gap-2 text-xs">
                            <span className="font-semibold text-amber-800">
                              Leave quiz and discard {answeredCount} answer{answeredCount === 1 ? "" : "s"}?
                            </span>
                            <button
                              type="button"
                              onClick={enterSetupState}
                              className="px-2.5 py-1 rounded-lg bg-rose-600 text-white font-semibold hover:bg-rose-700 transition cursor-pointer"
                            >
                              Leave Quiz
                            </button>
                            <button
                              type="button"
                              onClick={() => setConfirmExitActive(false)}
                              className="px-2.5 py-1 rounded-lg bg-white border border-slate-200 text-slate-700 font-semibold hover:bg-slate-50 transition cursor-pointer"
                            >
                              Keep Testing
                            </button>
                          </div>
                        ) : (
                          <button
                            type="button"
                            onClick={() => {
                              if (answeredCount > 0) {
                                setConfirmExitActive(true);
                              } else {
                                enterSetupState();
                              }
                            }}
                            className="inline-flex items-center gap-1 text-xs font-semibold text-slate-600 hover:text-slate-900 transition cursor-pointer"
                          >
                            <ArrowLeft className="w-3.5 h-3.5" />
                            Change Level / Timer
                          </button>
                        )}

                        <button
                          type="button"
                          onClick={() => setViewMode((m) => (m === "step" ? "all" : "step"))}
                          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200/70 text-xs font-semibold text-slate-700 transition cursor-pointer"
                        >
                          {viewMode === "step" ? (
                            <>
                              <Layers className="w-3.5 h-3.5" />
                              Show All Questions
                            </>
                          ) : (
                            <>
                              <ListChecks className="w-3.5 h-3.5" />
                              One-by-One View
                            </>
                          )}
                        </button>
                      </div>

                      {totalQuestions > 0 && (
                        <div className="space-y-2">
                          <div className="w-full h-1.5 rounded-full bg-slate-100 overflow-hidden">
                            <div
                              className="h-full bg-brand-indigo transition-all"
                              style={{
                                width: `${Math.round((answeredCount / totalQuestions) * 100)}%`,
                              }}
                            />
                          </div>
                          {viewMode === "step" && (
                            <div className="flex flex-wrap items-center gap-1.5">
                              {activeQuiz.questions.map((q, idx) => {
                                const isCurrent = idx === safeIdx;
                                const isAnswered = answers[q.id] !== undefined;
                                return (
                                  <button
                                    key={q.id}
                                    type="button"
                                    onClick={() => setCurrentIdx(idx)}
                                    className={`w-7 h-7 rounded-lg text-xs font-semibold border transition cursor-pointer ${
                                      isCurrent
                                        ? "bg-brand-indigo text-white border-brand-indigo"
                                        : isAnswered
                                          ? "bg-emerald-50 text-emerald-700 border-emerald-300"
                                          : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
                                    }`}
                                  >
                                    {idx + 1}
                                  </button>
                                );
                              })}
                            </div>
                          )}
                        </div>
                      )}
                    </div>

                    {viewMode === "step" && currentQuestion ? (
                      <div className="space-y-5">
                        {renderQuestionBlock(currentQuestion, safeIdx)}

                        <div className="pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-3">
                          <div className="flex items-center gap-2">
                            <Button
                              type="button"
                              variant="secondary"
                              onClick={() => setCurrentIdx((i) => Math.max(0, i - 1))}
                              disabled={safeIdx === 0}
                              className="text-xs"
                            >
                              <ChevronLeft className="w-3.5 h-3.5" />
                              Previous
                            </Button>
                            <Button
                              type="button"
                              variant="secondary"
                              onClick={() =>
                                setCurrentIdx((i) => Math.min(totalQuestions - 1, i + 1))
                              }
                              disabled={safeIdx >= totalQuestions - 1}
                              className="text-xs"
                            >
                              Next
                              <ChevronRight className="w-3.5 h-3.5" />
                            </Button>
                          </div>

                          <div className="flex items-center gap-3">
                            <span className="text-xs text-slate-500 hidden sm:inline">
                              {answeredCount < totalQuestions
                                ? `${totalQuestions - answeredCount} left unanswered`
                                : "All questions answered!"}
                            </span>
                            <Button
                              onClick={handleSubmit}
                              loading={submitting}
                              disabled={submitting}
                            >
                              Submit Assessment
                            </Button>
                          </div>
                        </div>
                      </div>
                    ) : (
                      <>
                        <div className="space-y-6">
                          {activeQuiz.questions.map((item, idx) =>
                            renderQuestionBlock(item, idx)
                          )}
                        </div>

                        <div className="pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-3">
                          <span className="text-xs text-slate-500">
                            {answeredCount < totalQuestions
                              ? `${totalQuestions - answeredCount} question(s) left unanswered (you can still submit anytime).`
                              : "All questions answered — ready to submit!"}
                          </span>
                          <Button
                            onClick={handleSubmit}
                            loading={submitting}
                            disabled={submitting}
                          >
                            Submit Assessment
                          </Button>
                        </div>
                      </>
                    )}
                  </>
                )}

                {/* REVIEW & EXPLANATIONS PHASE */}
                {phase === "review" && result && (
                  <div className="space-y-6">
                    <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-base font-bold text-slate-900">
                          {result.title} Review
                        </h3>
                        {result.difficulty && (
                          <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 text-xs font-semibold capitalize">
                            {result.difficulty}
                          </span>
                        )}
                      </div>
                      <button
                        type="button"
                        onClick={enterSetupState}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-brand-indigo hover:underline cursor-pointer"
                      >
                        <ArrowLeft className="w-3.5 h-3.5" />
                        Change Level / Timer
                      </button>
                    </div>

                    <div
                      className={`p-4 rounded-2xl border text-sm flex flex-wrap items-center justify-between gap-4 ${
                        result.passed
                          ? "bg-emerald-50 border-emerald-200 text-emerald-900"
                          : "bg-amber-50 border-amber-200 text-amber-900"
                      }`}
                    >
                      <div>
                        <p className="font-bold text-base tabular-nums">
                          Score: {result.score}% ({result.correct}/{result.total} correct)
                          {result.time_spent_seconds !== null &&
                            result.time_spent_seconds !== undefined && (
                              <span className="ml-2 text-xs font-medium opacity-80">
                                • Completed in {formatClock(result.time_spent_seconds)}
                              </span>
                            )}
                        </p>
                        <p className="text-xs mt-0.5">
                          {result.passed
                            ? `Verified! Earned ${result.badge}`
                            : "Score 60%+ to earn the Verified Skill Badge. Review your topic breakdown and explanations below!"}
                        </p>
                      </div>
                      <div className="flex items-center gap-2.5">
                        {!activeQuiz.quiz_id.startsWith("custom-") && (
                          <Button
                            type="button"
                            variant="secondary"
                            onClick={handleRetakeFromReview}
                            disabled={startingQuiz}
                            className="text-xs"
                          >
                            <RotateCcw className="w-3.5 h-3.5" />
                            {activeQuiz.source === "ai" ? "Practice Bank Set" : "Retake Quiz"}
                          </Button>
                        )}
                        <Button
                          type="button"
                          variant="secondary"
                          onClick={handleRegenerateFromReview}
                          loading={startingQuiz}
                          disabled={startingQuiz}
                          className="text-xs"
                        >
                          <Sparkles className="w-3.5 h-3.5" />
                          New AI Set
                        </Button>
                        {result.passed ? (
                          <Award className="w-7 h-7 text-emerald-600 shrink-0" />
                        ) : (
                          <AlertCircle className="w-6 h-6 text-amber-600 shrink-0" />
                        )}
                      </div>
                    </div>

                    {/* Step 4: Topic Breakdown Summary */}
                    {result.topic_breakdown && result.topic_breakdown.topics.length > 0 && (
                      <div className="p-4 rounded-2xl border border-slate-200 bg-slate-50/70 space-y-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div>
                            <h4 className="text-sm font-bold text-slate-900">
                              Topic Breakdown
                            </h4>
                            <p className="text-xs text-slate-600 mt-0.5">
                              {result.topic_breakdown.summary}
                            </p>
                          </div>
                          <span className="text-xs font-medium text-slate-500">
                            {result.topic_breakdown.topics.length} topic
                            {result.topic_breakdown.topics.length !== 1 ? "s" : ""} covered
                          </span>
                        </div>

                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                          {result.topic_breakdown.topics.map((t) => {
                            const barColor =
                              t.status === "strong"
                                ? "bg-emerald-500"
                                : t.status === "developing"
                                  ? "bg-amber-500"
                                  : "bg-rose-500";
                            const textColor =
                              t.status === "strong"
                                ? "text-emerald-700"
                                : t.status === "developing"
                                  ? "text-amber-700"
                                  : "text-rose-700";
                            return (
                              <div
                                key={t.topic}
                                className="p-3 rounded-xl bg-white border border-slate-200/80 space-y-1.5"
                              >
                                <div className="flex items-center justify-between gap-2 text-xs">
                                  <span className="font-semibold text-slate-800 truncate">
                                    {t.topic}
                                  </span>
                                  <span className={`font-semibold tabular-nums shrink-0 ${textColor}`}>
                                    {t.correct}/{t.total} ({t.percent}%)
                                  </span>
                                </div>
                                <div className="w-full h-1.5 rounded-full bg-slate-100 overflow-hidden">
                                  <div
                                    className={`h-full rounded-full ${barColor}`}
                                    style={{ width: `${t.percent}%` }}
                                  />
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    )}

                    {/* Step 8: Guided Next Steps when score is low or topics need improvement */}
                    {(!result.passed ||
                      (result.topic_breakdown?.weak_topics?.length ?? 0) > 0) && (
                      <div className="p-4 rounded-2xl border border-indigo-200 bg-indigo-50/60 flex flex-wrap items-center justify-between gap-3">
                        <div className="space-y-0.5">
                          <h4 className="text-sm font-bold text-slate-900">
                            {result.passed
                              ? "Polish Your Remaining Weak Topics"
                              : "Recommended Next Steps to Reach 60%+"}
                          </h4>
                          <p className="text-xs text-slate-600">
                            Revise your weak areas step-by-step or practice explaining them in an interview.
                          </p>
                        </div>
                        <div className="flex flex-wrap items-center gap-2.5">
                          <Button
                            type="button"
                            onClick={() => handleOpenCopilotForWeakTopics(result)}
                            className="text-xs"
                          >
                            <MessageSquare className="w-3.5 h-3.5" />
                            Revise Weak Topics in AI Career Copilot
                          </Button>
                          <Button
                            type="button"
                            variant="secondary"
                            onClick={() => handleOpenMockInterview(result)}
                            className="text-xs"
                          >
                            <BrainCircuit className="w-3.5 h-3.5" />
                            Practice in Mock Interview
                          </Button>
                        </div>
                      </div>
                    )}

                    {/* Answer Review & Explanations */}
                    <div className="space-y-4">
                      <h4 className="text-sm font-bold text-slate-900">
                        Answer Review &amp; Explanations
                      </h4>
                      {(result.review || []).map((item, idx) => {
                        const skipped = item.selected_index === null;
                        return (
                          <div
                            key={item.id}
                            className={`p-4 rounded-2xl border space-y-3 ${
                              item.is_correct
                                ? "border-emerald-200 bg-emerald-50/25"
                                : skipped
                                  ? "border-amber-200 bg-amber-50/25"
                                  : "border-rose-200 bg-rose-50/25"
                            }`}
                          >
                            <div className="flex flex-wrap items-start justify-between gap-2">
                              <p className="text-sm font-bold text-slate-900 leading-relaxed flex-1">
                                {idx + 1}. {renderInlineCode(item.question)}
                              </p>
                              <div className="flex items-center gap-1.5 shrink-0">
                                <span className="px-2 py-0.5 rounded-md bg-slate-100 text-xs font-medium text-slate-600">
                                  {item.topic}
                                </span>
                                {item.is_correct ? (
                                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-emerald-100 text-emerald-800 text-xs font-semibold">
                                    <CheckCircle2 className="w-3 h-3" />
                                    Correct
                                  </span>
                                ) : skipped ? (
                                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-amber-100 text-amber-800 text-xs font-semibold">
                                    <HelpCircle className="w-3 h-3" />
                                    Skipped
                                  </span>
                                ) : (
                                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-rose-100 text-rose-800 text-xs font-semibold">
                                    <XCircle className="w-3 h-3" />
                                    Incorrect
                                  </span>
                                )}
                              </div>
                            </div>

                            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                              {item.options.map((opt, optIdx) => {
                                const isCorrectOpt = optIdx === item.correct_index;
                                const isUserPick = optIdx === item.selected_index;
                                let cls = "bg-white border-slate-200 text-slate-600";
                                if (isCorrectOpt) {
                                  cls = "bg-emerald-50 border-emerald-400 text-emerald-900 font-semibold";
                                } else if (isUserPick && !isCorrectOpt) {
                                  cls = "bg-rose-50 border-rose-300 text-rose-800 font-semibold";
                                }
                                return (
                                  <div
                                    key={optIdx}
                                    className={`p-3 rounded-xl border flex items-start justify-between gap-2 ${cls}`}
                                  >
                                    <span className="leading-relaxed">{renderInlineCode(opt)}</span>
                                    {isCorrectOpt && isUserPick && (
                                      <span className="text-xs px-1.5 py-0.5 rounded bg-emerald-200/80 text-emerald-900 shrink-0">
                                        Your pick ✓
                                      </span>
                                    )}
                                    {isCorrectOpt && !isUserPick && (
                                      <span className="text-xs px-1.5 py-0.5 rounded bg-emerald-200/80 text-emerald-900 shrink-0">
                                        Correct answer
                                      </span>
                                    )}
                                    {isUserPick && !isCorrectOpt && (
                                      <span className="text-xs px-1.5 py-0.5 rounded bg-rose-200/80 text-rose-900 shrink-0">
                                        Your answer
                                      </span>
                                    )}
                                  </div>
                                );
                              })}
                            </div>

                            {item.explanation && (
                              <div className="p-3 rounded-xl bg-white border border-slate-200/80 text-xs text-slate-700 leading-relaxed">
                                <span className="font-bold text-slate-900">Why: </span>
                                {renderInlineCode(item.explanation)}
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}
              </Card>
            )
          )}
        </>
      )}
    </div>
  );
}

export default function AssessmentsPage() {
  return (
    <Suspense fallback={<Skeleton className="h-96 w-full rounded-2xl" />}>
      <AssessmentsContent />
    </Suspense>
  );
}
