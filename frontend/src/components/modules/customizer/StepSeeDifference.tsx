"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  Briefcase,
  Building2,
  CheckCircle2,
  ChevronDown,
  ChevronsRight,
  ExternalLink,
  FileText,
  HelpCircle,
  Loader2,
  MapPin,
  Plus,
  Sparkles,
  ThumbsUp,
  X,
} from "lucide-react";
import { safeExternalUrl } from "@/lib/utils";
import { MatchScoreGauge } from "./MatchScoreGauge";
import { JobOption, ResumeItem, getScoreTier } from "./types";

interface CustomJobInput {
  title: string;
  company_name: string;
  location: string;
  is_remote: boolean;
  min_yoe: number;
  description: string;
  required_skills: string[];
  source_url?: string;
}

interface StepSeeDifferenceProps {
  jobs: JobOption[];
  selectedJobId: string;
  onSelectJob: (jobId: string) => void;
  resumes: ResumeItem[];
  selectedResumeId: string;
  onSelectResume: (resumeId: string) => void;
  matchedSkills: string[];
  missingSkills: string[];
  confirmedSkills?: string[];
  onTogglePreselectSkill?: (skill: string) => void;
  score10: number;
  candidateRole: string;
  candidateYoe: number;
  candidateExperienceLabel?: string;
  candidateEducation: string;
  hasSummary: boolean;
  openAddJobTrigger?: number;
  onCreateCustomJob?: (payload: CustomJobInput) => Promise<JobOption>;
  onNext: () => void;
}

const JD_DETECT_SKILLS = [
  "Python",
  "TypeScript",
  "JavaScript",
  "Java",
  "C++",
  "Go",
  "SQL",
  "React",
  "Next.js",
  "Node.js",
  "FastAPI",
  "Django",
  "Flask",
  "Spring Boot",
  "PostgreSQL",
  "MongoDB",
  "Redis",
  "Docker",
  "Kubernetes",
  "AWS",
  "GCP",
  "Azure",
  "Terraform",
  "CI/CD",
  "REST API",
  "GraphQL",
  "Microservices",
  "PyTorch",
  "TensorFlow",
  "Scikit-learn",
  "LangChain",
  "LLM",
  "RAG",
  "OpenCV",
  "Linux",
  "Git",
  "Unit Testing",
  "Data Structures",
  "Algorithms",
  "System Design",
];

function detectSkillsFromDescription(text: string): string[] {
  if (!text.trim()) return [];
  const low = text.toLowerCase();
  return JD_DETECT_SKILLS.filter((sk) => {
    const esc = sk.toLowerCase().replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    return new RegExp(`(?<![a-z0-9])${esc}s?(?![a-z0-9])`, "i").test(low);
  });
}

export function StepSeeDifference({
  jobs,
  selectedJobId,
  onSelectJob,
  resumes,
  selectedResumeId,
  onSelectResume,
  matchedSkills,
  missingSkills,
  score10,
  candidateRole,
  candidateYoe,
  candidateExperienceLabel,
  candidateEducation,
  hasSummary,
  openAddJobTrigger = 0,
  onCreateCustomJob,
  onNext,
}: StepSeeDifferenceProps) {
  const [showSwitchHint, setShowSwitchHint] = useState(true);

  const [addingCustomJob, setAddingCustomJob] = useState(false);
  const [savingCustomJob, setSavingCustomJob] = useState(false);
  const [customJobError, setCustomJobError] = useState<string | null>(null);
  const [newTitle, setNewTitle] = useState("");
  const [newCompany, setNewCompany] = useState("");
  const [newLocation, setNewLocation] = useState("Bengaluru, India");
  const [newRemote, setNewRemote] = useState(false);
  const [newMinYoe, setNewMinYoe] = useState(0);
  const [newSkillsText, setNewSkillsText] = useState("");
  const [newUrl, setNewUrl] = useState("");
  const [newDescription, setNewDescription] = useState("");

  useEffect(() => {
    if (openAddJobTrigger > 0) {
      setAddingCustomJob(true);
    }
  }, [openAddJobTrigger]);

  const autoDetectedJdSkills = useMemo(
    () => detectSkillsFromDescription(newDescription),
    [newDescription]
  );

  const activeJob = jobs.find((j) => j.job_id === selectedJobId);
  const activeResume =
    resumes.find((r) => r.resume_id === selectedResumeId) || resumes[0];
  const tier = getScoreTier(score10);

  const totalKeywords = matchedSkills.length + missingSkills.length;
  const coveragePct =
    totalKeywords > 0
      ? Math.round((matchedSkills.length / totalKeywords) * 100)
      : 100;

  const titleMatches =
    !!activeJob &&
    !!candidateRole &&
    (activeJob.title.toLowerCase().includes(candidateRole.toLowerCase()) ||
      candidateRole
        .toLowerCase()
        .includes(activeJob.title.split(" ")[0]?.toLowerCase() || ""));

  const handleSaveCustomJob = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!onCreateCustomJob) return;
    if (!newTitle.trim() || !newCompany.trim()) {
      setCustomJobError("Please enter both a Job Title and Company Name.");
      return;
    }
    setCustomJobError(null);
    setSavingCustomJob(true);
    try {
      const explicit = newSkillsText
        .split(/[,;\n]+/)
        .map((s) => s.trim())
        .filter(Boolean);
      const mergedSkills = Array.from(
        new Set([...explicit, ...autoDetectedJdSkills])
      );
      await onCreateCustomJob({
        title: newTitle.trim(),
        company_name: newCompany.trim(),
        location: newLocation.trim() || "Remote / Flexible",
        is_remote: newRemote,
        min_yoe: Number(newMinYoe) || 0,
        description: newDescription.trim(),
        required_skills: mergedSkills,
        source_url: newUrl.trim() || undefined,
      });
      setAddingCustomJob(false);
      setNewTitle("");
      setNewCompany("");
      setNewSkillsText("");
      setNewUrl("");
      setNewDescription("");
    } catch {
      setCustomJobError(
        "Could not save custom job. Restart the backend server if needed so the new route is active."
      );
    } finally {
      setSavingCustomJob(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Inline Add Custom Target Job Role & Company Form */}
      {addingCustomJob && onCreateCustomJob && (
        <form
          onSubmit={handleSaveCustomJob}
          className="bg-white rounded-2xl border-2 border-brand-emerald/60 shadow-saas p-5 sm:p-6 space-y-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
            <div>
              <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-800 text-[10px] font-bold uppercase tracking-wider">
                Custom Target Role
              </span>
              <h3 className="text-base font-extrabold text-brand-slate mt-1">
                Add Another Job Role &amp; Company
              </h3>
              <p className="text-xs text-brand-muted">
                Enter any role &amp; company from Jobright, LinkedIn, or company career sites to evaluate match score and tailor your resume.
              </p>
            </div>
            <button
              type="button"
              onClick={() => setAddingCustomJob(false)}
              className="p-1.5 rounded-lg hover:bg-slate-100 text-slate-500 cursor-pointer"
              aria-label="Close add job form"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          {customJobError && (
            <div className="p-2.5 rounded-xl bg-rose-50 border border-rose-200 text-xs font-medium text-rose-700">
              {customJobError}
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs">
            <div className="space-y-1">
              <label className="font-semibold text-brand-slate">Job Title *</label>
              <input
                required
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
                placeholder="e.g. Software Engineer 0 (D26)"
                className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
              />
            </div>
            <div className="space-y-1">
              <label className="font-semibold text-brand-slate">Company Name *</label>
              <input
                required
                value={newCompany}
                onChange={(e) => setNewCompany(e.target.value)}
                placeholder="e.g. Duit Holdings, Inc."
                className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
              />
            </div>
            <div className="space-y-1">
              <label className="font-semibold text-brand-slate">Location</label>
              <input
                value={newLocation}
                onChange={(e) => setNewLocation(e.target.value)}
                placeholder="e.g. Fort Meade, MD / Bengaluru"
                className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div className="space-y-1">
                <label className="font-semibold text-brand-slate">Min YOE</label>
                <input
                  type="number"
                  min={0}
                  max={20}
                  value={newMinYoe}
                  onChange={(e) => setNewMinYoe(Number(e.target.value))}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
                />
              </div>
              <label className="flex items-end pb-2 gap-2 cursor-pointer font-semibold text-brand-slate">
                <input
                  type="checkbox"
                  checked={newRemote}
                  onChange={(e) => setNewRemote(e.target.checked)}
                  className="accent-brand-indigo w-4 h-4"
                />
                Remote
              </label>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
            <div className="space-y-1">
              <label className="font-semibold text-brand-slate">
                Must-Have Skills (comma separated)
              </label>
              <input
                value={newSkillsText}
                onChange={(e) => setNewSkillsText(e.target.value)}
                placeholder="e.g. Python, TypeScript, React, REST API, Docker, SQL"
                className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
              />
            </div>
            <div className="space-y-1">
              <label className="font-semibold text-brand-slate">
                Employer Job URL (optional)
              </label>
              <input
                value={newUrl}
                onChange={(e) => setNewUrl(e.target.value)}
                placeholder="https://jobright.ai/jobs/info/... or careers link"
                className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
              />
            </div>
          </div>

          <div className="space-y-1.5 text-xs">
            <label className="font-semibold text-brand-slate">
              Job Description (Responsibilities &amp; Qualifications)
            </label>
            <textarea
              rows={3}
              value={newDescription}
              onChange={(e) => setNewDescription(e.target.value)}
              placeholder="Paste the job description here — required skills will be extracted automatically..."
              className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
            />
            {autoDetectedJdSkills.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5 pt-1">
                <span className="text-[11px] font-semibold text-emerald-700">
                  Auto-detected skills:
                </span>
                {autoDetectedJdSkills.map((sk) => (
                  <span
                    key={sk}
                    className="px-2 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-800 text-[11px] font-medium"
                  >
                    {sk}
                  </span>
                ))}
              </div>
            )}
          </div>

          <div className="flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={() => setAddingCustomJob(false)}
              className="px-4 py-2 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-xs font-semibold text-slate-700 cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={savingCustomJob}
              className="inline-flex items-center gap-1.5 px-5 py-2 rounded-xl bg-brand-indigo hover:bg-indigo-700 text-white text-xs font-semibold shadow-xs transition cursor-pointer disabled:opacity-50"
            >
              {savingCustomJob ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Sparkles className="w-3.5 h-3.5" />
              )}
              {savingCustomJob ? "Scoring & Saving..." : "Save & Compare Role"}
            </button>
          </div>
        </form>
      )}

      {/* Main Two-Column Jobright-Inspired Step 1 Workspace */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        {/* Left Column: Diagnostic Fit Table + Always-Visible Role & Company Tabs */}
        <div className="xl:col-span-8 space-y-5">
          {/* Job Hero + Comparison Card */}
          <div className="bg-white rounded-2xl border border-slate-200/90 shadow-saas overflow-hidden">
            {/* Top Job Hero Strip */}
            <div className="p-5 sm:p-6 bg-gradient-to-r from-indigo-50/70 via-white to-emerald-50/40 border-b border-slate-100 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-indigo-100/70 text-brand-indigo text-[11px] font-bold uppercase tracking-wider">
                  <Sparkles className="w-3 h-3" />
                  Resume Fit Diagnostic
                </div>
                {safeExternalUrl(activeJob?.source_url) && (
                  <a
                    href={safeExternalUrl(activeJob?.source_url)}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-brand-emerald hover:bg-emerald-600 text-white text-xs font-bold transition shadow-2xs"
                  >
                    <ExternalLink className="w-3 h-3" />
                    Apply on Employer Site
                  </a>
                )}
              </div>

              <h2 className="text-xl sm:text-2xl font-extrabold text-brand-slate tracking-tight">
                {activeJob
                  ? `${activeJob.title} @ ${activeJob.company_name}`
                  : tier.headline}
              </h2>

              {activeJob && (
                <div className="flex flex-wrap items-center gap-2 text-xs text-slate-700">
                  <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-slate-200 font-medium">
                    <Building2 className="w-3.5 h-3.5 text-brand-indigo" />
                    {activeJob.company_name}
                  </span>
                  {activeJob.location && (
                    <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-slate-200 font-medium">
                      <MapPin className="w-3.5 h-3.5 text-brand-emerald" />
                      {activeJob.location}
                    </span>
                  )}
                  <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-slate-200 font-medium">
                    <Briefcase className="w-3.5 h-3.5 text-brand-amber" />
                    {activeJob.is_remote ? "Remote Friendly" : "Onsite / Hybrid"} ·{" "}
                    {activeJob.min_yoe ?? 0}+ years exp
                  </span>
                </div>
              )}

              <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-amber-50 border border-amber-200/80 text-xs text-amber-900 font-medium">
                <span className="w-4 h-4 rounded-full bg-brand-amber text-white inline-flex items-center justify-center text-[10px] font-bold shrink-0">
                  i
                </span>
                <span>
                  {missingSkills.length > 0
                    ? tier.banner
                    : "Great keyword coverage! You can still make targeted ATS refinements."}
                </span>
              </div>
            </div>

            {/* Comparison Table */}
            <div className="divide-y divide-slate-100 text-sm">
              {/* Row 1: Target Job vs Uploaded Resume */}
              <div className="grid grid-cols-1 lg:grid-cols-12 items-center">
                <div className="lg:col-span-3 px-5 py-3.5 font-semibold text-brand-slate">
                  Overview
                </div>
                <div className="lg:col-span-5 px-5 py-3.5 lg:border-l border-slate-100 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5 min-w-0 flex-1">
                    <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-brand-indigo to-indigo-500 text-white flex items-center justify-center font-bold text-xs shrink-0 shadow-xs">
                      {(activeJob?.company_name || "J").slice(0, 2).toUpperCase()}
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="text-[11px] text-brand-muted font-medium truncate">
                        {activeJob?.company_name || "Target Company"}
                      </p>
                      {jobs.length > 0 ? (
                        <div className="relative flex items-center">
                          <select
                            aria-label="Select target job"
                            value={selectedJobId}
                            onChange={(e) => onSelectJob(e.target.value)}
                            className="w-full appearance-none bg-transparent pr-5 font-bold text-brand-slate text-xs sm:text-sm focus:outline-none cursor-pointer truncate"
                          >
                            {jobs.map((j) => (
                              <option key={j.job_id} value={j.job_id}>
                                {j.title} — {j.company_name}
                              </option>
                            ))}
                          </select>
                          <ChevronDown className="w-3.5 h-3.5 text-slate-400 pointer-events-none -ml-4 shrink-0" />
                        </div>
                      ) : (
                        <p className="font-bold text-brand-slate text-xs">No jobs loaded</p>
                      )}
                    </div>
                  </div>
                  {onCreateCustomJob && (
                    <button
                      type="button"
                      onClick={() => setAddingCustomJob((v) => !v)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-emerald-50 hover:bg-emerald-100 border border-emerald-200 text-emerald-800 text-[11px] font-bold transition cursor-pointer shrink-0"
                    >
                      <Plus className="w-3 h-3" />
                      Add
                    </button>
                  )}
                </div>

                <div className="lg:col-span-4 px-5 py-3.5 lg:border-l border-slate-100 flex items-center justify-between gap-2 relative">
                  <div className="flex items-center gap-2 min-w-0">
                    <div className="w-8 h-8 rounded-xl border border-indigo-100 bg-indigo-50/70 flex items-center justify-center text-brand-indigo shrink-0">
                      <FileText className="w-3.5 h-3.5" />
                    </div>
                    <div className="min-w-0">
                      <p className="text-[11px] text-brand-muted">Your resume</p>
                      <p className="font-bold text-brand-slate truncate text-xs max-w-[100px]">
                        {activeResume?.title || "No resume"}
                      </p>
                    </div>
                  </div>
                  {resumes.length > 0 && (
                    <div className="relative shrink-0">
                      <select
                        aria-label="Switch uploaded resume"
                        value={selectedResumeId}
                        onChange={(e) => {
                          onSelectResume(e.target.value);
                          setShowSwitchHint(false);
                        }}
                        className="appearance-none max-w-[115px] truncate pl-2.5 pr-6 py-1 rounded-full bg-indigo-50 hover:bg-indigo-100 border border-indigo-200 text-brand-indigo text-[11px] font-semibold cursor-pointer focus:outline-none"
                      >
                        {resumes.map((r) => (
                          <option key={r.resume_id} value={r.resume_id}>
                            {r.title} {r.is_primary ? "(Primary)" : ""}
                          </option>
                        ))}
                      </select>
                      <ChevronDown className="w-3 h-3 text-brand-indigo pointer-events-none absolute right-2 top-1/2 -translate-y-1/2" />
                      {resumes.length > 1 && showSwitchHint && (
                        <button
                          type="button"
                          onClick={() => setShowSwitchHint(false)}
                          className="hidden sm:block absolute right-0 top-full mt-1.5 z-20 w-44 text-left bg-brand-slate text-white text-[10px] rounded-xl px-2.5 py-1.5 shadow-lg"
                        >
                          Switch resumes here anytime.
                        </button>
                      )}
                    </div>
                  )}
                </div>
              </div>

              {/* Row 2: Job Title */}
              <div className="grid grid-cols-1 lg:grid-cols-12 items-center">
                <div className="lg:col-span-3 px-5 py-3.5 flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 font-semibold text-brand-slate text-xs sm:text-sm">
                    Job Title
                    <span title="Extracted directly from your uploaded resume.">
                      <HelpCircle className="w-3.5 h-3.5 text-slate-400" />
                    </span>
                  </span>
                  {titleMatches ? (
                    <CheckCircle2 className="w-4 h-4 text-brand-emerald shrink-0" />
                  ) : (
                    <AlertCircle className="w-4 h-4 text-brand-amber shrink-0" />
                  )}
                </div>
                <div className="lg:col-span-5 px-5 py-3.5 lg:border-l border-slate-100 text-slate-700 font-medium text-xs sm:text-sm">
                  {activeJob?.title || "Target Role"}
                </div>
                <div className="lg:col-span-4 px-5 py-3.5 lg:border-l border-slate-100 text-slate-700 font-medium text-xs sm:text-sm">
                  {candidateRole || "Detected from resume"}
                </div>
              </div>

              {/* Row 3: Experience */}
              <div className="grid grid-cols-1 lg:grid-cols-12 items-center">
                <div className="lg:col-span-3 px-5 py-3.5 flex items-center justify-between gap-2">
                  <span className="font-semibold text-brand-slate text-xs sm:text-sm">
                    Experience
                  </span>
                  {candidateYoe >= (activeJob?.min_yoe ?? 0) ? (
                    <CheckCircle2 className="w-4 h-4 text-brand-emerald shrink-0" />
                  ) : (
                    <AlertCircle className="w-4 h-4 text-brand-amber shrink-0" />
                  )}
                </div>
                <div className="lg:col-span-5 px-5 py-3.5 lg:border-l border-slate-100 text-slate-700 font-medium text-xs sm:text-sm">
                  {activeJob?.min_yoe ?? 0}+ years exp
                </div>
                <div className="lg:col-span-4 px-5 py-3.5 lg:border-l border-slate-100 text-slate-600 text-xs sm:text-sm">
                  {candidateExperienceLabel ||
                    (candidateYoe > 0
                      ? `${candidateYoe}+ years exp`
                      : "Fresher (0 yrs exp)")}
                </div>
              </div>

              {/* Row 4: Education */}
              <div className="grid grid-cols-1 lg:grid-cols-12 items-center">
                <div className="lg:col-span-3 px-5 py-3.5 flex items-center justify-between gap-2">
                  <span className="font-semibold text-brand-slate text-xs sm:text-sm">
                    Education
                  </span>
                  <CheckCircle2 className="w-4 h-4 text-brand-emerald shrink-0" />
                </div>
                <div className="lg:col-span-5 px-5 py-3.5 lg:border-l border-slate-100 text-slate-700 font-medium text-xs sm:text-sm">
                  Bachelor&apos;s / B.Tech or equivalent
                </div>
                <div className="lg:col-span-4 px-5 py-3.5 lg:border-l border-slate-100 text-slate-600 truncate text-xs sm:text-sm">
                  {candidateEducation}
                </div>
              </div>

              {/* Row 5: ATS Job Keywords */}
              <div className="grid grid-cols-1 lg:grid-cols-12 items-start">
                <div className="lg:col-span-3 px-5 py-3.5 space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-brand-slate text-xs sm:text-sm tabular-nums">
                      ATS Keywords ({matchedSkills.length}/
                      {Math.max(totalKeywords, matchedSkills.length)})
                    </span>
                    {missingSkills.length === 0 ? (
                      <CheckCircle2 className="w-4 h-4 text-brand-emerald shrink-0" />
                    ) : (
                      <AlertCircle className="w-4 h-4 text-brand-amber shrink-0" />
                    )}
                  </div>
                  <div className="w-full h-1.5 rounded-full bg-slate-100 overflow-hidden">
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-brand-indigo to-brand-emerald transition-all duration-500"
                      style={{ width: `${coveragePct}%` }}
                    />
                  </div>
                  <p className="text-[11px] text-brand-muted tabular-nums">
                    {coveragePct}% coverage
                  </p>
                </div>

                <div className="lg:col-span-9 px-5 py-3.5 lg:border-l border-slate-100 space-y-2">
                  {totalKeywords === 0 ? (
                    <span className="text-xs text-brand-muted">
                      No additional keyword gaps detected — you can customize sections in Step 2.
                    </span>
                  ) : (
                    <>
                      <div className="flex flex-wrap gap-1.5">
                        {matchedSkills.map((skill) => (
                          <span
                            key={`m-${skill}`}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-50 text-emerald-800 text-xs font-semibold border border-emerald-200 select-none"
                          >
                            <ThumbsUp className="w-3 h-3 text-brand-emerald" />
                            {skill}
                          </span>
                        ))}
                        {missingSkills.map((skill) => (
                          <span
                            key={`x-${skill}`}
                            className="inline-flex items-center px-2.5 py-1 rounded-lg text-xs font-medium border bg-slate-100 text-slate-700 border-slate-200/80 select-none"
                          >
                            {skill}
                          </span>
                        ))}
                      </div>
                      {missingSkills.length > 0 && (
                        <p className="text-[11px] text-brand-muted">
                          Green skills are matched in your resume; select missing skills in Step 2 (Align Your Resume).
                        </p>
                      )}
                    </>
                  )}
                </div>
              </div>

              {/* Row 6: Summary status */}
              <div className="grid grid-cols-1 lg:grid-cols-12 items-center">
                <div className="lg:col-span-3 px-5 py-3.5 font-semibold text-brand-slate text-xs sm:text-sm">
                  Summary
                </div>
                <div className="lg:col-span-9 px-5 py-3.5 lg:border-l border-slate-100 text-brand-muted text-xs">
                  {hasSummary
                    ? "Your existing summary paragraph stays intact — only confirmed keywords are added cleanly."
                    : "Your resume format is kept 100% unchanged unless you ask AI Rewrite to edit sections."}
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Right Rail: "Boost Your Interview Chances" + Custom Role Trigger */}
        <div className="xl:col-span-4 space-y-4">
          {/* Card 1: Score Benchmark & Primary Conversion */}
          <div className="bg-white rounded-2xl border border-slate-200/90 shadow-saas p-5 space-y-4">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-extrabold text-brand-slate">
                Boost Your Interview Chances
              </h3>
              <span className="px-2 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700 text-[10px] font-bold uppercase">
                Live Score
              </span>
            </div>

            <div className="flex items-center justify-around gap-2 py-2 bg-slate-50/70 rounded-xl border border-slate-100">
              <div className="text-center">
                <MatchScoreGauge score={score10} size="sm" />
                <p className="text-[11px] font-bold text-brand-muted mt-1">
                  Your Score
                </p>
              </div>
              <ChevronsRight className="w-5 h-5 text-brand-emerald shrink-0" />
              <div className="px-4 py-3 rounded-xl bg-white border border-slate-200 text-center">
                <p className="text-[10px] font-bold uppercase tracking-wider text-brand-muted">
                  Top Applicants
                </p>
                <p className="text-2xl font-extrabold text-brand-slate tabular-nums">
                  8.5
                </p>
                <p className="text-[10px] font-semibold text-emerald-700">
                  {score10 >= 8.5
                    ? "Strong Fit"
                    : `+${(8.5 - score10).toFixed(1)} to reach`}
                </p>
              </div>
            </div>

            {missingSkills.length > 0 && (
              <div className="space-y-1.5">
                <p className="text-[11px] font-bold uppercase tracking-wider text-brand-muted">
                  Must-Have Missing Skills ({missingSkills.length})
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {missingSkills.slice(0, 6).map((sk) => (
                    <span
                      key={sk}
                      className="px-2.5 py-1 rounded-lg border text-[11px] font-medium bg-slate-50 border-slate-200 text-slate-700 select-none"
                    >
                      {sk}
                    </span>
                  ))}
                </div>
              </div>
            )}

            <button
              type="button"
              onClick={onNext}
              disabled={!activeResume || !activeJob}
              className="w-full inline-flex items-center justify-center gap-2 px-5 py-3 rounded-xl bg-brand-indigo hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed text-white font-bold text-sm shadow-sm shadow-indigo-500/25 transition cursor-pointer"
            >
              <Sparkles className="w-4 h-4" />
              Improve My Resume for This Job
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>

          {/* Card 2: Prominent Custom Company/Role Trigger */}
          {onCreateCustomJob && (
            <div className="bg-gradient-to-br from-emerald-50/70 via-white to-indigo-50/70 rounded-2xl border border-emerald-200/80 shadow-saas p-5 space-y-3">
              <div className="flex items-start gap-3">
                <div className="w-9 h-9 rounded-xl bg-brand-emerald text-white flex items-center justify-center shrink-0">
                  <Building2 className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-brand-slate">
                    Targeting a Different Company?
                  </h3>
                  <p className="text-xs text-brand-muted leading-snug mt-0.5">
                    Add any external job role, company, and job description right here to see your fit score &amp; customize for it.
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setAddingCustomJob(true)}
                className="w-full inline-flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-xl bg-white hover:bg-emerald-50 border border-emerald-300 text-emerald-800 text-xs font-bold transition cursor-pointer"
              >
                <Plus className="w-4 h-4" />
                Add Custom Job Role &amp; Company
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
