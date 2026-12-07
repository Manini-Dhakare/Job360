"use client";

import React from "react";
import { GeneratedResumeContent, TemplateId } from "./types";

export function ResumePreviewCanvas({
  data,
  templateId,
}: {
  data: GeneratedResumeContent;
  templateId: TemplateId;
}) {
  const p = data.personal;
  const contacts = [
    p.email,
    p.phone,
    p.location,
    p.linkedin_url,
    p.github_url,
    p.portfolio_url,
  ]
    .map((v) => (v || "").trim())
    .filter(Boolean);

  const isClassic = templateId === "executive-classic";
  const isModern = templateId === "modern-slate";
  const isFaang = templateId === "faang-engineering";
  const isSidebar = templateId === "sidebar-pro";
  const isConsulting = templateId === "consulting-clean";

  const accentText = isModern
    ? "text-brand-indigo"
    : isSidebar
    ? "text-indigo-900"
    : isConsulting
    ? "text-blue-700"
    : "text-slate-900";

  const SectionHeader = ({ title }: { title: string }) => {
    if (isClassic) {
      return (
        <h3 className="mt-4 mb-1.5 pb-0.5 border-b-2 border-double border-slate-800 text-[11px] font-bold tracking-[0.12em] uppercase text-slate-900">
          {title}
        </h3>
      );
    }
    if (isModern) {
      return (
        <h3 className="mt-4 mb-1.5 pb-1 border-b border-indigo-200 text-[11px] font-extrabold tracking-[0.12em] uppercase text-brand-indigo">
          {title}
        </h3>
      );
    }
    if (isFaang) {
      return (
        <h3 className="mt-3 mb-1 pb-0.5 border-b border-slate-900 text-[11px] font-extrabold tracking-[0.08em] uppercase text-slate-950">
          {title}
        </h3>
      );
    }
    if (isConsulting) {
      return (
        <h3 className="mt-4 mb-1.5 pl-2 border-l-[3px] border-blue-700 border-b border-slate-200 pb-0.5 text-[11px] font-extrabold tracking-[0.08em] uppercase text-slate-900">
          {title}
        </h3>
      );
    }
    return (
      <h3 className="mt-3.5 mb-1.5 pb-0.5 border-b border-slate-300 text-[11px] font-bold tracking-[0.09em] uppercase text-indigo-950">
        {title}
      </h3>
    );
  };

  const renderBullets = (bullets: string[]) => {
    const clean = bullets.map((b) => b.trim()).filter(Boolean);
    if (!clean.length) return null;
    return (
      <ul className="list-disc pl-4.5 mt-1 space-y-0.5 text-[11.5px] leading-[1.42] text-slate-700">
        {clean.map((b, i) => (
          <li key={i}>{b}</li>
        ))}
      </ul>
    );
  };

  const renderExperience = () =>
    data.experience.length > 0 && (
      <section>
        <SectionHeader title="Work Experience" />
        <div className="space-y-2.5">
          {data.experience.map((ex, idx) => (
            <div key={idx}>
              <div className="flex items-baseline justify-between gap-3">
                <p className="text-[12px] text-slate-900">
                  <span className="font-bold">{ex.role}</span>
                  {ex.company ? (
                    <span className="font-semibold text-slate-700"> &mdash; {ex.company}</span>
                  ) : null}
                  {ex.location ? (
                    <span className="text-slate-500 font-normal"> &bull; {ex.location}</span>
                  ) : null}
                </p>
                <span className="text-[11px] font-semibold text-slate-600 shrink-0 tabular-nums">
                  {[ex.start_date, ex.end_date].filter(Boolean).join(" - ")}
                </span>
              </div>
              {renderBullets(ex.bullets)}
            </div>
          ))}
        </div>
      </section>
    );

  const renderInternships = () =>
    data.internships.length > 0 && (
      <section>
        <SectionHeader title="Internships" />
        <div className="space-y-2.5">
          {data.internships.map((it, idx) => (
            <div key={idx}>
              <div className="flex items-baseline justify-between gap-3">
                <p className="text-[12px] text-slate-900">
                  <span className="font-bold">{it.role}</span>
                  {it.company ? (
                    <span className="font-semibold text-slate-700"> &mdash; {it.company}</span>
                  ) : null}
                  {it.location ? (
                    <span className="text-slate-500 font-normal"> &bull; {it.location}</span>
                  ) : null}
                </p>
                <span className="text-[11px] font-semibold text-slate-600 shrink-0 tabular-nums">
                  {it.duration}
                </span>
              </div>
              {renderBullets(it.bullets)}
            </div>
          ))}
        </div>
      </section>
    );

  const renderProjects = () =>
    data.projects.length > 0 && (
      <section>
        <SectionHeader title="Technical Projects" />
        <div className="space-y-2.5">
          {data.projects.map((pr, idx) => (
            <div key={idx}>
              <div className="flex items-baseline justify-between gap-3">
                <p className="text-[12px] text-slate-900">
                  <span className="font-bold">{pr.name}</span>
                  {pr.tech_stack ? (
                    <span className="text-slate-600 font-normal text-[11px]">
                      {" "}
                      | {pr.tech_stack}
                    </span>
                  ) : null}
                </p>
                <span className={`text-[10.5px] font-medium shrink-0 ${accentText}`}>
                  {pr.link || pr.duration}
                </span>
              </div>
              {renderBullets(pr.bullets)}
            </div>
          ))}
        </div>
      </section>
    );

  const renderEducation = (compact = false) =>
    data.education.length > 0 && (
      <section>
        <SectionHeader title="Education" />
        <div className="space-y-2">
          {data.education.map((ed, idx) => {
            const degLine = [ed.degree, ed.field_of_study].filter(Boolean).join(" in ");
            const dates = [ed.start_date, ed.end_date].filter(Boolean).join(" - ");
            return compact ? (
              <div key={idx} className="text-[11px]">
                <p className="font-bold text-slate-900">{ed.institution}</p>
                <p className="text-slate-700">
                  {degLine}
                  {ed.score ? <span className="font-semibold"> &bull; {ed.score}</span> : null}
                </p>
                {dates && <p className="text-[10px] text-slate-500">{dates}</p>}
                {ed.highlights && (
                  <p className="text-[10.5px] text-slate-600 mt-0.5">{ed.highlights}</p>
                )}
              </div>
            ) : (
              <div key={idx}>
                <div className="flex items-baseline justify-between gap-3">
                  <div>
                    <p className="text-[12px] font-bold text-slate-900">{ed.institution}</p>
                    <p className="text-[11.5px] text-slate-700">
                      {degLine}
                      {ed.score ? (
                        <span className="font-semibold text-slate-900"> &bull; {ed.score}</span>
                      ) : null}
                    </p>
                  </div>
                  <span className="text-[11px] font-semibold text-slate-600 shrink-0 tabular-nums">
                    {dates}
                  </span>
                </div>
                {ed.highlights && (
                  <p className="text-[11px] text-slate-600 mt-0.5">{ed.highlights}</p>
                )}
              </div>
            );
          })}
        </div>
      </section>
    );

  const renderSkills = (stacked = false) =>
    data.skill_groups.length > 0 && (
      <section>
        <SectionHeader title="Technical Skills" />
        <div className={stacked ? "space-y-2" : "space-y-1"}>
          {data.skill_groups.map((g, idx) =>
            g.items.length > 0 ? (
              stacked ? (
                <div key={idx} className="text-[11px]">
                  <p className="font-bold text-slate-900">{g.category}</p>
                  <p className="text-slate-700 leading-snug">{g.items.join(", ")}</p>
                </div>
              ) : (
                <p key={idx} className="text-[11.5px] leading-snug text-slate-700">
                  <span className="font-bold text-slate-900">{g.category}: </span>
                  {g.items.join(", ")}
                </p>
              )
            ) : null
          )}
        </div>
      </section>
    );

  const renderCertsAndAchievements = () => (
    <>
      {data.certifications.length > 0 && (
        <section>
          <SectionHeader title="Certifications" />
          <ul className="list-disc pl-4.5 mt-1 space-y-0.5 text-[11.5px] text-slate-700">
            {data.certifications.map((c, idx) => (
              <li key={idx}>
                <span className="font-bold text-slate-900">{c.name}</span>
                {c.issuer ? ` — ${c.issuer}` : ""}
                {c.year ? ` (${c.year})` : ""}
              </li>
            ))}
          </ul>
        </section>
      )}
      {data.achievements.length > 0 && (
        <section>
          <SectionHeader title="Achievements & Honors" />
          <ul className="list-disc pl-4.5 mt-1 space-y-0.5 text-[11.5px] text-slate-700">
            {data.achievements.map((a, idx) => (
              <li key={idx}>
                {a.title ? <span className="font-bold text-slate-900">{a.title}</span> : null}
                {a.title && a.description ? ": " : ""}
                {a.description}
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );

  return (
    <div
      className={`bg-white rounded-xl border border-slate-200/90 shadow-lg mx-auto w-full max-w-[794px] p-7 sm:p-9 text-slate-800 ${
        isClassic ? "font-serif" : "font-sans"
      }`}
    >
      {isSidebar ? (
        <div className="space-y-4">
          <header className="border-b-2 border-indigo-900 pb-3">
            <h2 className="text-2xl font-extrabold text-slate-900 tracking-tight">
              {p.full_name}
            </h2>
            {p.target_role && (
              <p className="text-sm font-bold text-indigo-900 mt-0.5">{p.target_role}</p>
            )}
          </header>

          <div className="grid grid-cols-1 md:grid-cols-12 gap-5">
            <aside className="md:col-span-4 bg-slate-50/90 border border-slate-200/70 rounded-lg p-3.5 space-y-1">
              <SectionHeader title="Contact" />
              <div className="space-y-1 text-[11px] text-slate-700 break-words">
                {contacts.map((c, idx) => (
                  <p key={idx}>{c}</p>
                ))}
              </div>
              {renderSkills(true)}
              {renderEducation(true)}
              {renderCertsAndAchievements()}
            </aside>

            <main className="md:col-span-8 space-y-1">
              {data.summary.trim() && (
                <section>
                  <SectionHeader title="Profile Summary" />
                  <p className="text-[11.5px] leading-[1.45] text-slate-700">
                    {data.summary}
                  </p>
                </section>
              )}
              {renderExperience()}
              {renderInternships()}
              {renderProjects()}
            </main>
          </div>
        </div>
      ) : (
        <div>
          {isClassic && (
            <header className="text-center border-b-2 border-slate-900 pb-3 mb-3">
              <h2 className="text-[22px] font-bold tracking-wide text-slate-950 uppercase">
                {p.full_name}
              </h2>
              {p.target_role && (
                <p className="text-xs font-bold text-slate-700 mt-0.5">{p.target_role}</p>
              )}
              <p className="text-[11px] text-slate-600 mt-1">{contacts.join("  •  ")}</p>
            </header>
          )}

          {isModern && (
            <header className="border-l-4 border-brand-indigo pl-4 mb-4">
              <h2 className="text-[23px] font-extrabold text-slate-950 tracking-tight">
                {p.full_name}
              </h2>
              {p.target_role && (
                <p className="text-sm font-bold text-brand-indigo mt-0.5">{p.target_role}</p>
              )}
              <p className="text-[11px] text-slate-600 mt-1">{contacts.join("  •  ")}</p>
            </header>
          )}

          {isConsulting && (
            <header className="border-t-4 border-blue-700 pt-3 mb-4">
              <h2 className="text-[22px] font-extrabold text-slate-950">{p.full_name}</h2>
              {p.target_role && (
                <p className="text-sm font-bold text-blue-700 mt-0.5">{p.target_role}</p>
              )}
              <p className="text-[11px] text-slate-600 mt-1">{contacts.join("  •  ")}</p>
            </header>
          )}

          {isFaang && (
            <header className="text-center mb-3">
              <h2 className="text-[22px] font-extrabold text-slate-950">{p.full_name}</h2>
              {p.target_role && (
                <p className="text-xs font-bold text-slate-700 mt-0.5">{p.target_role}</p>
              )}
              <p className="text-[11px] text-slate-700 mt-1">{contacts.join("  |  ")}</p>
            </header>
          )}

          {data.summary.trim() && (
            <section>
              <SectionHeader title={isConsulting ? "Executive Summary" : "Summary"} />
              <p
                className={
                  isConsulting
                    ? "text-[11.5px] leading-[1.45] text-slate-800 bg-slate-50 border border-blue-100 rounded-md px-3 py-2"
                    : "text-[11.5px] leading-[1.42] text-slate-700"
                }
              >
                {data.summary}
              </p>
            </section>
          )}

          {renderEducation(false)}
          {renderSkills(false)}
          {renderExperience()}
          {renderInternships()}
          {renderProjects()}
          {renderCertsAndAchievements()}
        </div>
      )}
    </div>
  );
}
