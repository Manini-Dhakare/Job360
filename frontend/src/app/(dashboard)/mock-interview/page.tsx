"use client";

import React, { Suspense, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  ArrowRight,
  Award,
  Briefcase,
  CheckCircle2,
  Clock,
  FileText,
  History,
  Loader2,
  MessageSquarePlus,
  Mic,
  Play,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react";
import { apiClient } from "@/lib/api-client";
import { Card } from "@/components/ui/Card";
import { EmptyState, Skeleton } from "@/components/ui/Feedback";
import { EditableQuestionList } from "@/components/modules/mock-interview/EditableQuestionList";
import {
  MockInterviewFormat,
  MockInterviewType,
  MockSessionDetail,
  MockSessionSummary,
  ProjectDifficulty,
  StoredResumeOption,
} from "@/components/modules/mock-interview/types";

const INSTRUCTION_CHIPS = [
  "Focus on SQL joins and indexing",
  "Ask strict system design follow-ups",
  "Evaluate STAR clarity and measurable impact",
  "Probe edge cases and failure recovery",
];

const LANGUAGES = ["English", "Hindi", "Spanish", "French", "German"];

const INDUSTRIES = [
  "Software Engineering",
  "Data & AI",
  "Cybersecurity",
  "Product Management",
  "Finance & Accounting",
  "Marketing & Growth",
  "Human Resources (HR)",
  "Sales & Business Development",
  "Consulting & Operations",
  "Healthcare & Clinical",
  "Non-IT / General Business",
  "General",
];

const NON_IT_INDUSTRY_SET = new Set([
  "Finance & Accounting",
  "Marketing & Growth",
  "Human Resources (HR)",
  "Sales & Business Development",
  "Healthcare & Clinical",
  "Non-IT / General Business",
]);

function formatLabel(fmt: string) {
  return fmt === "voice_ai" ? "Voice AI (Real-time Speech)" : "Standard (Text/Form Based)";
}

function typeLabel(t: string) {
  if (t === "technical_coding") return "Technical (+ Coding)";
  if (t === "case_study") return "Non-Technical (Case Studies)";
  return "Normal (IT & Non-IT AI)";
}

function MockInterviewSetupContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const replaySessionId = searchParams.get("replaySessionId") || "";

  const [activeTab, setActiveTab] = useState<"setup" | "history">(
    searchParams.get("tab") === "history" ? "history" : "setup"
  );

  // Resume & JD context
  const [storedResumes, setStoredResumes] = useState<StoredResumeOption[]>([]);
  const [selectedStoredId, setSelectedStoredId] = useState<string>("");
  const [showCustomQuestions, setShowCustomQuestions] = useState(false);
  const [showCustomInstructions, setShowCustomInstructions] = useState(false);
  const [showProjectDiscussion, setShowProjectDiscussion] = useState(false);
  const [resumeFilename, setResumeFilename] = useState<string>("");
  const [resumeText, setResumeText] = useState<string>("");
  const [resumeSkills, setResumeSkills] = useState<string[]>([]);
  const [jobDescription, setJobDescription] = useState<string>("");

  // Optional customization
  const [customQuestions, setCustomQuestions] = useState<string[]>([]);
  const [aiInstructions, setAiInstructions] = useState<string[]>([]);
  const [projectDifficulty, setProjectDifficulty] = useState<ProjectDifficulty>("medium");
  const [projectQuestions, setProjectQuestions] = useState<string[]>([]);

  // Right column settings
  const [interviewFormat, setInterviewFormat] = useState<MockInterviewFormat>("standard");
  const [interviewType, setInterviewType] = useState<MockInterviewType>("technical_coding");
  const [language, setLanguage] = useState<string>("English");
  const [durationMinutes, setDurationMinutes] = useState<number>(10);
  const [industry, setIndustry] = useState<string>("Software Engineering");

  // UI states
  const [loadingInit, setLoadingInit] = useState(true);
  const [parsingResume, setParsingResume] = useState(false);
  const [parsingJd, setParsingJd] = useState(false);
  const [generatingProjQs, setGeneratingProjQs] = useState(false);
  const [startingSession, setStartingSession] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pastSessions, setPastSessions] = useState<MockSessionSummary[]>([]);

  const resumeInputRef = useRef<HTMLInputElement | null>(null);
  const jdInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    const loadInitial = async () => {
      setLoadingInit(true);
      try {
        const [storedRes, sessRes] = await Promise.all([
          apiClient.get("/mock-interview/stored-resumes").catch(() => ({ data: { data: [] } })),
          apiClient.get("/mock-interview/sessions").catch(() => ({ data: { data: [] } })),
        ]);
        const resumesList: StoredResumeOption[] = storedRes.data?.data || [];
        setStoredResumes(resumesList);
        setPastSessions(sessRes.data?.data || []);

        if (replaySessionId) {
          try {
            const repRes = await apiClient.get(
              `/mock-interview/sessions/${encodeURIComponent(replaySessionId)}`
            );
            const rep: MockSessionDetail | undefined = repRes.data?.data;
            if (rep) {
              setResumeText(rep.resume_text || "");
              setResumeFilename(rep.resume_filename || "Previous Resume");
              setJobDescription(rep.job_description || "");
              setInterviewFormat(rep.interview_format || "standard");
              setInterviewType(rep.interview_type || "technical_coding");
              setLanguage(rep.language || "English");
              setDurationMinutes(rep.duration_minutes || 30);
              setIndustry(rep.industry || "Software Engineering");
              setCustomQuestions(rep.custom_questions || []);
              setAiInstructions(rep.ai_instructions || []);
              setProjectDifficulty((rep.project_difficulty as ProjectDifficulty) || "medium");
              setProjectQuestions(rep.project_questions || []);
              setLoadingInit(false);
              return;
            }
          } catch {
            // Fall back to primary resume prefill
          }
        }

        const primary = resumesList.find((r) => r.is_primary) || resumesList[0];
        if (primary && primary.raw_text) {
          setSelectedStoredId(primary.resume_id);
          setResumeFilename(`${primary.title} (Profile Resume)`);
          setResumeText(primary.raw_text);
          setResumeSkills(primary.skills || []);
        }
      } finally {
        setLoadingInit(false);
      }
    };
    loadInitial();
  }, [replaySessionId]);

  const handleUploadDocument = async (file: File, target: "resume" | "jd") => {
    setError(null);
    if (target === "resume") setParsingResume(true);
    else setParsingJd(true);

    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await apiClient.post("/mock-interview/parse-document", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      const data = res.data?.data;
      if (target === "resume") {
        setSelectedStoredId("");
        setResumeFilename(data.filename || file.name);
        setResumeText(data.text || "");
        setResumeSkills(data.skills || []);
      } else {
        setJobDescription(data.text || "");
      }
    } catch (err: any) {
      setError(
        err?.response?.data?.error?.message ||
          err?.response?.data?.detail ||
          "Could not parse uploaded file. Please upload a valid PDF, DOCX, or TXT file under 10 MB."
      );
    } finally {
      if (target === "resume") setParsingResume(false);
      else setParsingJd(false);
    }
  };

  const handleSelectStoredResume = (id: string) => {
    setSelectedStoredId(id);
    const chosen = storedResumes.find((r) => r.resume_id === id);
    if (chosen) {
      setResumeFilename(`${chosen.title} (Profile Resume)`);
      setResumeText(chosen.raw_text || "");
      setResumeSkills(chosen.skills || []);
    }
  };

  const handleGenerateProjectQuestions = async () => {
    setError(null);
    if (!resumeText.trim() && !jobDescription.trim()) {
      setError("Upload your resume or paste a job description first to generate project questions.");
      return;
    }
    setGeneratingProjQs(true);
    try {
      const res = await apiClient.post("/mock-interview/generate-project-questions", {
        resume_text: resumeText,
        job_description: jobDescription,
        difficulty: projectDifficulty,
        industry,
        ai_instructions: aiInstructions,
      });
      const qs: string[] = res.data?.data?.questions || [];
      if (qs.length > 0) {
        setProjectQuestions((prev) => Array.from(new Set([...prev, ...qs])));
      }
    } catch (err: any) {
      setError(
        err?.response?.data?.detail || "Could not generate project questions right now."
      );
    } finally {
      setGeneratingProjQs(false);
    }
  };

  const unlockBrowserAudio = () => {
    try {
      const AudioCtx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
      if (AudioCtx) {
        const ctx = new AudioCtx();
        if (ctx.state === "suspended") {
          void ctx.resume();
        }
        const buf = ctx.createBuffer(1, 1, 22050);
        const src = ctx.createBufferSource();
        src.buffer = buf;
        src.connect(ctx.destination);
        src.start(0);
        window.setTimeout(() => {
          void ctx.close().catch(() => {});
        }, 250);
      }
      if ("speechSynthesis" in window) {
        window.speechSynthesis.getVoices();
      }
      window.sessionStorage.setItem("job360_mock_audio_unlocked", "1");
    } catch {
      // Audio unlock is best-effort
    }
  };

  const handleStartInterview = async () => {
    setError(null);
    if (!resumeText.trim() && !jobDescription.trim()) {
      setError("Please upload a Resume or paste a target Job Description before starting.");
      return;
    }
    unlockBrowserAudio();
    const rawDuration = Number(durationMinutes);
    const clampedDuration =
      rawDuration === 0 ? 0 : Math.max(5, Math.min(120, rawDuration || 10));
    setStartingSession(true);
    try {
      const res = await apiClient.post("/mock-interview/sessions", {
        resume_text: resumeText,
        resume_filename: resumeFilename || undefined,
        job_description: jobDescription,
        interview_format: interviewFormat,
        interview_type: interviewType,
        language,
        duration_minutes: clampedDuration,
        industry,
        custom_questions: customQuestions,
        ai_instructions: aiInstructions,
        project_difficulty: projectDifficulty,
        project_questions: projectQuestions,
      });
      const created = res.data?.data;
      if (created?.session_id) {
        router.push(`/mock-interview/${created.session_id}`);
      }
    } catch (err: any) {
      setError(
        err?.response?.data?.error?.message ||
          err?.response?.data?.detail ||
          "Could not start mock interview session."
      );
      setStartingSession(false);
    }
  };

  const handleDeletePastSession = async (sessionId: string) => {
    try {
      await apiClient.delete(`/mock-interview/sessions/${sessionId}`);
      setPastSessions((prev) => prev.filter((s) => s.session_id !== sessionId));
    } catch {
      setError("Could not delete this practice session.");
    }
  };

  return (
    <div className="space-y-6 pb-8">
      {/* Studio Hero Banner inspired by Mock Interview Studio reference */}
      <div className="relative overflow-hidden rounded-3xl border border-indigo-200/80 bg-gradient-to-r from-indigo-50 via-white to-sky-50 px-6 py-6 sm:px-8 sm:py-7 shadow-saas">
        <div className="grid grid-cols-1 lg:grid-cols-12 items-center gap-6">
          <div className="lg:col-span-12 space-y-3">
            <h1 className="text-2xl sm:text-4xl font-extrabold tracking-tight text-brand-slate">
              Mock Interview{" "}
              <span className="bg-gradient-to-r from-brand-indigo to-violet-600 bg-clip-text text-transparent">
                Studio
              </span>
            </h1>

            <div className="flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                onClick={() => setActiveTab("setup")}
                className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs sm:text-sm font-bold transition cursor-pointer ${
                  activeTab === "setup"
                    ? "bg-brand-indigo text-white shadow-sm shadow-indigo-500/25"
                    : "bg-white hover:bg-slate-50 text-brand-slate border border-slate-200"
                }`}
              >
                <SlidersHorizontal className="w-4 h-4" />
                Interview Setup
              </button>
              <button
                type="button"
                onClick={() => setActiveTab("history")}
                className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs sm:text-sm font-bold transition cursor-pointer ${
                  activeTab === "history"
                    ? "bg-brand-indigo text-white shadow-sm shadow-indigo-500/25"
                    : "bg-white hover:bg-slate-50 text-brand-slate border border-slate-200"
                }`}
              >
                <History className="w-4 h-4" />
                My Past Mock Interviews ({pastSessions.length})
              </button>
            </div>
          </div>

          {/* Friendly AI Companion Illustration */}
          <div className="hidden">
            <div className="relative flex items-center gap-3">
              <div className="px-3.5 py-2 rounded-2xl rounded-br-sm bg-white border border-indigo-100 shadow-sm text-xs font-bold text-brand-indigo -mt-12">
                You&apos;ve got this!
              </div>
              <div className="w-32 h-32 rounded-3xl bg-gradient-to-br from-indigo-500/10 to-sky-400/15 border border-indigo-200/70 flex items-center justify-center shadow-inner">
                <svg
                  viewBox="0 0 120 120"
                  className="w-24 h-24"
                  fill="none"
                  aria-hidden="true"
                >
                  <rect x="28" y="24" width="64" height="50" rx="22" fill="#FFFFFF" stroke="#4F46E5" strokeWidth="3.5" />
                  <rect x="38" y="34" width="44" height="28" rx="12" fill="#1E1B4B" />
                  <circle cx="51" cy="48" r="4" fill="#38BDF8" />
                  <circle cx="69" cy="48" r="4" fill="#38BDF8" />
                  <path d="M53 55C56 58 64 58 67 55" stroke="#34D399" strokeWidth="2.8" strokeLinecap="round" />
                  <rect x="20" y="38" width="8" height="22" rx="4" fill="#6366F1" />
                  <rect x="92" y="38" width="8" height="22" rx="4" fill="#6366F1" />
                  <rect x="36" y="79" width="48" height="26" rx="12" fill="#4F46E5" />
                  <circle cx="60" cy="92" r="6" fill="#A5B4FC" />
                </svg>
              </div>
            </div>
          </div>
        </div>
      </div>

      {error && (
        <div className="p-3.5 rounded-2xl bg-rose-50 border border-rose-200 text-xs sm:text-sm font-medium text-rose-700 flex items-center justify-between gap-3">
          <span>{error}</span>
          <button
            type="button"
            onClick={() => setError(null)}
            className="text-rose-500 hover:text-rose-800 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {loadingInit ? (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
          <Skeleton className="xl:col-span-7 h-96 rounded-2xl" />
          <Skeleton className="xl:col-span-5 h-96 rounded-2xl" />
        </div>
      ) : activeTab === "history" ? (
        <Card className="p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
            <div>
              <h2 className="text-lg font-bold text-brand-slate">
                My Past Mock Interviews
              </h2>
              <p className="text-xs text-brand-muted">
                All practice attempts are private to your student account. Resume active
                sessions or review detailed AI scorecards anytime.
              </p>
            </div>
            <button
              type="button"
              onClick={() => setActiveTab("setup")}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-brand-indigo hover:bg-indigo-700 text-white text-xs font-bold transition cursor-pointer"
            >
              <Sparkles className="w-3.5 h-3.5" />
              New Mock Interview
            </button>
          </div>

          {pastSessions.length === 0 ? (
            <EmptyState
              icon={<History className="w-6 h-6" />}
              title="No Mock Interviews Yet"
              description="Configure your resume and target job description to launch your first AI mock interview."
              action={
                <button
                  type="button"
                  onClick={() => setActiveTab("setup")}
                  className="px-5 py-2.5 rounded-xl bg-brand-indigo hover:bg-indigo-700 text-white text-xs font-bold cursor-pointer"
                >
                  Create First Mock Interview
                </button>
              }
            />
          ) : (
            <div className="space-y-3">
              {pastSessions.map((sess) => {
                const isDone = sess.status === "completed";
                return (
                  <div
                    key={sess.session_id}
                    className="flex flex-col md:flex-row md:items-center justify-between gap-4 p-4 rounded-2xl border border-slate-200/90 bg-slate-50/50 hover:bg-white transition"
                  >
                    <div className="space-y-1.5 min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="font-bold text-sm sm:text-base text-brand-slate truncate">
                          {sess.title}
                        </h3>
                        <span
                          className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${
                            isDone
                              ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                              : "bg-amber-50 border-amber-200 text-amber-800"
                          }`}
                        >
                          {isDone ? "Completed" : "In Progress"}
                        </span>
                        {sess.overall_score != null && (
                          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-indigo-50 border border-indigo-200 text-brand-indigo text-[11px] font-extrabold tabular-nums">
                            <Award className="w-3 h-3" />
                            {sess.overall_score}/100 ({sess.performance_tier})
                          </span>
                        )}
                      </div>
                      <p className="text-xs text-slate-600 line-clamp-1">
                        {sess.jd_snippet}
                      </p>
                      <div className="flex flex-wrap items-center gap-3 text-[11px] text-brand-muted">
                        <span>{formatLabel(sess.interview_format)}</span>
                        <span>&bull;</span>
                        <span>{typeLabel(sess.interview_type)}</span>
                        <span>&bull;</span>
                        <span>
                          {sess.answered_count}/{sess.question_count} answered
                        </span>
                        <span>&bull;</span>
                        <span>
                          {sess.created_at
                            ? new Date(sess.created_at).toLocaleDateString()
                            : "Recent"}
                        </span>
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 shrink-0">
                      {isDone ? (
                        <button
                          type="button"
                          onClick={() =>
                            router.push(`/mock-interview/${sess.session_id}/report`)
                          }
                          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-brand-indigo hover:bg-indigo-700 text-white text-xs font-bold transition cursor-pointer"
                        >
                          View Report
                          <ArrowRight className="w-3.5 h-3.5" />
                        </button>
                      ) : (
                        <button
                          type="button"
                          onClick={() =>
                            router.push(`/mock-interview/${sess.session_id}`)
                          }
                          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-brand-emerald hover:bg-emerald-600 text-white text-xs font-bold transition cursor-pointer"
                        >
                          <Play className="w-3.5 h-3.5" />
                          Resume
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => handleDeletePastSession(sess.session_id)}
                        className="p-2 rounded-xl border border-slate-200 bg-white hover:bg-rose-50 hover:border-rose-200 text-slate-500 hover:text-rose-600 transition cursor-pointer"
                        aria-label="Delete session"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </Card>
      ) : (
        /* SCREEN A: 2-Column Student Setup Grid */
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
          {/* LEFT COLUMN: Inputs & Context */}
          <div className="xl:col-span-7 space-y-6">
            {/* 1. Resume & Job Profile Card */}
            <Card className="p-6 space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                <div className="flex items-center gap-2">
                  <div className="w-8 h-8 rounded-xl bg-indigo-50 text-brand-indigo flex items-center justify-center">
                    <FileText className="w-4 h-4" />
                  </div>
                  <div>
                    <h2 className="text-base font-bold text-brand-slate">
                      Resume &amp; Target Job Profile
                    </h2>
                    <p className="text-xs text-brand-muted">
                      Use your saved Job360 resume or upload PDF, DOCX, or TXT + Job
                      Description
                    </p>
                  </div>
                </div>
                {storedResumes.length > 0 && (
                  <select
                    aria-label="Choose saved Job360 resume"
                    value={selectedStoredId}
                    onChange={(e) => handleSelectStoredResume(e.target.value)}
                    className="max-w-[210px] px-3 py-1.5 rounded-xl border border-indigo-200 bg-indigo-50/70 text-brand-indigo text-xs font-semibold focus:outline-none cursor-pointer"
                  >
                    <option value="">Custom uploaded resume...</option>
                    {storedResumes.map((r) => (
                      <option key={r.resume_id} value={r.resume_id}>
                        {r.title} {r.is_primary ? "(Primary)" : ""}
                      </option>
                    ))}
                  </select>
                )}
              </div>

              {/* Drag & Drop Resume Uploader */}
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragActive(true);
                }}
                onDragLeave={() => setDragActive(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragActive(false);
                  const file = e.dataTransfer.files?.[0];
                  if (file) handleUploadDocument(file, "resume");
                }}
                className={`rounded-2xl border-2 border-dashed p-5 transition text-center space-y-2.5 ${
                  dragActive
                    ? "border-brand-indigo bg-indigo-50/70"
                    : "border-slate-200 bg-slate-50/60 hover:border-brand-indigo/60"
                }`}
              >
                <input
                  ref={resumeInputRef}
                  type="file"
                  accept=".pdf,.docx,.txt"
                  className="hidden"
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (file) handleUploadDocument(file, "resume");
                    e.target.value = "";
                  }}
                />
                {parsingResume ? (
                  <div className="flex flex-col items-center gap-2 py-2 text-brand-indigo">
                    <Loader2 className="w-6 h-6 animate-spin" />
                    <span className="text-xs font-semibold">
                      Extracting text &amp; skills from resume...
                    </span>
                  </div>
                ) : resumeText ? (
                  <div className="text-left space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 text-xs font-bold text-emerald-800">
                        <CheckCircle2 className="w-4 h-4 text-brand-emerald" />
                        {resumeFilename || "Resume Loaded"} ({resumeText.length} chars)
                      </span>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => resumeInputRef.current?.click()}
                          className="text-xs font-semibold text-brand-indigo hover:underline cursor-pointer"
                        >
                          Replace File
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedStoredId("");
                            setResumeFilename("");
                            setResumeText("");
                            setResumeSkills([]);
                          }}
                          className="text-xs font-semibold text-slate-500 hover:text-rose-600 cursor-pointer"
                        >
                          Clear
                        </button>
                      </div>
                    </div>
                    {resumeSkills.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {resumeSkills.slice(0, 10).map((sk) => (
                          <span
                            key={sk}
                            className="px-2 py-0.5 rounded-md bg-white border border-slate-200 text-[11px] font-medium text-slate-700"
                          >
                            {sk}
                          </span>
                        ))}
                      </div>
                    )}
                    <p className="text-[11px] text-slate-600 bg-white border border-slate-200/80 rounded-xl p-2.5 line-clamp-3">
                      {resumeText}
                    </p>
                  </div>
                ) : (
                  <>
                    <div className="w-10 h-10 rounded-2xl bg-indigo-50 text-brand-indigo flex items-center justify-center mx-auto">
                      <UploadCloud className="w-5 h-5" />
                    </div>
                    <p className="text-xs sm:text-sm font-semibold text-brand-slate">
                      Drag &amp; drop your resume here, or{" "}
                      <button
                        type="button"
                        onClick={() => resumeInputRef.current?.click()}
                        className="text-brand-indigo underline underline-offset-2 cursor-pointer"
                      >
                        Browse Files
                      </button>
                    </p>
                    <p className="text-[11px] text-brand-muted">
                      Supports PDF, DOCX, and TXT (Max 10 MB)
                    </p>
                  </>
                )}
              </div>

              {/* Job Description Textarea + File Upload */}
              <div className="space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label className="text-xs sm:text-sm font-bold text-brand-slate flex items-center gap-1.5">
                    <Briefcase className="w-4 h-4 text-brand-indigo" />
                    Target Job Description
                  </label>
                  <div className="flex items-center gap-2">
                    <input
                      ref={jdInputRef}
                      type="file"
                      accept=".pdf,.docx,.txt"
                      className="hidden"
                      onChange={(e) => {
                        const file = e.target.files?.[0];
                        if (file) handleUploadDocument(file, "jd");
                        e.target.value = "";
                      }}
                    />
                    <button
                      type="button"
                      disabled={parsingJd}
                      onClick={() => jdInputRef.current?.click()}
                      className="inline-flex items-center gap-1.5 px-3 py-1 rounded-xl bg-slate-100 hover:bg-indigo-50 border border-slate-200 hover:border-indigo-200 text-xs font-semibold text-brand-slate hover:text-brand-indigo transition cursor-pointer"
                    >
                      {parsingJd ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <UploadCloud className="w-3.5 h-3.5" />
                      )}
                      Upload JD File
                    </button>
                  </div>
                </div>
                <textarea
                  rows={5}
                  value={jobDescription}
                  onChange={(e) => setJobDescription(e.target.value)}
                  placeholder="Paste target job role, responsibilities, and required skills here..."
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-white text-xs sm:text-sm text-brand-slate focus:outline-none focus:ring-2 focus:ring-brand-indigo/25 focus:border-brand-indigo"
                />
                <div className="flex items-center justify-between text-[11px] text-brand-muted">
                  <span>Include role title and skills for strongest AI alignment</span>
                  <span className="tabular-nums">{jobDescription.length} chars</span>
                </div>
              </div>
            </Card>

            {/* 2. Custom Practice Questions (Optional) */}
            <Card className="p-5 space-y-3">
              <button
                type="button"
                onClick={() => setShowCustomQuestions((p) => !p)}
                className="w-full flex items-center justify-between gap-2 text-left cursor-pointer"
              >
                <div className="flex items-center gap-2">
                  <MessageSquarePlus className="w-4 h-4 text-brand-indigo" />
                  <h2 className="text-base font-bold text-brand-slate">
                    Custom Practice Questions{" "}
                    <span className="text-xs font-medium text-brand-muted">(Optional)</span>
                  </h2>
                </div>
                <span className="text-xs font-semibold text-brand-indigo">
                  {showCustomQuestions ? "Hide" : "+ Add"}
                </span>
              </button>
              {showCustomQuestions && (
                <EditableQuestionList
                  items={customQuestions}
                  onChange={setCustomQuestions}
                  placeholder="Add a specific question you want the AI interviewer to ask..."
                  emptyHint="Add specific behavioral or technical questions you want included in your session."
                />
              )}
            </Card>

            {/* 3. Custom AI Interviewer Instructions (Optional) */}
            <Card className="p-5 space-y-3">
              <button
                type="button"
                onClick={() => setShowCustomInstructions((p) => !p)}
                className="w-full flex items-center justify-between gap-2 text-left cursor-pointer"
              >
                <h2 className="text-base font-bold text-brand-slate">
                  Custom AI Interviewer Instructions{" "}
                  <span className="text-xs font-medium text-brand-muted">(Optional)</span>
                </h2>
                <span className="text-xs font-semibold text-brand-indigo">
                  {showCustomInstructions ? "Hide" : "+ Add"}
                </span>
              </button>
              {showCustomInstructions && (
                <>
              <div className="flex flex-wrap gap-1.5">
                {INSTRUCTION_CHIPS.map((chip) => (
                  <button
                    key={chip}
                    type="button"
                    onClick={() => {
                      if (!aiInstructions.includes(chip)) {
                        setAiInstructions([...aiInstructions, chip]);
                      }
                    }}
                    className="px-2.5 py-1 rounded-full bg-indigo-50/70 hover:bg-indigo-100 border border-indigo-200/80 text-[11px] font-semibold text-brand-indigo transition cursor-pointer"
                  >
                    + {chip}
                  </button>
                ))}
              </div>
              <EditableQuestionList
                items={aiInstructions}
                onChange={setAiInstructions}
                placeholder='e.g. "Focus on React hooks and SQL joins"'
                emptyHint="Guide the interviewer style, difficulty depth, or priority topics."
              />
                </>
              )}
            </Card>
          </div>

          {/* RIGHT COLUMN: Configuration, Launch & Project Discussion */}
          <div className="xl:col-span-5 space-y-6">
            <Card className="p-6 space-y-5">
              <div className="flex items-center gap-2 border-b border-slate-100 pb-3">
                <div className="w-8 h-8 rounded-xl bg-indigo-50 text-brand-indigo flex items-center justify-center">
                  <SlidersHorizontal className="w-4 h-4" />
                </div>
                <div>
                  <h2 className="text-base font-bold text-brand-slate">
                    Interview Settings
                  </h2>
                  <p className="text-xs text-brand-muted">
                    Configure format, round structure, and pacing
                  </p>
                </div>
              </div>

              <div className="space-y-4 text-xs sm:text-sm">
                <div className="space-y-1.5">
                  <label className="font-bold text-brand-slate block">
                    Interview Format
                  </label>
                  <select
                    value={interviewFormat}
                    onChange={(e) =>
                      setInterviewFormat(e.target.value as MockInterviewFormat)
                    }
                    className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-white text-brand-slate font-medium focus:outline-none focus:ring-2 focus:ring-brand-indigo/25"
                  >
                    <option value="standard">Standard (Text/Form Based)</option>
                    <option value="voice_ai">Voice AI (Real-time Speech)</option>
                  </select>
                  {interviewFormat === "voice_ai" && (
                    <p className="text-[11px] text-brand-indigo inline-flex items-center gap-1 pt-0.5">
                      <Mic className="w-3 h-3" />
                      Includes standard speaker TTS &amp; quick mic readiness test (audio
                      only, zero video recording).
                    </p>
                  )}
                </div>

                <div className="space-y-1.5">
                  <label className="font-bold text-brand-slate block">
                    Interview Type
                  </label>
                  <select
                    value={interviewType}
                    onChange={(e) =>
                      setInterviewType(e.target.value as MockInterviewType)
                    }
                    className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-white text-brand-slate font-medium focus:outline-none focus:ring-2 focus:ring-brand-indigo/25"
                  >
                    <option value="technical_coding">Technical (+ Coding)</option>
                    <option value="normal">Normal (IT &amp; Non-IT Standard AI)</option>
                    <option value="case_study">Non-Technical (Case Studies)</option>
                  </select>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div className="space-y-1.5">
                    <label className="font-bold text-brand-slate block">Language</label>
                    <select
                      value={language}
                      onChange={(e) => setLanguage(e.target.value)}
                      className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-white text-brand-slate font-medium focus:outline-none focus:ring-2 focus:ring-brand-indigo/25"
                    >
                      {LANGUAGES.map((lang) => (
                        <option key={lang} value={lang}>
                          {lang}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="space-y-1.5">
                    <label className="font-bold text-brand-slate flex items-center gap-1">
                      <Clock className="w-3.5 h-3.5 text-brand-indigo" />
                      Duration (Minutes)
                    </label>
                    <input
                      type="number"
                      min={0}
                      max={120}
                      value={durationMinutes}
                      onChange={(e) => setDurationMinutes(Number(e.target.value))}
                      className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-white text-brand-slate font-medium focus:outline-none focus:ring-2 focus:ring-brand-indigo/25"
                    />
                    <div className="flex flex-wrap gap-1 pt-0.5">
                      {[
                        { label: "10 min", val: 10 },
                        { label: "15 min", val: 15 },
                        { label: "30 min", val: 30 },
                        { label: "No Timer (∞)", val: 0 },
                      ].map((preset) => (
                        <button
                          key={preset.label}
                          type="button"
                          onClick={() => setDurationMinutes(preset.val)}
                          className={`px-2 py-0.5 rounded-lg text-[11px] font-bold border transition cursor-pointer ${
                            durationMinutes === preset.val
                              ? "bg-indigo-50 border-indigo-300 text-brand-indigo"
                              : "bg-slate-50 border-slate-200 text-slate-600 hover:bg-slate-100"
                          }`}
                        >
                          {preset.label}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>

                <div className="space-y-1.5">
                  <label className="font-bold text-brand-slate block">
                    Industry / Domain (IT &amp; Non-IT)
                  </label>
                  <select
                    value={industry}
                    onChange={(e) => {
                      const nextInd = e.target.value;
                      setIndustry(nextInd);
                      if (
                        NON_IT_INDUSTRY_SET.has(nextInd) &&
                        interviewType === "technical_coding"
                      ) {
                        setInterviewType("normal");
                      }
                    }}
                    className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-white text-brand-slate font-medium focus:outline-none focus:ring-2 focus:ring-brand-indigo/25"
                  >
                    {INDUSTRIES.map((ind) => (
                      <option key={ind} value={ind}>
                        {ind}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {/* Readiness Checklist */}
              <div className="rounded-2xl bg-slate-50 border border-slate-200/80 p-4 space-y-2 text-xs">
                <p className="font-bold text-brand-slate uppercase tracking-wider text-[11px]">
                  Session Readiness Summary
                </p>
                <div className="flex flex-wrap gap-2">
                  <span
                    className={`px-2.5 py-1 rounded-lg border font-semibold ${
                      resumeText.trim()
                        ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                        : "bg-white border-slate-200 text-slate-500"
                    }`}
                  >
                    {resumeText.trim() ? "✓ Resume Ready" : "○ Resume Optional"}
                  </span>
                  <span
                    className={`px-2.5 py-1 rounded-lg border font-semibold ${
                      jobDescription.trim()
                        ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                        : "bg-white border-slate-200 text-slate-500"
                    }`}
                  >
                    {jobDescription.trim()
                      ? "✓ Job Description Ready"
                      : "○ Paste or Upload JD"}
                  </span>
                  <span className="px-2.5 py-1 rounded-lg bg-indigo-50 border border-indigo-200 text-brand-indigo font-semibold">
                    {durationMinutes === 0
                      ? "∞ Unlimited (No Timer)"
                      : `∞ Unlimited Qs up to ${durationMinutes || 10} min`}{" "}
                    · {typeLabel(interviewType)}
                  </span>
                </div>
                {customQuestions.length + projectQuestions.length > 0 && (
                  <p className="text-[11px] text-brand-muted">
                    Includes {customQuestions.length} custom + {projectQuestions.length}{" "}
                    project discussion question(s).
                  </p>
                )}
              </div>

              <button
                type="button"
                disabled={
                  startingSession || (!resumeText.trim() && !jobDescription.trim())
                }
                onClick={handleStartInterview}
                className="w-full inline-flex items-center justify-center gap-2 px-6 py-3.5 rounded-2xl bg-brand-indigo hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed text-white font-bold text-sm shadow-sm shadow-indigo-500/25 transition cursor-pointer"
              >
                {startingSession ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    Generating Tailored Interview Questions...
                  </>
                ) : (
                  <>
                    <Sparkles className="w-4 h-4" />
                    Start Mock Interview
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>
              {!resumeText.trim() && !jobDescription.trim() && (
                <p className="text-[11px] text-center text-amber-700 font-medium">
                  Provide at least your Resume or a Job Description to start.
                </p>
              )}
            </Card>

            {/* 4. Project Discussion (Optional) */}
            <Card className="p-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-base font-bold text-brand-slate">
                    Project Discussion{" "}
                    <span className="text-xs font-medium text-brand-muted">(Optional)</span>
                  </h2>
                  <p className="text-xs text-brand-muted">
                    Generate architecture &amp; implementation questions from your resume
                    projects
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <div className="inline-flex rounded-xl bg-slate-100 p-1">
                    {(["easy", "medium", "hard"] as ProjectDifficulty[]).map((lvl) => (
                      <button
                        key={lvl}
                        type="button"
                        onClick={() => setProjectDifficulty(lvl)}
                        className={`px-3 py-1 rounded-lg text-xs font-bold capitalize transition cursor-pointer ${
                          projectDifficulty === lvl
                            ? "bg-white text-brand-indigo shadow-2xs"
                            : "text-slate-600 hover:text-brand-slate"
                        }`}
                      >
                        {lvl}
                      </button>
                    ))}
                  </div>
                  <button
                    type="button"
                    disabled={generatingProjQs}
                    onClick={handleGenerateProjectQuestions}
                    className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-brand-indigo hover:bg-indigo-700 disabled:opacity-50 text-white text-xs font-bold shadow-2xs transition cursor-pointer"
                  >
                    {generatingProjQs ? (
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    ) : (
                      <Sparkles className="w-3.5 h-3.5" />
                    )}
                    {generatingProjQs ? "Generating..." : "Generate Questions"}
                  </button>
                </div>
              </div>

              <EditableQuestionList
                items={projectQuestions}
                onChange={setProjectQuestions}
                placeholder="Or manually add a project discussion question..."
                emptyHint='Click "Generate Questions" above or add your own project deep-dive prompts.'
              />
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}

export default function MockInterviewStudioPage() {
  return (
    <Suspense fallback={<Skeleton className="h-[600px] w-full rounded-3xl" />}>
      <MockInterviewSetupContent />
    </Suspense>
  );
}
