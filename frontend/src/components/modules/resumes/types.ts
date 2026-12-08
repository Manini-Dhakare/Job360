export type TemplateId =
  | "executive-classic"
  | "modern-slate"
  | "faang-engineering"
  | "sidebar-pro"
  | "consulting-clean";

export interface ResumeTemplateMeta {
  id: TemplateId;
  name: string;
  tagline: string;
  best_for: string;
  accent: string;
}

export interface EducationEntry {
  institution: string;
  degree: string;
  field_of_study: string;
  location: string;
  start_date: string;
  end_date: string;
  score: string;
  highlights: string;
}

export interface ExperienceEntry {
  company: string;
  role: string;
  location: string;
  start_date: string;
  end_date: string;
  details: string;
  bullets: string[];
}

export interface InternshipEntry {
  company: string;
  role: string;
  location: string;
  duration: string;
  details: string;
  bullets: string[];
}

export interface ProjectEntry {
  name: string;
  tech_stack: string;
  link: string;
  duration: string;
  details: string;
  bullets: string[];
}

export interface CertificationEntry {
  name: string;
  issuer: string;
  year: string;
}

export interface AchievementEntry {
  title: string;
  description: string;
}

export interface SkillGroup {
  category: string;
  items: string[];
}

export interface BuilderPersonalInfo {
  full_name: string;
  target_role: string;
  email: string;
  phone: string;
  location: string;
  linkedin_url: string;
  github_url: string;
  portfolio_url: string;
  summary_notes: string;
}

export interface ResumeBuilderFormState {
  template_id: TemplateId;
  personal: BuilderPersonalInfo;
  education: EducationEntry[];
  skills: string[];
  experience: ExperienceEntry[];
  internships: InternshipEntry[];
  projects: ProjectEntry[];
  certifications: CertificationEntry[];
  achievements: AchievementEntry[];
}

export interface GeneratedResumeContent {
  personal: BuilderPersonalInfo;
  summary: string;
  skill_groups: SkillGroup[];
  education: EducationEntry[];
  experience: ExperienceEntry[];
  internships: InternshipEntry[];
  projects: ProjectEntry[];
  certifications: CertificationEntry[];
  achievements: AchievementEntry[];
}

export interface ResumeBuildRecord {
  build_id: string;
  resume_id: string | null;
  template_id: TemplateId;
  title: string;
  provider: string;
  input_data: ResumeBuilderFormState;
  generated_data: GeneratedResumeContent;
  ats_score?: number | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export const RESUME_TEMPLATES: ResumeTemplateMeta[] = [
  {
    id: "executive-classic",
    name: "Executive Classic",
    tagline: "Harvard-style serif headings, double rules & timeless hierarchy",
    best_for: "Software, Product, Finance & Placements",
    accent: "#1e293b",
  },
  {
    id: "modern-slate",
    name: "Modern Tech Slate",
    tagline: "Indigo accent rail, categorized skill groups & airy layout",
    best_for: "Full-Stack, Frontend, AI/ML & Startups",
    accent: "#4f46e5",
  },
  {
    id: "faang-engineering",
    name: "FAANG Engineering",
    tagline: "Sharp 1-page technical format built for maximum ATS clarity",
    best_for: "SDE, Backend, Cloud & Data Roles",
    accent: "#0f172a",
  },
  {
    id: "sidebar-pro",
    name: "Two-Column Pro",
    tagline: "Dedicated credentials sidebar paired with high-impact experience column",
    best_for: "Data Science, UI/UX & Hybrid Profiles",
    accent: "#312e81",
  },
  {
    id: "consulting-clean",
    name: "Consulting Impact",
    tagline: "Executive callout summary box with achievement-first alignment",
    best_for: "Consulting, Analyst & Leadership Tracks",
    accent: "#1d4ed8",
  },
];

export const EMPTY_BUILDER_FORM: ResumeBuilderFormState = {
  template_id: "executive-classic",
  personal: {
    full_name: "",
    target_role: "",
    email: "",
    phone: "",
    location: "",
    linkedin_url: "",
    github_url: "",
    portfolio_url: "",
    summary_notes: "",
  },
  education: [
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
  skills: [],
  experience: [],
  internships: [],
  projects: [
    {
      name: "",
      tech_stack: "",
      link: "",
      duration: "",
      details: "",
      bullets: [],
    },
  ],
  certifications: [],
  achievements: [],
};
