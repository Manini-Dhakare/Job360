export type MockInterviewFormat = "standard" | "voice_ai";

export type MockInterviewType = "technical_coding" | "normal" | "case_study";

export type ProjectDifficulty = "easy" | "medium" | "hard";

export type RoundType = "verbal" | "coding" | "case_study";

export interface SampleTestCase {
  args: any[];
  expected: any;
  label: string;
}

export interface MockQuestion {
  id: string;
  round: RoundType;
  question_text: string;
  difficulty: ProjectDifficulty | string;
  topic: string;
  is_followup?: boolean;
  parent_question_id?: string;
  function_name?: string;
  starter_code?: Record<string, string>;
  sample_test_cases?: SampleTestCase[];
}

export interface CodeTestResultItem {
  label: string;
  passed: boolean;
  detail: string;
}

export interface CodeEvaluation {
  syntax_ok: boolean;
  passed: number;
  total: number;
  time_complexity?: string;
  space_complexity?: string;
  test_results: CodeTestResultItem[];
}

export interface MockReviewItem {
  index: number;
  question_id: string;
  round: RoundType;
  topic: string;
  question_text: string;
  is_followup: boolean;
  answer_text: string;
  code_submission?: string | null;
  code_language?: string | null;
  code_evaluation?: CodeEvaluation | null;
  score: number | null;
  feedback: string;
  suggested_ideal_answer: string;
  answered: boolean;
}

export interface DimensionScore {
  score: number;
  reason: string;
}

export interface MockScoresPayload {
  overall_score: number;
  performance_tier: "Strong Fit" | "Good" | "Needs Practice" | string;
  dimensions: {
    role_alignment: DimensionScore;
    technical_knowledge: DimensionScore;
    communication_clarity: DimensionScore;
    problem_solving: DimensionScore;
  };
}

export interface MockSessionDetail {
  session_id: string;
  student_id: string;
  title: string;
  resume_filename?: string | null;
  resume_text: string;
  job_description: string;
  interview_format: MockInterviewFormat;
  interview_type: MockInterviewType;
  language: string;
  duration_minutes: number;
  industry: string;
  custom_questions: string[];
  ai_instructions: string[];
  project_difficulty: ProjectDifficulty;
  project_questions: string[];
  questions: MockQuestion[];
  answers: Record<
    string,
    {
      question_id: string;
      answer_text: string;
      code_submission?: string | null;
      code_language?: string | null;
      code_evaluation?: CodeEvaluation | null;
      score: number;
      feedback: string;
      suggested_ideal_answer: string;
    }
  >;
  review_items: MockReviewItem[];
  scores?: MockScoresPayload | null;
  strengths: string[];
  improvements: string[];
  status: "in_progress" | "completed" | string;
  question_count: number;
  answered_count: number;
  started_at?: string | null;
  completed_at?: string | null;
  created_at?: string | null;
}

export interface MockSessionSummary {
  session_id: string;
  title: string;
  jd_snippet: string;
  interview_format: MockInterviewFormat;
  interview_type: MockInterviewType;
  industry: string;
  duration_minutes: number;
  status: "in_progress" | "completed" | string;
  overall_score?: number | null;
  performance_tier?: string | null;
  question_count: number;
  answered_count: number;
  created_at?: string | null;
  completed_at?: string | null;
}

export interface StoredResumeOption {
  resume_id: string;
  title: string;
  is_primary: boolean;
  raw_text: string;
  skills: string[];
}
