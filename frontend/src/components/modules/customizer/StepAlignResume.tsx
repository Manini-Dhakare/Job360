"use client";

import React, { useMemo, useState } from "react";
import {
  ArrowLeft,
  Check,
  CheckCircle2,
  FileCheck2,
  HelpCircle,
  Plus,
  ShieldCheck,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { EnhanceSection, ExperienceEditMode } from "./types";

const TOOL_KEYWORDS = new Set([
  "docker",
  "kubernetes",
  "aws",
  "gcp",
  "azure",
  "git",
  "github",
  "github actions",
  "gitlab",
  "jenkins",
  "ci/cd",
  "vscode",
  "vs code",
  "terraform",
  "postgresql",
  "mysql",
  "mongodb",
  "redis",
  "pgvector",
  "elasticsearch",
  "snowflake",
  "bigquery",
  "kafka",
  "rabbitmq",
  "celery",
  "pytorch",
  "tensorflow",
  "keras",
  "scikit-learn",
  "numpy",
  "pandas",
  "opencv",
  "streamlit",
  "langchain",
  "openai",
  "react",
  "next.js",
  "node.js",
  "express",
  "fastapi",
  "django",
  "flask",
  "spring boot",
  "tailwind css",
  "playwright",
  "pytest",
  "selenium",
  "cypress",
  "jest",
  "junit",
  "linux",
  "bash",
  "c++",
  "python",
  "java",
  "typescript",
  "javascript",
  "sql",
  "blue prism",
]);

function isCertificationSkill(skill: string): boolean {
  return /(clearance|certified|certification|certificate|polygraph|pmp|cissp|aws\s+certified|scrum\s+master|ckad|cka|comptia)/i.test(
    skill
  );
}

const SECTION_ITEMS: Array<{
  key: EnhanceSection;
  label: string;
  hint: string;
}> = [
  {
    key: "summary",
    label: "Summary",
    hint: "Aligns your professional summary with priority target-role keywords when you generate or tweak.",
  },
  {
    key: "skills",
    label: "Skills",
    hint: "Cleanly weaves confirmed unmatched keywords into your Skills section without changing your layout.",
  },
  {
    key: "experience",
    label: "Work Experience",
    hint: "Tailors impact bullets using Quick Edit (first 2 roles) or Full Edit across all roles.",
  },
  {
    key: "projects",
    label: "Projects",
    hint: "Highlights technical stack & measurable outcomes in relevant academic or personal projects.",
  },
];

interface KeywordCategoryBlockProps {
  title: string;
  skills: string[];
  confirmedSkills: string[];
  onToggleSkill: (skill: string) => void;
  adding: boolean;
  setAdding: (v: boolean) => void;
  inputValue: string;
  setInputValue: (v: string) => void;
  onSubmitCustom: () => void;
  tooltip: string;
}

function KeywordCategoryBlock({
  title,
  skills,
  confirmedSkills,
  onToggleSkill,
  adding,
  setAdding,
  inputValue,
  setInputValue,
  onSubmitCustom,
  tooltip,
}: KeywordCategoryBlockProps) {
  return (
    <div className="space-y-2">
      <h4 className="text-xs font-bold text-brand-slate">{title}</h4>
      <div className="flex flex-wrap items-center gap-2">
        {skills.map((skill) => {
          const checked = confirmedSkills.includes(skill);
          return (
            <button
              key={skill}
              type="button"
              onClick={() => onToggleSkill(skill)}
              className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-xl border text-xs sm:text-sm font-medium transition cursor-pointer ${
                checked
                  ? "bg-emerald-50 border-brand-emerald text-emerald-950 shadow-2xs"
                  : "bg-slate-50/90 border-slate-200 text-brand-slate hover:bg-slate-100"
              }`}
            >
              <span
                className={`w-4 h-4 rounded border flex items-center justify-center shrink-0 ${
                  checked
                    ? "bg-brand-emerald border-brand-emerald text-white"
                    : "bg-white border-slate-300 text-transparent"
                }`}
              >
                <Check className="w-3 h-3 stroke-[3]" />
              </span>
              <span>{skill}</span>
            </button>
          );
        })}

        {adding ? (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              onSubmitCustom();
            }}
            className="inline-flex items-center gap-1.5"
          >
            <input
              autoFocus
              value={inputValue}
              onChange={(e) => setInputValue(e.target.value)}
              onBlur={onSubmitCustom}
              placeholder="Type keyword + Enter"
              className="px-3 py-1.5 rounded-xl border border-brand-indigo text-xs sm:text-sm focus:outline-none w-44 bg-white"
            />
          </form>
        ) : (
          <button
            type="button"
            onClick={() => setAdding(true)}
            title={tooltip}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-50 hover:bg-indigo-50/60 border border-slate-200 hover:border-brand-indigo/50 text-xs sm:text-sm text-brand-muted hover:text-brand-indigo transition cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Add Keywords</span>
            <HelpCircle className="w-3.5 h-3.5 text-slate-400" />
          </button>
        )}
      </div>
    </div>
  );
}

interface StepAlignResumeProps {
  currentScore10: number;
  sections: EnhanceSection[];
  onToggleSection: (section: EnhanceSection) => void;
  experienceMode: ExperienceEditMode;
  onChangeExperienceMode: (mode: ExperienceEditMode) => void;
  skillPlacement: "inline" | "separate";
  onChangeSkillPlacement: (mode: "inline" | "separate") => void;
  keepOnePage: boolean;
  onChangeKeepOnePage: (val: boolean) => void;
  highlightAdditions: boolean;
  onChangeHighlightAdditions: (val: boolean) => void;
  matchedSkills?: string[];
  missingSkills: string[];
  customAddedSkills: string[];
  confirmedSkills: string[];
  onToggleSkill: (skill: string) => void;
  onSelectAllSkills: () => void;
  onClearAllSkills: () => void;
  onAddCustomSkill: (skill: string) => void;
  customizing: boolean;
  onBack: () => void;
  onGenerate: () => void;
}

export function StepAlignResume({
  currentScore10,
  sections,
  onToggleSection,
  experienceMode,
  onChangeExperienceMode,
  skillPlacement,
  onChangeSkillPlacement,
  keepOnePage,
  onChangeKeepOnePage,
  highlightAdditions,
  onChangeHighlightAdditions,
  matchedSkills = [],
  missingSkills,
  customAddedSkills,
  confirmedSkills,
  onToggleSkill,
  onSelectAllSkills,
  onClearAllSkills,
  onAddCustomSkill,
  customizing,
  onBack,
  onGenerate,
}: StepAlignResumeProps) {
  const [functionalInput, setFunctionalInput] = useState("");
  const [toolsInput, setToolsInput] = useState("");
  const [certInput, setCertInput] = useState("");
  const [addingFunctional, setAddingFunctional] = useState(false);
  const [addingTools, setAddingTools] = useState(false);
  const [addingCert, setAddingCert] = useState(false);

  const { functionalSkills, toolSkills, certificationSkills, allMissing } = useMemo(() => {
    const merged = Array.from(new Set([...missingSkills, ...customAddedSkills]));
    const tools: string[] = [];
    const certs: string[] = [];
    const functional: string[] = [];
    for (const skill of merged) {
      if (isCertificationSkill(skill)) {
        certs.push(skill);
      } else if (TOOL_KEYWORDS.has(skill.toLowerCase())) {
        tools.push(skill);
      } else {
        functional.push(skill);
      }
    }
    return {
      functionalSkills: functional,
      toolSkills: tools,
      certificationSkills: certs,
      allMissing: merged,
    };
  }, [missingSkills, customAddedSkills]);

  const projectedScore10 = useMemo(() => {
    if (confirmedSkills.length === 0) return currentScore10;
    const denom = Math.max(allMissing.length, 4);
    const maxBoost = Math.max(0.6, 9.5 - currentScore10);
    const skillBoost = (confirmedSkills.length / denom) * maxBoost * 0.78;
    return Number(Math.min(9.8, currentScore10 + skillBoost).toFixed(1));
  }, [currentScore10, confirmedSkills.length, allMissing.length]);

  const projectedDelta = Number(
    Math.max(0, projectedScore10 - currentScore10).toFixed(1)
  );

  const allSelected =
    allMissing.length > 0 && allMissing.every((s) => confirmedSkills.includes(s));

  const submitCustomSkill = (raw: string, reset: () => void) => {
    const items = raw
      .split(/[,;]+/)
      .map((s) => s.trim())
      .filter((s) => s.length > 0);
    if (items.length === 0) {
      reset();
      return;
    }
    items.forEach((item) => onAddCustomSkill(item));
    reset();
  };

  if (customizing) {
    return (
      <div className="space-y-8 py-6">
        <div className="max-w-2xl mx-auto bg-white rounded-2xl border border-slate-200/90 shadow-saas px-8 py-16 flex flex-col items-center text-center space-y-5">
          <div className="w-12 h-12 rounded-2xl bg-emerald-50 border border-emerald-200 flex items-center justify-center text-brand-emerald animate-pulse">
            <Sparkles className="w-6 h-6" />
          </div>

          <div className="w-full max-w-md h-1.5 bg-slate-100 rounded-full overflow-hidden">
            <div className="h-full w-2/5 bg-gradient-to-r from-brand-indigo to-brand-emerald rounded-full animate-pulse" />
          </div>

          <div className="space-y-2">
            <h3 className="text-lg font-bold text-brand-slate">
              Generating Your Custom Resume...
            </h3>
            <p className="inline-flex items-center gap-1.5 text-xs sm:text-sm text-brand-muted">
              <ShieldCheck className="w-4 h-4 text-brand-emerald" />
              Keeping 100% of your original resume wording and layout intact.
            </p>
          </div>
        </div>

        <div className="flex items-center justify-center gap-3">
          <button
            type="button"
            disabled
            className="w-10 h-10 rounded-xl border border-slate-200 bg-white text-slate-400 inline-flex items-center justify-center opacity-60 cursor-not-allowed"
            aria-label="Back"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          <button
            type="button"
            disabled
            className="px-7 py-3 rounded-xl bg-emerald-200 text-emerald-950 font-semibold text-sm cursor-not-allowed"
          >
            Generate My New Resume
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Live Projected Score Strip */}
      <div className="bg-gradient-to-r from-indigo-50/90 via-white to-emerald-50/75 rounded-2xl border border-indigo-200/80 px-5 py-3.5 flex flex-wrap items-center justify-between gap-3 shadow-2xs transition">
        <div className="flex items-center gap-2.5 text-xs sm:text-sm">
          <span className="w-8 h-8 rounded-xl bg-brand-indigo text-white flex items-center justify-center shadow-2xs">
            <TrendingUp className="w-4 h-4" />
          </span>
          <div>
            <p className="font-bold text-brand-slate">Live Match Score Projection</p>
            <p className="text-xs text-brand-muted">
              Review matched skills and confirm unmatched job keywords to add cleanly
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2 tabular-nums">
          <span className="px-3 py-1 rounded-full bg-white border border-slate-200 text-xs font-semibold text-slate-600">
            Current: {currentScore10.toFixed(1)}
          </span>
          <span className="text-slate-400">→</span>
          <span className="px-3 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-xs font-bold text-emerald-800">
            Projected: {projectedScore10.toFixed(1)} (+{projectedDelta.toFixed(1)})
          </span>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
        {/* Left Panel: 1. Choose sections to enhance + Placement Options */}
        <div className="bg-white rounded-2xl border border-slate-200/90 shadow-saas p-6 space-y-5">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <h2 className="text-base font-bold text-brand-slate">
              1. Choose sections to enhance
            </h2>
            <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-800 bg-emerald-50 border border-emerald-200 px-2.5 py-0.5 rounded-full">
              <FileCheck2 className="w-3.5 h-3.5" />
              Original Format Kept
            </span>
          </div>

          <div className="space-y-2.5">
            {SECTION_ITEMS.map((item) => {
              const active = sections.includes(item.key);
              return (
                <div
                  key={item.key}
                  className="rounded-xl border border-slate-200/80 bg-slate-50/70 transition overflow-hidden"
                >
                  <div
                    role="button"
                    tabIndex={0}
                    onClick={() => onToggleSection(item.key)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        onToggleSection(item.key);
                      }
                    }}
                    className="flex items-center justify-between px-4 py-3 cursor-pointer hover:bg-slate-100/70 transition"
                  >
                    <div className="flex items-center gap-3">
                      <span
                        className={`w-5 h-5 rounded-md border flex items-center justify-center transition ${
                          active
                            ? "bg-brand-emerald border-brand-emerald text-white"
                            : "bg-white border-slate-300 text-transparent"
                        }`}
                      >
                        <Check className="w-3.5 h-3.5 stroke-[3]" />
                      </span>
                      <span className="text-sm font-semibold text-brand-slate">
                        {item.label}
                      </span>
                    </div>
                    <span title={item.hint} onClick={(e) => e.stopPropagation()}>
                      <HelpCircle className="w-4 h-4 text-slate-400" />
                    </span>
                  </div>

                  {item.key === "experience" && active && (
                    <div className="px-4 pb-3 pt-1 pl-11 space-y-2 border-t border-slate-200/70 bg-slate-50/90">
                      <label className="flex items-center gap-2.5 text-xs sm:text-sm text-brand-slate cursor-pointer">
                        <input
                          type="radio"
                          name="experienceMode"
                          checked={experienceMode === "quick"}
                          onChange={() => onChangeExperienceMode("quick")}
                          className="accent-brand-emerald"
                        />
                        <span>Quick Edit (First 2 key experiences)</span>
                      </label>
                      <label className="flex items-center gap-2.5 text-xs sm:text-sm text-brand-slate cursor-pointer">
                        <input
                          type="radio"
                          name="experienceMode"
                          checked={experienceMode === "full"}
                          onChange={() => onChangeExperienceMode("full")}
                          className="accent-brand-emerald"
                        />
                        <span>Full Edit (All experiences with longer processing time)</span>
                      </label>
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {/* Skill Placement & Export Preferences */}
          <div className="pt-2 border-t border-slate-100 space-y-3">
            <p className="text-xs font-bold text-brand-muted uppercase tracking-wider">
              Where to place added skills
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <label
                className={`flex items-start gap-2.5 p-3 rounded-xl border cursor-pointer transition text-xs ${
                  skillPlacement === "inline"
                    ? "border-brand-indigo bg-indigo-50/40"
                    : "border-slate-200/80 bg-slate-50/60"
                }`}
              >
                <input
                  type="radio"
                  name="skillPlacement"
                  checked={skillPlacement === "inline"}
                  onChange={() => onChangeSkillPlacement("inline")}
                  className="mt-0.5 accent-brand-indigo"
                />
                <div>
                  <p className="font-semibold text-brand-slate">Append Inline</p>
                  <p className="text-[11px] text-brand-muted">
                    Adds into existing Skills line.
                  </p>
                </div>
              </label>

              <label
                className={`flex items-start gap-2.5 p-3 rounded-xl border cursor-pointer transition text-xs ${
                  skillPlacement === "separate"
                    ? "border-brand-indigo bg-indigo-50/40"
                    : "border-slate-200/80 bg-slate-50/60"
                }`}
              >
                <input
                  type="radio"
                  name="skillPlacement"
                  checked={skillPlacement === "separate"}
                  onChange={() => onChangeSkillPlacement("separate")}
                  className="mt-0.5 accent-brand-indigo"
                />
                <div>
                  <p className="font-semibold text-brand-slate">Target Role Line</p>
                  <p className="text-[11px] text-brand-muted">
                    Adds &ldquo;Target Role Skills:&rdquo; row.
                  </p>
                </div>
              </label>
            </div>

            <div className="space-y-2 pt-1">
              <label className="flex items-center justify-between text-xs font-medium text-brand-slate cursor-pointer">
                <span>Keep 1-page compact spacing</span>
                <input
                  type="checkbox"
                  checked={keepOnePage}
                  onChange={(e) => onChangeKeepOnePage(e.target.checked)}
                  className="accent-brand-indigo w-4 h-4"
                />
              </label>
              <label className="flex items-center justify-between text-xs font-medium text-brand-slate cursor-pointer">
                <span>Highlight newly added skills in preview</span>
                <input
                  type="checkbox"
                  checked={highlightAdditions}
                  onChange={(e) => onChangeHighlightAdditions(e.target.checked)}
                  className="accent-brand-indigo w-4 h-4"
                />
              </label>
            </div>
          </div>

          {/* Live Ongoing Changes Preview */}
          <div className="p-3.5 rounded-xl bg-emerald-50/70 border border-emerald-200/80 space-y-1">
            <p className="text-[11px] font-bold uppercase tracking-wider text-emerald-800">
              Live Ongoing Change Preview
            </p>
            {confirmedSkills.length > 0 ? (
              <p className="text-xs text-emerald-950 leading-relaxed">
                <strong>
                  {skillPlacement === "inline" ? "Appending inline:" : "Target Role Skills:"}
                </strong>{" "}
                {confirmedSkills.join(", ")}
              </p>
            ) : (
              <p className="text-xs text-emerald-800/80">
                Select unmatched skills on the right to see them queued live here.
              </p>
            )}
          </div>
        </div>

        {/* Right Panel: 2. Matched Skills & Unmatched ATS Job Keywords */}
        <div className="bg-white rounded-2xl border border-slate-200/90 shadow-saas p-6 space-y-5">
          <div className="flex items-center justify-between gap-3 border-b border-slate-100 pb-3">
            <h2 className="text-base font-bold text-brand-slate tabular-nums">
              2. Add missing ATS job keywords ({confirmedSkills.length}/{allMissing.length})
            </h2>
            {allMissing.length > 0 && (
              <button
                type="button"
                onClick={allSelected ? onClearAllSkills : onSelectAllSkills}
                className="text-xs sm:text-sm font-semibold text-brand-indigo underline underline-offset-2 cursor-pointer"
              >
                {allSelected ? "Clear all" : "Select all"}
              </button>
            )}
          </div>

          {/* Matched Skills Block */}
          <div className="p-3.5 rounded-xl bg-emerald-50/60 border border-emerald-200/80 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-emerald-800 inline-flex items-center gap-1.5">
                <CheckCircle2 className="w-4 h-4 text-brand-emerald" />
                Matched Skills ({matchedSkills.length})
              </h3>
              <span className="text-[11px] font-semibold text-emerald-700">
                Already in your resume
              </span>
            </div>
            {matchedSkills.length > 0 ? (
              <div className="flex flex-wrap gap-1.5">
                {matchedSkills.map((skill) => (
                  <span
                    key={`matched-${skill}`}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-emerald-200 text-emerald-800 text-xs font-semibold"
                  >
                    <Check className="w-3 h-3 text-brand-emerald stroke-[3]" />
                    {skill}
                  </span>
                ))}
              </div>
            ) : (
              <p className="text-xs text-emerald-900/75">
                No direct keyword overlap detected yet — select matching skills below to align your resume.
              </p>
            )}
          </div>

          {/* Unmatched / Missing Skills Header */}
          <div className="flex items-center justify-between gap-2 pt-1">
            <span className="text-xs font-bold uppercase tracking-wider text-brand-muted">
              Unmatched Job Skills ({allMissing.length})
            </span>
            <span className="text-[11px] text-amber-800 bg-amber-50 border border-amber-200 px-2 py-0.5 rounded-full font-medium">
              Confirm only skills you genuinely have
            </span>
          </div>

          <KeywordCategoryBlock
            title="Functional Skills"
            skills={functionalSkills}
            confirmedSkills={confirmedSkills}
            onToggleSkill={onToggleSkill}
            adding={addingFunctional}
            setAdding={setAddingFunctional}
            inputValue={functionalInput}
            setInputValue={setFunctionalInput}
            onSubmitCustom={() =>
              submitCustomSkill(functionalInput, () => {
                setFunctionalInput("");
                setAddingFunctional(false);
              })
            }
            tooltip="Add functional or domain keywords you possess (comma-separated supported)."
          />

          <KeywordCategoryBlock
            title="Tools"
            skills={toolSkills}
            confirmedSkills={confirmedSkills}
            onToggleSkill={onToggleSkill}
            adding={addingTools}
            setAdding={setAddingTools}
            inputValue={toolsInput}
            setInputValue={setToolsInput}
            onSubmitCustom={() =>
              submitCustomSkill(toolsInput, () => {
                setToolsInput("");
                setAddingTools(false);
              })
            }
            tooltip="Add tools, languages, frameworks, or cloud technologies."
          />

          <KeywordCategoryBlock
            title="Certifications"
            skills={certificationSkills}
            confirmedSkills={confirmedSkills}
            onToggleSkill={onToggleSkill}
            adding={addingCert}
            setAdding={setAddingCert}
            inputValue={certInput}
            setInputValue={setCertInput}
            onSubmitCustom={() =>
              submitCustomSkill(certInput, () => {
                setCertInput("");
                setAddingCert(false);
              })
            }
            tooltip="Add relevant certifications or clearances required by this role."
          />
        </div>
      </div>

      {/* Bottom Navigation */}
      <div className="flex items-center justify-center gap-3 pt-1">
        <button
          type="button"
          onClick={onBack}
          className="w-10 h-10 rounded-xl bg-emerald-50 hover:bg-emerald-100 border border-emerald-200 text-emerald-900 inline-flex items-center justify-center transition cursor-pointer shadow-2xs"
          aria-label="Back to See Your Difference"
        >
          <ArrowLeft className="w-4 h-4" />
        </button>
        <button
          type="button"
          onClick={onGenerate}
          className="inline-flex items-center gap-2 px-7 py-3 rounded-xl bg-brand-emerald hover:bg-emerald-600 disabled:opacity-50 text-white font-semibold text-sm shadow-sm shadow-emerald-500/25 transition cursor-pointer"
        >
          <Sparkles className="w-4 h-4" />
          {confirmedSkills.length > 0
            ? `Generate My New Resume · Add ${confirmedSkills.length} Skill${confirmedSkills.length === 1 ? "" : "s"}`
            : "Generate My New Resume"}
        </button>
      </div>
    </div>
  );
}
