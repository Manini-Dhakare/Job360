export type WizardStep = 1 | 2 | 3;

export type EnhanceSection = "summary" | "skills" | "experience" | "projects";

export type ExperienceEditMode = "quick" | "full";

export type ReviewTab = "ai_rewrite" | "editor" | "style";

export interface ResumeItem {
  resume_id: string;
  title: string;
  is_primary: boolean;
  created_at?: string;
  parsed_json?: {
    skills?: string[];
    bullets?: string[];
    ats?: {
      ats_score?: number;
      word_count?: number;
      checks?: Record<string, boolean>;
    };
    job_title?: string;
    experience_years?: number;
    experience_level?: string;
    experience_label?: string;
    preview_lines?: string[];
  };
}

export interface JobOption {
  job_id: string;
  title: string;
  company_name: string;
  location?: string;
  is_remote?: boolean;
  min_yoe?: number;
  source_url?: string;
  description?: string;
  best_match_score?: number;
  resume_match_score?: number;
  ats_score?: number;
  missing_skills: string[];
  matched_skills: string[];
}

export interface ProjectEntry {
  title: string;
  description: string;
  tech_stack?: string[];
}

export interface LayoutSpan {
  text: string;
  bold?: boolean;
  italic?: boolean;
  size?: number;
  color?: string;
  is_added?: boolean;
  is_modified?: boolean;
}

export interface LayoutRow {
  page?: number;
  align: "center" | "left" | "split";
  is_heading: boolean;
  has_rule: boolean;
  indent: number;
  gap_top: number;
  spans: LayoutSpan[];
  right_spans?: LayoutSpan[];
}

export interface CustomizedResult {
  cust_id: string;
  resume_id: string;
  resume_title: string;
  job_title?: string | null;
  company_name?: string | null;
  customized_bullets: string[];
  original_bullets: string[];
  added_skills: string[];
  original_raw_text?: string;
  tailored_raw_text?: string;
  layout_rows?: LayoutRow[];
  font_family?: "sans" | "serif" | "mono";
  original_summary?: string;
  tailored_summary: string;
  tailored_skills: string[];
  changes_summary: string[];
  before_score: number;
  after_score: number;
  projects: ProjectEntry[];
  education: string[];
  candidate: {
    full_name: string;
    email: string;
    headline: string;
    location: string;
  };
  remaining_credits?: number;
  lifetime_granted?: number;
  lifetime_consumed?: number;
}

export interface StyleSettings {
  fontFamily: "sans" | "serif" | "mono";
  accentColor: "original" | "slate" | "emerald" | "indigo";
  density: "compact" | "standard" | "comfortable";
  fitToOnePage: boolean;
  highlightChanges: boolean;
}

export function toTenScale(pct?: number): number {
  if (typeof pct !== "number" || Number.isNaN(pct)) return 6.5;
  return Number(Math.max(1.0, Math.min(9.9, pct / 10)).toFixed(1));
}

export function getScoreTier(score10: number): {
  label: "Needs Work" | "Fair" | "Good" | "Excellent";
  headline: string;
  banner: string;
} {
  if (score10 >= 8.2) {
    return {
      label: "Excellent",
      headline: "Your Resume is a Strong Match — Let's Polish It",
      banner: "Your resume already aligns well. Fine-tune keywords and bullets to stand out.",
    };
  }
  if (score10 >= 7.0) {
    return {
      label: "Good",
      headline: "Your Resume is a Good Match — Let's Make It Great",
      banner: "Adding a few missing ATS keywords and tightening your summary will boost your score.",
    };
  }
  if (score10 >= 5.0) {
    return {
      label: "Fair",
      headline: "Your Resume is a Partial Match — Let's Make It Great",
      banner: "You're on the right track, but some keywords are still missing.",
    };
  }
  return {
    label: "Needs Work",
    headline: "Your Resume Needs Alignment — Let's Tailor It",
    banner: "Confirm your genuine skills and tailor your summary & bullets for this role.",
  };
}
