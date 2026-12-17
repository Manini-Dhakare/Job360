"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import {
  Check,
  Download,
  History,
  MessageSquare,
  Plus,
  RotateCcw,
  SlidersHorizontal,
  Sparkles,
  UploadCloud,
} from "lucide-react";
import { apiClient } from "@/lib/api-client";
import { setStoredToken } from "@/lib/api";
import { useUserStore } from "@/stores/user-store";
import { Skeleton } from "@/components/ui/Feedback";
import { StepSeeDifference } from "./StepSeeDifference";
import { StepAlignResume } from "./StepAlignResume";
import { StepReviewResume } from "./StepReviewResume";
import {
  CustomizedResult,
  EnhanceSection,
  ExperienceEditMode,
  JobOption,
  ResumeItem,
  WizardStep,
  toTenScale,
} from "./types";

export function TwoPanelEditor() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const initialJobId = searchParams.get("job_id") || "";

  const user = useUserStore((s) => s.user);

  const [step, setStep] = useState<WizardStep>(1);
  const [resumes, setResumes] = useState<ResumeItem[]>([]);
  const [selectedResumeId, setSelectedResumeId] = useState<string>("");
  const [jobs, setJobs] = useState<JobOption[]>([]);
  const [selectedJobId, setSelectedJobId] = useState<string>("");

  const [sections, setSections] = useState<EnhanceSection[]>([
    "summary",
    "skills",
    "experience",
    "projects",
  ]);
  const [experienceMode, setExperienceMode] =
    useState<ExperienceEditMode>("quick");
  const [skillPlacement, setSkillPlacement] = useState<"inline" | "separate">("inline");
  const [keepOnePage, setKeepOnePage] = useState(true);
  const [highlightAdditions, setHighlightAdditions] = useState(true);
  const [confirmedSkills, setConfirmedSkills] = useState<string[]>([]);
  const [customAddedSkills, setCustomAddedSkills] = useState<string[]>([]);

  const [loading, setLoading] = useState(true);
  const [customizing, setCustomizing] = useState(false);
  const [result, setResult] = useState<CustomizedResult | null>(null);
  const [recentHistory, setRecentHistory] = useState<
    Array<{
      cust_id: string;
      resume_title: string;
      job_title: string;
      company_name: string;
      added_skills: string[];
      created_at: string;
    }>
  >([]);
  const [showHistory, setShowHistory] = useState(false);
  const [openAddJobRequest, setOpenAddJobRequest] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [feedbackOpen, setFeedbackOpen] = useState(false);

  useEffect(() => {
    const loadData = async () => {
      setLoading(true);
      setError(null);
      try {
        const [resRes, jobsRes, customJobsRes, histRes] = await Promise.all([
          apiClient.get("/resumes"),
          apiClient
            .get("/jobs/search?page_size=40&india_only=false&match_roles=false")
            .catch(() => ({ data: { data: { jobs: [] } } })),
          apiClient.get("/resumes/customizer/jobs").catch(() => ({ data: { data: [] } })),
          apiClient.get("/resumes/customized").catch(() => ({ data: { data: [] } })),
        ]);
        const resumeList: ResumeItem[] = resRes.data.data || [];
        setResumes(resumeList);
        const primary =
          resumeList.find((r) => r.is_primary) || resumeList[0] || null;
        if (primary) {
          setSelectedResumeId(primary.resume_id);
        }

        const feedJobs: JobOption[] = jobsRes.data.data?.jobs || [];
        const customJobs: JobOption[] = customJobsRes.data?.data || [];
        const seenIds = new Set(customJobs.map((j) => j.job_id));
        let jobList: JobOption[] = [
          ...customJobs,
          ...feedJobs.filter((j) => !seenIds.has(j.job_id)),
        ];
        if (
          initialJobId &&
          !jobList.some((j) => j.job_id === initialJobId)
        ) {
          try {
            const singleJobRes = await apiClient.get(
              `/jobs/${encodeURIComponent(initialJobId)}`
            );
            const fetchedJob: JobOption | undefined = singleJobRes.data?.data;
            if (fetchedJob?.job_id) {
              jobList = [fetchedJob, ...jobList];
            }
          } catch {
            // Keep existing feed if the linked job is unavailable
          }
        }
        setJobs(jobList);
        if (
          initialJobId &&
          jobList.some((j) => j.job_id === initialJobId)
        ) {
          setSelectedJobId(initialJobId);
        } else if (jobList.length > 0) {
          setSelectedJobId(jobList[0].job_id);
        }
        setRecentHistory(histRes.data?.data || []);
      } catch (err: any) {
        if (err?.response?.status === 401) {
          setStoredToken(null);
          router.replace("/login?next=%2Fcustomizer");
          return;
        }
        setError("Failed to load resumes or jobs. Make sure the backend is running.");
      } finally {
        setLoading(false);
      }
    };
    loadData();
  }, [initialJobId, router]);

  const activeResume = useMemo(
    () => resumes.find((r) => r.resume_id === selectedResumeId) || resumes[0],
    [resumes, selectedResumeId]
  );

  const activeJob = useMemo(
    () => jobs.find((j) => j.job_id === selectedJobId),
    [jobs, selectedJobId]
  );

  const { matchedSkills, missingSkills, score10 } = useMemo(() => {
    const aliasMap: Record<string, string> = {
      reactjs: "react",
      "react.js": "react",
      nextjs: "next.js",
      nodejs: "node.js",
      postgres: "postgresql",
      k8s: "kubernetes",
      golang: "go",
      restful: "rest api",
      "rest apis": "rest api",
      "restful api": "rest api",
      "restful apis": "rest api",
      tailwind: "tailwind css",
      ml: "machine learning",
      dl: "deep learning",
      sklearn: "scikit-learn",
      "scikit learn": "scikit-learn",
      "object oriented programming": "oop",
      "object-oriented programming": "oop",
      "unit test": "unit testing",
      "unit tests": "unit testing",
      llms: "llm",
      "llm orchestration": "llm",
      "rag pipelines": "rag",
      "time series": "time-series",
      "time-series modeling": "time-series",
      "time-series forecasting": "time-series",
      observability: "monitoring",
      ec2: "aws",
      s3: "aws",
      iam: "aws",
      macos: "mac os",
    };

    const normSkill = (val: string) => {
      const low = val.trim().toLowerCase();
      return aliasMap[low] || low;
    };

    const escapeRx = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

    const textMatchesSkill = (skill: string, blob: string) => {
      const low = blob.toLowerCase();
      const target = normSkill(skill);
      if (!target || !low) return false;
      if (target === "c" || target === "r") {
        return new RegExp(`(?<![A-Za-z0-9+#.])${escapeRx(skill.trim())}(?![A-Za-z0-9+#.])`).test(blob);
      }
      const pluralOpt = target.length >= 4 && !/[sxz#+]$/.test(target) ? "s?" : "";
      if (new RegExp(`(?<![a-z0-9])${escapeRx(target)}${pluralOpt}(?![a-z0-9])`, "i").test(low)) {
        return true;
      }
      return false;
    };

    const extraRoleSkills: Array<[RegExp, string[]]> = [
      [/\b(recruiter|talent\s+acquisition|sourcer|hr)\b/i, ["Technical Recruiting", "Communication", "Agile", "CRM", "Leadership"]],
      [/\b(product manager|product owner|product lead)\b/i, ["Product Management", "Data Analytics", "Experimentation", "UI/UX", "Agile", "Communication"]],
      [/\b(ai\/ml|aiml|machine learning|deep learning|data scientist|ml engineer)\b/i, ["Python", "Machine Learning", "Deep Learning", "SQL", "Scikit-learn", "TensorFlow", "PyTorch", "Pandas", "NumPy", "Git"]],
      [/\b(full[\s-]*stack|mern|mean)\b/i, ["JavaScript", "TypeScript", "React", "Next.js", "Node.js", "Python", "REST API", "SQL", "PostgreSQL", "Docker", "Git"]],
      [/\b(frontend|front-end|ui engineer|web developer)\b/i, ["JavaScript", "TypeScript", "React", "Next.js", "HTML", "CSS", "Tailwind CSS", "REST API", "Git"]],
      [/\b(backend|back-end|api engineer|platform engineer)\b/i, ["Python", "Java", "SQL", "PostgreSQL", "REST API", "Microservices", "Docker", "AWS", "Linux", "Git"]],
      [/\b(devops|sre|site reliability|cloud engineer|infrastructure)\b/i, ["Linux", "Docker", "Kubernetes", "AWS", "Terraform", "CI/CD", "Jenkins", "Git", "Bash", "Monitoring"]],
      [/\b(data analyst|business analyst|bi analyst|analytics)\b/i, ["SQL", "Excel", "Python", "Power BI", "Tableau", "Data Analytics", "Pandas", "Communication"]],
      [/\b(cyber\s*security|appsec|security engineer|infosec)\b/i, ["Cyber Security", "OWASP", "DevSecOps", "SIEM", "AWS", "Linux", "Networking", "Python"]],
      [/\b(sde|software engineer|software developer|programmer)\b/i, ["Python", "Java", "SQL", "Data Structures", "Algorithms", "OOP", "REST API", "Git", "Linux", "Unit Testing"]],
    ];

    const jobMatched = activeJob?.matched_skills || [];
    const jobMissing = activeJob?.missing_skills || [];
    const jobAllMap = new Map<string, string>();
    for (const sk of [...jobMatched, ...jobMissing]) {
      const key = normSkill(sk);
      if (key && !jobAllMap.has(key)) {
        jobAllMap.set(key, sk);
      }
    }

    if (jobAllMap.size < 4 && activeJob) {
      let matchedDefaults: string[] | null = null;
      for (const [pat, defaults] of extraRoleSkills) {
        if (pat.test(activeJob.title || "")) {
          matchedDefaults = defaults;
          break;
        }
      }
      if (!matchedDefaults) {
        for (const [pat, defaults] of extraRoleSkills) {
          if (pat.test(activeJob.description || "")) {
            matchedDefaults = defaults;
            break;
          }
        }
      }
      if (matchedDefaults) {
        for (const sk of matchedDefaults) {
          const key = normSkill(sk);
          if (!jobAllMap.has(key)) {
            jobAllMap.set(key, sk);
          }
          if (jobAllMap.size >= 10) break;
        }
      }
    }

    const jobAllSkills = Array.from(jobAllMap.values());
    const resumeSkillSet = new Set(
      (activeResume?.parsed_json?.skills || []).flatMap((s) => {
        const low = s.trim().toLowerCase();
        const canon = normSkill(s);
        return canon && canon !== low ? [low, canon] : [low];
      })
    );
    const resumePreviewBlob = [
      ...(activeResume?.parsed_json?.skills || []),
      ...(activeResume?.parsed_json?.preview_lines || []),
      ...(activeResume?.parsed_json?.bullets || []),
    ].join("\n");

    if (jobAllSkills.length === 0) {
      return {
        matchedSkills: activeResume?.parsed_json?.skills?.slice(0, 6) || [],
        missingSkills: [],
        score10: toTenScale(activeJob?.best_match_score ?? 65),
      };
    }

    const matched: string[] = [];
    const missing: string[] = [];
    for (const s of jobAllSkills) {
      const low = s.trim().toLowerCase();
      const canon = normSkill(s);
      if (resumeSkillSet.has(low) || resumeSkillSet.has(canon) || textMatchesSkill(s, resumePreviewBlob)) {
        matched.push(s);
      } else {
        missing.push(s);
      }
    }

    const ratioScore =
      jobAllSkills.length > 0
        ? 45 + (matched.length / jobAllSkills.length) * 48
        : 65;

    const computed10 = toTenScale(
      activeResume?.is_primary && matched.length === jobMatched.length && missing.length === jobMissing.length
        ? (activeJob?.best_match_score ?? ratioScore)
        : ratioScore
    );

    return {
      matchedSkills: matched,
      missingSkills: missing,
      score10: computed10,
    };
  }, [activeJob, activeResume]);

  const { candidateYoe, candidateExperienceLabel } = useMemo(() => {
    const parsedYoe = activeResume?.parsed_json?.experience_years;
    const parsedLabel = activeResume?.parsed_json?.experience_label;
    if (typeof parsedYoe === "number" && !Number.isNaN(parsedYoe)) {
      return {
        candidateYoe: parsedYoe,
        candidateExperienceLabel:
          parsedLabel ||
          (parsedYoe > 0 ? `${parsedYoe}+ years exp` : "Fresher (0 yrs exp)"),
      };
    }
    const previewText = (activeResume?.parsed_json?.preview_lines || []).join("\n");
    const explicit = previewText.match(
      /\b(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:work\s+|industry\s+|professional\s+|relevant\s+)?experience\b/i
    );
    if (explicit && !/intern/i.test(explicit[0])) {
      const val = Number(explicit[1]);
      if (val >= 1) {
        return { candidateYoe: val, candidateExperienceLabel: `${val}+ years exp` };
      }
    }
    if (/\b(internship|ai intern|software intern|ml intern)\b/i.test(previewText)) {
      return { candidateYoe: 0, candidateExperienceLabel: "Fresher / Intern (0 yrs exp)" };
    }
    if (/\b(student|b\.?tech|b\.?e\.?|bachelor|university|college|fresher|cgpa|gpa)\b/i.test(previewText)) {
      return { candidateYoe: 0, candidateExperienceLabel: "Fresher / Student (0 yrs exp)" };
    }
    return { candidateYoe: 0, candidateExperienceLabel: "Fresher (0 yrs exp)" };
  }, [activeResume]);

  const toggleSection = (section: EnhanceSection) => {
    setSections((prev) =>
      prev.includes(section)
        ? prev.filter((s) => s !== section)
        : [...prev, section]
    );
  };

  const toggleSkill = (skill: string) => {
    setConfirmedSkills((prev) =>
      prev.includes(skill) ? prev.filter((s) => s !== skill) : [...prev, skill]
    );
  };

  const handleAddCustomSkill = (skill: string) => {
    setCustomAddedSkills((prev) =>
      prev.includes(skill) ? prev : [...prev, skill]
    );
    setConfirmedSkills((prev) =>
      prev.includes(skill) ? prev : [...prev, skill]
    );
  };

  const handleCreateCustomJob = async (payload: {
    title: string;
    company_name: string;
    location: string;
    is_remote: boolean;
    min_yoe: number;
    description: string;
    required_skills: string[];
    source_url?: string;
  }) => {
    const res = await apiClient.post("/resumes/customizer/jobs", {
      ...payload,
      resume_id: selectedResumeId || undefined,
    });
    const created: JobOption = res.data.data;
    setJobs((prev) => [
      created,
      ...prev.filter((j) => j.job_id !== created.job_id),
    ]);
    setSelectedJobId(created.job_id);
    setConfirmedSkills([]);
    setCustomAddedSkills([]);
    setResult(null);
    return created;
  };

  const handleGenerate = async () => {
    setError(null);
    setCustomizing(true);
    try {
      const res = await apiClient.post("/resumes/customize", {
        job_id: selectedJobId || undefined,
        resume_id: selectedResumeId || undefined,
        confirmed_skills: confirmedSkills,
        sections,
        experience_mode: experienceMode,
        skill_placement: skillPlacement,
      });
      const data: CustomizedResult = res.data.data;
      setResult(data);
      setRecentHistory((prev) => [
        {
          cust_id: data.cust_id,
          resume_title: data.resume_title,
          job_title: data.job_title || "Target Role",
          company_name: data.company_name || "Target Company",
          added_skills: data.added_skills || [],
          created_at: new Date().toISOString(),
        },
        ...prev.slice(0, 9),
      ]);
      setStep(3);
    } catch (err: any) {
      if (err?.response?.status === 401) {
        setStoredToken(null);
        router.replace("/login?next=%2Fcustomizer");
        return;
      }
      setError(
        err.response?.data?.error?.message ||
          err.response?.data?.detail ||
          "Could not customize resume."
      );
    } finally {
      setCustomizing(false);
    }
  };

  if (loading) {
    return (
      <div className="space-y-5">
        <Skeleton className="h-14 w-full rounded-2xl" />
        <Skeleton className="h-96 w-full rounded-2xl" />
      </div>
    );
  }

  if (resumes.length === 0) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200/90 shadow-saas p-10 text-center space-y-4">
        <div className="w-12 h-12 rounded-2xl bg-indigo-50 text-brand-indigo flex items-center justify-center mx-auto">
          <UploadCloud className="w-6 h-6" />
        </div>
        <div className="space-y-1">
          <h2 className="text-lg font-bold text-brand-slate">
            Upload a Resume to Start Customizing
          </h2>
          <p className="text-sm text-brand-muted max-w-md mx-auto">
            Upload your PDF or DOCX resume in Resume Studio first so we can compare
            your skills against target jobs without rewriting your core experience.
          </p>
        </div>
        <Link
          href="/resumes"
          className="inline-flex items-center justify-center px-6 py-2.5 rounded-xl bg-brand-indigo hover:bg-indigo-700 text-white font-semibold text-sm transition shadow-sm shadow-indigo-500/20"
        >
          Go to Resume Studio
        </Link>
      </div>
    );
  }

  const stepperItems: Array<{ num: WizardStep; label: string }> = [
    { num: 1, label: "See Your Difference" },
    { num: 2, label: "Align Your Resume" },
    { num: 3, label: "Review Your New Resume" },
  ];

  const candidateRole = (() => {
    const resumeJobTitle = activeResume?.parsed_json?.job_title?.trim();
    if (resumeJobTitle) return resumeJobTitle;

    const lines = activeResume?.parsed_json?.preview_lines || [];
    const roleRegex =
      /\b(engineer|developer|scientist|analyst|intern|architect|designer|manager|consultant|specialist|researcher|associate|lead|sde|devops|aiml|ai\/ml|full[\s-]*stack|frontend|backend|data|software|cloud|security|qa)\b/i;
    const contactRegex = /(@|https?:\/\/|linkedin\.com|github\.com|\+?\d[\d\s\-]{7,})/i;
    for (let i = 0; i < Math.min(lines.length, 7); i++) {
      const l = lines[i].trim();
      if (!l || contactRegex.test(l)) continue;
      if (i === 0 && !roleRegex.test(l) && !l.includes("|")) continue;
      if (roleRegex.test(l) || l.includes("|")) {
        const primary = l.split("|")[0].trim();
        if (primary.length >= 2 && primary.length <= 65) return primary;
      }
    }

    const emailLocal = (user?.email || "").split("@")[0].trim().toLowerCase();
    const candidateNameLower = (activeResume?.parsed_json?.preview_lines?.[0] || "")
      .trim()
      .toLowerCase();
    const fallbackHeadline = (user?.target_role || user?.headline || "").trim();
    if (
      fallbackHeadline &&
      fallbackHeadline.toLowerCase() !== emailLocal &&
      fallbackHeadline.toLowerCase() !== candidateNameLower
    ) {
      return fallbackHeadline;
    }
    return "Detected from resume";
  })();

  const candidateEducation =
    activeResume?.parsed_json?.preview_lines?.find((l) =>
      /(b\.tech|bachelor|master|m\.tech|b\.e\.|m\.s\.|ph\.?d|university|college|degree)/i.test(l)
    ) || "Detected in uploaded resume";

  const hasSummary = Boolean(
    activeResume?.parsed_json?.preview_lines?.some((l) =>
      l.toLowerCase().includes("summary")
    )
  );

  return (
    <div className="space-y-6">
      {/* Top Bar: Clean Conversion Studio Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5 rounded-2xl border border-indigo-200/80 bg-white shadow-saas">
        <div className="flex flex-wrap items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-brand-indigo to-brand-emerald text-white flex items-center justify-center shadow-xs shrink-0">
            <SlidersHorizontal className="w-4 h-4" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-lg sm:text-xl font-extrabold tracking-tight text-brand-slate">
                Generate Your Custom Resume
              </h1>
              <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-indigo-50 border border-indigo-200/80 text-brand-indigo text-[10px] font-bold uppercase tracking-wider">
                <Sparkles className="w-3 h-3" />
                2-Panel Customizer
              </span>
            </div>
            <p className="text-[11px] text-brand-muted hidden sm:block">
              Compare job fit, add custom roles from any company, and tailor your resume cleanly
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => {
              setStep(1);
              setOpenAddJobRequest((n) => n + 1);
            }}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-brand-emerald hover:bg-emerald-600 text-white text-xs font-bold shadow-2xs transition cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" />
            Add Another Job
          </button>
          {recentHistory.length > 0 && (
            <button
              type="button"
              onClick={() => setShowHistory((v) => !v)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-slate-800 text-xs font-semibold transition cursor-pointer"
            >
              <History className="w-3.5 h-3.5 text-brand-indigo" />
              History ({recentHistory.length})
            </button>
          )}
          {step === 3 && (
            <button
              type="button"
              onClick={() => {
                setStep(1);
                setResult(null);
              }}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-slate-800 text-xs font-semibold transition cursor-pointer"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              New Job
            </button>
          )}
          <button
            type="button"
            onClick={() => setFeedbackOpen((v) => !v)}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-indigo-50 hover:bg-indigo-100 border border-indigo-200/80 text-brand-indigo text-xs font-semibold transition cursor-pointer"
          >
            <MessageSquare className="w-3.5 h-3.5" />
            Guardrails
          </button>
        </div>
      </div>

      {showHistory && recentHistory.length > 0 && (
        <div className="bg-white rounded-2xl border border-slate-200/90 shadow-saas p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-bold uppercase tracking-wider text-brand-slate">
              Recent Tailored Resumes
            </h3>
            <button
              type="button"
              onClick={() => setShowHistory(false)}
              className="text-xs font-semibold text-brand-indigo hover:underline cursor-pointer"
            >
              Close
            </button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
            {recentHistory.slice(0, 4).map((item) => (
              <div
                key={item.cust_id}
                className="p-3 rounded-xl border border-slate-200/80 bg-slate-50/70 flex items-center justify-between gap-3"
              >
                <div className="min-w-0">
                  <p className="text-xs font-bold text-brand-slate truncate">
                    {item.job_title} — {item.company_name}
                  </p>
                  <p className="text-[11px] text-brand-muted truncate">
                    {item.resume_title} · +{item.added_skills.length} skills ·{" "}
                    {new Date(item.created_at).toLocaleDateString()}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={async () => {
                    const res = await apiClient.get(
                      `/resumes/customized/${item.cust_id}/download`,
                      { responseType: "blob" }
                    );
                    const url = window.URL.createObjectURL(new Blob([res.data]));
                    const a = document.createElement("a");
                    a.href = url;
                    a.download = `job360_tailored_${item.cust_id.slice(0, 8)}.docx`;
                    a.click();
                    window.URL.revokeObjectURL(url);
                  }}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-white border border-slate-200 hover:border-brand-indigo text-xs font-semibold text-brand-indigo shrink-0 cursor-pointer"
                >
                  <Download className="w-3 h-3" />
                  DOCX
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {feedbackOpen && (
        <div className="p-3.5 rounded-xl bg-indigo-50/70 border border-indigo-200 text-xs text-indigo-950 flex items-center justify-between gap-3">
          <span>
            Anti-fabrication mode is active: your original resume stays intact, and
            only confirmed keywords are highlighted and added.
          </span>
          <button
            type="button"
            onClick={() => setFeedbackOpen(false)}
            className="font-bold underline cursor-pointer"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* 3-Step Interactive Progress Stepper */}
      <div className="flex items-center justify-center">
        <div className="flex flex-wrap items-center justify-center gap-3 sm:gap-4">
          {stepperItems.map((item, idx) => {
            const isActive = step === item.num;
            const isDone = step > item.num;
            const clickable =
              item.num === 1 ||
              item.num === 2 ||
              (item.num === 3 && Boolean(result));

            return (
              <React.Fragment key={item.num}>
                <button
                  type="button"
                  disabled={!clickable}
                  onClick={() => clickable && setStep(item.num)}
                  className={`inline-flex items-center gap-2 text-xs sm:text-sm font-semibold transition ${
                    clickable ? "cursor-pointer" : "cursor-not-allowed"
                  } ${
                    isActive
                      ? "text-brand-indigo"
                      : isDone
                      ? "text-brand-slate"
                      : "text-slate-400"
                  }`}
                >
                  <span
                    className={`w-6 h-6 rounded-full inline-flex items-center justify-center text-xs font-bold transition ${
                      isDone
                        ? "bg-brand-emerald text-white"
                        : isActive
                        ? "bg-brand-indigo text-white shadow-xs"
                        : "bg-slate-200 text-slate-500"
                    }`}
                  >
                    {isDone ? <Check className="w-3.5 h-3.5 stroke-[3]" /> : item.num}
                  </span>
                  <span>{item.label}</span>
                </button>
                {idx < stepperItems.length - 1 && (
                  <div
                    className={`hidden sm:block w-10 h-0.5 rounded-full transition-colors ${
                      step > item.num ? "bg-brand-emerald" : "bg-slate-200"
                    }`}
                  />
                )}
              </React.Fragment>
            );
          })}
        </div>
      </div>

      {error && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-xs font-medium text-rose-700">
          {error}
        </div>
      )}

      {/* Animated Step Content */}
      <AnimatePresence mode="wait">
        <motion.div
          key={step}
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -6 }}
          transition={{ duration: 0.2, ease: "easeOut" }}
        >
          {step === 1 && (
            <StepSeeDifference
              jobs={jobs}
              selectedJobId={selectedJobId}
              onSelectJob={(id) => {
                setSelectedJobId(id);
                setConfirmedSkills([]);
                setCustomAddedSkills([]);
                setResult(null);
              }}
              resumes={resumes}
              selectedResumeId={selectedResumeId}
              onSelectResume={(id) => {
                setSelectedResumeId(id);
                setConfirmedSkills([]);
                setResult(null);
              }}
              matchedSkills={matchedSkills}
              missingSkills={missingSkills}
              confirmedSkills={confirmedSkills}
              onTogglePreselectSkill={toggleSkill}
              score10={score10}
              candidateRole={candidateRole}
              candidateYoe={candidateYoe}
              candidateExperienceLabel={candidateExperienceLabel}
              candidateEducation={candidateEducation}
              hasSummary={hasSummary}
              openAddJobTrigger={openAddJobRequest}
              onCreateCustomJob={handleCreateCustomJob}
              onNext={() => setStep(2)}
            />
          )}

          {step === 2 && (
            <StepAlignResume
              currentScore10={score10}
              sections={sections}
              onToggleSection={toggleSection}
              experienceMode={experienceMode}
              onChangeExperienceMode={setExperienceMode}
              skillPlacement={skillPlacement}
              onChangeSkillPlacement={setSkillPlacement}
              keepOnePage={keepOnePage}
              onChangeKeepOnePage={setKeepOnePage}
              highlightAdditions={highlightAdditions}
              onChangeHighlightAdditions={setHighlightAdditions}
              matchedSkills={matchedSkills}
              missingSkills={missingSkills}
              customAddedSkills={customAddedSkills}
              confirmedSkills={confirmedSkills}
              onToggleSkill={toggleSkill}
              onSelectAllSkills={() =>
                setConfirmedSkills(
                  Array.from(new Set([...missingSkills, ...customAddedSkills]))
                )
              }
              onClearAllSkills={() => setConfirmedSkills([])}
              onAddCustomSkill={handleAddCustomSkill}
              customizing={customizing}
              onBack={() => setStep(1)}
              onGenerate={handleGenerate}
            />
          )}

          {step === 3 && result && (
            <StepReviewResume
              result={result}
              activeJob={activeJob}
              initialKeepOnePage={keepOnePage}
              initialHighlightAdditions={highlightAdditions}
              onUpdateResult={setResult}
              onBack={() => setStep(2)}
            />
          )}
        </motion.div>
      </AnimatePresence>
    </div>
  );
}
