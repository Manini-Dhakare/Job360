"use client";

import React from "react";
import { Plus, Trash2 } from "lucide-react";
import { GeneratedResumeContent } from "./types";

export function ResumeEditPanel({
  data,
  onChange,
}: {
  data: GeneratedResumeContent;
  onChange: (next: GeneratedResumeContent) => void;
}) {
  const updatePersonal = (key: keyof GeneratedResumeContent["personal"], value: string) => {
    onChange({ ...data, personal: { ...data.personal, [key]: value } });
  };

  return (
    <div className="bg-white rounded-2xl border border-slate-200/90 p-5 space-y-6 max-h-[82vh] overflow-y-auto shadow-sm">
      <div>
        <h3 className="text-sm font-extrabold text-slate-900">Edit Generated Resume</h3>
        <p className="text-xs text-slate-500 mt-0.5">
          All edits update the preview live. Click &ldquo;Save Changes&rdquo; before downloading PDF.
        </p>
      </div>

      {/* Contact & Summary */}
      <div className="space-y-3 border-t border-slate-100 pt-4">
        <p className="text-xs font-bold uppercase tracking-wider text-brand-indigo">
          Header & Summary
        </p>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
          <input
            type="text"
            value={data.personal.full_name}
            onChange={(e) => updatePersonal("full_name", e.target.value)}
            placeholder="Full Name"
            className="px-3 py-2 rounded-lg border border-slate-200 text-xs"
          />
          <input
            type="text"
            value={data.personal.target_role}
            onChange={(e) => updatePersonal("target_role", e.target.value)}
            placeholder="Target Role"
            className="px-3 py-2 rounded-lg border border-slate-200 text-xs"
          />
          <input
            type="text"
            value={data.personal.email}
            onChange={(e) => updatePersonal("email", e.target.value)}
            placeholder="Email"
            className="px-3 py-2 rounded-lg border border-slate-200 text-xs"
          />
          <input
            type="text"
            value={data.personal.phone}
            onChange={(e) => updatePersonal("phone", e.target.value)}
            placeholder="Phone"
            className="px-3 py-2 rounded-lg border border-slate-200 text-xs"
          />
          <input
            type="text"
            value={data.personal.location}
            onChange={(e) => updatePersonal("location", e.target.value)}
            placeholder="Location"
            className="px-3 py-2 rounded-lg border border-slate-200 text-xs"
          />
          <input
            type="text"
            value={data.personal.linkedin_url}
            onChange={(e) => updatePersonal("linkedin_url", e.target.value)}
            placeholder="LinkedIn URL"
            className="px-3 py-2 rounded-lg border border-slate-200 text-xs"
          />
        </div>
        <textarea
          rows={3}
          value={data.summary}
          onChange={(e) => onChange({ ...data, summary: e.target.value })}
          placeholder="Executive Summary"
          className="w-full px-3 py-2 rounded-lg border border-slate-200 text-xs leading-relaxed"
        />
      </div>

      {/* Skill Groups */}
      <div className="space-y-3 border-t border-slate-100 pt-4">
        <div className="flex items-center justify-between">
          <p className="text-xs font-bold uppercase tracking-wider text-brand-indigo">Skills</p>
          <button
            type="button"
            onClick={() =>
              onChange({
                ...data,
                skill_groups: [...data.skill_groups, { category: "Skills", items: [] }],
              })
            }
            className="text-xs font-semibold text-brand-indigo inline-flex items-center gap-1 cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" /> Group
          </button>
        </div>
        {data.skill_groups.map((grp, gIdx) => (
          <div key={gIdx} className="p-3 rounded-xl bg-slate-50 border border-slate-200/80 space-y-2">
            <div className="flex items-center gap-2">
              <input
                type="text"
                value={grp.category}
                onChange={(e) => {
                  const next = [...data.skill_groups];
                  next[gIdx] = { ...grp, category: e.target.value };
                  onChange({ ...data, skill_groups: next });
                }}
                placeholder="Category"
                className="flex-1 px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-semibold"
              />
              <button
                type="button"
                onClick={() =>
                  onChange({
                    ...data,
                    skill_groups: data.skill_groups.filter((_, i) => i !== gIdx),
                  })
                }
                className="text-slate-400 hover:text-rose-600 cursor-pointer"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
            <input
              type="text"
              value={grp.items.join(", ")}
              onChange={(e) => {
                const next = [...data.skill_groups];
                next[gIdx] = {
                  ...grp,
                  items: e.target.value.split(",").map((s) => s.trim()).filter(Boolean),
                };
                onChange({ ...data, skill_groups: next });
              }}
              placeholder="Comma-separated skills"
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs"
            />
          </div>
        ))}
      </div>

      {/* Experience Bullets */}
      {data.experience.length > 0 && (
        <div className="space-y-3 border-t border-slate-100 pt-4">
          <p className="text-xs font-bold uppercase tracking-wider text-brand-indigo">
            Experience
          </p>
          {data.experience.map((ex, idx) => (
            <div key={idx} className="p-3 rounded-xl bg-slate-50 border border-slate-200/80 space-y-2">
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="text"
                  value={ex.role}
                  onChange={(e) => {
                    const next = [...data.experience];
                    next[idx] = { ...ex, role: e.target.value };
                    onChange({ ...data, experience: next });
                  }}
                  placeholder="Role"
                  className="px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-semibold"
                />
                <input
                  type="text"
                  value={ex.company}
                  onChange={(e) => {
                    const next = [...data.experience];
                    next[idx] = { ...ex, company: e.target.value };
                    onChange({ ...data, experience: next });
                  }}
                  placeholder="Company"
                  className="px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs"
                />
              </div>
              <textarea
                rows={4}
                value={ex.bullets.join("\n")}
                onChange={(e) => {
                  const next = [...data.experience];
                  next[idx] = {
                    ...ex,
                    bullets: e.target.value.split("\n").map((s) => s.trim()).filter(Boolean),
                  };
                  onChange({ ...data, experience: next });
                }}
                placeholder="One bullet point per line"
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs leading-relaxed"
              />
            </div>
          ))}
        </div>
      )}

      {/* Internships Bullets */}
      {data.internships.length > 0 && (
        <div className="space-y-3 border-t border-slate-100 pt-4">
          <p className="text-xs font-bold uppercase tracking-wider text-brand-indigo">
            Internships
          </p>
          {data.internships.map((it, idx) => (
            <div key={idx} className="p-3 rounded-xl bg-slate-50 border border-slate-200/80 space-y-2">
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="text"
                  value={it.role}
                  onChange={(e) => {
                    const next = [...data.internships];
                    next[idx] = { ...it, role: e.target.value };
                    onChange({ ...data, internships: next });
                  }}
                  placeholder="Intern Role"
                  className="px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-semibold"
                />
                <input
                  type="text"
                  value={it.company}
                  onChange={(e) => {
                    const next = [...data.internships];
                    next[idx] = { ...it, company: e.target.value };
                    onChange({ ...data, internships: next });
                  }}
                  placeholder="Company"
                  className="px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs"
                />
              </div>
              <textarea
                rows={3}
                value={it.bullets.join("\n")}
                onChange={(e) => {
                  const next = [...data.internships];
                  next[idx] = {
                    ...it,
                    bullets: e.target.value.split("\n").map((s) => s.trim()).filter(Boolean),
                  };
                  onChange({ ...data, internships: next });
                }}
                placeholder="One bullet point per line"
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs leading-relaxed"
              />
            </div>
          ))}
        </div>
      )}

      {/* Projects Bullets */}
      {data.projects.length > 0 && (
        <div className="space-y-3 border-t border-slate-100 pt-4">
          <p className="text-xs font-bold uppercase tracking-wider text-brand-indigo">
            Projects
          </p>
          {data.projects.map((pr, idx) => (
            <div key={idx} className="p-3 rounded-xl bg-slate-50 border border-slate-200/80 space-y-2">
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="text"
                  value={pr.name}
                  onChange={(e) => {
                    const next = [...data.projects];
                    next[idx] = { ...pr, name: e.target.value };
                    onChange({ ...data, projects: next });
                  }}
                  placeholder="Project Name"
                  className="px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-semibold"
                />
                <input
                  type="text"
                  value={pr.tech_stack}
                  onChange={(e) => {
                    const next = [...data.projects];
                    next[idx] = { ...pr, tech_stack: e.target.value };
                    onChange({ ...data, projects: next });
                  }}
                  placeholder="Tech Stack"
                  className="px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs"
                />
              </div>
              <textarea
                rows={3}
                value={pr.bullets.join("\n")}
                onChange={(e) => {
                  const next = [...data.projects];
                  next[idx] = {
                    ...pr,
                    bullets: e.target.value.split("\n").map((s) => s.trim()).filter(Boolean),
                  };
                  onChange({ ...data, projects: next });
                }}
                placeholder="One bullet point per line"
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs leading-relaxed"
              />
            </div>
          ))}
        </div>
      )}

      {/* Education */}
      {data.education.length > 0 && (
        <div className="space-y-3 border-t border-slate-100 pt-4">
          <p className="text-xs font-bold uppercase tracking-wider text-brand-indigo">
            Education
          </p>
          {data.education.map((ed, idx) => (
            <div key={idx} className="p-3 rounded-xl bg-slate-50 border border-slate-200/80 grid grid-cols-2 gap-2">
              <input
                type="text"
                value={ed.institution}
                onChange={(e) => {
                  const next = [...data.education];
                  next[idx] = { ...ed, institution: e.target.value };
                  onChange({ ...data, education: next });
                }}
                placeholder="Institution"
                className="col-span-2 px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-semibold"
              />
              <input
                type="text"
                value={ed.degree}
                onChange={(e) => {
                  const next = [...data.education];
                  next[idx] = { ...ed, degree: e.target.value };
                  onChange({ ...data, education: next });
                }}
                placeholder="Degree"
                className="px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs"
              />
              <input
                type="text"
                value={ed.score}
                onChange={(e) => {
                  const next = [...data.education];
                  next[idx] = { ...ed, score: e.target.value };
                  onChange({ ...data, education: next });
                }}
                placeholder="CGPA / Score"
                className="px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs"
              />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
