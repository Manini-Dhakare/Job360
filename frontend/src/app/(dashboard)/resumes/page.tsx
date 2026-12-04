"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BarChart3,
  CheckCircle2,
  Eye,
  FileText,
  Loader2,
  Pencil,
  Search,
  Sparkles,
  Star,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react";
import { apiClient } from "@/lib/api-client";
import {
  analyzeResumeImprovements,
  deleteResume,
  getResumeAnalysis,
  getSavedSectionsForResume,
  IS_MOCK_RESUME_API,
  isPaymentRequiredError,
  saveResumeSections,
} from "@/lib/resume-api";
import { PageHeader, Skeleton, EmptyState } from "@/components/ui/Feedback";
import { Badge, Card } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { ReportCard } from "@/components/modules/resume/ReportCard";
import {
  ResumeImprover,
  type ImprovementRecord,
} from "@/components/modules/resume/ResumeImprover";
import { SectionEditor } from "@/components/modules/resume/SectionEditor";
import { ResumePreview } from "@/components/modules/resume/ResumePreview";
import type {
  Resume,
  ResumeImprovementAnalysis,
  ResumeSections,
  ResumeTemplateId,
  Suggestion,
} from "@/types/resume";

type ResumeTab = "report" | "improve" | "edit" | "preview";
type ResumeFilter = "all" | "primary" | "high_ats";

const TEMPLATES: Array<{ id: ResumeTemplateId; label: string }> = [
  { id: "classic", label: "Classic Editorial" },
  { id: "minimal", label: "Modern Minimal" },
  { id: "compact", label: "Executive Compact" },
];

const MAX_FILE_BYTES = 10 * 1024 * 1024;
const ALLOWED_EXTENSIONS = [".pdf", ".docx"];

const TABS: Array<{ id: ResumeTab; label: string; icon: React.ReactNode }> = [
  { id: "report", label: "Report", icon: <BarChart3 className="w-3.5 h-3.5" /> },
  { id: "improve", label: "Improve", icon: <Sparkles className="w-3.5 h-3.5" /> },
  { id: "edit", label: "Edit", icon: <Pencil className="w-3.5 h-3.5" /> },
  { id: "preview", label: "Preview", icon: <Eye className="w-3.5 h-3.5" /> },
];

export default function ResumesPage() {
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<ResumeTab>("report");
  const [draftSectionsById, setDraftSectionsById] = useState<
    Record<string, ResumeSections>
  >({});
  const [saveSuccessId, setSaveSuccessId] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Resume | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [uploadSuccessTitle, setUploadSuccessTitle] = useState<string | null>(
    null
  );
  const [uploadProgress, setUploadProgress] = useState<number>(0);
  const [isDragging, setIsDragging] = useState(false);

  const [searchQuery, setSearchQuery] = useState("");
  const [filterMode, setFilterMode] = useState<ResumeFilter>("all");
  const [selectedTemplate, setSelectedTemplate] =
    useState<ResumeTemplateId>("classic");
  const [improveAnalysisById, setImproveAnalysisById] = useState<
    Record<string, ResumeImprovementAnalysis>
  >({});
  const [improveRecordsById, setImproveRecordsById] = useState<
    Record<string, Record<string, ImprovementRecord>>
  >({});
  const [analyzingImprove, setAnalyzingImprove] = useState(false);

  const tabRefs = useRef<Record<ResumeTab, HTMLButtonElement | null>>({
    report: null,
    improve: null,
    edit: null,
    preview: null,
  });

  const {
    data: resumes = [],
    isLoading: loadingResumes,
    error: resumesError,
  } = useQuery<Resume[]>({
    queryKey: ["resumes"],
    queryFn: async () => {
      const res = await apiClient.get("/resumes");
      return res.data.data || [];
    },
  });

  const filteredResumes = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return resumes.filter((r) => {
      if (filterMode === "primary" && !r.is_primary) return false;
      if (
        filterMode === "high_ats" &&
        (r.parsed_json?.ats?.ats_score ?? 0) < 75
      ) {
        return false;
      }
      if (!q) return true;
      const titleMatch = r.title.toLowerCase().includes(q);
      const skillMatch = (r.parsed_json?.skills || []).some((s) =>
        s.toLowerCase().includes(q)
      );
      return titleMatch || skillMatch;
    });
  }, [resumes, searchQuery, filterMode]);

  const dashboardStats = useMemo(() => {
    const primary = resumes.find((r) => r.is_primary) || null;
    const atsScores = resumes
      .map((r) => r.parsed_json?.ats?.ats_score)
      .filter((s): s is number => typeof s === "number");
    const avgAts =
      atsScores.length > 0
        ? Math.round(atsScores.reduce((a, b) => a + b, 0) / atsScores.length)
        : null;
    const uniqueSkills = new Set(
      resumes.flatMap((r) => r.parsed_json?.skills || [])
    );
    return {
      total: resumes.length,
      primaryTitle: primary?.title || "None set",
      avgAts,
      uniqueSkillsCount: uniqueSkills.size,
    };
  }, [resumes]);

  useEffect(() => {
    if (resumes.length === 0) {
      setSelectedId(null);
      return;
    }
    if (!selectedId || !resumes.some((r) => r.resume_id === selectedId)) {
      const primary = resumes.find((r) => r.is_primary) || resumes[0];
      setSelectedId(primary.resume_id);
    }
  }, [resumes, selectedId]);

  const selected = useMemo(
    () => resumes.find((r) => r.resume_id === selectedId) || null,
    [resumes, selectedId]
  );

  const savedSections = useMemo<ResumeSections | null>(() => {
    if (!selected) return null;
    return getSavedSectionsForResume(selected.resume_id, selected.parsed_json);
  }, [selected]);

  const currentSections = useMemo<ResumeSections | null>(() => {
    if (!selected) return null;
    return draftSectionsById[selected.resume_id] || savedSections;
  }, [selected, draftSectionsById, savedSections]);

  const isSelectedDirty = useMemo(() => {
    if (!selected || !savedSections || !draftSectionsById[selected.resume_id]) {
      return false;
    }
    return (
      JSON.stringify(draftSectionsById[selected.resume_id]) !==
      JSON.stringify(savedSections)
    );
  }, [selected, savedSections, draftSectionsById]);

  const analysisQuery = useQuery({
    queryKey: ["resume-analysis", selected?.resume_id],
    queryFn: () =>
      getResumeAnalysis(selected!.resume_id, selected!.parsed_json),
    enabled: Boolean(selected?.resume_id),
  });

  useEffect(() => {
    if (
      activeTab === "improve" &&
      selected &&
      currentSections &&
      !improveAnalysisById[selected.resume_id]
    ) {
      setImproveAnalysisById((prev) => ({
        ...prev,
        [selected.resume_id]: analyzeResumeImprovements(currentSections),
      }));
    }
  }, [activeTab, selected, currentSections, improveAnalysisById]);

  const handleReanalyzeImprove = () => {
    if (!selected || !currentSections) return;
    setAnalyzingImprove(true);
    const nextAnalysis = analyzeResumeImprovements(currentSections);
    setImproveAnalysisById((prev) => ({
      ...prev,
      [selected.resume_id]: nextAnalysis,
    }));
    setImproveRecordsById((prev) => ({
      ...prev,
      [selected.resume_id]: {},
    }));
    setAnalyzingImprove(false);
  };

  const handleAcceptImprovement = (
    suggestion: Suggestion,
    finalText: string
  ) => {
    if (!selected || !currentSections) return;

    let previousValue = "";
    let nextSections: ResumeSections;

    if (suggestion.target_item_id === "summary") {
      previousValue = currentSections.summary;
      nextSections = { ...currentSections, summary: finalText };
    } else {
      const matched = currentSections.experience
        .flatMap((exp) => exp.bullets)
        .find((b) => b.id === suggestion.target_item_id);
      previousValue = matched?.text ?? suggestion.original;
      nextSections = {
        ...currentSections,
        experience: currentSections.experience.map((exp) => ({
          ...exp,
          bullets: exp.bullets.map((b) =>
            b.id === suggestion.target_item_id ? { ...b, text: finalText } : b
          ),
        })),
      };
    }

    setSaveSuccessId(null);
    setDraftSectionsById((prev) => ({
      ...prev,
      [selected.resume_id]: nextSections,
    }));
    setImproveRecordsById((prev) => ({
      ...prev,
      [selected.resume_id]: {
        ...(prev[selected.resume_id] || {}),
        [suggestion.id]: {
          status: "accepted",
          appliedText: finalText,
          previousValue,
        },
      },
    }));
  };

  const handleRejectImprovement = (suggestionId: string) => {
    if (!selected) return;
    setImproveRecordsById((prev) => ({
      ...prev,
      [selected.resume_id]: {
        ...(prev[selected.resume_id] || {}),
        [suggestionId]: { status: "rejected" },
      },
    }));
  };

  const handleUndoImprovement = (suggestion: Suggestion) => {
    if (!selected || !currentSections) return;
    const rec = improveRecordsById[selected.resume_id]?.[suggestion.id];
    if (!rec) return;

    if (rec.status === "accepted" && typeof rec.previousValue === "string") {
      const nextSections: ResumeSections =
        suggestion.target_item_id === "summary"
          ? { ...currentSections, summary: rec.previousValue }
          : {
              ...currentSections,
              experience: currentSections.experience.map((exp) => ({
                ...exp,
                bullets: exp.bullets.map((b) =>
                  b.id === suggestion.target_item_id
                    ? { ...b, text: rec.previousValue! }
                    : b
                ),
              })),
            };

      setSaveSuccessId(null);
      setDraftSectionsById((prev) => ({
        ...prev,
        [selected.resume_id]: nextSections,
      }));
    }

    setImproveRecordsById((prev) => {
      const nextForResume = { ...(prev[selected.resume_id] || {}) };
      delete nextForResume[suggestion.id];
      return { ...prev, [selected.resume_id]: nextForResume };
    });
  };

  const uploadMutation = useMutation({
    mutationFn: async (file: File) => {
      setUploadProgress(0);
      const formData = new FormData();
      formData.append("file", file);
      const res = await apiClient.post("/resumes/upload", formData, {
        headers: { "Content-Type": "multipart/form-data" },
        onUploadProgress: (evt) => {
          if (evt.total && evt.total > 0) {
            setUploadProgress(Math.round((evt.loaded / evt.total) * 100));
          }
        },
      });
      return res.data.data as Resume;
    },
    onSuccess: (created) => {
      setActionError(null);
      setUploadProgress(100);
      setUploadSuccessTitle(created.title);
      queryClient.setQueryData<Resume[]>(["resumes"], (prev = []) => [
        created,
        ...prev,
      ]);
      setSelectedId(created.resume_id);
      setActiveTab("report");
    },
    onError: (err: unknown) => {
      setUploadProgress(0);
      setUploadSuccessTitle(null);
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail || "Resume upload failed.";
      setActionError(msg);
    },
  });

  const validateAndUpload = (file: File | undefined) => {
    if (!file) return;
    setActionError(null);
    setUploadSuccessTitle(null);

    const lower = file.name.toLowerCase();
    const validExt = ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext));
    if (!validExt) {
      setActionError("Unsupported file type. Please upload a .pdf or .docx file.");
      return;
    }
    if (file.size > MAX_FILE_BYTES) {
      setActionError("File exceeds the 10 MB size limit.");
      return;
    }
    uploadMutation.mutate(file);
  };

  const setPrimaryMutation = useMutation({
    mutationFn: async (resumeId: string) => {
      await apiClient.post(`/resumes/${resumeId}/primary`);
      return resumeId;
    },
    onSuccess: (resumeId) => {
      setActionError(null);
      queryClient.setQueryData<Resume[]>(["resumes"], (prev = []) =>
        prev.map((r) => ({ ...r, is_primary: r.resume_id === resumeId }))
      );
    },
    onError: () => {
      setActionError("Could not update primary resume.");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: async (resumeId: string) => {
      await deleteResume(resumeId);
      return resumeId;
    },
    onSuccess: (resumeId) => {
      setActionError(null);
      setDeleteTarget(null);
      queryClient.setQueryData<Resume[]>(["resumes"], (prev = []) =>
        prev.filter((r) => r.resume_id !== resumeId)
      );
      queryClient.removeQueries({ queryKey: ["resume-analysis", resumeId] });
      setDraftSectionsById((prev) => {
        const next = { ...prev };
        delete next[resumeId];
        return next;
      });
      setImproveAnalysisById((prev) => {
        const next = { ...prev };
        delete next[resumeId];
        return next;
      });
      setImproveRecordsById((prev) => {
        const next = { ...prev };
        delete next[resumeId];
        return next;
      });
    },
    onError: () => {
      setDeleteTarget(null);
      setActionError("Could not delete resume.");
    },
  });

  const saveSectionsMutation = useMutation({
    mutationFn: async ({
      resumeId,
      sections,
    }: {
      resumeId: string;
      sections: ResumeSections;
    }) => saveResumeSections(resumeId, sections),
    onSuccess: (saved, vars) => {
      setSaveSuccessId(vars.resumeId);
      setDraftSectionsById((prev) => ({ ...prev, [vars.resumeId]: saved }));
      queryClient.setQueryData<Resume[]>(["resumes"], (prev = []) =>
        prev.map((r) =>
          r.resume_id === vars.resumeId
            ? { ...r, parsed_json: { ...r.parsed_json, sections: saved } }
            : r
        )
      );
      queryClient.invalidateQueries({
        queryKey: ["resume-analysis", vars.resumeId],
      });
    },
  });

  useEffect(() => {
    if (!deleteTarget) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setDeleteTarget(null);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [deleteTarget]);

  const handleTabKeyDown = (
    e: React.KeyboardEvent<HTMLButtonElement>,
    idx: number
  ) => {
    let nextIdx: number | null = null;
    if (e.key === "ArrowRight") nextIdx = (idx + 1) % TABS.length;
    else if (e.key === "ArrowLeft")
      nextIdx = (idx - 1 + TABS.length) % TABS.length;
    else if (e.key === "Home") nextIdx = 0;
    else if (e.key === "End") nextIdx = TABS.length - 1;

    if (nextIdx !== null) {
      e.preventDefault();
      const nextTab = TABS[nextIdx].id;
      setActiveTab(nextTab);
      tabRefs.current[nextTab]?.focus();
    }
  };

  const listIs402 = isPaymentRequiredError(resumesError);
  const uploadIs402 = isPaymentRequiredError(uploadMutation.error);
  const combinedError =
    actionError ||
    (resumesError && !listIs402 ? "Failed to load resumes." : null);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Resume Studio & ATS Parser"
        badge={
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="indigo">{resumes.length} Uploaded</Badge>
            <Badge variant={IS_MOCK_RESUME_API ? "amber" : "emerald"}>
              {IS_MOCK_RESUME_API
                ? "Live Upload & List • Mock Analysis/Editor"
                : "Live Backend API"}
            </Badge>
          </div>
        }
        description="Upload your PDF or DOCX resume for an instant report card, edit sections with a live ATS preview, or tailor for a target role."
      />

      {/* Dashboard Summary Strip */}
      {!loadingResumes && resumes.length > 0 && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <Card className="p-4">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-brand-muted">
              Total Resumes
            </p>
            <p className="text-xl font-extrabold text-brand-slate tabular-nums mt-1">
              {dashboardStats.total}
            </p>
          </Card>
          <Card className="p-4">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-brand-muted">
              Primary Resume
            </p>
            <p className="text-sm font-bold text-brand-slate truncate mt-1.5">
              {dashboardStats.primaryTitle}
            </p>
          </Card>
          <Card className="p-4">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-brand-muted">
              Avg. ATS Baseline
            </p>
            <p className="text-xl font-extrabold text-brand-indigo tabular-nums mt-1">
              {dashboardStats.avgAts !== null ? `${dashboardStats.avgAts}%` : "—"}
            </p>
          </Card>
          <Card className="p-4">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-brand-muted">
              Unique Skills Detected
            </p>
            <p className="text-xl font-extrabold text-brand-slate tabular-nums mt-1">
              {dashboardStats.uniqueSkillsCount}
            </p>
          </Card>
        </div>
      )}

      {(listIs402 || uploadIs402) && (
        <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-sm font-medium flex flex-wrap items-center justify-between gap-3">
          <span>
            You are out of credits for this action. Upgrade or purchase credits to continue.
          </span>
          <Link
            href="/billing"
            className="text-xs font-bold text-brand-indigo underline underline-offset-2"
          >
            Go to Billing
          </Link>
        </div>
      )}

      {uploadSuccessTitle && (
        <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm font-medium flex items-center justify-between gap-3">
          <span className="inline-flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            Uploaded and parsed <strong>{uploadSuccessTitle}</strong>.
          </span>
          <button
            type="button"
            onClick={() => setUploadSuccessTitle(null)}
            aria-label="Dismiss upload notice"
            className="text-emerald-700 hover:text-emerald-900 p-1"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {combinedError && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm font-medium flex items-center justify-between gap-3">
          <span>{combinedError}</span>
          <button
            type="button"
            onClick={() => setActionError(null)}
            aria-label="Dismiss error"
            className="text-rose-600 hover:text-rose-800 p-1"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Drag-and-drop Upload Zone */}
      <label
        onDragOver={(e) => {
          e.preventDefault();
          if (!isDragging) setIsDragging(true);
        }}
        onDragLeave={(e) => {
          e.preventDefault();
          setIsDragging(false);
        }}
        onDrop={(e) => {
          e.preventDefault();
          setIsDragging(false);
          validateAndUpload(e.dataTransfer.files?.[0]);
        }}
        className={`group block border-2 border-dashed rounded-2xl p-8 text-center cursor-pointer bg-white shadow-2xs transition-all ${
          isDragging
            ? "border-brand-indigo bg-indigo-50/40 ring-4 ring-brand-indigo/10"
            : "border-slate-300 hover:border-brand-indigo"
        }`}
      >
        <div className="w-12 h-12 rounded-2xl bg-indigo-50 text-brand-indigo flex items-center justify-center mx-auto mb-3 group-hover:scale-105 transition-transform">
          {uploadMutation.isPending ? (
            <Loader2 className="w-6 h-6 animate-spin" />
          ) : (
            <UploadCloud className="w-6 h-6" />
          )}
        </div>
        <p className="text-sm font-bold text-brand-slate">
          {uploadMutation.isPending
            ? uploadProgress < 100
              ? `Uploading resume... ${uploadProgress}%`
              : "Parsing resume & running ATS diagnostics..."
            : isDragging
            ? "Drop your PDF or DOCX resume here"
            : "Drag & drop or click to upload PDF or DOCX Resume (max 10 MB)"}
        </p>
        <p className="text-xs text-brand-muted mt-1">
          Uses layout-aware extraction (PyMuPDF / python-docx)
        </p>

        {uploadMutation.isPending && (
          <div className="max-w-xs mx-auto mt-4">
            <div className="h-1.5 w-full rounded-full bg-slate-200 overflow-hidden">
              <div
                className="h-full bg-brand-indigo transition-all duration-200"
                style={{ width: `${Math.max(8, uploadProgress)}%` }}
              />
            </div>
          </div>
        )}

        <input
          type="file"
          accept=".pdf,.docx"
          className="hidden"
          disabled={uploadMutation.isPending}
          onChange={(e) => {
            validateAndUpload(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
      </label>

      {loadingResumes ? (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <Skeleton className="h-48 rounded-2xl" />
          <Skeleton className="h-72 lg:col-span-2 rounded-2xl" />
        </div>
      ) : resumes.length === 0 ? (
        <EmptyState
          icon={<FileText className="w-6 h-6" />}
          title="No resumes uploaded yet"
          description="Upload your first resume above to unlock your instant report card, section editor, and live ATS preview."
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-start">
          {/* Resume List with Search & Filter */}
          <div className="space-y-3">
            <div className="space-y-2.5">
              <h2 className="text-xs font-bold text-slate-500 uppercase tracking-wider px-1">
                Your Resumes ({filteredResumes.length}
                {filteredResumes.length !== resumes.length
                  ? ` of ${resumes.length}`
                  : ""}
                )
              </h2>

              <div className="relative">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  type="search"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search by title or skill..."
                  aria-label="Search resumes"
                  className="w-full rounded-xl border border-slate-200 bg-white pl-8 pr-3 py-2 text-xs text-brand-slate focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
                />
              </div>

              <div className="flex flex-wrap gap-1.5">
                {(
                  [
                    { id: "all", label: "All" },
                    { id: "primary", label: "Primary" },
                    { id: "high_ats", label: "ATS ≥ 75%" },
                  ] as const
                ).map((pill) => (
                  <button
                    key={pill.id}
                    type="button"
                    onClick={() => setFilterMode(pill.id)}
                    className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold border transition ${
                      filterMode === pill.id
                        ? "bg-brand-indigo text-white border-brand-indigo"
                        : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
                    }`}
                  >
                    {pill.label}
                  </button>
                ))}
              </div>
            </div>

            {filteredResumes.length === 0 ? (
              <EmptyState
                icon={<Search className="w-5 h-5" />}
                title="No matching resumes"
                description="Try adjusting your search query or filter."
                action={
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      setSearchQuery("");
                      setFilterMode("all");
                    }}
                  >
                    Clear Filters
                  </Button>
                }
                className="py-8"
              />
            ) : (
              filteredResumes.map((r) => (
                <button
                  key={r.resume_id}
                  type="button"
                  aria-pressed={selected?.resume_id === r.resume_id}
                  onClick={() => {
                    setSelectedId(r.resume_id);
                    setSaveSuccessId(null);
                  }}
                  className={`w-full text-left p-4 rounded-2xl border cursor-pointer transition-all bg-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-indigo/40 ${
                    selected?.resume_id === r.resume_id
                      ? "border-brand-indigo ring-2 ring-brand-indigo/15 shadow-saas"
                      : "border-slate-200/90 hover:border-indigo-200 shadow-2xs"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <FileText className="w-4 h-4 text-brand-indigo shrink-0" />
                      <span className="font-semibold text-sm text-brand-slate truncate">
                        {r.title}
                      </span>
                    </div>
                    {r.is_primary && (
                      <Badge variant="emerald" className="shrink-0">
                        <Star className="w-3 h-3 fill-emerald-600" /> Primary
                      </Badge>
                    )}
                  </div>
                  <p className="text-xs text-brand-muted mt-2 tabular-nums">
                    {r.parsed_json?.skills?.length ?? 0} skills &bull;{" "}
                    {r.parsed_json?.ats?.word_count ?? 0} words &bull; ATS:{" "}
                    <span className="font-semibold text-brand-slate">
                      {r.parsed_json?.ats?.ats_score ?? 0}%
                    </span>
                  </p>
                  <p className="text-[11px] text-slate-400 mt-1 tabular-nums">
                    Uploaded {new Date(r.created_at).toLocaleDateString()}
                  </p>
                </button>
              ))
            )}
          </div>

          {/* Selected Resume Workspace */}
          {selected && currentSections && (
            <Card className="lg:col-span-2 p-6 space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
                <div className="min-w-0">
                  <h3 className="text-lg font-extrabold text-brand-slate truncate">
                    {selected.title}
                  </h3>
                  <p className="text-xs text-brand-muted tabular-nums mt-0.5">
                    Word count: {selected.parsed_json?.ats?.word_count ?? 0} words
                    &bull; {selected.parsed_json?.skills?.length ?? 0} skills
                    detected
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {!selected.is_primary && (
                    <Button
                      size="sm"
                      loading={setPrimaryMutation.isPending}
                      onClick={() =>
                        setPrimaryMutation.mutate(selected.resume_id)
                      }
                    >
                      Set as Primary
                    </Button>
                  )}
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => setDeleteTarget(selected)}
                    className="text-rose-600 border-rose-200 hover:bg-rose-50 hover:border-rose-300"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    Delete
                  </Button>
                </div>
              </div>

              {/* Accessible Tabs */}
              <div
                role="tablist"
                aria-label="Resume workspace views"
                className="inline-flex p-1 rounded-xl bg-slate-100 border border-slate-200/80 gap-1"
              >
                {TABS.map((tab, idx) => {
                  const isActive = activeTab === tab.id;
                  return (
                    <button
                      key={tab.id}
                      ref={(el) => {
                        tabRefs.current[tab.id] = el;
                      }}
                      type="button"
                      role="tab"
                      id={`resume-tab-${tab.id}`}
                      aria-selected={isActive}
                      aria-controls={`resume-panel-${tab.id}`}
                      tabIndex={isActive ? 0 : -1}
                      onClick={() => setActiveTab(tab.id)}
                      onKeyDown={(e) => handleTabKeyDown(e, idx)}
                      className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-semibold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-indigo/40 ${
                        isActive
                          ? "bg-white text-brand-slate shadow-2xs"
                          : "text-slate-600 hover:text-brand-slate"
                      }`}
                    >
                      {tab.icon}
                      {tab.label}
                      {tab.id === "edit" && isSelectedDirty && (
                        <span
                          aria-label="Unsaved changes"
                          className="w-1.5 h-1.5 rounded-full bg-amber-500"
                        />
                      )}
                    </button>
                  );
                })}
              </div>

              {/* Tab Panels */}
              <div
                role="tabpanel"
                id="resume-panel-report"
                aria-labelledby="resume-tab-report"
                hidden={activeTab !== "report"}
              >
                {activeTab === "report" && (
                  <ReportCard
                    report={analysisQuery.data}
                    loading={analysisQuery.isLoading}
                    hasUnsavedChanges={isSelectedDirty}
                    onFixInEditor={() => {
                      setActiveTab("edit");
                      tabRefs.current.edit?.focus();
                    }}
                    isPaymentRequired={isPaymentRequiredError(
                      analysisQuery.error
                    )}
                    error={
                      analysisQuery.error &&
                      !isPaymentRequiredError(analysisQuery.error)
                        ? "Could not load resume report card."
                        : null
                    }
                  />
                )}
              </div>

              <div
                role="tabpanel"
                id="resume-panel-improve"
                aria-labelledby="resume-tab-improve"
                hidden={activeTab !== "improve"}
              >
                {activeTab === "improve" && (
                  <ResumeImprover
                    analysis={improveAnalysisById[selected.resume_id] || null}
                    analyzing={analyzingImprove}
                    records={improveRecordsById[selected.resume_id] || {}}
                    onReanalyze={handleReanalyzeImprove}
                    onAccept={handleAcceptImprovement}
                    onReject={handleRejectImprovement}
                    onUndo={handleUndoImprovement}
                    onSave={() =>
                      saveSectionsMutation.mutate({
                        resumeId: selected.resume_id,
                        sections: currentSections,
                      })
                    }
                    onGoToEdit={() => {
                      setActiveTab("edit");
                      tabRefs.current.edit?.focus();
                    }}
                    saving={saveSectionsMutation.isPending}
                    saveSuccess={saveSuccessId === selected.resume_id}
                    isDirty={isSelectedDirty}
                    isMockMode={IS_MOCK_RESUME_API}
                    isPaymentRequired={isPaymentRequiredError(
                      saveSectionsMutation.error
                    )}
                    saveError={
                      saveSectionsMutation.error &&
                      !isPaymentRequiredError(saveSectionsMutation.error)
                        ? "Failed to save resume sections."
                        : null
                    }
                  />
                )}
              </div>

              <div
                role="tabpanel"
                id="resume-panel-edit"
                aria-labelledby="resume-tab-edit"
                hidden={activeTab !== "edit"}
              >
                {activeTab === "edit" && (
                  <SectionEditor
                    sections={currentSections}
                    onChange={(next) => {
                      setSaveSuccessId(null);
                      setDraftSectionsById((prev) => ({
                        ...prev,
                        [selected.resume_id]: next,
                      }));
                    }}
                    onSave={() =>
                      saveSectionsMutation.mutate({
                        resumeId: selected.resume_id,
                        sections: currentSections,
                      })
                    }
                    saving={saveSectionsMutation.isPending}
                    saveSuccess={saveSuccessId === selected.resume_id}
                    isDirty={isSelectedDirty}
                    isMockMode={IS_MOCK_RESUME_API}
                    isPaymentRequired={isPaymentRequiredError(
                      saveSectionsMutation.error
                    )}
                    saveError={
                      saveSectionsMutation.error &&
                      !isPaymentRequiredError(saveSectionsMutation.error)
                        ? "Failed to save resume sections."
                        : null
                    }
                  />
                )}
              </div>

              <div
                role="tabpanel"
                id="resume-panel-preview"
                aria-labelledby="resume-tab-preview"
                hidden={activeTab !== "preview"}
              >
                {activeTab === "preview" && (
                  <div className="space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-2 pb-1">
                      <span className="text-xs font-semibold text-brand-muted">
                        ATS Template Layout:
                      </span>
                      <div className="inline-flex p-1 rounded-xl bg-slate-100 border border-slate-200/80 gap-1">
                        {TEMPLATES.map((tpl) => (
                          <button
                            key={tpl.id}
                            type="button"
                            onClick={() => setSelectedTemplate(tpl.id)}
                            className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                              selectedTemplate === tpl.id
                                ? "bg-white text-brand-slate shadow-2xs"
                                : "text-slate-600 hover:text-brand-slate"
                            }`}
                          >
                            {tpl.label}
                          </button>
                        ))}
                      </div>
                    </div>
                    <ResumePreview
                      title={selected.title}
                      sections={currentSections}
                      template={selectedTemplate}
                    />
                  </div>
                )}
              </div>
            </Card>
          )}
        </div>
      )}

      {/* Delete Confirm Dialog */}
      {deleteTarget && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-resume-title"
          onClick={() => {
            if (!deleteMutation.isPending) setDeleteTarget(null);
          }}
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-xs p-4"
        >
          <Card
            className="w-full max-w-md p-6 space-y-4"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="space-y-1.5">
              <h3
                id="delete-resume-title"
                className="text-base font-bold text-brand-slate"
              >
                Delete resume?
              </h3>
              <p className="text-sm text-brand-muted leading-relaxed">
                Are you sure you want to delete{" "}
                <span className="font-semibold text-brand-slate">
                  {deleteTarget.title}
                </span>
                ? This action cannot be undone.
              </p>
            </div>
            <div className="flex justify-end gap-2.5">
              <Button
                type="button"
                variant="outline"
                onClick={() => setDeleteTarget(null)}
                disabled={deleteMutation.isPending}
              >
                Cancel
              </Button>
              <Button
                type="button"
                variant="danger"
                loading={deleteMutation.isPending}
                onClick={() => deleteMutation.mutate(deleteTarget.resume_id)}
              >
                Delete Resume
              </Button>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
