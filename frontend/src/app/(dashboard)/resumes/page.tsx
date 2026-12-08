"use client";

<<<<<<< HEAD
import React, { useState } from "react";
import {
  ArrowLeft,
  CheckCircle2,
  Download,
  Edit3,
  Eye,
  FileText,
  Save,
  Sparkles,
} from "lucide-react";
=======
import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Award, UploadCloud, FileText, CheckCircle2, Star, Loader2 } from "lucide-react";
>>>>>>> 4a18b84 (updated skill assessments page)
import { apiClient } from "@/lib/api";
import { useUserStore } from "@/stores/user-store";
import { Button } from "@/components/ui/Button";
import { Badge } from "@/components/ui/Card";
import { BuilderForm } from "@/components/modules/resumes/BuilderForm";
import { ResumeEditPanel } from "@/components/modules/resumes/ResumeEditPanel";
import { ResumePreviewCanvas } from "@/components/modules/resumes/ResumePreviewCanvas";
import { TemplateGallery } from "@/components/modules/resumes/TemplateGallery";
import {
  EMPTY_BUILDER_FORM,
  GeneratedResumeContent,
  RESUME_TEMPLATES,
  ResumeBuildRecord,
  ResumeBuilderFormState,
  TemplateId,
} from "@/components/modules/resumes/types";

type BuilderStage = "landing" | "templates" | "form" | "preview";

interface EarnedBadge {
  quiz_id: string;
  skill: string;
  badge: string;
  best_score: number;
  earned_at: string | null;
}

const RESUME_SKILL_TO_TRACK: Record<string, string> = {
  python: "python",
  fastapi: "python",
  django: "python",
  flask: "python",
  sql: "sql",
  postgresql: "sql",
  mysql: "sql",
  pytorch: "aiml",
  tensorflow: "aiml",
  "scikit-learn": "aiml",
  langchain: "aiml",
  llm: "aiml",
  nlp: "aiml",
  react: "react",
  "next.js": "react",
  java: "java",
  "spring boot": "java",
  docker: "devops",
  kubernetes: "devops",
  aws: "devops",
  gcp: "devops",
  azure: "devops",
  terraform: "devops",
  "ci/cd": "devops",
  "github actions": "devops",
  pytest: "qa",
  playwright: "qa",
  "unit testing": "qa",
  "data structures": "dsa",
  algorithms: "dsa",
  "system design": "dsa",
  mechanical: "mechanical",
  solidworks: "mechanical",
  autocad: "mechanical",
  ece: "ece",
  vlsi: "ece",
  embedded: "ece",
  civil: "civil",
  staad: "civil",
  electrical: "electrical",
  plc: "electrical",
  hr: "hr",
  recruiting: "hr",
  finance: "finance",
  accounting: "finance",
  marketing: "marketing",
  seo: "marketing",
  sales: "sales",
  operations: "operations",
  "supply chain": "operations",
};

export default function ResumesPage() {
<<<<<<< HEAD
  const setResumeAtsScore = useUserStore((s) => s.setResumeAtsScore);

  const [stage, setStage] = useState<BuilderStage>("landing");
  const [form, setForm] = useState<ResumeBuilderFormState>(EMPTY_BUILDER_FORM);
  const [buildRecord, setBuildRecord] = useState<ResumeBuildRecord | null>(null);
  const [previewData, setPreviewData] = useState<GeneratedResumeContent | null>(null);
  const [activeTemplate, setActiveTemplate] = useState<TemplateId>("executive-classic");

  const [generating, setGenerating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [showEditor, setShowEditor] = useState(false);
  const [hasUnsavedEdits, setHasUnsavedEdits] = useState(false);
=======
  const [resumes, setResumes] = useState<ParsedResume[]>([]);
  const [badges, setBadges] = useState<EarnedBadge[]>([]);
  const [selected, setSelected] = useState<ParsedResume | null>(null);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
>>>>>>> 4a18b84 (updated skill assessments page)
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

<<<<<<< HEAD
  const handleGenerate = async () => {
=======
  const fetchResumes = async () => {
    setLoading(true);
    try {
      const [res, badgeRes] = await Promise.all([
        apiClient.get("/resumes"),
        apiClient.get("/assessments/history").catch(() => null),
      ]);
      const list: ParsedResume[] = res.data.data || [];
      setResumes(list);
      if (list.length > 0 && !selected) {
        setSelected(list.find((r) => r.is_primary) || list[0]);
      }
      const badgeList = badgeRes?.data?.data?.badges;
      if (Array.isArray(badgeList)) {
        setBadges(badgeList);
      }
    } catch {
      setError("Failed to load resumes.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchResumes();
  }, []);

  const handleUpload = async (file: File | undefined) => {
    if (!file) return;
>>>>>>> 4a18b84 (updated skill assessments page)
    setError(null);
    if (!form.personal.full_name.trim() || !form.personal.email.trim()) {
      setError("Please fill in your Full Name and Email Address before generating.");
      return;
    }

    setGenerating(true);
    try {
      const res = await apiClient.post("/resumes/builder/generate", form);
      const record: ResumeBuildRecord = res.data?.data;
      setBuildRecord(record);
      setPreviewData(record.generated_data);
      setActiveTemplate(record.template_id);
      setHasUnsavedEdits(false);
      setShowEditor(false);
      setStage("preview");
      if (typeof record.ats_score === "number") {
        setResumeAtsScore(record.ats_score);
      }
      setNotice("AI Resume generated and saved to your account.");
      setTimeout(() => setNotice(null), 4000);
    } catch (err: any) {
      const msg =
        err?.response?.data?.error?.message ||
        err?.response?.data?.detail ||
        "Failed to generate resume. Please check your details and try again.";
      setError(msg);
    } finally {
      setGenerating(false);
    }
  };

  const handleSaveEdits = async () => {
    if (!buildRecord || !previewData) return;
    setError(null);
    setSaving(true);
    try {
      const res = await apiClient.put(`/resumes/builder/${buildRecord.build_id}`, {
        template_id: activeTemplate,
        generated_data: previewData,
      });
      const updated: ResumeBuildRecord = res.data?.data;
      setBuildRecord(updated);
      setPreviewData(updated.generated_data);
      setHasUnsavedEdits(false);
      if (typeof updated.ats_score === "number") {
        setResumeAtsScore(updated.ats_score);
      }
      setNotice("Saved changes cleanly to your resume.");
      setTimeout(() => setNotice(null), 3500);
    } catch {
      setError("Could not save edits right now.");
    } finally {
      setSaving(false);
    }
  };

  const handleDownloadPdf = async () => {
    if (!buildRecord || !previewData) return;
    setError(null);
    setDownloading(true);
    try {
      if (hasUnsavedEdits) {
        await apiClient.put(`/resumes/builder/${buildRecord.build_id}`, {
          template_id: activeTemplate,
          generated_data: previewData,
        });
        setHasUnsavedEdits(false);
      }

      const res = await apiClient.get(
        `/resumes/builder/${buildRecord.build_id}/pdf?template=${encodeURIComponent(
          activeTemplate
        )}`,
        { responseType: "blob" }
      );
      const blob = new Blob([res.data], { type: "application/pdf" });
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      const safeName = (previewData.personal.full_name || "Resume")
        .trim()
        .replace(/[^A-Za-z0-9_-]+/g, "_");
      a.download = `${safeName}_Resume.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch {
      setError("Failed to download PDF. Please try again.");
    } finally {
      setDownloading(false);
    }
  };

  // Stage 1: Landing Page — strictly shows ONLY ONE option: "Create Your Resume"
  if (stage === "landing") {
    return (
      <div className="min-h-[76vh] flex items-center justify-center px-4">
        <div className="w-full max-w-2xl rounded-3xl bg-white border border-slate-200/90 shadow-xl p-8 sm:p-12 text-center space-y-6">
          <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-brand-indigo to-violet-600 text-white flex items-center justify-center mx-auto shadow-lg shadow-indigo-500/25">
            <FileText className="w-8 h-8" />
          </div>

          <div className="space-y-2.5">
            <h1 className="text-3xl sm:text-4xl font-extrabold text-slate-900 tracking-tight">
              AI Resume Builder
            </h1>
            <p className="text-sm sm:text-base text-slate-600 max-w-lg mx-auto leading-relaxed">
              Craft an executive, ATS-friendly resume tailored to your education, skills,
              projects, and experience — ready to edit and export as PDF.
            </p>
          </div>

          <div className="pt-2">
            <Button
              type="button"
              variant="primary"
              size="lg"
              onClick={() => setStage("templates")}
              className="px-8 py-3.5 text-base rounded-2xl shadow-lg shadow-indigo-500/25"
            >
              <Sparkles className="w-5 h-5" />
              Create Your Resume
            </Button>
          </div>
        </div>
      </div>
    );
  }

  // Stage 2: 5 ATS-Friendly Templates
  if (stage === "templates") {
    return (
      <TemplateGallery
        selectedTemplate={form.template_id}
        onBack={() => setStage("landing")}
        onSelect={(tpl) => {
          setForm((prev) => ({ ...prev, template_id: tpl.id }));
          setActiveTemplate(tpl.id);
          setError(null);
          setStage("form");
        }}
      />
    );
  }

  // Stage 3: Structured Form
  if (stage === "form") {
    return (
      <BuilderForm
        form={form}
        onChange={setForm}
        onSubmit={handleGenerate}
        onBackToTemplates={() => setStage("templates")}
        generating={generating}
        error={error}
      />
    );
  }

  // Stage 4: Preview, Live Edit & PDF Export
  return (
    <div className="space-y-5 pb-10">
      {/* Top Action Bar */}
      <div className="rounded-2xl bg-white border border-slate-200/90 p-4 flex flex-wrap items-center justify-between gap-4 shadow-2xs">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setStage("form")}
              className="inline-flex items-center gap-1 text-xs font-semibold text-slate-500 hover:text-brand-indigo mr-1 cursor-pointer"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              Edit Form
            </button>
            <h1 className="text-lg font-extrabold text-slate-900">
              {buildRecord?.title || "Generated Resume"}
            </h1>
            {typeof buildRecord?.ats_score === "number" && (
              <Badge variant="emerald">ATS Score {Math.round(buildRecord.ats_score)}%</Badge>
            )}
          </div>
          <p className="text-xs text-slate-500">
            Preview your polished resume, switch templates, edit directly, or download as PDF.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <Button
            type="button"
            variant="outline"
            onClick={() => setShowEditor((prev) => !prev)}
          >
            {showEditor ? <Eye className="w-4 h-4" /> : <Edit3 className="w-4 h-4" />}
            {showEditor ? "Hide Editor" : "Edit Resume"}
          </Button>

          {hasUnsavedEdits && (
            <Button
              type="button"
              variant="secondary"
              onClick={handleSaveEdits}
              loading={saving}
            >
              <Save className={`w-4 h-4 ${saving ? "hidden" : ""}`} />
              Save Changes
            </Button>
          )}

          <Button
            type="button"
            variant="primary"
            onClick={handleDownloadPdf}
            loading={downloading}
          >
            <Download className={`w-4 h-4 ${downloading ? "hidden" : ""}`} />
            {downloading ? "Preparing PDF..." : "Download PDF"}
          </Button>
        </div>
      </div>

      {/* Template Switcher Strip */}
      <div className="flex flex-wrap items-center gap-2 bg-white border border-slate-200/80 rounded-2xl px-4 py-2.5">
        <span className="text-xs font-bold text-slate-500 uppercase tracking-wider mr-1">
          Template:
        </span>
        {RESUME_TEMPLATES.map((tpl) => (
          <button
            key={tpl.id}
            type="button"
            onClick={() => {
              setActiveTemplate(tpl.id);
              setHasUnsavedEdits(true);
            }}
            className={`px-3 py-1.5 rounded-xl text-xs font-semibold border transition cursor-pointer ${
              activeTemplate === tpl.id
                ? "bg-brand-indigo text-white border-brand-indigo shadow-xs"
                : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-indigo-50 hover:text-brand-indigo"
            }`}
          >
            {tpl.name}
          </button>
        ))}
      </div>

      {notice && (
        <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-semibold flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{notice}</span>
        </div>
      )}

      {error && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs font-semibold">
          {error}
        </div>
      )}

      {/* Preview + Optional Side Edit Drawer */}
      {previewData && (
        <div
          className={
            showEditor
              ? "grid grid-cols-1 xl:grid-cols-12 gap-6 items-start"
              : "flex justify-center"
          }
        >
          {showEditor && (
            <div className="xl:col-span-5">
              <ResumeEditPanel
                data={previewData}
                onChange={(next) => {
                  setPreviewData(next);
                  setHasUnsavedEdits(true);
                }}
              />
            </div>
          )}

          <div className={showEditor ? "xl:col-span-7" : "w-full"}>
            <ResumePreviewCanvas data={previewData} templateId={activeTemplate} />
          </div>
<<<<<<< HEAD
=======

          {selected && (
            <Card className="lg:col-span-2 p-6 space-y-6">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
                <div>
                  <h3 className="text-lg font-extrabold text-brand-slate">
                    {selected.title}
                  </h3>
                  <p className="text-xs text-brand-muted tabular-nums mt-0.5">
                    Word count: {selected.parsed_json?.ats?.word_count ?? 0} words
                  </p>
                </div>
                {!selected.is_primary && (
                  <Button
                    size="sm"
                    onClick={() => handleSetPrimary(selected.resume_id)}
                  >
                    Set as Primary
                  </Button>
                )}
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="p-3.5 rounded-2xl bg-indigo-50/80 border border-indigo-200/80">
                  <p className="text-[11px] font-semibold text-indigo-800 uppercase tracking-wider">
                    ATS Readiness
                  </p>
                  <p className="text-2xl font-extrabold text-brand-indigo tabular-nums mt-0.5">
                    {selected.parsed_json?.ats?.ats_score ?? 0}%
                  </p>
                </div>
                <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200/80">
                  <p className="text-[11px] font-semibold text-brand-muted uppercase tracking-wider">
                    Headings
                  </p>
                  <p className="text-sm font-bold text-brand-slate mt-1.5 flex items-center gap-1.5">
                    <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                    {selected.parsed_json?.ats?.checks?.standard_headings
                      ? "Pass"
                      : "Needs Work"}
                  </p>
                </div>
                <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200/80">
                  <p className="text-[11px] font-semibold text-brand-muted uppercase tracking-wider">
                    Skills Section
                  </p>
                  <p className="text-sm font-bold text-brand-slate mt-1.5">
                    {selected.parsed_json?.ats?.checks?.skills_section
                      ? "Detected"
                      : "Missing"}
                  </p>
                </div>
                <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200/80">
                  <p className="text-[11px] font-semibold text-brand-muted uppercase tracking-wider">
                    Contact Email
                  </p>
                  <p className="text-sm font-bold text-brand-slate mt-1.5">
                    {selected.parsed_json?.ats?.checks?.contact_email
                      ? "Found"
                      : "Missing"}
                  </p>
                </div>
              </div>

              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="text-sm font-bold text-brand-slate">
                    Extracted Resume Skills ({selected.parsed_json?.skills?.length ?? 0})
                  </h4>
                  <Link
                    href="/assessments"
                    className="inline-flex items-center gap-1.5 text-xs font-semibold text-brand-indigo hover:underline"
                  >
                    <Award className="w-3.5 h-3.5" />
                    {badges.length > 0
                      ? `${badges.length} Verified Skill Badge${badges.length > 1 ? "s" : ""} Earned`
                      : "Verify Skills via Assessments →"}
                  </Link>
                </div>

                {badges.length > 0 && (
                  <div className="p-3.5 rounded-2xl bg-emerald-50/70 border border-emerald-200/80 flex flex-wrap items-center gap-2">
                    <span className="text-xs font-bold text-emerald-900 mr-1">
                      Verified Job360 Badges:
                    </span>
                    {badges.map((b) => (
                      <span
                        key={b.quiz_id}
                        className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-white border border-emerald-300 text-xs font-semibold text-emerald-800"
                      >
                        <Award className="w-3.5 h-3.5 text-emerald-600" />
                        {b.badge} ({b.best_score}%)
                      </span>
                    ))}
                  </div>
                )}

                <div className="flex flex-wrap gap-2">
                  {(selected.parsed_json?.skills || []).map((skill) => {
                    const lower = skill.trim().toLowerCase();
                    const mappedTrack = RESUME_SKILL_TO_TRACK[lower];
                    const matchedBadge = badges.find(
                      (b) =>
                        (mappedTrack && b.quiz_id === mappedTrack) ||
                        b.skill.toLowerCase() === lower
                    );
                    const verifyHref = mappedTrack
                      ? `/assessments?track=${encodeURIComponent(mappedTrack)}`
                      : `/assessments?custom=${encodeURIComponent(skill)}`;

                    return matchedBadge ? (
                      <span
                        key={skill}
                        className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-800 border border-emerald-300"
                        title={`Verified via ${matchedBadge.badge}`}
                      >
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                        {skill} • {matchedBadge.best_score}%
                      </span>
                    ) : (
                      <Link
                        key={skill}
                        href={verifyHref}
                        className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium bg-slate-100 text-brand-slate border border-slate-200/80 hover:border-brand-indigo hover:bg-indigo-50/60 transition"
                        title={`Verify ${skill} in Skill Assessments`}
                      >
                        <span>{skill}</span>
                        <span className="text-[11px] font-semibold text-brand-indigo">
                          Verify →
                        </span>
                      </Link>
                    );
                  })}
                </div>
              </div>
            </Card>
          )}
>>>>>>> 4a18b84 (updated skill assessments page)
        </div>
      )}
    </div>
  );
}
