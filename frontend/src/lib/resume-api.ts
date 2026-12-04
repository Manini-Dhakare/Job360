import { apiClient } from "@/lib/api-client";
import type {
  Comparison,
  ComparisonScoreBreakdown,
  ComparisonSection,
  ComparisonSource,
  CustomizeResult,
  FormattingCheck,
  ParsedResumeJson,
  ReportCard,
  ReportCategoryScore,
  ReportIssue,
  ReportRecommendation,
  ResumeImprovementAnalysis,
  ResumeSectionKey,
  ResumeSections,
  Suggestion,
  TailoredVersion,
  WeakBulletFinding,
} from "@/types/resume";

export const DEFAULT_SECTION_ORDER: ResumeSectionKey[] = [
  "summary",
  "skills",
  "experience",
  "education",
  "projects",
  "certifications",
];

const MOCK_SECTIONS_STORAGE_KEY = "job360_mock_resume_sections_v1";

const USE_MOCK = process.env.NEXT_PUBLIC_USE_MOCK_RESUME_API !== "false";
export const IS_MOCK_RESUME_API = USE_MOCK;

function delay(ms = 320): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function isMock402Enabled(): boolean {
  if (typeof window === "undefined") return false;
  if (process.env.NODE_ENV === "production") return false;
  return new URLSearchParams(window.location.search).get("mock402") === "1";
}

export class ResumeApiError extends Error {
  status: number;
  code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.name = "ResumeApiError";
    this.status = status;
    this.code = code;
  }
}

export function isPaymentRequiredError(err: unknown): boolean {
  if (!err || typeof err !== "object") return false;
  const anyErr = err as {
    status?: number;
    response?: { status?: number };
  };
  return anyErr.status === 402 || anyErr.response?.status === 402;
}

export function normalizeResumeSections(sections: ResumeSections): ResumeSections {
  const existingOrder = sections.section_order || [];
  const validKeys = new Set<ResumeSectionKey>(DEFAULT_SECTION_ORDER);
  const filteredOrder = existingOrder.filter((k): k is ResumeSectionKey =>
    validKeys.has(k)
  );
  const finalOrder =
    filteredOrder.length > 0 ? filteredOrder : [...DEFAULT_SECTION_ORDER];

  return {
    contact: {
      email: sections.contact?.email || "",
      phone: sections.contact?.phone || "",
      links: Array.isArray(sections.contact?.links)
        ? [...sections.contact.links]
        : [],
    },
    summary: sections.summary || "",
    experience: Array.isArray(sections.experience) ? sections.experience : [],
    education: Array.isArray(sections.education) ? sections.education : [],
    skills: Array.isArray(sections.skills) ? [...sections.skills] : [],
    projects: Array.isArray(sections.projects) ? [...sections.projects] : [],
    certifications: Array.isArray(sections.certifications)
      ? [...sections.certifications]
      : [],
    section_order: finalOrder,
  };
}

export function buildSectionsFromParsedJson(
  parsedJson?: ParsedResumeJson
): ResumeSections {
  if (parsedJson?.sections) {
    return normalizeResumeSections(parsedJson.sections);
  }

  const previewLines = parsedJson?.preview_lines || [];
  const rawBullets = parsedJson?.bullets || [];
  const cleanParsedBullets = Array.from(
    new Set(rawBullets.map((b) => b.trim()).filter(Boolean))
  );
  const skills = parsedJson?.skills || [];
  const joinedPreview = previewLines.join(" ");

  const emailMatch = joinedPreview.match(
    /[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/i
  );
  const phoneMatch = joinedPreview.match(/(\+?\d[\d\s\-()]{7,}\d)/);

  const linkMatches = Array.from(
    new Set(
      (
        joinedPreview.match(
          /https?:\/\/[^\s,|)]+|(?:linkedin\.com\/in\/|github\.com\/)[A-Za-z0-9._-]+/gi
        ) || []
      ).map((raw) => (raw.startsWith("http") ? raw : `https://${raw}`))
    )
  );

  const isEducationLine = (line: string) =>
    /\b(bachelor|b\.?\s?tech|b\.?\s?e\.?|b\.?\s?s\.?|b\.?\s?sc|master|m\.?\s?tech|m\.?\s?s\.?|mba|ph\.?\s?d|cgpa|gpa|university|college|institute of|school of|diploma)\b/i.test(
      line
    );

  const isContactOrLinkLine = (line: string) =>
    /@/.test(line) ||
    /https?:\/\/|linkedin\.com\/|github\.com\//i.test(line) ||
    /^\+?\d[\d\s\-()]{7,}\d$/.test(line.trim());

  const lowerSkills = new Set(skills.map((s) => s.toLowerCase()));
  const isSkillOnlyLine = (line: string) => {
    if (lowerSkills.size === 0) return false;
    const parts = line
      .split(/[,|•·]/)
      .map((p) => p.trim().toLowerCase())
      .filter(Boolean);
    return parts.length >= 2 && parts.every((p) => lowerSkills.has(p));
  };

  const isHeadingLine = (
    line: string
  ):
    | "summary"
    | "education"
    | "experience"
    | "projects"
    | "certifications"
    | "skills"
    | null => {
    const clean = line.replace(/[:\-_]+$/, "").trim().toLowerCase();
    if (
      /^(summary|professional summary|profile|career objective|objective|about me)$/.test(
        clean
      )
    ) {
      return "summary";
    }
    if (/^(education|academic background|academics)$/.test(clean)) {
      return "education";
    }
    if (
      /^(experience|work experience|employment|professional experience|internships?)$/.test(
        clean
      )
    ) {
      return "experience";
    }
    if (/^(projects|personal projects|key projects)$/.test(clean)) {
      return "projects";
    }
    if (/^(certifications|certificates|licenses)$/.test(clean)) {
      return "certifications";
    }
    if (/^(skills|technical skills|core competencies)$/.test(clean)) {
      return "skills";
    }
    return null;
  };

  let activeSection:
    | "summary"
    | "education"
    | "experience"
    | "projects"
    | "certifications"
    | "skills"
    | null = null;

  const summaryLines: string[] = [];
  const educationLines: string[] = [];
  const projectLines: string[] = [];
  const certificationLines: string[] = [];
  const experiencePreviewBullets: string[] = [];
  let firstExperienceHeading = "";

  for (const rawLine of previewLines) {
    const line = rawLine.trim();
    if (!line) continue;

    const heading = isHeadingLine(line);
    if (heading) {
      activeSection = heading;
      continue;
    }

    const strippedBullet = line.replace(/^[•\-*]+\s*/, "").trim();
    if (!strippedBullet) continue;

    const hasBulletPrefix = /^[•\-*]/.test(line);
    const isBullet =
      hasBulletPrefix || cleanParsedBullets.includes(strippedBullet);

    if (
      activeSection === "education" ||
      (!activeSection && isEducationLine(line))
    ) {
      if (!isBullet && !educationLines.includes(strippedBullet)) {
        educationLines.push(strippedBullet);
      }
      continue;
    }

    if (activeSection === "summary" && !isBullet && !isEducationLine(line)) {
      summaryLines.push(line);
      continue;
    }

    if (activeSection === "experience") {
      if (!firstExperienceHeading && !isBullet && !isContactOrLinkLine(line)) {
        firstExperienceHeading = line;
        continue;
      }
      if (
        strippedBullet !== firstExperienceHeading &&
        !isEducationLine(strippedBullet) &&
        !isContactOrLinkLine(strippedBullet) &&
        !isSkillOnlyLine(strippedBullet) &&
        !isExperienceMetadataLine(strippedBullet) &&
        !experiencePreviewBullets.includes(strippedBullet)
      ) {
        experiencePreviewBullets.push(strippedBullet);
      }
      continue;
    }

    if (activeSection === "projects") {
      if (!projectLines.includes(strippedBullet)) {
        projectLines.push(strippedBullet);
      }
      continue;
    }

    if (activeSection === "certifications") {
      if (!certificationLines.includes(strippedBullet)) {
        certificationLines.push(strippedBullet);
      }
      continue;
    }
  }

  // Fallback for summary only if an explicit non-education descriptive sentence exists
  if (summaryLines.length === 0) {
    const fallbackSummary = previewLines.find((line) => {
      const stripped = line.replace(/^[•\-*]+\s*/, "").trim();
      return (
        line.length > 50 &&
        !isContactOrLinkLine(line) &&
        !cleanParsedBullets.includes(stripped) &&
        !isEducationLine(line) &&
        !isHeadingLine(line)
      );
    });
    if (fallbackSummary) {
      summaryLines.push(fallbackSummary);
    }
  }

  // Fallback for education across preview_lines if heading wasn't in first 25 lines
  if (educationLines.length === 0) {
    for (const line of previewLines) {
      if (
        isEducationLine(line) &&
        !/^[•\-*]/.test(line) &&
        !educationLines.includes(line)
      ) {
        educationLines.push(line);
      }
    }
  }

  const finalBullets =
    cleanParsedBullets.length > 0
      ? cleanParsedBullets
      : experiencePreviewBullets;

  const mappedBullets = finalBullets.map((text, idx) => ({
    id: `exp-b-${idx + 1}`,
    text,
  }));

  const experience =
    mappedBullets.length > 0 || firstExperienceHeading
      ? [
          {
            id: "exp-1",
            heading: firstExperienceHeading || "Experience",
            bullets: mappedBullets,
          },
        ]
      : [];

  return {
    contact: {
      email: emailMatch?.[0] || "",
      phone: phoneMatch?.[0] || "",
      links: linkMatches,
    },
    summary: summaryLines.join(" "),
    experience,
    education: educationLines.map((text, idx) => ({
      id: `edu-${idx + 1}`,
      text,
    })),
    skills: [...skills],
    projects: projectLines,
    certifications: certificationLines,
    section_order: [...DEFAULT_SECTION_ORDER],
  };
}

// In-memory + localStorage mock state for local development when NEXT_PUBLIC_USE_MOCK_RESUME_API !== "false"
const mockSectionsStore = new Map<string, ResumeSections>();
const mockVersionsStore: TailoredVersion[] = [];

function readPersistedMockSections(): Record<string, ResumeSections> {
  if (typeof window === "undefined") return {};
  try {
    const raw = window.localStorage.getItem(MOCK_SECTIONS_STORAGE_KEY);
    return raw ? (JSON.parse(raw) as Record<string, ResumeSections>) : {};
  } catch {
    return {};
  }
}

function writePersistedMockSections(
  resumeId: string,
  sections: ResumeSections | null
): void {
  if (typeof window === "undefined") return;
  try {
    const all = readPersistedMockSections();
    if (sections) {
      all[resumeId] = sections;
    } else {
      delete all[resumeId];
    }
    window.localStorage.setItem(MOCK_SECTIONS_STORAGE_KEY, JSON.stringify(all));
  } catch {
    // ignore storage quota errors
  }
}

function recoverSnapshotIfEmptyBullets(
  saved: ResumeSections,
  fallbackParsed?: ParsedResumeJson
): ResumeSections {
  const allSavedBullets = saved.experience.flatMap((exp) => exp.bullets);
  const allBulletsEmpty =
    allSavedBullets.length > 0 &&
    allSavedBullets.every((b) => !b.text.trim());

  if (!allBulletsEmpty) {
    return saved;
  }

  const recovered = buildSectionsFromParsedJson(fallbackParsed);
  const recoveredBullets = recovered.experience.flatMap((exp) => exp.bullets);
  if (recoveredBullets.length === 0) {
    // Safe automatic recovery is not possible from parsed_json; leave snapshot unchanged
    return saved;
  }

  const firstSavedHeading = saved.experience[0]?.heading?.trim();
  const nextExperience = recovered.experience.map((exp, idx) =>
    idx === 0 && firstSavedHeading && firstSavedHeading !== "Experience"
      ? { ...exp, heading: firstSavedHeading }
      : exp
  );

  return {
    ...saved,
    experience: nextExperience,
  };
}

export function getSavedSectionsForResume(
  resumeId: string,
  fallbackParsed?: ParsedResumeJson
): ResumeSections {
  if (USE_MOCK) {
    const inMemory = mockSectionsStore.get(resumeId);
    if (inMemory) {
      return recoverSnapshotIfEmptyBullets(
        normalizeResumeSections(inMemory),
        fallbackParsed
      );
    }

    const persisted = readPersistedMockSections()[resumeId];
    if (persisted) {
      const recovered = recoverSnapshotIfEmptyBullets(
        normalizeResumeSections(persisted),
        fallbackParsed
      );
      mockSectionsStore.set(resumeId, recovered);
      return recovered;
    }
  }
  return buildSectionsFromParsedJson(fallbackParsed);
}

function getOrCreateMockSections(
  resumeId: string,
  fallbackParsed?: ParsedResumeJson
): ResumeSections {
  const existing = getSavedSectionsForResume(resumeId, fallbackParsed);
  mockSectionsStore.set(resumeId, existing);
  return existing;
}

const DATE_RANGE_LINE_PATTERN =
  /^(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{4}|\d{1,2}\/\d{4}|\d{4})\s*(?:[-–—]|to)\s*(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{4}|\d{1,2}\/\d{4}|\d{4}|present|current|now)(?:\s*[·|,/\-]\s*(?:remote|hybrid|on-site|onsite|[a-z\s,.-]+))?$/i;

const SINGLE_DATE_LINE_PATTERN =
  /^(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{4}|\d{1,2}\/\d{4})$/i;

const METADATA_PREFIX_PATTERN =
  /^(?:tech(?:nologies| stack)?|tools|stack|skills|environment|location|duration|dates?)\s*:/i;

const WORK_MODE_LINE_PATTERN =
  /^(?:remote|hybrid|on-site|onsite)(?:\s*[·|,/\-]\s*[a-z\s,.-]+)?$/i;

const PROSE_SIGNAL_PATTERN =
  /\b(?:collaborat\w*|design\w*|develop\w*|built|build\w*|creat\w*|implement\w*|optimi[sz]\w*|manag\w*|led|lead\w*|reduc\w*|increas\w*|achiev\w*|deliver\w*|architect\w*|test\w*|deploy\w*|integrat\w*|maintai\w*|improv\w*|automat\w*|launched|shipped|wrote|writing|spearheaded|engineered|configured|with|using|for|through|across)\b/i;

function isExperienceMetadataLine(rawText: string): boolean {
  const text = rawText.trim();
  if (!text) return true;

  if (
    DATE_RANGE_LINE_PATTERN.test(text) ||
    SINGLE_DATE_LINE_PATTERN.test(text) ||
    METADATA_PREFIX_PATTERN.test(text) ||
    WORK_MODE_LINE_PATTERN.test(text)
  ) {
    return true;
  }

  // Trailing work-mode/location tag (e.g. "HTML, CSS, JavaScript, React.js, Node.js · Remote")
  if (
    /[·|]\s*(?:remote|hybrid|on-site|onsite)\s*$/i.test(text) &&
    !PROSE_SIGNAL_PATTERN.test(text)
  ) {
    return true;
  }

  // Pure comma/dot/pipe-separated tech/location tag list without prose verbs
  if (
    /[,·|]/.test(text) &&
    !/[.!?]\s+[A-Z]/.test(text) &&
    !text.endsWith(".") &&
    !PROSE_SIGNAL_PATTERN.test(text)
  ) {
    const tokens = text
      .split(/[,·|]/)
      .map((t) => t.trim())
      .filter(Boolean);
    if (
      tokens.length >= 2 &&
      tokens.every((t) => t.split(/\s+/).length <= 3)
    ) {
      return true;
    }
  }

  return false;
}

function getAchievementBullets(sections: ResumeSections) {
  return sections.experience
    .flatMap((exp) => exp.bullets)
    .filter((b) => {
      const text = b.text.trim();
      return text.length > 0 && !isExperienceMetadataLine(text);
    });
}

const METRIC_PATTERN =
  /\d+%|\$\d+|\d+x|\b\d+(?:\.\d+)?\s*(?:ms|s|sec|seconds|min|minutes|hours|hrs|days|users|customers|clients|requests|req|k|m|b|\+)\b|\b\d{1,3}(?:,\d{3})+\b/i;

const WEAK_START_PATTERN =
  /^(worked on|helped|assisted|responsible for|duties included|participated in|involved in|did|made|handled|tasked with)\b/i;

function findWeakBullets(sections: ResumeSections): WeakBulletFinding[] {
  const achievementBullets = getAchievementBullets(sections);
  const findings: WeakBulletFinding[] = [];

  for (const bullet of achievementBullets) {
    const text = bullet.text.trim();

    const reasons: string[] = [];
    if (!METRIC_PATTERN.test(text)) {
      reasons.push("Missing quantifiable metric (%, count, latency, revenue, or scale)");
    }
    if (WEAK_START_PATTERN.test(text)) {
      reasons.push("Starts with a passive or vague phrase instead of a strong action verb");
    }
    if (text.split(/\s+/).length < 6) {
      reasons.push("Too brief to convey action and measurable outcome");
    }

    if (reasons.length > 0) {
      findings.push({
        id: bullet.id,
        text,
        reasons,
      });
    }
  }

  return findings;
}

function buildDeterministicReport(
  sections: ResumeSections,
  fallbackParsed?: ParsedResumeJson,
  liveAnalysisEndpoint = false
): ReportCard {
  const hasBackendAts = typeof fallbackParsed?.ats?.ats_score === "number";
  const backendAtsScore = hasBackendAts ? fallbackParsed!.ats!.ats_score! : 0;
  const wordCount = fallbackParsed?.ats?.word_count;

  const skills =
    sections.skills.length > 0
      ? sections.skills
      : fallbackParsed?.skills || [];

  const sectionsFound: string[] = [];
  const sectionsMissing: string[] = [];

  const hasContact = Boolean(sections.contact.email?.trim());
  if (hasContact) sectionsFound.push("Contact");
  else sectionsMissing.push("Contact");

  const hasSummary = sections.summary.trim().length > 0;
  if (hasSummary) sectionsFound.push("Summary");
  else sectionsMissing.push("Summary");

  const nonEmptyBullets = getAchievementBullets(sections);
  const hasExperience =
    sections.experience.length > 0 && nonEmptyBullets.length > 0;
  if (sections.experience.length > 0) sectionsFound.push("Experience");
  else sectionsMissing.push("Experience");

  if (skills.length > 0) sectionsFound.push("Skills");
  else sectionsMissing.push("Skills");

  const hasEducation = sections.education.some((e) => e.text.trim().length > 0);
  if (hasEducation) sectionsFound.push("Education");
  else sectionsMissing.push("Education");

  const hasProjects = (sections.projects || []).some((p) => p.trim().length > 0);
  if (hasProjects) sectionsFound.push("Projects");
  else sectionsMissing.push("Projects");

  const hasCertifications = (sections.certifications || []).some(
    (c) => c.trim().length > 0
  );
  if (hasCertifications) sectionsFound.push("Certifications");
  else sectionsMissing.push("Certifications");

  const weakBullets = findWeakBullets(sections);
  const strongBulletsCount = Math.max(
    0,
    nonEmptyBullets.length - weakBullets.length
  );

  // Dynamic diagnostic checks combining saved sections with backend parser flags
  const checks = {
    standard_headings:
      (sections.experience.length > 0 && hasEducation) ||
      Boolean(fallbackParsed?.ats?.checks?.standard_headings),
    skills_section: skills.length > 0,
    contact_email:
      hasContact || Boolean(fallbackParsed?.ats?.checks?.contact_email),
    chronology_dates: fallbackParsed?.ats?.checks?.chronology_dates,
  };

  // Transparent category scoring (0-100 each)
  const coreSectionCount = [
    hasContact,
    hasSummary,
    hasExperience,
    skills.length > 0,
    hasEducation,
  ].filter(Boolean).length;
  const completenessScore = Math.round((coreSectionCount / 5) * 100);

  const impactScore =
    nonEmptyBullets.length === 0
      ? 0
      : Math.round((strongBulletsCount / nonEmptyBullets.length) * 100);

  const skillsContactPoints =
    (hasContact ? 25 : 0) +
    (sections.contact.phone?.trim() ? 15 : 0) +
    ((sections.contact.links || []).some((l) => l.trim()) ? 20 : 0) +
    Math.min(40, skills.length * 4);
  const skillsContactScore = Math.min(100, skillsContactPoints);

  const wordCountOk =
    typeof wordCount === "number"
      ? wordCount >= 180 && wordCount <= 1100
      : undefined;

  const formattingChecks: FormattingCheck[] = [
    {
      id: "fmt-email",
      label: "Contact Email Present",
      passed: checks.contact_email,
      detail: checks.contact_email
        ? "Email address is available for ATS contact extraction."
        : "Add an email address in Contact Information.",
    },
    {
      id: "fmt-headings",
      label: "Core Section Headings",
      passed: Boolean(checks.standard_headings),
      detail: checks.standard_headings
        ? "Experience and Education sections are structured cleanly."
        : "Ensure both Experience and Education sections are populated.",
    },
    {
      id: "fmt-bullets",
      label: "Experience Bullet Density",
      passed: nonEmptyBullets.length >= 3,
      detail:
        nonEmptyBullets.length >= 3
          ? `${nonEmptyBullets.length} experience bullets detected.`
          : `Only ${nonEmptyBullets.length} experience bullets present (recommend at least 3).`,
    },
    {
      id: "fmt-words",
      label: "Recommended Length (180–1100 words)",
      passed: wordCountOk ?? true,
      detail:
        typeof wordCount === "number"
          ? wordCountOk
            ? `${wordCount} words is within the ideal ATS range.`
            : `${wordCount} words is outside the 180–1100 word target range.`
          : "Word count comes from the uploaded file parser.",
    },
  ];

  const formattingPassedCount = formattingChecks.filter((c) => c.passed).length;
  const formattingScore = Math.round(
    (formattingPassedCount / formattingChecks.length) * 100
  );

  const categories: ReportCategoryScore[] = [
    {
      id: "completeness",
      label: "Section Completeness",
      score: completenessScore,
      max_score: 100,
      detail: `${coreSectionCount} of 5 core sections present (Contact, Summary, Experience, Skills, Education).`,
      source: "client_check",
    },
    {
      id: "impact",
      label: "Impact & Quantified Bullets",
      score: impactScore,
      max_score: 100,
      detail:
        nonEmptyBullets.length > 0
          ? `${strongBulletsCount} of ${nonEmptyBullets.length} bullets include metrics and strong action verbs.`
          : "No experience bullets available to evaluate yet.",
      source: "client_check",
    },
    {
      id: "skills_contact",
      label: "Skills & Contact Readiness",
      score: skillsContactScore,
      max_score: 100,
      detail: `${skills.length} verified skills detected; ${(sections.contact.links || []).filter((l) => l.trim()).length} profile link(s) listed.`,
      source: hasBackendAts ? "backend" : "client_check",
    },
    {
      id: "formatting",
      label: "ATS Structure & Formatting",
      score: hasBackendAts ? Math.round((backendAtsScore + formattingScore) / 2) : formattingScore,
      max_score: 100,
      detail: hasBackendAts
        ? `Combines backend parser ATS structure (${backendAtsScore}%) with ${formattingPassedCount}/${formattingChecks.length} formatting checks.`
        : `${formattingPassedCount} of ${formattingChecks.length} formatting checks passed.`,
      source: hasBackendAts ? "backend" : "client_check",
    },
  ];

  const overallScore = Math.round(
    categories.reduce((sum, c) => sum + c.score, 0) / categories.length
  );

  const issues: ReportIssue[] = [];
  const recommendations: ReportRecommendation[] = [];

  if (!hasContact) {
    issues.push({
      id: "issue-contact",
      severity: "high",
      message: "Contact email is missing from your resume header.",
      target_section: "contact",
    });
    recommendations.push({
      id: "rec-contact",
      title: "Add a professional email address",
      description:
        "Recruiters and ATS parsers rely on an email address in the header to link applications.",
      target_section: "contact",
    });
  }

  if (nonEmptyBullets.length === 0) {
    issues.push({
      id: "issue-no-bullets",
      severity: "high",
      message:
        "No experience accomplishment bullets are currently populated in the editor.",
      target_section: "experience",
    });
    recommendations.push({
      id: "rec-no-bullets",
      title: "Add measurable experience bullets",
      description:
        "Add role headings and 3–5 bullet points describing your work and outcomes.",
      target_section: "experience",
    });
  } else if (weakBullets.length > 0) {
    issues.push({
      id: "issue-weak-bullets",
      severity: "high",
      message: `${weakBullets.length} experience bullet(s) lack measurable metrics or start with weak/passive phrasing.`,
      target_section: "experience",
    });
    recommendations.push({
      id: "rec-weak-bullets",
      title: "Quantify weak experience bullets",
      description:
        "Replace vague phrasing with strong action verbs and real numbers (%, latency, users, or scale).",
      target_section: "experience",
    });
  }

  if (!hasSummary) {
    issues.push({
      id: "issue-summary",
      severity: "medium",
      message: "Professional Summary is empty.",
      target_section: "summary",
    });
    recommendations.push({
      id: "rec-summary",
      title: "Write a concise 2–3 sentence summary",
      description:
        "Summarize your core specialization, experience level, and verified domain skills.",
      target_section: "summary",
    });
  } else if (sections.summary.trim().split(/\s+/).length < 15) {
    issues.push({
      id: "issue-summary-short",
      severity: "medium",
      message:
        "Professional Summary is very brief (<15 words); consider highlighting your core stack and focus.",
      target_section: "summary",
    });
  }

  if (skills.length < 5) {
    issues.push({
      id: "issue-skills",
      severity: skills.length === 0 ? "high" : "medium",
      message:
        skills.length === 0
          ? "No technical or domain skills are listed."
          : `Only ${skills.length} skill(s) listed; consider adding verified tools and frameworks.`,
      target_section: "skills",
    });
    recommendations.push({
      id: "rec-skills",
      title: "Expand your verified Skills section",
      description:
        "Include accurate languages, frameworks, databases, and tooling you actively use.",
      target_section: "skills",
    });
  }

  if (!hasEducation) {
    issues.push({
      id: "issue-education",
      severity: "medium",
      message: "Education section has no entries.",
      target_section: "education",
    });
  }

  if (!hasProjects && (sections.contact.links || []).length === 0) {
    issues.push({
      id: "issue-projects-links",
      severity: "low",
      message:
        "Consider adding a Projects section or portfolio/GitHub link for additional technical proof.",
      target_section: "projects",
    });
    recommendations.push({
      id: "rec-projects",
      title: "Add Projects or portfolio links",
      description:
        "Linking GitHub repositories or highlighting key projects strengthens early-career and engineering resumes.",
      target_section: "projects",
    });
  }

  if (typeof wordCount === "number" && !wordCountOk) {
    issues.push({
      id: "issue-word-count",
      severity: "medium",
      message: `Uploaded resume length (${wordCount} words) is outside the recommended 180–1100 word range.`,
      target_section: "experience",
    });
  }

  return {
    overall_score: overallScore,
    ats_score: backendAtsScore,
    sections_found: sectionsFound,
    sections_missing: sectionsMissing,
    skills,
    word_count: wordCount,
    checks,
    issues,
    categories,
    weak_bullets: weakBullets,
    formatting_checks: formattingChecks,
    recommendations,
    data_sources: {
      backend_parser: hasBackendAts,
      local_diagnostics: true,
      live_analysis_endpoint: liveAnalysisEndpoint,
    },
  };
}

export async function getResumeAnalysis(
  resumeId: string,
  fallbackParsed?: ParsedResumeJson
): Promise<ReportCard> {
  if (!USE_MOCK) {
    try {
      const res = await apiClient.get(`/resumes/${resumeId}/analysis`);
      return res.data.data;
    } catch (err) {
      const status = (err as { response?: { status?: number } })?.response
        ?.status;
      if (status === 404 || status === 405) {
        const sections = getSavedSectionsForResume(resumeId, fallbackParsed);
        return buildDeterministicReport(sections, fallbackParsed, false);
      }
      throw err;
    }
  }

  await delay();
  const sections = getOrCreateMockSections(resumeId, fallbackParsed);
  return buildDeterministicReport(sections, fallbackParsed, false);
}

const CANONICAL_JOB_SKILLS: string[] = [
  "Python",
  "JavaScript",
  "TypeScript",
  "Java",
  "C++",
  "C#",
  "Go",
  "Rust",
  "SQL",
  "React",
  "Next.js",
  "Node.js",
  "Express",
  "FastAPI",
  "Django",
  "Flask",
  "Spring Boot",
  "PostgreSQL",
  "MySQL",
  "MongoDB",
  "Redis",
  "pgvector",
  "Elasticsearch",
  "Docker",
  "Kubernetes",
  "AWS",
  "GCP",
  "Azure",
  "Terraform",
  "CI/CD",
  "GitHub Actions",
  "Git",
  "REST API",
  "GraphQL",
  "Microservices",
  "Kafka",
  "RabbitMQ",
  "Celery",
  "PyTorch",
  "TensorFlow",
  "Scikit-learn",
  "LangChain",
  "OpenAI",
  "LLM",
  "NLP",
  "Tailwind CSS",
  "HTML",
  "CSS",
  "Linux",
  "Agile",
  "Scrum",
  "System Design",
  "Unit Testing",
  "Pytest",
  "Playwright",
  "Data Structures",
  "Algorithms",
];

const JOB_SKILL_ALIASES: Array<[string, string]> = [
  ["reactjs", "React"],
  ["react.js", "React"],
  ["nextjs", "Next.js"],
  ["next.js", "Next.js"],
  ["nodejs", "Node.js"],
  ["node.js", "Node.js"],
  ["expressjs", "Express"],
  ["express.js", "Express"],
  ["postgres", "PostgreSQL"],
  ["postgresql", "PostgreSQL"],
  ["k8s", "Kubernetes"],
  ["restful", "REST API"],
  ["rest apis", "REST API"],
  ["tailwind", "Tailwind CSS"],
  ["ci/cd", "CI/CD"],
];

function escapeRegExp(str: string): string {
  return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function hasSkillToken(textLower: string, term: string): boolean {
  const pattern = new RegExp(
    `(?<![a-z0-9])${escapeRegExp(term.toLowerCase())}(?![a-z0-9])`,
    "i"
  );
  return pattern.test(textLower);
}

export function extractSkillsFromJobText(text: string): string[] {
  const normalized = text.trim().toLowerCase();
  if (!normalized) return [];

  const found: string[] = [];

  for (const [alias, canonical] of JOB_SKILL_ALIASES) {
    if (hasSkillToken(normalized, alias) && !found.includes(canonical)) {
      found.push(canonical);
    }
  }

  for (const skill of CANONICAL_JOB_SKILLS) {
    if (hasSkillToken(normalized, skill) && !found.includes(skill)) {
      found.push(skill);
    }
  }

  return found;
}

function buildComparisonSections(
  sections: ResumeSections,
  requiredSkills: string[],
  matchedSkills: string[],
  missingSkills: string[]
): ComparisonSection[] {
  const summaryText = sections.summary.trim();
  const summaryLower = summaryText.toLowerCase();
  const summaryMatches = requiredSkills.filter((skill) =>
    hasSkillToken(summaryLower, skill)
  );

  const summaryLevel: ComparisonSection["level"] = !summaryText
    ? "weak"
    : summaryText.length >= 60 &&
      (requiredSkills.length === 0 || summaryMatches.length > 0)
    ? "strong"
    : "partial";

  const summaryFeedback = !summaryText
    ? "Professional Summary is empty. Add a concise overview referencing your actual domain experience."
    : requiredSkills.length > 0 && summaryMatches.length === 0
    ? "Summary does not mention any of the target job's extracted skills yet."
    : summaryText.length < 60
    ? "Summary is brief; consider expanding slightly to highlight your core responsibilities."
    : `Summary aligns with ${summaryMatches.length} target requirement(s).`;

  const achievementBullets = getAchievementBullets(sections);
  const weakBullets = findWeakBullets(sections);
  const expLevel: ComparisonSection["level"] =
    achievementBullets.length === 0
      ? "weak"
      : weakBullets.length === 0
      ? "strong"
      : "partial";

  const expFeedback =
    achievementBullets.length === 0
      ? "No experience description bullets detected to evaluate against this role."
      : weakBullets.length > 0
      ? `${weakBullets.length} of ${achievementBullets.length} experience bullet(s) lack measurable metrics or strong opening verbs.`
      : `All ${achievementBullets.length} experience bullet(s) include strong action verbs and measurable metrics.`;

  const skillsLevel: ComparisonSection["level"] =
    requiredSkills.length === 0
      ? sections.skills.length > 0
        ? "partial"
        : "weak"
      : missingSkills.length === 0
      ? "strong"
      : matchedSkills.length > 0
      ? "partial"
      : "weak";

  const skillsFeedback =
    requiredSkills.length === 0
      ? "No canonical technical skills were extracted from this job description for automated keyword matching."
      : missingSkills.length === 0
      ? `All ${matchedSkills.length} extracted job skill(s) appear in your resume.`
      : `${matchedSkills.length} of ${requiredSkills.length} extracted job skill(s) matched; ${missingSkills.length} not detected in your resume.`;

  const hasEdu = sections.education.some((e) => e.text.trim().length > 0);

  return [
    {
      name: "Summary",
      level: summaryLevel,
      feedback: summaryFeedback,
    },
    {
      name: "Experience",
      level: expLevel,
      feedback: expFeedback,
    },
    {
      name: "Skills",
      level: skillsLevel,
      feedback: skillsFeedback,
    },
    {
      name: "Education",
      level: hasEdu ? "strong" : "weak",
      feedback: hasEdu
        ? "Education section is populated and formatted for ATS parsing."
        : "No education entries found in your resume.",
    },
  ];
}

function buildLocalComparison(
  sections: ResumeSections,
  jobText: string,
  meta?: {
    job_title?: string;
    company_name?: string;
    job_description?: string;
    explicit_skills?: string[];
  }
): Comparison {
  const extracted =
    meta?.explicit_skills && meta.explicit_skills.length > 0
      ? Array.from(new Set(meta.explicit_skills))
      : extractSkillsFromJobText(jobText);

  const resumeSkillsLower = new Set(
    sections.skills.map((s) => s.trim().toLowerCase()).filter(Boolean)
  );
  const resumeBodyLower = [
    sections.summary,
    ...getAchievementBullets(sections).map((b) => b.text),
    ...(sections.projects || []),
    ...(sections.certifications || []),
  ]
    .join("\n")
    .toLowerCase();

  const matchedSkills = extracted.filter(
    (skill) =>
      resumeSkillsLower.has(skill.toLowerCase()) ||
      hasSkillToken(resumeBodyLower, skill)
  );
  const missingSkills = extracted.filter(
    (skill) => !matchedSkills.includes(skill)
  );

  const matchScore =
    extracted.length > 0
      ? Math.round((matchedSkills.length / extracted.length) * 100)
      : null;

  return {
    sections: buildComparisonSections(
      sections,
      extracted,
      matchedSkills,
      missingSkills
    ),
    matched_skills: matchedSkills,
    missing_skills: missingSkills,
    extracted_skills: extracted,
    match_score: matchScore,
    source: "local_keyword_match",
    source_label: "Local Keyword Overlap (Deterministic)",
    job_title: meta?.job_title,
    company_name: meta?.company_name,
    job_description: meta?.job_description ?? jobText,
  };
}

export interface CompareResumePayload {
  job_id?: string;
  job_description?: string;
  job_title?: string;
  company_name?: string;
  required_skills?: string[];
  is_primary_resume?: boolean;
}

export async function compareResumeToJob(
  resumeId: string,
  payload: CompareResumePayload,
  fallbackParsed?: ParsedResumeJson
): Promise<Comparison> {
  const sections = getSavedSectionsForResume(resumeId, fallbackParsed);

  if (payload.job_id) {
    let jobData: {
      title?: string;
      company_name?: string;
      description?: string;
      best_match_score?: number;
      job_match_score?: number;
      resume_match_score?: number;
      ats_score?: number;
      matched_skills?: string[];
      missing_skills?: string[];
      breakdown?: ComparisonScoreBreakdown;
    } | null = null;

    try {
      const res = await apiClient.get(`/jobs/${payload.job_id}`);
      jobData = res.data?.data || null;
    } catch (err) {
      const status = (err as { response?: { status?: number } })?.response
        ?.status;
      if (status === 401 || status === 402) {
        throw err;
      }
      // Fall back to supplied description if job detail fetch is unavailable (e.g. offline/test)
      if (!payload.job_description?.trim()) {
        throw err;
      }
    }

    const description =
      jobData?.description || payload.job_description || "";
    const jobTitle = jobData?.title || payload.job_title;
    const companyName = jobData?.company_name || payload.company_name;

    // Backend /jobs/{id} & /matching/job/{id} always score against the user's primary resume
    const canUseBackendScores =
      Boolean(jobData) && payload.is_primary_resume !== false;

    if (canUseBackendScores && jobData) {
      const backendMatched = Array.isArray(jobData.matched_skills)
        ? jobData.matched_skills
        : [];
      const backendMissing = Array.isArray(jobData.missing_skills)
        ? jobData.missing_skills
        : [];
      const extracted = Array.from(
        new Set([
          ...backendMatched,
          ...backendMissing,
          ...extractSkillsFromJobText(`${jobTitle || ""}\n${description}`),
        ])
      );

      const source: ComparisonSource = jobData.breakdown
        ? "backend_matching"
        : "backend_job_detail";

      return {
        sections: buildComparisonSections(
          sections,
          extracted,
          backendMatched,
          backendMissing
        ),
        matched_skills: backendMatched,
        missing_skills: backendMissing,
        extracted_skills: extracted,
        match_score:
          typeof jobData.best_match_score === "number"
            ? Math.round(jobData.best_match_score)
            : null,
        source,
        source_label: "Backend Matching & Tri-Score",
        job_title: jobTitle,
        company_name: companyName,
        job_description: description,
        breakdown: {
          best_match_score: jobData.best_match_score,
          job_match_score: jobData.job_match_score,
          resume_match_score: jobData.resume_match_score,
          ats_score: jobData.ats_score,
          ...(jobData.breakdown || {}),
        },
      };
    }

    return buildLocalComparison(sections, `${jobTitle || ""}\n${description}`, {
      job_title: jobTitle,
      company_name: companyName,
      job_description: description,
      explicit_skills: payload.required_skills,
    });
  }

  if (USE_MOCK) {
    await delay(220);
  }

  return buildLocalComparison(sections, payload.job_description || "", {
    job_title: payload.job_title,
    company_name: payload.company_name,
    job_description: payload.job_description || "",
    explicit_skills: payload.required_skills,
  });
}

export async function saveResumeSections(
  resumeId: string,
  sections: ResumeSections
): Promise<ResumeSections> {
  if (!USE_MOCK) {
    const res = await apiClient.patch(`/resumes/${resumeId}/sections`, {
      sections,
    });
    return res.data.data;
  }

  await delay(250);
  const cloned = normalizeResumeSections(
    JSON.parse(JSON.stringify(sections)) as ResumeSections
  );
  mockSectionsStore.set(resumeId, cloned);
  writePersistedMockSections(resumeId, cloned);
  return cloned;
}

export async function deleteResume(resumeId: string): Promise<void> {
  if (!USE_MOCK) {
    await apiClient.delete(`/resumes/${resumeId}`);
    return;
  }

  await delay(220);
  mockSectionsStore.delete(resumeId);
  writePersistedMockSections(resumeId, null);
}

const VERB_UPGRADES: Array<[RegExp, string]> = [
  [/^worked on\b/i, "Developed"],
  [/^helped(?:\s+the\s+team)?(?:\s+(?:with|to))?\b/i, "Supported"],
  [/^assisted(?:\s+(?:with|in))?\b/i, "Contributed to"],
  [/^responsible for\b/i, "Managed"],
  [/^collaborating with\b/i, "Collaborated with"],
  [/^working with\b/i, "Partnered with"],
  [/^participated in\b/i, "Contributed to"],
  [/^involved in\b/i, "Contributed to"],
  [/^handled\b/i, "Executed"],
  [/^tasked with\b/i, "Executed"],
  [/^duties included\b/i, "Executed"],
];

function improveBulletPreservingMeaning(originalText: string): {
  suggested: string;
  needsMetric: boolean;
  verbUpgraded: boolean;
} {
  const trimmed = originalText.trim();
  let updated = trimmed;
  let verbUpgraded = false;

  for (const [pattern, replacement] of VERB_UPGRADES) {
    if (pattern.test(updated)) {
      updated = updated.replace(pattern, replacement);
      verbUpgraded = true;
      break;
    }
  }

  if (updated.length > 0) {
    updated = updated.charAt(0).toUpperCase() + updated.slice(1);
  }

  const needsMetric = !METRIC_PATTERN.test(trimmed);
  if (needsMetric) {
    const base = updated.replace(/[.]+$/, "");
    updated = `${base}, achieving <YOUR_METRIC>.`;
  } else if (!/[.!?]$/.test(updated)) {
    updated = `${updated}.`;
  }

  return { suggested: updated, needsMetric, verbUpgraded };
}

function adaptLiveCustomizeResponse(
  raw: Record<string, unknown>,
  sections: ResumeSections,
  fallbackParsed?: ParsedResumeJson
): CustomizeResult {
  const cust_id = typeof raw.cust_id === "string" ? raw.cust_id : undefined;
  const remaining_credits =
    typeof raw.remaining_credits === "number" ? raw.remaining_credits : null;

  if (Array.isArray(raw.suggestions)) {
    return {
      cust_id,
      suggestions: raw.suggestions as Suggestion[],
      remaining_credits,
      source: "live_backend",
    };
  }

  if (Array.isArray(raw.customized_bullets)) {
    const customizedList = raw.customized_bullets.filter(
      (item): item is string => typeof item === "string" && item.trim().length > 0
    );

    if (customizedList.length === 0) {
      throw new ResumeApiError(
        "Customization service returned no usable suggestions.",
        502,
        "EMPTY_CUSTOMIZATION_RESPONSE"
      );
    }

    const rawSourceBullets = fallbackParsed?.bullets || [];
    const sectionBullets = getAchievementBullets(sections);
    const usedIds = new Set<string>();
    const suggestions: Suggestion[] = [];

    customizedList.forEach((tailoredText, idx) => {
      const sourceRaw = rawSourceBullets[idx]?.trim() || "";
      let matchedBullet = sourceRaw
        ? sectionBullets.find(
            (b) => !usedIds.has(b.id) && b.text.trim() === sourceRaw
          )
        : undefined;

      if (!matchedBullet && !sourceRaw && sectionBullets[idx] && !usedIds.has(sectionBullets[idx].id)) {
        // Do not guess an unrelated original; only pair if raw bullets matched 1-to-1
        matchedBullet = undefined;
      }

      if (matchedBullet) {
        usedIds.add(matchedBullet.id);
      }

      const originalText = matchedBullet?.text.trim() || sourceRaw;
      suggestions.push({
        id: `live-sug-${cust_id ? cust_id.slice(0, 8) : "b"}-${idx + 1}`,
        target_item_id: matchedBullet?.id || `unmatched-bullet-${idx + 1}`,
        type: "rewrite",
        original: originalText,
        suggested: tailoredText.trim(),
        rationale: originalText
          ? "Server-aligned bullet wording incorporating your confirmed skills."
          : "Server-generated bullet alignment (no matching source bullet found in resume sections).",
      });
    });

    const addedSkills = Array.isArray(raw.added_skills)
      ? raw.added_skills.filter(
          (s): s is string => typeof s === "string" && s.trim().length > 0
        )
      : [];

    const missingFromSectionSkills = addedSkills.filter(
      (skill) =>
        !sections.skills.some(
          (existing) => existing.toLowerCase() === skill.toLowerCase()
        )
    );

    if (missingFromSectionSkills.length > 0) {
      suggestions.push({
        id: `live-sug-skills-${cust_id ? cust_id.slice(0, 8) : "s"}`,
        target_item_id: "skills",
        type: "add_skill",
        original: sections.skills.join(", ") || "(No skills listed)",
        suggested: Array.from(
          new Set([...sections.skills, ...missingFromSectionSkills])
        ).join(", "),
        rationale:
          "Adds the target skills you explicitly confirmed to your Skills section.",
      });
    }

    return {
      cust_id,
      suggestions,
      remaining_credits,
      source: "live_legacy_adapter",
    };
  }

  throw new ResumeApiError(
    "Unexpected response format from resume customization endpoint.",
    502,
    "MALFORMED_CUSTOMIZATION_RESPONSE"
  );
}

export function analyzeResumeImprovements(
  sections: ResumeSections
): ResumeImprovementAnalysis {
  const suggestions: Suggestion[] = [];
  let summaryCount = 0;
  let experienceCount = 0;
  let weakVerbCount = 0;
  let missingMetricCount = 0;
  let clarityIssueCount = 0;

  // 1. Analyze existing Professional Summary (never invent one if empty)
  const rawSummary = sections.summary.trim();
  if (rawSummary.length > 0) {
    const reasons: string[] = [];
    const changes: string[] = [];
    let nextSummary = rawSummary.replace(/\s+/g, " ");

    if (/^(?:i am|my name is|seeking|looking for)\b/i.test(nextSummary)) {
      reasons.push("Opens with first-person or objective-style phrasing");
      nextSummary = nextSummary
        .replace(/^(?:i am a|i am an|i am)\s+/i, "")
        .replace(/^(?:looking for|seeking)\s+(?:a|an)?\s*/i, "Focused on ");
      changes.push("Removed first-person/objective opener");
      clarityIssueCount += 1;
    }

    if (/\b(?:i|me|my)\b/i.test(nextSummary)) {
      if (!reasons.includes("Opens with first-person or objective-style phrasing")) {
        reasons.push("Uses first-person pronouns instead of concise resume style");
      }
      nextSummary = nextSummary.replace(/\b(?:my|i)\s+/gi, "").replace(/\s+/g, " ").trim();
      changes.push("Trimmed first-person pronouns");
    }

    if (/\bin order to\b/i.test(nextSummary)) {
      nextSummary = nextSummary.replace(/\bin order to\b/gi, "to");
      changes.push("Simplified wordy phrasing");
      clarityIssueCount += 1;
    }

    if (nextSummary.length > 0) {
      nextSummary = nextSummary.charAt(0).toUpperCase() + nextSummary.slice(1);
    }
    if (nextSummary && !/[.!?]$/.test(nextSummary)) {
      nextSummary = `${nextSummary}.`;
      changes.push("Added terminal punctuation");
    }

    const summaryWordCount = rawSummary.split(/\s+/).length;
    const summaryMissingMetric = !METRIC_PATTERN.test(rawSummary);
    if (summaryWordCount < 15) {
      reasons.push("Summary is very brief (<15 words) and may lack scope");
      clarityIssueCount += 1;
    }
    if (summaryMissingMetric) {
      reasons.push("No measurable scale or years/outcome mentioned");
      missingMetricCount += 1;
      nextSummary = `${nextSummary.replace(/[.]+$/, "")}, bringing <YOUR_METRIC> of proven impact.`;
      changes.push("Added a <YOUR_METRIC> placeholder for real scope or outcomes");
    }

    if (reasons.length > 0 && nextSummary !== rawSummary) {
      summaryCount += 1;
      suggestions.push({
        id: "improve-summary",
        target_item_id: "summary",
        type: "summary",
        section: "summary",
        original: rawSummary,
        suggested: nextSummary,
        rationale: reasons.join(". ") + ".",
        change_summary: changes.join("; "),
        requires_user_metric: summaryMissingMetric,
      });
    }
  }

  // 2. Analyze genuine experience description bullets (metadata excluded)
  const achievementBullets = getAchievementBullets(sections);
  const openerCounts = new Map<string, number>();

  for (const b of achievementBullets) {
    const firstWord = b.text.trim().split(/\s+/)[0]?.toLowerCase() || "";
    if (firstWord) {
      openerCounts.set(firstWord, (openerCounts.get(firstWord) || 0) + 1);
    }
  }

  for (const bullet of achievementBullets) {
    const raw = bullet.text.trim();
    const reasons: string[] = [];
    const changes: string[] = [];

    let updated = raw.replace(/\s+/g, " ");
    let verbUpgraded = false;

    for (const [pattern, replacement] of VERB_UPGRADES) {
      if (pattern.test(updated)) {
        updated = updated.replace(pattern, replacement);
        verbUpgraded = true;
        weakVerbCount += 1;
        reasons.push("Starts with a weak or passive opening phrase");
        changes.push(`Replaced weak opener with "${replacement}"`);
        break;
      }
    }

    if (/\bwas responsible for\b/i.test(updated)) {
      updated = updated.replace(/\bwas responsible for\b/gi, "Managed");
      reasons.push("Uses passive phrasing ('was responsible for')");
      changes.push("Converted passive phrasing to active voice");
      clarityIssueCount += 1;
    }

    if (/\bin order to\b/i.test(updated)) {
      updated = updated.replace(/\bin order to\b/gi, "to");
      reasons.push("Contains wordy connective phrasing");
      changes.push("Tightened 'in order to' -> 'to'");
      clarityIssueCount += 1;
    }

    const firstWord = raw.split(/\s+/)[0]?.toLowerCase() || "";
    if (!verbUpgraded && firstWord && (openerCounts.get(firstWord) || 0) >= 3) {
      reasons.push(`Opening word "${firstWord}" is repeated across 3+ bullets`);
      clarityIssueCount += 1;
    }

    if (raw.split(/\s+/).length < 6) {
      reasons.push("Too brief (<6 words) to show action and outcome");
      clarityIssueCount += 1;
    }

    if (updated.length > 0) {
      updated = updated.charAt(0).toUpperCase() + updated.slice(1);
    }

    const needsMetric = !METRIC_PATTERN.test(raw);
    if (needsMetric) {
      missingMetricCount += 1;
      reasons.push("Missing a quantifiable outcome (%, count, time, or scale)");
      updated = `${updated.replace(/[.]+$/, "")}, achieving <YOUR_METRIC>.`;
      changes.push("Added a <YOUR_METRIC> placeholder where a real number is needed");
    } else if (!/[.!?]$/.test(updated)) {
      updated = `${updated}.`;
      changes.push("Normalized punctuation");
    }

    if (reasons.length > 0) {
      experienceCount += 1;
      suggestions.push({
        id: `improve-${bullet.id}`,
        target_item_id: bullet.id,
        type: needsMetric ? "add_metric" : "rewrite",
        section: "experience",
        original: raw,
        suggested: updated,
        rationale: reasons.join(". ") + ".",
        change_summary:
          changes.length > 0
            ? changes.join("; ")
            : "Review wording for specificity and measurable outcome.",
        requires_user_metric: needsMetric,
      });
    }
  }

  return {
    suggestions,
    summary_count: summaryCount,
    experience_count: experienceCount,
    weak_verb_count: weakVerbCount,
    missing_metric_count: missingMetricCount,
    clarity_issue_count: clarityIssueCount,
  };
}

export async function customizeResume(
  payload: {
    resume_id: string;
    job_id?: string;
    job_description?: string;
    confirmed_skills: string[];
  },
  fallbackParsed?: ParsedResumeJson
): Promise<CustomizeResult> {
  if (!USE_MOCK) {
    const res = await apiClient.post("/resumes/customize", payload);
    const raw = res.data?.data;
    if (!raw || typeof raw !== "object") {
      throw new ResumeApiError(
        "Malformed response from resume customization endpoint.",
        502,
        "MALFORMED_CUSTOMIZATION_RESPONSE"
      );
    }
    const sections = getSavedSectionsForResume(payload.resume_id, fallbackParsed);
    return adaptLiveCustomizeResponse(
      raw as Record<string, unknown>,
      sections,
      fallbackParsed
    );
  }

  await delay(420);

  if (isMock402Enabled()) {
    throw new ResumeApiError(
      "Insufficient credits. Upgrade your plan or purchase credits to generate AI suggestions.",
      402,
      "INSUFFICIENT_CREDITS"
    );
  }

  const sections = getOrCreateMockSections(payload.resume_id, fallbackParsed);
  const achievementBullets = getAchievementBullets(sections);
  const weakBullets = findWeakBullets(sections);
  const confirmedSkills = payload.confirmed_skills
    .map((s) => s.trim())
    .filter(Boolean);

  const suggestions: Suggestion[] = [];
  const primaryWeak = weakBullets[0];

  if (primaryWeak) {
    const improved = improveBulletPreservingMeaning(primaryWeak.text);
    const type = improved.needsMetric ? "add_metric" : "rewrite";
    suggestions.push({
      id: `mock-sug-${primaryWeak.id}`,
      target_item_id: primaryWeak.id,
      type,
      original: primaryWeak.text,
      suggested: improved.suggested,
      rationale: improved.needsMetric
        ? "Deterministic rule-based suggestion: preserves your original wording while strengthening the opening phrase and adding a <YOUR_METRIC> placeholder. Enter a genuine metric before accepting."
        : "Deterministic rule-based suggestion: strengthens the opening action verb without changing your underlying claim.",
      requires_user_metric: improved.needsMetric,
    });
  }

  // Only suggest incorporating confirmed skills if the user explicitly checked at least one
  if (confirmedSkills.length > 0) {
    const candidateBullet = achievementBullets.find(
      (b) =>
        b.id !== primaryWeak?.id &&
        confirmedSkills.some(
          (skill) => !b.text.toLowerCase().includes(skill.toLowerCase())
        )
    );

    if (candidateBullet) {
      const missingInBullet = confirmedSkills.filter(
        (skill) => !candidateBullet.text.toLowerCase().includes(skill.toLowerCase())
      );
      suggestions.push({
        id: `mock-sug-rewrite-${candidateBullet.id}`,
        target_item_id: candidateBullet.id,
        type: "rewrite",
        original: candidateBullet.text,
        suggested: `${candidateBullet.text.trim().replace(/[.]+$/, "")}, using ${missingInBullet.join(", ")}.`,
        rationale:
          "Deterministic rule-based suggestion: weaves only your confirmed skills into an existing bullet without altering its core claim.",
      });
    }

    const summaryText = sections.summary.trim();
    const missingInSummary = confirmedSkills.filter(
      (skill) => !summaryText.toLowerCase().includes(skill.toLowerCase())
    );
    if (summaryText && missingInSummary.length > 0) {
      suggestions.push({
        id: "mock-sug-summary",
        target_item_id: "summary",
        type: "summary",
        original: summaryText,
        suggested: `${summaryText.replace(/[.]+$/, "")}. Core skills include ${missingInSummary.join(", ")}.`,
        rationale:
          "Deterministic rule-based suggestion: appends only your confirmed skills to your existing summary.",
      });
    }

    const missingInSkills = confirmedSkills.filter(
      (skill) =>
        !sections.skills.some(
          (existing) => existing.toLowerCase() === skill.toLowerCase()
        )
    );
    if (missingInSkills.length > 0) {
      suggestions.push({
        id: "mock-sug-skills",
        target_item_id: "skills",
        type: "add_skill",
        original: sections.skills.join(", ") || "(No skills listed)",
        suggested: Array.from(
          new Set([...sections.skills, ...missingInSkills])
        ).join(", "),
        rationale:
          "Deterministic rule-based suggestion: adds only the missing skills you explicitly confirmed.",
      });
    }
  }

  return {
    suggestions,
    remaining_credits: null,
    source: "mock_deterministic",
  };
}

export async function saveTailoredVersion(payload: {
  resume_id: string;
  job_id?: string;
  job_title?: string;
  sections: ResumeSections;
  confirmed_skills: string[];
}): Promise<TailoredVersion> {
  if (!USE_MOCK) {
    const res = await apiClient.post("/resumes/customized", payload);
    return res.data.data;
  }

  await delay(260);
  const version: TailoredVersion = {
    id: `ver-${Date.now()}`,
    resume_id: payload.resume_id,
    job_id: payload.job_id || null,
    job_title: payload.job_title || "Custom Job Description",
    sections: JSON.parse(JSON.stringify(payload.sections)),
    confirmed_skills: [...payload.confirmed_skills],
    created_at: new Date().toISOString(),
  };
  mockVersionsStore.unshift(version);
  return version;
}

export async function listTailoredVersions(
  jobId?: string
): Promise<TailoredVersion[]> {
  if (!USE_MOCK) {
    const res = await apiClient.get("/resumes/customized", {
      params: jobId ? { job_id: jobId } : undefined,
    });
    return res.data.data || [];
  }

  await delay(200);
  if (!jobId) return [...mockVersionsStore];
  return mockVersionsStore.filter((v) => v.job_id === jobId);
}

export async function downloadTailoredVersion(
  versionId: string,
  format: "docx" | "pdf"
): Promise<Blob> {
  if (!USE_MOCK) {
    const res = await apiClient.get(
      `/resumes/customized/${versionId}/download`,
      {
        params: { format },
        responseType: "blob",
      }
    );
    return new Blob([res.data]);
  }

  await delay(240);
  const version = mockVersionsStore.find((v) => v.id === versionId);
  const lines = [
    `Job360 Tailored Resume (${format.toUpperCase()})`,
    `Version: ${versionId}`,
    `Target Role: ${version?.job_title || "Tailored"}`,
    "",
    "SUMMARY",
    version?.sections.summary || "",
    "",
    "SKILLS",
    (version?.sections.skills || []).join(", "),
    "",
    "EXPERIENCE",
    ...(version?.sections.experience.flatMap((e) => [
      e.heading,
      ...e.bullets.map((b) => `- ${b.text}`),
    ]) || []),
  ].join("\n");

  const mime =
    format === "pdf"
      ? "application/pdf"
      : "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

  return new Blob([lines], { type: mime });
}
