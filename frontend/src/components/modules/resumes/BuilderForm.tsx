"use client";

import React, { useState } from "react";
import {
  ArrowLeft,
  Award,
  Briefcase,
  FolderGit2,
  GraduationCap,
  Loader2,
  Plus,
  Sparkles,
  Trash2,
  Trophy,
  User,
  Wand2,
  Wrench,
  X,
} from "lucide-react";
import { apiClient } from "@/lib/api";
import { isValidEmail } from "@/lib/utils";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import {
  RESUME_TEMPLATES,
  ResumeBuilderFormState,
} from "./types";
import {
  calculateDurationInfo,
  formatDurationRange,
  formatMonthYear,
  parseDurationToMonths,
  toMonthInputValue,
  validateCgpaOrScore,
  validateDegreeOrBranch,
  validateEducationYear,
  validateInstitution,
  validateResumePhone,
  validateResumeUrl,
  validateYearRange,
} from "./validation";

const QUICK_SKILLS = [
  "Python",
  "Java",
  "JavaScript",
  "TypeScript",
  "React",
  "Next.js",
  "Node.js",
  "FastAPI",
  "SQL",
  "PostgreSQL",
  "Docker",
  "AWS",
  "Git",
  "Machine Learning",
];

const SECTIONS = [
  { id: "personal", label: "Personal Details", icon: User },
  { id: "education", label: "Education", icon: GraduationCap },
  { id: "skills", label: "Skills", icon: Wrench },
  { id: "experience", label: "Experience", icon: Briefcase },
  { id: "internships", label: "Internships", icon: Briefcase },
  { id: "projects", label: "Projects", icon: FolderGit2 },
  { id: "certifications", label: "Certifications", icon: Award },
  { id: "achievements", label: "Achievements", icon: Trophy },
] as const;

type SectionId = (typeof SECTIONS)[number]["id"];

export function BuilderForm({
  form,
  onChange,
  onSubmit,
  onBackToTemplates,
  generating,
  error,
}: {
  form: ResumeBuilderFormState;
  onChange: (next: ResumeBuilderFormState) => void;
  onSubmit: () => void;
  onBackToTemplates: () => void;
  generating: boolean;
  error: string | null;
}) {
  const [skillInput, setSkillInput] = useState("");
  const [activeNav, setActiveNav] = useState<SectionId>("personal");
  const [prefilling, setPrefilling] = useState(false);

  const fullNameErr = form.personal.full_name.trim()
    ? /[a-zA-Z]/.test(form.personal.full_name)
      ? null
      : "Full name must contain letters."
    : null;
  const emailErr = form.personal.email.trim()
    ? isValidEmail(form.personal.email)
      ? null
      : "Please enter a valid email address (e.g., name@example.com)."
    : null;
  const phoneErr = form.personal.phone.trim() ? validateResumePhone(form.personal.phone) : null;
  const linkedinErr = validateResumeUrl(form.personal.linkedin_url, "linkedin");
  const githubErr = validateResumeUrl(form.personal.github_url, "github");
  const portfolioErr = validateResumeUrl(form.personal.portfolio_url, "portfolio");

  const totalWorkMonths = form.experience.reduce((acc, ex) => {
    const isPresent = /^present$/i.test(ex.end_date.trim());
    const info = calculateDurationInfo(ex.start_date, ex.end_date, isPresent);
    return acc + info.months;
  }, 0);
  const totalWorkLabel =
    totalWorkMonths > 0
      ? [
          Math.floor(totalWorkMonths / 12) > 0
            ? `${Math.floor(totalWorkMonths / 12)} ${Math.floor(totalWorkMonths / 12) === 1 ? "yr" : "yrs"}`
            : "",
          totalWorkMonths % 12 > 0
            ? `${totalWorkMonths % 12} ${totalWorkMonths % 12 === 1 ? "mo" : "mos"}`
            : "",
        ]
          .filter(Boolean)
          .join(" ")
      : "";

  const totalInternshipMonths = form.internships.reduce((acc, it) => {
    const parsed = parseDurationToMonths(it.duration);
    const info = calculateDurationInfo(parsed.start, parsed.end, parsed.ongoing);
    return acc + info.months;
  }, 0);
  const totalInternshipLabel =
    totalInternshipMonths > 0
      ? [
          Math.floor(totalInternshipMonths / 12) > 0
            ? `${Math.floor(totalInternshipMonths / 12)} ${Math.floor(totalInternshipMonths / 12) === 1 ? "yr" : "yrs"}`
            : "",
          totalInternshipMonths % 12 > 0
            ? `${totalInternshipMonths % 12} ${totalInternshipMonths % 12 === 1 ? "mo" : "mos"}`
            : "",
        ]
          .filter(Boolean)
          .join(" ")
      : "";

  const selectedTpl =
    RESUME_TEMPLATES.find((t) => t.id === form.template_id) || RESUME_TEMPLATES[0];

  const updatePersonal = (field: keyof ResumeBuilderFormState["personal"], value: string) => {
    onChange({
      ...form,
      personal: { ...form.personal, [field]: value },
    });
  };

  const addSkill = (raw: string) => {
    const tokens = raw
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    if (!tokens.length) return;
    const existing = new Set(form.skills.map((s) => s.toLowerCase()));
    const merged = [...form.skills];
    for (const t of tokens) {
      if (!existing.has(t.toLowerCase())) {
        existing.add(t.toLowerCase());
        merged.push(t);
      }
    }
    onChange({ ...form, skills: merged });
    setSkillInput("");
  };

  const removeSkill = (idx: number) => {
    onChange({ ...form, skills: form.skills.filter((_, i) => i !== idx) });
  };

  const handlePrefillFromProfile = async () => {
    setPrefilling(true);
    try {
      const res = await apiClient.get("/profiles/me");
      const p = res.data?.data;
      if (!p) return;
      const mergedSkills = [...form.skills];
      const seen = new Set(mergedSkills.map((s) => s.toLowerCase()));
      for (const s of p.skills || []) {
        if (typeof s === "string" && s.trim() && !seen.has(s.trim().toLowerCase())) {
          seen.add(s.trim().toLowerCase());
          mergedSkills.push(s.trim());
        }
      }
      onChange({
        ...form,
        personal: {
          ...form.personal,
          full_name: form.personal.full_name || p.full_name || "",
          email: form.personal.email || p.email || "",
          phone: form.personal.phone || p.phone || "",
          location: form.personal.location || p.location || "",
          linkedin_url: form.personal.linkedin_url || p.linkedin_url || "",
          target_role: form.personal.target_role || p.target_role || p.headline || "",
          summary_notes: form.personal.summary_notes || p.bio || "",
        },
        skills: mergedSkills,
        education:
          form.education.length === 1 &&
          !form.education[0].institution &&
          Array.isArray(p.education) &&
          p.education.length > 0
            ? p.education.map((ed: any) => ({
                institution: ed.institution || "",
                degree: ed.degree || "",
                field_of_study: ed.field_of_study || "",
                location: "",
                start_date: ed.start_date || "",
                end_date: ed.end_date || "",
                score: ed.gpa ? `${ed.gpa}` : "",
                highlights: "",
              }))
            : form.education,
        experience:
          form.experience.length === 0 && Array.isArray(p.experience) && p.experience.length > 0
            ? p.experience.map((ex: any) => ({
                company: ex.company || "",
                role: ex.title || "",
                location: ex.location || "",
                start_date: ex.start_date || "",
                end_date: ex.is_current ? "Present" : ex.end_date || "",
                details: Array.isArray(ex.bullets) ? ex.bullets.join(". ") : "",
                bullets: Array.isArray(ex.bullets) ? ex.bullets : [],
              }))
            : form.experience,
      });
    } catch {
      // Non-fatal if profile empty
    } finally {
      setPrefilling(false);
    }
  };

  const scrollToSection = (id: SectionId) => {
    setActiveNav(id);
    const el = document.getElementById(`builder-section-${id}`);
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  return (
    <div className="space-y-6 pb-10">
      {/* Header Bar */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <button
            type="button"
            onClick={onBackToTemplates}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-500 hover:text-brand-indigo mb-2 cursor-pointer"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            Change Template ({selectedTpl.name})
          </button>
          <h1 className="text-2xl font-extrabold text-brand-slate tracking-tight">
            Fill Your Resume Details
          </h1>
          <p className="text-sm text-brand-muted mt-0.5">
            Enter rough notes or complete details — our AI writes strong executive bullet points & formats your resume cleanly.
          </p>
        </div>

        <Button
          type="button"
          variant="outline"
          onClick={handlePrefillFromProfile}
          loading={prefilling}
        >
          <Wand2 className={`w-4 h-4 ${prefilling ? "hidden" : ""}`} />
          Auto-fill from Profile
        </Button>
      </div>

      {/* Section Quick Jump Pills */}
      <div className="flex flex-wrap gap-2 sticky top-0 z-10 bg-slate-50/95 backdrop-blur-xs py-2.5 border-b border-slate-200/70">
        {SECTIONS.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => scrollToSection(id)}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold border transition cursor-pointer ${
              activeNav === id
                ? "bg-brand-indigo text-white border-brand-indigo shadow-xs"
                : "bg-white text-slate-600 border-slate-200 hover:border-indigo-300"
            }`}
          >
            <Icon className="w-3.5 h-3.5" />
            {label}
          </button>
        ))}
      </div>

      {error && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm font-medium">
          {error}
        </div>
      )}

      {/* 1. Personal Details */}
      <Card id="builder-section-personal" className="p-6 space-y-4">
        <div className="flex items-center gap-2 border-b border-slate-100 pb-3">
          <User className="w-4 h-4 text-brand-indigo" />
          <h2 className="text-base font-extrabold text-slate-900">Personal Details</h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Full Name <span className="text-rose-500">*</span>
            </label>
            <input
              type="text"
              required
              value={form.personal.full_name}
              onChange={(e) => updatePersonal("full_name", e.target.value)}
              placeholder="e.g., Aarav Sharma"
              className={`w-full px-3.5 py-2.5 rounded-xl border text-sm focus:outline-none focus:ring-2 ${
                fullNameErr
                  ? "border-rose-400 focus:ring-rose-500/25 focus:border-rose-500"
                  : "border-slate-200 focus:ring-brand-indigo/25 focus:border-brand-indigo"
              }`}
            />
            {fullNameErr && <p className="mt-1 text-[11px] font-medium text-rose-600">{fullNameErr}</p>}
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Target Role / Job Title
            </label>
            <input
              type="text"
              value={form.personal.target_role}
              onChange={(e) => updatePersonal("target_role", e.target.value)}
              placeholder="e.g., Full-Stack Software Engineer / AI Engineer"
              className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-brand-indigo/25 focus:border-brand-indigo"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Email <span className="text-rose-500">*</span>
            </label>
            <input
              type="email"
              required
              value={form.personal.email}
              onChange={(e) => updatePersonal("email", e.target.value)}
              placeholder="e.g., aarav.sharma@gmail.com"
              className={`w-full px-3.5 py-2.5 rounded-xl border text-sm focus:outline-none focus:ring-2 ${
                emailErr
                  ? "border-rose-400 focus:ring-rose-500/25 focus:border-rose-500"
                  : "border-slate-200 focus:ring-brand-indigo/25 focus:border-brand-indigo"
              }`}
            />
            {emailErr && <p className="mt-1 text-[11px] font-medium text-rose-600">{emailErr}</p>}
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Phone Number <span className="text-rose-500">*</span>
            </label>
            <input
              type="tel"
              required
              value={form.personal.phone}
              onChange={(e) => updatePersonal("phone", e.target.value)}
              placeholder="e.g., +91 9876543210"
              className={`w-full px-3.5 py-2.5 rounded-xl border text-sm focus:outline-none focus:ring-2 ${
                phoneErr
                  ? "border-rose-400 focus:ring-rose-500/25 focus:border-rose-500"
                  : "border-slate-200 focus:ring-brand-indigo/25 focus:border-brand-indigo"
              }`}
            />
            {phoneErr && <p className="mt-1 text-[11px] font-medium text-rose-600">{phoneErr}</p>}
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Location</label>
            <input
              type="text"
              value={form.personal.location}
              onChange={(e) => updatePersonal("location", e.target.value)}
              placeholder="e.g., Bengaluru, India"
              className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-brand-indigo/25 focus:border-brand-indigo"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">LinkedIn URL</label>
            <input
              type="url"
              value={form.personal.linkedin_url}
              onChange={(e) => updatePersonal("linkedin_url", e.target.value)}
              placeholder="e.g., https://linkedin.com/in/aarav-sharma"
              className={`w-full px-3.5 py-2.5 rounded-xl border text-sm focus:outline-none focus:ring-2 ${
                linkedinErr
                  ? "border-rose-400 focus:ring-rose-500/25 focus:border-rose-500"
                  : "border-slate-200 focus:ring-brand-indigo/25 focus:border-brand-indigo"
              }`}
            />
            {linkedinErr && <p className="mt-1 text-[11px] font-medium text-rose-600">{linkedinErr}</p>}
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">GitHub URL</label>
            <input
              type="url"
              value={form.personal.github_url}
              onChange={(e) => updatePersonal("github_url", e.target.value)}
              placeholder="e.g., https://github.com/aaravsharma"
              className={`w-full px-3.5 py-2.5 rounded-xl border text-sm focus:outline-none focus:ring-2 ${
                githubErr
                  ? "border-rose-400 focus:ring-rose-500/25 focus:border-rose-500"
                  : "border-slate-200 focus:ring-brand-indigo/25 focus:border-brand-indigo"
              }`}
            />
            {githubErr && <p className="mt-1 text-[11px] font-medium text-rose-600">{githubErr}</p>}
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Portfolio / Website (Optional)
            </label>
            <input
              type="url"
              value={form.personal.portfolio_url}
              onChange={(e) => updatePersonal("portfolio_url", e.target.value)}
              placeholder="e.g., https://aarav.dev"
              className={`w-full px-3.5 py-2.5 rounded-xl border text-sm focus:outline-none focus:ring-2 ${
                portfolioErr
                  ? "border-rose-400 focus:ring-rose-500/25 focus:border-rose-500"
                  : "border-slate-200 focus:ring-brand-indigo/25 focus:border-brand-indigo"
              }`}
            />
            {portfolioErr && <p className="mt-1 text-[11px] font-medium text-rose-600">{portfolioErr}</p>}
          </div>
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">
            Career Focus / Summary Notes (Optional — AI will craft your executive summary)
          </label>
          <textarea
            rows={2}
            value={form.personal.summary_notes}
            onChange={(e) => updatePersonal("summary_notes", e.target.value)}
            placeholder="Briefly mention your focus areas, strengths, or career goals (leave blank to let AI generate one from your profile)..."
            className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-brand-indigo/25 focus:border-brand-indigo"
          />
        </div>
      </Card>

      {/* 2. Education */}
      <Card id="builder-section-education" className="p-6 space-y-4">
        <div className="flex items-center justify-between gap-2 border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <GraduationCap className="w-4 h-4 text-brand-indigo" />
            <h2 className="text-base font-extrabold text-slate-900">Education</h2>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() =>
              onChange({
                ...form,
                education: [
                  ...form.education,
                  {
                    institution: "",
                    degree: "",
                    field_of_study: "",
                    location: "",
                    start_date: "",
                    end_date: "",
                    score: "",
                    highlights: "",
                  },
                ],
              })
            }
          >
            <Plus className="w-3.5 h-3.5" /> Add Education
          </Button>
        </div>

        <div className="space-y-4">
          {form.education.map((ed, idx) => (
            <div key={idx} className="p-4 rounded-xl bg-slate-50/70 border border-slate-200/80 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-slate-500 uppercase tracking-wider">
                  Education #{idx + 1}
                </span>
                {form.education.length > 1 && (
                  <button
                    type="button"
                    onClick={() =>
                      onChange({
                        ...form,
                        education: form.education.filter((_, i) => i !== idx),
                      })
                    }
                    className="text-slate-400 hover:text-rose-600 p-1 cursor-pointer"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                )}
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <input
                    type="text"
                    value={ed.institution}
                    onChange={(e) => {
                      const next = [...form.education];
                      next[idx] = { ...ed, institution: e.target.value };
                      onChange({ ...form, education: next });
                    }}
                    placeholder="Institution / University Name"
                    className={`w-full px-3 py-2 rounded-lg border bg-white text-sm ${
                      validateInstitution(ed.institution) ? "border-rose-400" : "border-slate-200"
                    }`}
                  />
                  {validateInstitution(ed.institution) && (
                    <p className="mt-1 text-[11px] font-medium text-rose-600">
                      {validateInstitution(ed.institution)}
                    </p>
                  )}
                </div>
                <div>
                  <input
                    type="text"
                    value={ed.degree}
                    onChange={(e) => {
                      const next = [...form.education];
                      next[idx] = { ...ed, degree: e.target.value };
                      onChange({ ...form, education: next });
                    }}
                    placeholder="Degree (e.g., B.Tech / B.E. / MCA)"
                    className={`w-full px-3 py-2 rounded-lg border bg-white text-sm ${
                      validateDegreeOrBranch(ed.degree, "Degree") ? "border-rose-400" : "border-slate-200"
                    }`}
                  />
                  {validateDegreeOrBranch(ed.degree, "Degree") && (
                    <p className="mt-1 text-[11px] font-medium text-rose-600">
                      {validateDegreeOrBranch(ed.degree, "Degree")}
                    </p>
                  )}
                </div>
                <div>
                  <input
                    type="text"
                    value={ed.field_of_study}
                    onChange={(e) => {
                      const next = [...form.education];
                      next[idx] = { ...ed, field_of_study: e.target.value };
                      onChange({ ...form, education: next });
                    }}
                    placeholder="Major / Branch (e.g., Computer Science)"
                    className={`w-full px-3 py-2 rounded-lg border bg-white text-sm ${
                      validateDegreeOrBranch(ed.field_of_study, "Branch") ? "border-rose-400" : "border-slate-200"
                    }`}
                  />
                  {validateDegreeOrBranch(ed.field_of_study, "Branch") && (
                    <p className="mt-1 text-[11px] font-medium text-rose-600">
                      {validateDegreeOrBranch(ed.field_of_study, "Branch")}
                    </p>
                  )}
                </div>
                <div>
                  <input
                    type="text"
                    value={ed.score}
                    onChange={(e) => {
                      const next = [...form.education];
                      next[idx] = { ...ed, score: e.target.value };
                      onChange({ ...form, education: next });
                    }}
                    placeholder="CGPA / Percentage (e.g., 8.8 or 88%)"
                    className={`w-full px-3 py-2 rounded-lg border bg-white text-sm ${
                      validateCgpaOrScore(ed.score) ? "border-rose-400" : "border-slate-200"
                    }`}
                  />
                  {validateCgpaOrScore(ed.score) && (
                    <p className="mt-1 text-[11px] font-medium text-rose-600">
                      {validateCgpaOrScore(ed.score)}
                    </p>
                  )}
                </div>
                <div>
                  <input
                    type="text"
                    inputMode="numeric"
                    maxLength={4}
                    value={ed.start_date}
                    onChange={(e) => {
                      const next = [...form.education];
                      next[idx] = { ...ed, start_date: e.target.value.replace(/[^0-9]/g, "").slice(0, 4) };
                      onChange({ ...form, education: next });
                    }}
                    placeholder="Start Year (e.g., 2021)"
                    className={`w-full px-3 py-2 rounded-lg border bg-white text-sm ${
                      validateEducationYear(ed.start_date, "Start Year") ? "border-rose-400" : "border-slate-200"
                    }`}
                  />
                  {validateEducationYear(ed.start_date, "Start Year") && (
                    <p className="mt-1 text-[11px] font-medium text-rose-600">
                      {validateEducationYear(ed.start_date, "Start Year")}
                    </p>
                  )}
                </div>
                <div>
                  <input
                    type="text"
                    inputMode="numeric"
                    maxLength={4}
                    value={ed.end_date}
                    onChange={(e) => {
                      const next = [...form.education];
                      next[idx] = { ...ed, end_date: e.target.value.replace(/[^0-9]/g, "").slice(0, 4) };
                      onChange({ ...form, education: next });
                    }}
                    placeholder="End / Expected Year (e.g., 2025)"
                    className={`w-full px-3 py-2 rounded-lg border bg-white text-sm ${
                      validateEducationYear(ed.end_date, "End Year") || validateYearRange(ed.start_date, ed.end_date)
                        ? "border-rose-400"
                        : "border-slate-200"
                    }`}
                  />
                  {(validateEducationYear(ed.end_date, "End Year") ||
                    validateYearRange(ed.start_date, ed.end_date)) && (
                    <p className="mt-1 text-[11px] font-medium text-rose-600">
                      {validateEducationYear(ed.end_date, "End Year") ||
                        validateYearRange(ed.start_date, ed.end_date)}
                    </p>
                  )}
                </div>
              </div>
              <input
                type="text"
                value={ed.highlights}
                onChange={(e) => {
                  const next = [...form.education];
                  next[idx] = { ...ed, highlights: e.target.value };
                  onChange({ ...form, education: next });
                }}
                placeholder="Relevant coursework or academic honors (optional)"
                className="w-full px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm"
              />
            </div>
          ))}
        </div>
      </Card>

      {/* 3. Skills */}
      <Card id="builder-section-skills" className="p-6 space-y-4">
        <div className="flex items-center gap-2 border-b border-slate-100 pb-3">
          <Wrench className="w-4 h-4 text-brand-indigo" />
          <h2 className="text-base font-extrabold text-slate-900">Technical & Core Skills</h2>
        </div>

        <div className="flex gap-2">
          <input
            type="text"
            value={skillInput}
            onChange={(e) => setSkillInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                addSkill(skillInput);
              }
            }}
            placeholder="Type skills separated by commas (e.g., Python, React, PostgreSQL) and press Enter"
            className="flex-1 px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-brand-indigo/25"
          />
          <Button type="button" variant="outline" onClick={() => addSkill(skillInput)}>
            Add
          </Button>
        </div>

        {form.skills.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {form.skills.map((skill, idx) => (
              <span
                key={`${skill}-${idx}`}
                className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-indigo-50 border border-indigo-200 text-brand-indigo text-xs font-semibold"
              >
                {skill}
                <button
                  type="button"
                  onClick={() => removeSkill(idx)}
                  aria-label={`Remove ${skill}`}
                  className="hover:text-rose-600 cursor-pointer"
                >
                  <X className="w-3 h-3" />
                </button>
              </span>
            ))}
          </div>
        )}

        <div className="space-y-1.5">
          <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
            Quick Add Popular Skills
          </p>
          <div className="flex flex-wrap gap-1.5">
            {QUICK_SKILLS.filter(
              (qs) => !form.skills.some((s) => s.toLowerCase() === qs.toLowerCase())
            ).map((qs) => (
              <button
                key={qs}
                type="button"
                onClick={() => addSkill(qs)}
                className="px-2.5 py-1 rounded-full bg-slate-100 hover:bg-indigo-50 text-slate-700 hover:text-brand-indigo text-xs font-medium transition cursor-pointer"
              >
                + {qs}
              </button>
            ))}
          </div>
        </div>
      </Card>

      {/* 4. Work Experience */}
      <Card id="builder-section-experience" className="p-6 space-y-4">
        <div className="flex items-center justify-between gap-2 border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <Briefcase className="w-4 h-4 text-brand-indigo" />
            <h2 className="text-base font-extrabold text-slate-900">
              Work Experience <span className="text-xs font-normal text-slate-500">(if applicable)</span>
            </h2>
            {totalWorkLabel && (
              <span className="ml-1 px-2.5 py-0.5 rounded-full bg-indigo-50 border border-indigo-200 text-[11px] font-semibold text-brand-indigo">
                Total: {totalWorkLabel}
              </span>
            )}
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() =>
              onChange({
                ...form,
                experience: [
                  ...form.experience,
                  {
                    company: "",
                    role: "",
                    location: "",
                    start_date: "",
                    end_date: "",
                    details: "",
                    bullets: [],
                  },
                ],
              })
            }
          >
            <Plus className="w-3.5 h-3.5" /> Add Experience
          </Button>
        </div>

        {form.experience.length === 0 ? (
          <p className="text-xs text-slate-500">
            Fresher or student with no full-time experience? Leave this empty or click &ldquo;Add Experience&rdquo; to include full-time/part-time roles.
          </p>
        ) : (
          <div className="space-y-4">
            {form.experience.map((ex, idx) => {
              const isPresent = /^present$/i.test(ex.end_date.trim());
              const startMonthVal = toMonthInputValue(ex.start_date);
              const endMonthVal = isPresent ? "" : toMonthInputValue(ex.end_date);
              const durInfo = calculateDurationInfo(ex.start_date, ex.end_date, isPresent);
              return (
              <div key={idx} className="p-4 rounded-xl bg-slate-50/70 border border-slate-200/80 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-bold text-slate-500 uppercase">Experience #{idx + 1}</span>
                    {durInfo.label && (
                      <span className="px-2 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-[11px] font-semibold text-emerald-700">
                        {durInfo.label}
                      </span>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      onChange({ ...form, experience: form.experience.filter((_, i) => i !== idx) })
                    }
                    className="text-slate-400 hover:text-rose-600 p-1 cursor-pointer"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  <input
                    type="text"
                    value={ex.company}
                    onChange={(e) => {
                      const next = [...form.experience];
                      next[idx] = { ...ex, company: e.target.value };
                      onChange({ ...form, experience: next });
                    }}
                    placeholder="Company Name"
                    className="px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm"
                  />
                  <input
                    type="text"
                    value={ex.role}
                    onChange={(e) => {
                      const next = [...form.experience];
                      next[idx] = { ...ex, role: e.target.value };
                      onChange({ ...form, experience: next });
                    }}
                    placeholder="Role / Designation"
                    className="px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm"
                  />
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-600 mb-1">Start Date</label>
                    <input
                      type="month"
                      value={startMonthVal}
                      onChange={(e) => {
                        const next = [...form.experience];
                        next[idx] = { ...ex, start_date: formatMonthYear(e.target.value) };
                        onChange({ ...form, experience: next });
                      }}
                      className="w-full px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm"
                    />
                  </div>
                  <div>
                    <div className="flex items-center justify-between mb-1">
                      <label className="block text-[11px] font-semibold text-slate-600">End Date</label>
                      <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-600 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={isPresent}
                          onChange={(e) => {
                            const next = [...form.experience];
                            next[idx] = { ...ex, end_date: e.target.checked ? "Present" : "" };
                            onChange({ ...form, experience: next });
                          }}
                          className="rounded border-slate-300 text-brand-indigo"
                        />
                        Present
                      </label>
                    </div>
                    <input
                      type="month"
                      value={endMonthVal}
                      disabled={isPresent}
                      onChange={(e) => {
                        const next = [...form.experience];
                        next[idx] = { ...ex, end_date: formatMonthYear(e.target.value) };
                        onChange({ ...form, experience: next });
                      }}
                      className={`w-full px-3 py-2 rounded-lg border bg-white text-sm disabled:bg-slate-100 disabled:text-slate-400 ${
                        durInfo.error ? "border-rose-400" : "border-slate-200"
                      }`}
                    />
                    {durInfo.error && (
                      <p className="mt-1 text-[11px] font-medium text-rose-600">{durInfo.error}</p>
                    )}
                  </div>
                </div>
                <input
                  type="text"
                  value={ex.location}
                  onChange={(e) => {
                    const next = [...form.experience];
                    next[idx] = { ...ex, location: e.target.value };
                    onChange({ ...form, experience: next });
                  }}
                  placeholder="Location (e.g., Bengaluru / Remote)"
                  className="w-full px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm"
                />
                <textarea
                  rows={3}
                  value={ex.details}
                  onChange={(e) => {
                    const next = [...form.experience];
                    next[idx] = { ...ex, details: e.target.value };
                    onChange({ ...form, experience: next });
                  }}
                  placeholder="Describe what you built, tools used, and results — AI will turn these into polished executive bullets..."
                  className="w-full px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm"
                />
              </div>
              );
            })}
          </div>
        )}
      </Card>

      {/* 5. Internships */}
      <Card id="builder-section-internships" className="p-6 space-y-4">
        <div className="flex items-center justify-between gap-2 border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <Briefcase className="w-4 h-4 text-brand-indigo" />
            <h2 className="text-base font-extrabold text-slate-900">Internships</h2>
            {totalInternshipLabel && (
              <span className="ml-1 px-2.5 py-0.5 rounded-full bg-indigo-50 border border-indigo-200 text-[11px] font-semibold text-brand-indigo">
                Total: {totalInternshipLabel}
              </span>
            )}
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() =>
              onChange({
                ...form,
                internships: [
                  ...form.internships,
                  { company: "", role: "", location: "", duration: "", details: "", bullets: [] },
                ],
              })
            }
          >
            <Plus className="w-3.5 h-3.5" /> Add Internship
          </Button>
        </div>

        {form.internships.length === 0 ? (
          <p className="text-xs text-slate-500">
            Add summer internships, virtual training, or industrial apprenticeships.
          </p>
        ) : (
          <div className="space-y-4">
            {form.internships.map((it, idx) => {
              const parsed = parseDurationToMonths(it.duration);
              const durInfo = calculateDurationInfo(parsed.start, parsed.end, parsed.ongoing);
              return (
              <div key={idx} className="p-4 rounded-xl bg-slate-50/70 border border-slate-200/80 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-bold text-slate-500 uppercase">Internship #{idx + 1}</span>
                    {durInfo.label && (
                      <span className="px-2 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-[11px] font-semibold text-emerald-700">
                        {durInfo.label}
                      </span>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      onChange({ ...form, internships: form.internships.filter((_, i) => i !== idx) })
                    }
                    className="text-slate-400 hover:text-rose-600 p-1 cursor-pointer"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  <input
                    type="text"
                    value={it.company}
                    onChange={(e) => {
                      const next = [...form.internships];
                      next[idx] = { ...it, company: e.target.value };
                      onChange({ ...form, internships: next });
                    }}
                    placeholder="Company / Organization"
                    className="px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm"
                  />
                  <input
                    type="text"
                    value={it.role}
                    onChange={(e) => {
                      const next = [...form.internships];
                      next[idx] = { ...it, role: e.target.value };
                      onChange({ ...form, internships: next });
                    }}
                    placeholder="Intern Role (e.g., ML Engineer Intern)"
                    className="px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm"
                  />
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-600 mb-1">Start Date</label>
                    <input
                      type="month"
                      value={parsed.start}
                      onChange={(e) => {
                        const next = [...form.internships];
                        next[idx] = {
                          ...it,
                          duration: formatDurationRange(e.target.value, parsed.end, parsed.ongoing),
                        };
                        onChange({ ...form, internships: next });
                      }}
                      className="w-full px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm"
                    />
                  </div>
                  <div>
                    <div className="flex items-center justify-between mb-1">
                      <label className="block text-[11px] font-semibold text-slate-600">End Date</label>
                      <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-600 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={parsed.ongoing}
                          onChange={(e) => {
                            const next = [...form.internships];
                            next[idx] = {
                              ...it,
                              duration: formatDurationRange(parsed.start, "", e.target.checked),
                            };
                            onChange({ ...form, internships: next });
                          }}
                          className="rounded border-slate-300 text-brand-indigo"
                        />
                        Ongoing
                      </label>
                    </div>
                    <input
                      type="month"
                      value={parsed.end}
                      disabled={parsed.ongoing}
                      onChange={(e) => {
                        const next = [...form.internships];
                        next[idx] = {
                          ...it,
                          duration: formatDurationRange(parsed.start, e.target.value, false),
                        };
                        onChange({ ...form, internships: next });
                      }}
                      className={`w-full px-3 py-2 rounded-lg border bg-white text-sm disabled:bg-slate-100 disabled:text-slate-400 ${
                        durInfo.error ? "border-rose-400" : "border-slate-200"
                      }`}
                    />
                    {durInfo.error && (
                      <p className="mt-1 text-[11px] font-medium text-rose-600">{durInfo.error}</p>
                    )}
                  </div>
                  <input
                    type="text"
                    value={it.location}
                    onChange={(e) => {
                      const next = [...form.internships];
                      next[idx] = { ...it, location: e.target.value };
                      onChange({ ...form, internships: next });
                    }}
                    placeholder="Location (e.g., Remote / Pune)"
                    className="md:col-span-2 px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm"
                  />
                </div>
                <textarea
                  rows={3}
                  value={it.details}
                  onChange={(e) => {
                    const next = [...form.internships];
                    next[idx] = { ...it, details: e.target.value };
                    onChange({ ...form, internships: next });
                  }}
                  placeholder="What did you work on? AI will rewrite it into sharp bullet points..."
                  className="w-full px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm"
                />
              </div>
              );
            })}
          </div>
        )}
      </Card>

      {/* 6. Projects */}
      <Card id="builder-section-projects" className="p-6 space-y-4">
        <div className="flex items-center justify-between gap-2 border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <FolderGit2 className="w-4 h-4 text-brand-indigo" />
            <h2 className="text-base font-extrabold text-slate-900">Projects</h2>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() =>
              onChange({
                ...form,
                projects: [
                  ...form.projects,
                  { name: "", tech_stack: "", link: "", duration: "", details: "", bullets: [] },
                ],
              })
            }
          >
            <Plus className="w-3.5 h-3.5" /> Add Project
          </Button>
        </div>

        <div className="space-y-4">
          {form.projects.map((pr, idx) => {
            const parsed = parseDurationToMonths(pr.duration);
            const durInfo = calculateDurationInfo(parsed.start, parsed.end, parsed.ongoing);
            const linkErr = validateResumeUrl(pr.link);
            return (
            <div key={idx} className="p-4 rounded-xl bg-slate-50/70 border border-slate-200/80 space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-bold text-slate-500 uppercase">Project #{idx + 1}</span>
                  {durInfo.label && (
                    <span className="px-2 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-[11px] font-semibold text-emerald-700">
                      {durInfo.label}
                    </span>
                  )}
                </div>
                {form.projects.length > 0 && (
                  <button
                    type="button"
                    onClick={() =>
                      onChange({ ...form, projects: form.projects.filter((_, i) => i !== idx) })
                    }
                    className="text-slate-400 hover:text-rose-600 p-1 cursor-pointer"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                )}
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <input
                  type="text"
                  value={pr.name}
                  onChange={(e) => {
                    const next = [...form.projects];
                    next[idx] = { ...pr, name: e.target.value };
                    onChange({ ...form, projects: next });
                  }}
                  placeholder="Project Name"
                  className="px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm"
                />
                <input
                  type="text"
                  value={pr.tech_stack}
                  onChange={(e) => {
                    const next = [...form.projects];
                    next[idx] = { ...pr, tech_stack: e.target.value };
                    onChange({ ...form, projects: next });
                  }}
                  placeholder="Tech Stack (e.g., React, FastAPI, PostgreSQL)"
                  className="px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm"
                />
                <div className="md:col-span-2">
                  <input
                    type="url"
                    value={pr.link}
                    onChange={(e) => {
                      const next = [...form.projects];
                      next[idx] = { ...pr, link: e.target.value };
                      onChange({ ...form, projects: next });
                    }}
                    placeholder="GitHub / Live URL (optional, e.g., https://github.com/user/repo)"
                    className={`w-full px-3 py-2 rounded-lg border bg-white text-sm ${
                      linkErr ? "border-rose-400" : "border-slate-200"
                    }`}
                  />
                  {linkErr && <p className="mt-1 text-[11px] font-medium text-rose-600">{linkErr}</p>}
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 mb-1">Start Date</label>
                  <input
                    type="month"
                    value={parsed.start}
                    onChange={(e) => {
                      const next = [...form.projects];
                      next[idx] = {
                        ...pr,
                        duration: formatDurationRange(e.target.value, parsed.end, parsed.ongoing),
                      };
                      onChange({ ...form, projects: next });
                    }}
                    className="w-full px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm"
                  />
                </div>
                <div>
                  <div className="flex items-center justify-between mb-1">
                    <label className="block text-[11px] font-semibold text-slate-600">End Date</label>
                    <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-600 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={parsed.ongoing}
                        onChange={(e) => {
                          const next = [...form.projects];
                          next[idx] = {
                            ...pr,
                            duration: formatDurationRange(parsed.start, "", e.target.checked),
                          };
                          onChange({ ...form, projects: next });
                        }}
                        className="rounded border-slate-300 text-brand-indigo"
                      />
                      Ongoing
                    </label>
                  </div>
                  <input
                    type="month"
                    value={parsed.end}
                    disabled={parsed.ongoing}
                    onChange={(e) => {
                      const next = [...form.projects];
                      next[idx] = {
                        ...pr,
                        duration: formatDurationRange(parsed.start, e.target.value, false),
                      };
                      onChange({ ...form, projects: next });
                    }}
                    className={`w-full px-3 py-2 rounded-lg border bg-white text-sm disabled:bg-slate-100 disabled:text-slate-400 ${
                      durInfo.error ? "border-rose-400" : "border-slate-200"
                    }`}
                  />
                  {durInfo.error && (
                    <p className="mt-1 text-[11px] font-medium text-rose-600">{durInfo.error}</p>
                  )}
                </div>
              </div>
              <textarea
                rows={3}
                value={pr.details}
                onChange={(e) => {
                  const next = [...form.projects];
                  next[idx] = { ...pr, details: e.target.value };
                  onChange({ ...form, projects: next });
                }}
                placeholder="Explain features built, architecture decisions, and impact..."
                className="w-full px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm"
              />
            </div>
            );
          })}
        </div>
      </Card>

      {/* 7. Certifications & 8. Achievements */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card id="builder-section-certifications" className="p-6 space-y-4">
          <div className="flex items-center justify-between gap-2 border-b border-slate-100 pb-3">
            <div className="flex items-center gap-2">
              <Award className="w-4 h-4 text-brand-indigo" />
              <h2 className="text-base font-extrabold text-slate-900">Certifications</h2>
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() =>
                onChange({
                  ...form,
                  certifications: [...form.certifications, { name: "", issuer: "", year: "" }],
                })
              }
            >
              <Plus className="w-3.5 h-3.5" /> Add
            </Button>
          </div>

          {form.certifications.length === 0 ? (
            <p className="text-xs text-slate-500">
              Add cloud, coding, or domain certifications (e.g., AWS Cloud Practitioner, NPTEL).
            </p>
          ) : (
            <div className="space-y-3">
              {form.certifications.map((ct, idx) => (
                <div key={idx} className="p-3 rounded-xl bg-slate-50/70 border border-slate-200/80 space-y-2">
                  <div className="flex justify-between items-center">
                    <span className="text-[11px] font-bold text-slate-500">Certificate #{idx + 1}</span>
                    <button
                      type="button"
                      onClick={() =>
                        onChange({
                          ...form,
                          certifications: form.certifications.filter((_, i) => i !== idx),
                        })
                      }
                      className="text-slate-400 hover:text-rose-600 cursor-pointer"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                  <input
                    type="text"
                    value={ct.name}
                    onChange={(e) => {
                      const next = [...form.certifications];
                      next[idx] = { ...ct, name: e.target.value };
                      onChange({ ...form, certifications: next });
                    }}
                    placeholder="Certification Name"
                    className="w-full px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-sm"
                  />
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="text"
                      value={ct.issuer}
                      onChange={(e) => {
                        const next = [...form.certifications];
                        next[idx] = { ...ct, issuer: e.target.value };
                        onChange({ ...form, certifications: next });
                      }}
                      placeholder="Issuer (e.g., AWS)"
                      className="px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-sm"
                    />
                    <div>
                      <input
                        type="text"
                        inputMode="numeric"
                        maxLength={4}
                        value={ct.year}
                        onChange={(e) => {
                          const next = [...form.certifications];
                          next[idx] = { ...ct, year: e.target.value.replace(/[^0-9]/g, "").slice(0, 4) };
                          onChange({ ...form, certifications: next });
                        }}
                        placeholder="Year (e.g., 2025)"
                        className={`w-full px-3 py-1.5 rounded-lg border bg-white text-sm ${
                          validateEducationYear(ct.year, "Year") ? "border-rose-400" : "border-slate-200"
                        }`}
                      />
                      {validateEducationYear(ct.year, "Year") && (
                        <p className="mt-1 text-[11px] font-medium text-rose-600">
                          {validateEducationYear(ct.year, "Year")}
                        </p>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card id="builder-section-achievements" className="p-6 space-y-4">
          <div className="flex items-center justify-between gap-2 border-b border-slate-100 pb-3">
            <div className="flex items-center gap-2">
              <Trophy className="w-4 h-4 text-brand-indigo" />
              <h2 className="text-base font-extrabold text-slate-900">Achievements</h2>
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() =>
                onChange({
                  ...form,
                  achievements: [...form.achievements, { title: "", description: "" }],
                })
              }
            >
              <Plus className="w-3.5 h-3.5" /> Add
            </Button>
          </div>

          {form.achievements.length === 0 ? (
            <p className="text-xs text-slate-500">
              Add hackathons, LeetCode/CodeChef ratings, scholarships, or awards.
            </p>
          ) : (
            <div className="space-y-3">
              {form.achievements.map((ac, idx) => (
                <div key={idx} className="p-3 rounded-xl bg-slate-50/70 border border-slate-200/80 space-y-2">
                  <div className="flex justify-between items-center">
                    <span className="text-[11px] font-bold text-slate-500">Achievement #{idx + 1}</span>
                    <button
                      type="button"
                      onClick={() =>
                        onChange({
                          ...form,
                          achievements: form.achievements.filter((_, i) => i !== idx),
                        })
                      }
                      className="text-slate-400 hover:text-rose-600 cursor-pointer"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                  <input
                    type="text"
                    value={ac.title}
                    onChange={(e) => {
                      const next = [...form.achievements];
                      next[idx] = { ...ac, title: e.target.value };
                      onChange({ ...form, achievements: next });
                    }}
                    placeholder="Title (e.g., Smart India Hackathon Finalist)"
                    className="w-full px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-sm"
                  />
                  <input
                    type="text"
                    value={ac.description}
                    onChange={(e) => {
                      const next = [...form.achievements];
                      next[idx] = { ...ac, description: e.target.value };
                      onChange({ ...form, achievements: next });
                    }}
                    placeholder="Impact / Detail (e.g., Top 5 out of 400+ national teams)"
                    className="w-full px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-sm"
                  />
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      {/* Bottom Generate CTA Bar */}
      <div className="rounded-2xl bg-white border border-slate-200 p-4 flex flex-wrap items-center justify-between gap-4 shadow-sm">
        <div className="text-xs text-slate-600">
          Template selected: <span className="font-bold text-slate-900">{selectedTpl.name}</span> &bull;{" "}
          You can preview, edit every line, or switch templates anytime after generating.
        </div>
        <div className="flex items-center gap-3">
          <Button type="button" variant="outline" onClick={onBackToTemplates} disabled={generating}>
            Back
          </Button>
          <Button type="button" variant="primary" size="lg" onClick={onSubmit} loading={generating}>
            {generating ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Crafting Polished Resume...
              </>
            ) : (
              <>
                <Sparkles className="w-4 h-4" />
                Generate Resume
              </>
            )}
          </Button>
        </div>
      </div>
    </div>
  );
}
