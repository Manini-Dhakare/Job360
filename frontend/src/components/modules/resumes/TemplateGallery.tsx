"use client";

import React from "react";
import { ArrowLeft, Check, ShieldCheck, Sparkles } from "lucide-react";
import { RESUME_TEMPLATES, ResumeTemplateMeta, TemplateId } from "./types";

function TemplateThumbnail({ id }: { id: TemplateId }) {
  if (id === "sidebar-pro") {
    return (
      <div className="w-full h-56 bg-white rounded-xl border border-slate-200 p-3 flex flex-col gap-2 overflow-hidden select-none shadow-2xs">
        <div className="border-b-2 border-indigo-900 pb-1.5">
          <div className="h-2.5 w-28 bg-slate-900 rounded-xs" />
          <div className="h-1.5 w-20 bg-indigo-700 rounded-xs mt-1" />
        </div>
        <div className="flex-1 grid grid-cols-12 gap-2">
          <div className="col-span-4 bg-slate-50 border-r border-slate-200 p-1.5 space-y-2 rounded-l-md">
            <div className="space-y-1">
              <div className="h-1 w-10 bg-indigo-900 rounded-xs" />
              <div className="h-1 w-full bg-slate-300 rounded-xs" />
              <div className="h-1 w-4/5 bg-slate-300 rounded-xs" />
            </div>
            <div className="space-y-1 pt-1">
              <div className="h-1 w-8 bg-indigo-900 rounded-xs" />
              <div className="flex flex-wrap gap-1">
                <span className="h-1.5 w-6 bg-indigo-200 rounded-xs" />
                <span className="h-1.5 w-7 bg-indigo-200 rounded-xs" />
                <span className="h-1.5 w-5 bg-indigo-200 rounded-xs" />
              </div>
            </div>
            <div className="space-y-1 pt-1">
              <div className="h-1 w-11 bg-indigo-900 rounded-xs" />
              <div className="h-1 w-full bg-slate-300 rounded-xs" />
              <div className="h-1 w-3/4 bg-slate-200 rounded-xs" />
            </div>
          </div>
          <div className="col-span-8 space-y-2 pt-0.5">
            <div className="space-y-1">
              <div className="h-1 w-14 bg-indigo-900 rounded-xs" />
              <div className="h-1 w-full bg-slate-200 rounded-xs" />
              <div className="h-1 w-11/12 bg-slate-200 rounded-xs" />
            </div>
            <div className="space-y-1">
              <div className="h-1 w-16 bg-indigo-900 rounded-xs" />
              <div className="flex justify-between">
                <div className="h-1.5 w-20 bg-slate-800 rounded-xs" />
                <div className="h-1 w-8 bg-slate-400 rounded-xs" />
              </div>
              <div className="h-1 w-full bg-slate-200 rounded-xs" />
              <div className="h-1 w-10/12 bg-slate-200 rounded-xs" />
            </div>
            <div className="space-y-1">
              <div className="h-1 w-14 bg-indigo-900 rounded-xs" />
              <div className="h-1 w-full bg-slate-200 rounded-xs" />
              <div className="h-1 w-4/5 bg-slate-200 rounded-xs" />
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (id === "modern-slate") {
    return (
      <div className="w-full h-56 bg-white rounded-xl border border-slate-200 p-3.5 space-y-2.5 overflow-hidden select-none shadow-2xs">
        <div className="border-l-4 border-brand-indigo pl-2.5 space-y-1">
          <div className="h-3 w-32 bg-slate-900 rounded-xs" />
          <div className="h-1.5 w-24 bg-brand-indigo rounded-xs" />
          <div className="h-1 w-40 bg-slate-400 rounded-xs" />
        </div>
        <div className="space-y-1">
          <div className="h-1 w-14 bg-brand-indigo rounded-xs" />
          <div className="h-px w-full bg-indigo-200" />
          <div className="h-1 w-full bg-slate-200 rounded-xs" />
          <div className="h-1 w-5/6 bg-slate-200 rounded-xs" />
        </div>
        <div className="space-y-1">
          <div className="h-1 w-20 bg-brand-indigo rounded-xs" />
          <div className="h-px w-full bg-indigo-200" />
          <div className="flex justify-between">
            <div className="h-1.5 w-24 bg-slate-800 rounded-xs" />
            <div className="h-1 w-10 bg-slate-400 rounded-xs" />
          </div>
          <div className="h-1 w-full bg-slate-200 rounded-xs" />
          <div className="h-1 w-11/12 bg-slate-200 rounded-xs" />
        </div>
        <div className="space-y-1">
          <div className="h-1 w-12 bg-brand-indigo rounded-xs" />
          <div className="h-px w-full bg-indigo-200" />
          <div className="flex flex-wrap gap-1 pt-0.5">
            <span className="h-2 w-10 bg-indigo-50 border border-indigo-200 rounded-xs" />
            <span className="h-2 w-12 bg-indigo-50 border border-indigo-200 rounded-xs" />
            <span className="h-2 w-9 bg-indigo-50 border border-indigo-200 rounded-xs" />
            <span className="h-2 w-11 bg-indigo-50 border border-indigo-200 rounded-xs" />
          </div>
        </div>
      </div>
    );
  }

  if (id === "consulting-clean") {
    return (
      <div className="w-full h-56 bg-white rounded-xl border border-slate-200 p-3.5 space-y-2.5 overflow-hidden select-none shadow-2xs">
        <div className="border-t-4 border-blue-700 pt-2 space-y-1">
          <div className="h-3 w-28 bg-slate-900 rounded-xs" />
          <div className="h-1.5 w-20 bg-blue-700 rounded-xs" />
          <div className="h-1 w-40 bg-slate-400 rounded-xs" />
        </div>
        <div className="bg-slate-50 border border-blue-100 rounded-md p-2 space-y-1">
          <div className="h-1 w-full bg-slate-300 rounded-xs" />
          <div className="h-1 w-10/12 bg-slate-300 rounded-xs" />
        </div>
        <div className="space-y-1.5">
          <div className="border-l-2 border-blue-700 pl-1.5 h-1.5 w-20 bg-slate-800 rounded-xs" />
          <div className="flex justify-between">
            <div className="h-1.5 w-24 bg-slate-700 rounded-xs" />
            <div className="h-1 w-10 bg-slate-400 rounded-xs" />
          </div>
          <div className="h-1 w-full bg-slate-200 rounded-xs" />
          <div className="h-1 w-4/5 bg-slate-200 rounded-xs" />
        </div>
        <div className="space-y-1.5">
          <div className="border-l-2 border-blue-700 pl-1.5 h-1.5 w-16 bg-slate-800 rounded-xs" />
          <div className="h-1 w-full bg-slate-200 rounded-xs" />
          <div className="h-1 w-5/6 bg-slate-200 rounded-xs" />
        </div>
      </div>
    );
  }

  if (id === "faang-engineering") {
    return (
      <div className="w-full h-56 bg-white rounded-xl border border-slate-200 p-3 space-y-2 overflow-hidden select-none shadow-2xs">
        <div className="text-center space-y-1">
          <div className="h-2.5 w-28 bg-slate-950 rounded-xs mx-auto" />
          <div className="h-1 w-44 bg-slate-400 rounded-xs mx-auto" />
        </div>
        {["EDUCATION", "EXPERIENCE", "PROJECTS", "SKILLS"].map((sec) => (
          <div key={sec} className="space-y-1">
            <div className="text-[7px] font-extrabold tracking-wider text-slate-900 border-b border-slate-900 pb-0.5">
              {sec}
            </div>
            <div className="flex justify-between">
              <div className="h-1 w-24 bg-slate-700 rounded-xs" />
              <div className="h-1 w-8 bg-slate-400 rounded-xs" />
            </div>
            <div className="h-1 w-full bg-slate-200 rounded-xs" />
            <div className="h-1 w-11/12 bg-slate-200 rounded-xs" />
          </div>
        ))}
      </div>
    );
  }

  // executive-classic default
  return (
    <div className="w-full h-56 bg-white rounded-xl border border-slate-200 p-3.5 space-y-2.5 overflow-hidden select-none shadow-2xs font-serif">
      <div className="text-center border-b-2 border-slate-800 pb-1.5 space-y-1">
        <div className="h-2.5 w-32 bg-slate-900 rounded-xs mx-auto" />
        <div className="h-1 w-24 bg-slate-500 rounded-xs mx-auto" />
        <div className="h-1 w-40 bg-slate-400 rounded-xs mx-auto" />
      </div>
      {["SUMMARY", "EXPERIENCE", "EDUCATION"].map((sec) => (
        <div key={sec} className="space-y-1">
          <div className="text-[7px] font-bold tracking-widest text-slate-900 border-b-2 border-double border-slate-700 pb-0.5">
            {sec}
          </div>
          <div className="flex justify-between">
            <div className="h-1.5 w-28 bg-slate-700 rounded-xs" />
            <div className="h-1 w-10 bg-slate-400 rounded-xs" />
          </div>
          <div className="h-1 w-full bg-slate-200 rounded-xs" />
          <div className="h-1 w-5/6 bg-slate-200 rounded-xs" />
        </div>
      ))}
    </div>
  );
}

export function TemplateGallery({
  selectedTemplate,
  onSelect,
  onBack,
}: {
  selectedTemplate: TemplateId;
  onSelect: (template: ResumeTemplateMeta) => void;
  onBack: () => void;
}) {
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <button
            type="button"
            onClick={onBack}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-500 hover:text-brand-indigo mb-2 cursor-pointer"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            Back
          </button>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-extrabold text-brand-slate tracking-tight">
              Choose Your ATS-Friendly Resume Template
            </h1>
            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs font-semibold">
              <ShieldCheck className="w-3.5 h-3.5" />
              ATS Verified
            </span>
          </div>
          <p className="text-sm text-brand-muted mt-1">
            Select any design below — our AI will craft tailored executive content formatted cleanly to A4 PDF.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
        {RESUME_TEMPLATES.map((tpl) => {
          const isCurrent = selectedTemplate === tpl.id;
          return (
            <div
              key={tpl.id}
              onClick={() => onSelect(tpl)}
              className={`group rounded-2xl border p-4 bg-white transition-all cursor-pointer flex flex-col justify-between gap-4 ${
                isCurrent
                  ? "border-brand-indigo ring-2 ring-brand-indigo/15 shadow-lg"
                  : "border-slate-200/90 hover:border-brand-indigo/60 hover:shadow-md shadow-2xs"
              }`}
            >
              <div className="space-y-3.5">
                <div className="relative rounded-xl bg-slate-100/80 p-2.5 group-hover:bg-indigo-50/60 transition-colors">
                  <TemplateThumbnail id={tpl.id} />
                  {isCurrent && (
                    <span className="absolute top-4 right-4 w-6 h-6 rounded-full bg-brand-indigo text-white flex items-center justify-center shadow-sm">
                      <Check className="w-3.5 h-3.5" />
                    </span>
                  )}
                </div>

                <div>
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-base font-extrabold text-slate-900">
                      {tpl.name}
                    </h3>
                    <span
                      className="w-3 h-3 rounded-full shrink-0"
                      style={{ backgroundColor: tpl.accent }}
                    />
                  </div>
                  <p className="text-xs text-slate-600 mt-1 leading-relaxed">
                    {tpl.tagline}
                  </p>
                  <p className="text-[11px] font-medium text-brand-indigo mt-2">
                    Best for: {tpl.best_for}
                  </p>
                </div>
              </div>

              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  onSelect(tpl);
                }}
                className="w-full py-2.5 rounded-xl bg-brand-indigo hover:bg-indigo-700 text-white text-xs font-bold inline-flex items-center justify-center gap-1.5 transition cursor-pointer shadow-xs"
              >
                <Sparkles className="w-3.5 h-3.5" />
                Use This Template
              </button>
            </div>
          );
        })}
      </div>
    </div>
  );
}
