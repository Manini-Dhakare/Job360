export interface ResumeContact {
  email?: string;
  phone?: string;
  links: string[];
}

export interface ResumeBullet {
  id: string;
  text: string;
}

export interface ExperienceEntry {
  id: string;
  heading: string;
  bullets: ResumeBullet[];
}

export interface EducationEntry {
  id: string;
  text: string;
}

export type ResumeSectionKey =
  | "summary"
  | "skills"
  | "experience"
  | "education"
  | "projects"
  | "certifications";

export type ResumeTemplateId = "classic" | "minimal" | "compact";

export interface ResumeSections {
  contact: ResumeContact;
  summary: string;
  experience: ExperienceEntry[];
  education: EducationEntry[];
  skills: string[];
  projects: string[];
  certifications?: string[];
  section_order?: ResumeSectionKey[];
}

export type Section = ResumeSections;

export interface ParsedResumeAts {
  ats_score?: number;
  word_count?: number;
  checks?: {
    standard_headings?: boolean;
    skills_section?: boolean;
    contact_email?: boolean;
    chronology_dates?: boolean;
  };
}

export interface ParsedResumeJson {
  skills?: string[];
  bullets?: string[];
  preview_lines?: string[];
  ats?: ParsedResumeAts;
  sections?: ResumeSections;
}

export interface Resume {
  resume_id: string;
  profile_id: string;
  title: string;
  file_url: string;
  is_primary: boolean;
  parsed_json?: ParsedResumeJson & Record<string, any>;
  created_at: string;
}

export interface CustomizedResume {
  cust_id: string;
  resume_id: string;
  job_id: string;
  customized_bullets: Array<{
    bullet_id: string;
    original: string;
    tailored: string;
    incorporated_skills: string[];
  }>;
  added_skills: string[];
  pdf_url?: string;
  docx_url?: string;
  created_at: string;
}

export type ReportIssueSeverity = "high" | "medium" | "low";

export interface ReportIssue {
  id: string;
  severity: ReportIssueSeverity;
  message: string;
  target_section?: ResumeSectionKey | "contact";
}

export interface ReportCategoryScore {
  id: string;
  label: string;
  score: number;
  max_score: number;
  detail: string;
  source: "backend" | "client_check";
}

export interface WeakBulletFinding {
  id: string;
  text: string;
  reasons: string[];
}

export interface FormattingCheck {
  id: string;
  label: string;
  passed: boolean;
  detail: string;
}

export interface ReportRecommendation {
  id: string;
  title: string;
  description: string;
  target_section?: ResumeSectionKey | "contact";
}

export interface ReportCard {
  overall_score: number;
  ats_score: number;
  sections_found: string[];
  sections_missing: string[];
  skills: string[];
  issues: ReportIssue[];
  word_count?: number;
  checks?: ParsedResumeAts["checks"];
  categories?: ReportCategoryScore[];
  weak_bullets?: WeakBulletFinding[];
  formatting_checks?: FormattingCheck[];
  recommendations?: ReportRecommendation[];
  data_sources?: {
    backend_parser: boolean;
    local_diagnostics: boolean;
    live_analysis_endpoint: boolean;
  };
}

export type ComparisonSectionName =
  | "Summary"
  | "Experience"
  | "Skills"
  | "Education";

export type ComparisonLevel = "strong" | "partial" | "weak";

export interface ComparisonSection {
  name: ComparisonSectionName;
  level: ComparisonLevel;
  feedback: string;
}

export type ComparisonSource =
  | "backend_matching"
  | "backend_job_detail"
  | "local_keyword_match";

export interface ComparisonScoreBreakdown {
  best_match_score?: number;
  job_match_score?: number;
  resume_match_score?: number;
  ats_score?: number;
  skills_score?: number;
  experience_score?: number;
  education_score?: number;
  location_score?: number;
}

export interface Comparison {
  sections: ComparisonSection[];
  matched_skills: string[];
  missing_skills: string[];
  extracted_skills?: string[];
  match_score?: number | null;
  source?: ComparisonSource;
  source_label?: string;
  job_title?: string;
  company_name?: string;
  job_description?: string;
  breakdown?: ComparisonScoreBreakdown;
}

export type SuggestionType =
  | "rewrite"
  | "add_metric"
  | "add_skill"
  | "remove"
  | "summary";

export interface Suggestion {
  id: string;
  target_item_id: string;
  type: SuggestionType;
  original: string;
  suggested: string;
  rationale: string;
  requires_user_metric?: boolean;
  section?: "summary" | "experience";
  change_summary?: string;
}

export interface ResumeImprovementAnalysis {
  suggestions: Suggestion[];
  summary_count: number;
  experience_count: number;
  weak_verb_count: number;
  missing_metric_count: number;
  clarity_issue_count: number;
}

export type CustomizeResponseSource =
  | "mock_deterministic"
  | "live_backend"
  | "live_legacy_adapter";

export interface CustomizeResult {
  cust_id?: string;
  suggestions: Suggestion[];
  remaining_credits?: number | null;
  source?: CustomizeResponseSource;
}

export interface TailoredVersion {
  id: string;
  resume_id: string;
  job_id?: string | null;
  job_title?: string;
  sections: ResumeSections;
  confirmed_skills: string[];
  created_at: string;
}
