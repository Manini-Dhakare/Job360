"use client";

import React from "react";
import { DEFAULT_SECTION_ORDER } from "@/lib/resume-api";
import type {
  ResumeSectionKey,
  ResumeSections,
  ResumeTemplateId,
} from "@/types/resume";

interface ResumePreviewProps {
  title: string;
  sections: ResumeSections;
  template?: ResumeTemplateId;
}

const TEMPLATE_STYLES: Record<
  ResumeTemplateId,
  {
    article: string;
    header: string;
    name: string;
    heading: string;
    body: string;
    sectionGap: string;
  }
> = {
  classic: {
    article: "p-6 sm:p-9 space-y-5 font-sans",
    header: "border-b border-slate-300 pb-4 text-center space-y-1",
    name: "text-xl font-bold tracking-tight text-slate-900",
    heading:
      "text-xs font-bold uppercase tracking-widest text-slate-700 border-b border-slate-200 pb-1",
    body: "text-xs leading-relaxed text-slate-700",
    sectionGap: "space-y-1.5",
  },
  minimal: {
    article: "p-6 sm:p-10 space-y-6 font-sans",
    header: "border-l-4 border-brand-indigo pl-4 text-left space-y-1",
    name: "text-2xl font-extrabold tracking-tight text-slate-900",
    heading:
      "text-[11px] font-bold uppercase tracking-[0.16em] text-brand-indigo pb-1",
    body: "text-xs leading-relaxed text-slate-700",
    sectionGap: "space-y-2",
  },
  compact: {
    article: "p-5 sm:p-7 space-y-3.5 font-sans",
    header: "border-b border-slate-200 pb-2.5 text-left space-y-0.5",
    name: "text-lg font-bold tracking-tight text-slate-900",
    heading:
      "text-[11px] font-extrabold uppercase tracking-wider text-slate-800 border-b border-slate-100 pb-0.5",
    body: "text-[11.5px] leading-snug text-slate-700",
    sectionGap: "space-y-1",
  },
};

export function ResumePreview({
  title,
  sections,
  template = "classic",
}: ResumePreviewProps) {
  const styles = TEMPLATE_STYLES[template];
  const contactParts = [
    sections.contact.email,
    sections.contact.phone,
    ...(sections.contact.links || []),
  ]
    .map((p) => (p || "").trim())
    .filter(Boolean);

  const sectionOrder =
    sections.section_order && sections.section_order.length > 0
      ? sections.section_order
      : DEFAULT_SECTION_ORDER;

  const cleanProjects = (sections.projects || [])
    .map((p) => p.trim())
    .filter(Boolean);
  const cleanCerts = (sections.certifications || [])
    .map((c) => c.trim())
    .filter(Boolean);

  const renderSection = (key: ResumeSectionKey) => {
    switch (key) {
      case "summary":
        if (!sections.summary.trim()) return null;
        return (
          <section key="summary" className={styles.sectionGap}>
            <h3 className={styles.heading}>Professional Summary</h3>
            <p className={`${styles.body} whitespace-pre-line`}>
              {sections.summary}
            </p>
          </section>
        );

      case "skills":
        if (sections.skills.length === 0) return null;
        return (
          <section key="skills" className={styles.sectionGap}>
            <h3 className={styles.heading}>Technical Skills</h3>
            <p className={styles.body}>{sections.skills.join(" • ")}</p>
          </section>
        );

      case "experience":
        if (sections.experience.length === 0) return null;
        return (
          <section key="experience" className="space-y-3">
            <h3 className={styles.heading}>Experience</h3>
            {sections.experience.map((exp) => {
              const nonEmptyBullets = exp.bullets.filter(
                (b) => b.text.trim().length > 0
              );
              return (
                <div key={exp.id} className="space-y-1">
                  <h4 className="text-xs font-bold text-slate-900">
                    {exp.heading}
                  </h4>
                  {nonEmptyBullets.length > 0 && (
                    <ul
                      className={`list-disc pl-4 space-y-1 ${styles.body}`}
                    >
                      {nonEmptyBullets.map((b) => (
                        <li key={b.id}>{b.text}</li>
                      ))}
                    </ul>
                  )}
                </div>
              );
            })}
          </section>
        );

      case "education": {
        const cleanEdu = sections.education.filter(
          (ed) => ed.text.trim().length > 0
        );
        if (cleanEdu.length === 0) return null;
        return (
          <section key="education" className={styles.sectionGap}>
            <h3 className={styles.heading}>Education</h3>
            <ul className={`space-y-1 ${styles.body}`}>
              {cleanEdu.map((ed) => (
                <li key={ed.id}>{ed.text}</li>
              ))}
            </ul>
          </section>
        );
      }

      case "projects":
        if (cleanProjects.length === 0) return null;
        return (
          <section key="projects" className={styles.sectionGap}>
            <h3 className={styles.heading}>Projects</h3>
            <ul className={`list-disc pl-4 space-y-1 ${styles.body}`}>
              {cleanProjects.map((proj, idx) => (
                <li key={`${idx}-${proj.slice(0, 12)}`}>{proj}</li>
              ))}
            </ul>
          </section>
        );

      case "certifications":
        if (cleanCerts.length === 0) return null;
        return (
          <section key="certifications" className={styles.sectionGap}>
            <h3 className={styles.heading}>Certifications</h3>
            <ul className={`list-disc pl-4 space-y-1 ${styles.body}`}>
              {cleanCerts.map((cert, idx) => (
                <li key={`${idx}-${cert.slice(0, 12)}`}>{cert}</li>
              ))}
            </ul>
          </section>
        );
    }
  };

  return (
    <article
      aria-label="Live ATS resume preview"
      className={`mx-auto max-w-2xl rounded-xl border border-slate-200 bg-white shadow-sm text-slate-900 ${styles.article}`}
    >
      <header className={styles.header}>
        <h2 className={styles.name}>
          {title.replace(/\.(pdf|docx)$/i, "")}
        </h2>
        {contactParts.length > 0 && (
          <p className="text-xs text-slate-600 break-words">
            {contactParts.join("  •  ")}
          </p>
        )}
      </header>

      {sectionOrder.map((key) => renderSection(key))}
    </article>
  );
}
