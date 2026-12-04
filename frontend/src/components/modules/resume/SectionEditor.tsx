"use client";

import React, { useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Plus,
  Save,
  Trash2,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { DEFAULT_SECTION_ORDER } from "@/lib/resume-api";
import type { ResumeSectionKey, ResumeSections } from "@/types/resume";

interface SectionEditorProps {
  sections: ResumeSections;
  onChange: (next: ResumeSections) => void;
  onSave: () => void;
  saving: boolean;
  saveSuccess: boolean;
  isDirty?: boolean;
  isMockMode?: boolean;
  saveError?: string | null;
  isPaymentRequired?: boolean;
}

const SECTION_LABELS: Record<ResumeSectionKey, string> = {
  summary: "Professional Summary",
  skills: "Skills",
  experience: "Experience",
  education: "Education",
  projects: "Projects",
  certifications: "Certifications",
};

const OPTIONAL_SECTIONS: ResumeSectionKey[] = [
  "summary",
  "projects",
  "certifications",
];

function moveItem<T>(items: T[], fromIndex: number, toIndex: number): T[] {
  if (
    fromIndex < 0 ||
    toIndex < 0 ||
    fromIndex >= items.length ||
    toIndex >= items.length ||
    fromIndex === toIndex
  ) {
    return items;
  }
  const next = [...items];
  const [moved] = next.splice(fromIndex, 1);
  next.splice(toIndex, 0, moved);
  return next;
}

function useStableArrayKeys(length: number, prefix: string) {
  const counterRef = useRef(0);
  const keysRef = useRef<string[]>([]);

  while (keysRef.current.length < length) {
    counterRef.current += 1;
    keysRef.current.push(`${prefix}-${counterRef.current}`);
  }
  if (keysRef.current.length > length) {
    keysRef.current = keysRef.current.slice(0, length);
  }

  const removeAt = (index: number) => {
    keysRef.current.splice(index, 1);
  };

  const moveKey = (from: number, to: number) => {
    keysRef.current = moveItem(keysRef.current, from, to);
  };

  return { keys: keysRef.current, removeAt, moveKey };
}

export function SectionEditor({
  sections,
  onChange,
  onSave,
  saving,
  saveSuccess,
  isDirty = false,
  isMockMode = false,
  saveError,
  isPaymentRequired,
}: SectionEditorProps) {
  const [newSkill, setNewSkill] = useState("");
  const [newEdu, setNewEdu] = useState("");
  const [newLink, setNewLink] = useState("");
  const [newProject, setNewProject] = useState("");
  const [newCertification, setNewCertification] = useState("");

  const links = sections.contact.links || [];
  const projects = sections.projects || [];
  const certifications = sections.certifications || [];
  const sectionOrder =
    sections.section_order && sections.section_order.length > 0
      ? sections.section_order
      : DEFAULT_SECTION_ORDER;

  const linkKeys = useStableArrayKeys(links.length, "link");
  const projectKeys = useStableArrayKeys(projects.length, "proj");
  const certKeys = useStableArrayKeys(certifications.length, "cert");

  const emailValue = sections.contact.email || "";
  const emailInvalid =
    emailValue.trim().length > 0 &&
    !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(emailValue.trim());

  const missingOptionalSections = OPTIONAL_SECTIONS.filter(
    (key) => !sectionOrder.includes(key)
  );

  const moveSection = (index: number, delta: -1 | 1) => {
    onChange({
      ...sections,
      section_order: moveItem(sectionOrder, index, index + delta),
    });
  };

  const removeSection = (key: ResumeSectionKey) => {
    const nextOrder = sectionOrder.filter((k) => k !== key);
    if (key === "summary") {
      onChange({ ...sections, summary: "", section_order: nextOrder });
    } else if (key === "projects") {
      onChange({ ...sections, projects: [], section_order: nextOrder });
    } else if (key === "certifications") {
      onChange({ ...sections, certifications: [], section_order: nextOrder });
    } else {
      onChange({ ...sections, section_order: nextOrder });
    }
  };

  const addSection = (key: ResumeSectionKey) => {
    if (sectionOrder.includes(key)) return;
    onChange({
      ...sections,
      section_order: [...sectionOrder, key],
    });
  };

  const updateContact = (field: "email" | "phone", value: string) => {
    onChange({
      ...sections,
      contact: {
        ...sections.contact,
        [field]: value,
      },
    });
  };

  const updateLink = (index: number, value: string) => {
    onChange({
      ...sections,
      contact: {
        ...sections.contact,
        links: links.map((link, i) => (i === index ? value : link)),
      },
    });
  };

  const handleAddLink = () => {
    const trimmed = newLink.trim();
    if (!trimmed) return;
    onChange({
      ...sections,
      contact: {
        ...sections.contact,
        links: [...links, trimmed],
      },
    });
    setNewLink("");
  };

  const removeLink = (index: number) => {
    linkKeys.removeAt(index);
    onChange({
      ...sections,
      contact: {
        ...sections.contact,
        links: links.filter((_, i) => i !== index),
      },
    });
  };

  const moveLink = (index: number, delta: -1 | 1) => {
    linkKeys.moveKey(index, index + delta);
    onChange({
      ...sections,
      contact: {
        ...sections.contact,
        links: moveItem(links, index, index + delta),
      },
    });
  };

  const updateSummary = (summary: string) => {
    onChange({ ...sections, summary });
  };

  const updateExpHeading = (expId: string, heading: string) => {
    onChange({
      ...sections,
      experience: sections.experience.map((exp) =>
        exp.id === expId ? { ...exp, heading } : exp
      ),
    });
  };

  const moveExperience = (index: number, delta: -1 | 1) => {
    onChange({
      ...sections,
      experience: moveItem(sections.experience, index, index + delta),
    });
  };

  const updateBullet = (expId: string, bulletId: string, text: string) => {
    onChange({
      ...sections,
      experience: sections.experience.map((exp) =>
        exp.id === expId
          ? {
              ...exp,
              bullets: exp.bullets.map((b) =>
                b.id === bulletId ? { ...b, text } : b
              ),
            }
          : exp
      ),
    });
  };

  const moveBullet = (expId: string, index: number, delta: -1 | 1) => {
    onChange({
      ...sections,
      experience: sections.experience.map((exp) =>
        exp.id === expId
          ? { ...exp, bullets: moveItem(exp.bullets, index, index + delta) }
          : exp
      ),
    });
  };

  const addBullet = (expId: string) => {
    const newId = `exp-b-${Date.now()}`;
    onChange({
      ...sections,
      experience: sections.experience.map((exp) =>
        exp.id === expId
          ? { ...exp, bullets: [...exp.bullets, { id: newId, text: "" }] }
          : exp
      ),
    });
  };

  const removeBullet = (expId: string, bulletId: string) => {
    onChange({
      ...sections,
      experience: sections.experience.map((exp) =>
        exp.id === expId
          ? {
              ...exp,
              bullets: exp.bullets.filter((b) => b.id !== bulletId),
            }
          : exp
      ),
    });
  };

  const addExperience = () => {
    onChange({
      ...sections,
      experience: [
        ...sections.experience,
        {
          id: `exp-${Date.now()}`,
          heading: "Role Title — Company",
          bullets: [{ id: `exp-b-${Date.now()}`, text: "" }],
        },
      ],
    });
  };

  const removeExperience = (expId: string) => {
    onChange({
      ...sections,
      experience: sections.experience.filter((exp) => exp.id !== expId),
    });
  };

  const handleAddSkill = () => {
    const trimmed = newSkill.trim();
    if (!trimmed) return;
    if (
      sections.skills.some((s) => s.toLowerCase() === trimmed.toLowerCase())
    ) {
      setNewSkill("");
      return;
    }
    onChange({ ...sections, skills: [...sections.skills, trimmed] });
    setNewSkill("");
  };

  const removeSkill = (skill: string) => {
    onChange({
      ...sections,
      skills: sections.skills.filter((s) => s !== skill),
    });
  };

  const moveSkill = (index: number, delta: -1 | 1) => {
    onChange({
      ...sections,
      skills: moveItem(sections.skills, index, index + delta),
    });
  };

  const updateEducation = (eduId: string, text: string) => {
    onChange({
      ...sections,
      education: sections.education.map((ed) =>
        ed.id === eduId ? { ...ed, text } : ed
      ),
    });
  };

  const moveEducation = (index: number, delta: -1 | 1) => {
    onChange({
      ...sections,
      education: moveItem(sections.education, index, index + delta),
    });
  };

  const handleAddEducation = () => {
    const trimmed = newEdu.trim();
    if (!trimmed) return;
    onChange({
      ...sections,
      education: [
        ...sections.education,
        { id: `edu-${Date.now()}`, text: trimmed },
      ],
    });
    setNewEdu("");
  };

  const removeEducation = (eduId: string) => {
    onChange({
      ...sections,
      education: sections.education.filter((ed) => ed.id !== eduId),
    });
  };

  const updateProject = (index: number, value: string) => {
    onChange({
      ...sections,
      projects: projects.map((proj, i) => (i === index ? value : proj)),
    });
  };

  const handleAddProject = () => {
    const trimmed = newProject.trim();
    if (!trimmed) return;
    onChange({
      ...sections,
      projects: [...projects, trimmed],
    });
    setNewProject("");
  };

  const removeProject = (index: number) => {
    projectKeys.removeAt(index);
    onChange({
      ...sections,
      projects: projects.filter((_, i) => i !== index),
    });
  };

  const moveProject = (index: number, delta: -1 | 1) => {
    projectKeys.moveKey(index, index + delta);
    onChange({
      ...sections,
      projects: moveItem(projects, index, index + delta),
    });
  };

  const updateCertification = (index: number, value: string) => {
    onChange({
      ...sections,
      certifications: certifications.map((c, i) => (i === index ? value : c)),
    });
  };

  const handleAddCertification = () => {
    const trimmed = newCertification.trim();
    if (!trimmed) return;
    onChange({
      ...sections,
      certifications: [...certifications, trimmed],
    });
    setNewCertification("");
  };

  const removeCertification = (index: number) => {
    certKeys.removeAt(index);
    onChange({
      ...sections,
      certifications: certifications.filter((_, i) => i !== index),
    });
  };

  const moveCertification = (index: number, delta: -1 | 1) => {
    certKeys.moveKey(index, index + delta);
    onChange({
      ...sections,
      certifications: moveItem(certifications, index, index + delta),
    });
  };

  const renderSectionBody = (key: ResumeSectionKey) => {
    switch (key) {
      case "summary":
        return (
          <textarea
            id="resume-summary-input"
            rows={4}
            value={sections.summary}
            onChange={(e) => updateSummary(e.target.value)}
            aria-label="Professional Summary"
            placeholder="Write a concise 2-3 sentence summary highlighting your experience and core strengths..."
            className="w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-sm text-brand-slate focus:outline-none focus:ring-2 focus:ring-brand-indigo/30 focus:border-brand-indigo"
          />
        );

      case "experience":
        return (
          <div className="space-y-4">
            <div className="flex justify-end">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={addExperience}
              >
                <Plus className="w-3.5 h-3.5" />
                Add Role
              </Button>
            </div>
            {sections.experience.length === 0 ? (
              <p className="text-xs text-brand-muted">
                No experience roles added yet. Click &ldquo;Add Role&rdquo; to add one.
              </p>
            ) : (
              sections.experience.map((exp, idx) => (
                <div
                  key={exp.id}
                  className="p-4 rounded-2xl border border-slate-200/90 bg-slate-50/50 space-y-3"
                >
                  <div className="flex items-center gap-2">
                    <input
                      type="text"
                      value={exp.heading}
                      onChange={(e) => updateExpHeading(exp.id, e.target.value)}
                      aria-label={`Experience role ${idx + 1} heading`}
                      placeholder="Role Title — Company (Dates)"
                      className="flex-1 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-brand-slate focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
                    />
                    <button
                      type="button"
                      onClick={() => moveExperience(idx, -1)}
                      disabled={idx === 0}
                      aria-label={`Move experience role ${idx + 1} up`}
                      className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-200/70 disabled:opacity-30"
                    >
                      <ArrowUp className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => moveExperience(idx, 1)}
                      disabled={idx === sections.experience.length - 1}
                      aria-label={`Move experience role ${idx + 1} down`}
                      className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-200/70 disabled:opacity-30"
                    >
                      <ArrowDown className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => removeExperience(exp.id)}
                      aria-label={`Remove experience role ${idx + 1}`}
                      className="p-2 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>

                  <div className="space-y-2">
                    {exp.bullets.map((bullet, bIdx) => (
                      <div key={bullet.id} className="flex items-start gap-1.5">
                        <textarea
                          rows={2}
                          value={bullet.text}
                          onChange={(e) =>
                            updateBullet(exp.id, bullet.id, e.target.value)
                          }
                          aria-label={`Role ${idx + 1} bullet ${bIdx + 1}`}
                          placeholder="Describe an accomplishment with measurable impact..."
                          className="flex-1 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-brand-slate leading-relaxed focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
                        />
                        <div className="flex flex-col gap-0.5 mt-0.5">
                          <button
                            type="button"
                            onClick={() => moveBullet(exp.id, bIdx, -1)}
                            disabled={bIdx === 0}
                            aria-label={`Move bullet ${bIdx + 1} up`}
                            className="p-1 rounded text-slate-400 hover:text-brand-slate disabled:opacity-30"
                          >
                            <ArrowUp className="w-3 h-3" />
                          </button>
                          <button
                            type="button"
                            onClick={() => moveBullet(exp.id, bIdx, 1)}
                            disabled={bIdx === exp.bullets.length - 1}
                            aria-label={`Move bullet ${bIdx + 1} down`}
                            className="p-1 rounded text-slate-400 hover:text-brand-slate disabled:opacity-30"
                          >
                            <ArrowDown className="w-3 h-3" />
                          </button>
                        </div>
                        <button
                          type="button"
                          onClick={() => removeBullet(exp.id, bullet.id)}
                          aria-label={`Remove bullet ${bIdx + 1}`}
                          className="p-2 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition mt-0.5"
                        >
                          <X className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>

                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => addBullet(exp.id)}
                  >
                    <Plus className="w-3.5 h-3.5" />
                    Add Bullet
                  </Button>
                </div>
              ))
            )}
          </div>
        );

      case "skills":
        return (
          <div className="space-y-3">
            <div className="flex gap-2">
              <input
                id="add-skill-input"
                type="text"
                value={newSkill}
                onChange={(e) => setNewSkill(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    handleAddSkill();
                  }
                }}
                aria-label="Add skill"
                placeholder="Add a verified skill (e.g., PostgreSQL)"
                className="flex-1 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm text-brand-slate focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
              />
              <Button type="button" variant="outline" onClick={handleAddSkill}>
                <Plus className="w-4 h-4" />
                Add
              </Button>
            </div>

            <div className="flex flex-wrap gap-2">
              {sections.skills.map((skill, idx) => (
                <span
                  key={skill}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium bg-slate-100 text-brand-slate border border-slate-200/80"
                >
                  <button
                    type="button"
                    onClick={() => moveSkill(idx, -1)}
                    disabled={idx === 0}
                    aria-label={`Move skill ${skill} left`}
                    className="text-slate-400 hover:text-brand-slate disabled:opacity-25"
                  >
                    <ChevronLeft className="w-3 h-3" />
                  </button>
                  <span>{skill}</span>
                  <button
                    type="button"
                    onClick={() => moveSkill(idx, 1)}
                    disabled={idx === sections.skills.length - 1}
                    aria-label={`Move skill ${skill} right`}
                    className="text-slate-400 hover:text-brand-slate disabled:opacity-25"
                  >
                    <ChevronRight className="w-3 h-3" />
                  </button>
                  <button
                    type="button"
                    onClick={() => removeSkill(skill)}
                    aria-label={`Remove skill ${skill}`}
                    className="text-slate-400 hover:text-rose-600 transition ml-0.5"
                  >
                    <X className="w-3 h-3" />
                  </button>
                </span>
              ))}
            </div>
          </div>
        );

      case "education":
        return (
          <div className="space-y-2.5">
            <div className="space-y-2">
              {sections.education.map((ed, idx) => (
                <div key={ed.id} className="flex items-center gap-1.5">
                  <input
                    type="text"
                    value={ed.text}
                    onChange={(e) => updateEducation(ed.id, e.target.value)}
                    aria-label={`Education entry ${idx + 1}`}
                    className="flex-1 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm text-brand-slate focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
                  />
                  <button
                    type="button"
                    onClick={() => moveEducation(idx, -1)}
                    disabled={idx === 0}
                    aria-label={`Move education entry ${idx + 1} up`}
                    className="p-1.5 rounded-lg text-slate-400 hover:text-brand-slate disabled:opacity-30"
                  >
                    <ArrowUp className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => moveEducation(idx, 1)}
                    disabled={idx === sections.education.length - 1}
                    aria-label={`Move education entry ${idx + 1} down`}
                    className="p-1.5 rounded-lg text-slate-400 hover:text-brand-slate disabled:opacity-30"
                  >
                    <ArrowDown className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => removeEducation(ed.id)}
                    aria-label={`Remove education entry ${idx + 1}`}
                    className="p-2 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>
              ))}
            </div>

            <div className="flex gap-2">
              <input
                id="add-education-input"
                type="text"
                value={newEdu}
                onChange={(e) => setNewEdu(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    handleAddEducation();
                  }
                }}
                aria-label="Add education"
                placeholder="Add degree or institution..."
                className="flex-1 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm text-brand-slate focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
              />
              <Button
                type="button"
                variant="outline"
                onClick={handleAddEducation}
              >
                <Plus className="w-4 h-4" />
                Add
              </Button>
            </div>
          </div>
        );

      case "projects":
        return (
          <div className="space-y-2.5">
            <div className="space-y-2">
              {projects.map((project, idx) => (
                <div
                  key={projectKeys.keys[idx]}
                  className="flex items-center gap-1.5"
                >
                  <input
                    type="text"
                    value={project}
                    onChange={(e) => updateProject(idx, e.target.value)}
                    aria-label={`Project entry ${idx + 1}`}
                    className="flex-1 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm text-brand-slate focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
                  />
                  <button
                    type="button"
                    onClick={() => moveProject(idx, -1)}
                    disabled={idx === 0}
                    aria-label={`Move project ${idx + 1} up`}
                    className="p-1.5 rounded-lg text-slate-400 hover:text-brand-slate disabled:opacity-30"
                  >
                    <ArrowUp className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => moveProject(idx, 1)}
                    disabled={idx === projects.length - 1}
                    aria-label={`Move project ${idx + 1} down`}
                    className="p-1.5 rounded-lg text-slate-400 hover:text-brand-slate disabled:opacity-30"
                  >
                    <ArrowDown className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => removeProject(idx)}
                    aria-label={`Remove project entry ${idx + 1}`}
                    className="p-2 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>
              ))}
            </div>

            <div className="flex gap-2">
              <input
                id="add-project-input"
                type="text"
                value={newProject}
                onChange={(e) => setNewProject(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    handleAddProject();
                  }
                }}
                aria-label="Add project"
                placeholder="Add project title & impact..."
                className="flex-1 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm text-brand-slate focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
              />
              <Button
                type="button"
                variant="outline"
                onClick={handleAddProject}
              >
                <Plus className="w-4 h-4" />
                Add
              </Button>
            </div>
          </div>
        );

      case "certifications":
        return (
          <div className="space-y-2.5">
            <div className="space-y-2">
              {certifications.map((cert, idx) => (
                <div
                  key={certKeys.keys[idx]}
                  className="flex items-center gap-1.5"
                >
                  <input
                    type="text"
                    value={cert}
                    onChange={(e) => updateCertification(idx, e.target.value)}
                    aria-label={`Certification entry ${idx + 1}`}
                    className="flex-1 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm text-brand-slate focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
                  />
                  <button
                    type="button"
                    onClick={() => moveCertification(idx, -1)}
                    disabled={idx === 0}
                    aria-label={`Move certification ${idx + 1} up`}
                    className="p-1.5 rounded-lg text-slate-400 hover:text-brand-slate disabled:opacity-30"
                  >
                    <ArrowUp className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => moveCertification(idx, 1)}
                    disabled={idx === certifications.length - 1}
                    aria-label={`Move certification ${idx + 1} down`}
                    className="p-1.5 rounded-lg text-slate-400 hover:text-brand-slate disabled:opacity-30"
                  >
                    <ArrowDown className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => removeCertification(idx)}
                    aria-label={`Remove certification entry ${idx + 1}`}
                    className="p-2 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>
              ))}
            </div>

            <div className="flex gap-2">
              <input
                id="add-certification-input"
                type="text"
                value={newCertification}
                onChange={(e) => setNewCertification(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    handleAddCertification();
                  }
                }}
                aria-label="Add certification"
                placeholder="Add certification (e.g., AWS Solutions Architect)"
                className="flex-1 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm text-brand-slate focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
              />
              <Button
                type="button"
                variant="outline"
                onClick={handleAddCertification}
              >
                <Plus className="w-4 h-4" />
                Add
              </Button>
            </div>
          </div>
        );
    }
  };

  return (
    <div className="space-y-6">
      {isPaymentRequired && (
        <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-xs font-medium flex items-center justify-between gap-3">
          <span>Insufficient credits to save updates.</span>
          <Link
            href="/billing"
            className="font-bold text-brand-indigo underline underline-offset-2"
          >
            Go to Billing
          </Link>
        </div>
      )}

      {saveError && !isPaymentRequired && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs font-medium">
          {saveError}
        </div>
      )}

      {/* Contact Information (Always at top) */}
      <div className="p-4 rounded-2xl border border-slate-200/80 bg-white space-y-3">
        <h4 className="text-sm font-bold text-brand-slate">
          Contact Information
        </h4>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div className="space-y-1">
            <label
              htmlFor="resume-contact-email"
              className="block text-xs font-semibold text-brand-muted"
            >
              Email
            </label>
            <input
              id="resume-contact-email"
              type="email"
              value={emailValue}
              onChange={(e) => updateContact("email", e.target.value)}
              placeholder="you@example.com"
              className={`w-full rounded-xl border bg-white px-3.5 py-2 text-sm text-brand-slate focus:outline-none focus:ring-2 focus:ring-brand-indigo/30 ${
                emailInvalid ? "border-amber-400" : "border-slate-200"
              }`}
            />
            {emailInvalid && (
              <p className="text-[11px] text-amber-700">
                Enter a valid email address (e.g., name@domain.com).
              </p>
            )}
          </div>
          <div className="space-y-1">
            <label
              htmlFor="resume-contact-phone"
              className="block text-xs font-semibold text-brand-muted"
            >
              Phone
            </label>
            <input
              id="resume-contact-phone"
              type="tel"
              value={sections.contact.phone || ""}
              onChange={(e) => updateContact("phone", e.target.value)}
              placeholder="+1 (555) 000-0000"
              className="w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm text-brand-slate focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
            />
          </div>
        </div>

        <div className="space-y-2">
          <label
            htmlFor="add-link-input"
            className="block text-xs font-semibold text-brand-muted"
          >
            Links (LinkedIn, GitHub, Portfolio)
          </label>
          {links.map((link, idx) => (
            <div key={linkKeys.keys[idx]} className="flex items-center gap-1.5">
              <input
                type="url"
                value={link}
                onChange={(e) => updateLink(idx, e.target.value)}
                aria-label={`Contact link ${idx + 1}`}
                className="flex-1 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm text-brand-slate focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
              />
              <button
                type="button"
                onClick={() => moveLink(idx, -1)}
                disabled={idx === 0}
                aria-label={`Move contact link ${idx + 1} up`}
                className="p-1.5 rounded-lg text-slate-400 hover:text-brand-slate disabled:opacity-30"
              >
                <ArrowUp className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={() => moveLink(idx, 1)}
                disabled={idx === links.length - 1}
                aria-label={`Move contact link ${idx + 1} down`}
                className="p-1.5 rounded-lg text-slate-400 hover:text-brand-slate disabled:opacity-30"
              >
                <ArrowDown className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={() => removeLink(idx)}
                aria-label={`Remove contact link ${idx + 1}`}
                className="p-2 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          ))}
          <div className="flex gap-2">
            <input
              id="add-link-input"
              type="url"
              value={newLink}
              onChange={(e) => setNewLink(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  handleAddLink();
                }
              }}
              placeholder="https://github.com/username"
              className="flex-1 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm text-brand-slate focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
            />
            <Button type="button" variant="outline" onClick={handleAddLink}>
              <Plus className="w-4 h-4" />
              Add
            </Button>
          </div>
        </div>
      </div>

      {/* Add Removed Optional Sections */}
      {missingOptionalSections.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 p-3 rounded-xl bg-slate-50 border border-slate-200/80">
          <span className="text-xs font-semibold text-brand-muted">
            Add section:
          </span>
          {missingOptionalSections.map((key) => (
            <Button
              key={key}
              type="button"
              size="sm"
              variant="outline"
              onClick={() => addSection(key)}
            >
              <Plus className="w-3.5 h-3.5" />
              {SECTION_LABELS[key]}
            </Button>
          ))}
        </div>
      )}

      {/* Reorderable Resume Sections */}
      <div className="space-y-4">
        {sectionOrder.map((key, idx) => {
          const isOptional = OPTIONAL_SECTIONS.includes(key);
          return (
            <div
              key={key}
              className="p-4 rounded-2xl border border-slate-200/80 bg-white space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-2.5">
                <h4 className="text-sm font-bold text-brand-slate">
                  {SECTION_LABELS[key]}
                </h4>
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={() => moveSection(idx, -1)}
                    disabled={idx === 0}
                    aria-label={`Move ${SECTION_LABELS[key]} section up`}
                    className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100 disabled:opacity-30"
                  >
                    <ArrowUp className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => moveSection(idx, 1)}
                    disabled={idx === sectionOrder.length - 1}
                    aria-label={`Move ${SECTION_LABELS[key]} section down`}
                    className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100 disabled:opacity-30"
                  >
                    <ArrowDown className="w-3.5 h-3.5" />
                  </button>
                  {isOptional && (
                    <button
                      type="button"
                      onClick={() => removeSection(key)}
                      aria-label={`Remove ${SECTION_LABELS[key]} section`}
                      className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </div>

              {renderSectionBody(key)}
            </div>
          );
        })}
      </div>

      {/* Save bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-slate-100">
        <div className="flex flex-wrap items-center gap-2">
          {isDirty && <Badge variant="amber">Unsaved changes</Badge>}
          {saveSuccess && !isDirty && (
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-700">
              <CheckCircle2 className="w-4 h-4" />
              {isMockMode
                ? "Changes saved locally (mock mode)"
                : "Changes saved"}
            </span>
          )}
        </div>
        <Button type="button" onClick={onSave} loading={saving}>
          <Save className={`w-4 h-4 ${saving ? "hidden" : ""}`} />
          Save Changes
        </Button>
      </div>
    </div>
  );
}
