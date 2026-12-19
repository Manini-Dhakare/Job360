import { isValidEmail } from "@/lib/utils";
import { getPhoneValidationError } from "@/constants/country-codes";
import { ResumeBuilderFormState } from "./types";

/**
 * Validate a profile/portfolio URL (accepts bare domains like "github.com/user" and normalizes scheme).
 */
export function validateResumeUrl(
  raw: string,
  kind?: "linkedin" | "github" | "portfolio"
): string | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  if (/\s/.test(trimmed)) return "URL cannot contain spaces.";
  if (/^(javascript|data|vbscript):/i.test(trimmed)) {
    return "Invalid URL scheme.";
  }
  const normalized = /^https?:\/\//i.test(trimmed) ? trimmed : `https://${trimmed}`;
  let parsed: URL;
  try {
    parsed = new URL(normalized);
  } catch {
    return "Please enter a valid URL (e.g., https://example.com).";
  }
  const host = parsed.hostname.toLowerCase();
  if (!host || !host.includes(".") || host.startsWith(".") || host.endsWith(".")) {
    return "Please enter a valid URL with a domain (e.g., https://example.com).";
  }
  const tld = host.split(".").pop() || "";
  if (!/^[a-z]{2,}$/i.test(tld)) {
    return "Please enter a valid URL with a valid domain extension.";
  }
  if (kind === "linkedin" && !host.includes("linkedin.com")) {
    return "Please enter a valid LinkedIn URL (e.g., linkedin.com/in/your-name).";
  }
  if (kind === "github" && !host.includes("github.com")) {
    return "Please enter a valid GitHub URL (e.g., github.com/username).";
  }
  return null;
}

/**
 * Validate resume phone number (allows 10 digits or +<country_code> <10 digits>).
 */
export function validateResumePhone(raw: string): string | null {
  const trimmed = raw.trim();
  if (!trimmed) return "Phone number is required.";
  const withoutPlusCode = trimmed.replace(/^\+[1-9][0-9]{0,3}[\s-]*/, "");
  const digitsOnly = withoutPlusCode.replace(/[\s-]/g, "");
  const iso = trimmed.startsWith("+91") || !trimmed.startsWith("+") ? "IN" : undefined;
  return getPhoneValidationError(digitsOnly, iso);
}

export function validateInstitution(raw: string): string | null {
  const v = raw.trim();
  if (!v) return null;
  if (!/[a-zA-Z]/.test(v) || /^[0-9\s.,-]+$/.test(v)) {
    return "Institution must be a valid name (not just numbers).";
  }
  return null;
}

export function validateDegreeOrBranch(raw: string, label: string): string | null {
  const v = raw.trim();
  if (!v) return null;
  if (/[0-9]/.test(v) || !/[a-zA-Z]/.test(v)) {
    return `${label} must contain text only (no numbers).`;
  }
  return null;
}

export function validateCgpaOrScore(raw: string): string | null {
  const v = raw.trim();
  if (!v) return null;
  if (/[a-zA-Z]/.test(v)) {
    // Allow optional trailing "CGPA" only if preceded by a valid number
    const cgpaMatch = v.match(/^(\d+(?:\.\d+)?)\s*(?:\/\s*10)?\s*(?:cgpa)?$/i);
    if (!cgpaMatch) {
      return "CGPA / Percentage must be numeric (e.g., 8.8 or 88%).";
    }
    const num = parseFloat(cgpaMatch[1]);
    if (Number.isNaN(num) || num < 0 || num > 10) {
      return "CGPA must be between 0.0 and 10.0.";
    }
    return null;
  }
  const pctMatch = v.match(/^(\d+(?:\.\d+)?)\s*%$/);
  if (pctMatch) {
    const pct = parseFloat(pctMatch[1]);
    if (Number.isNaN(pct) || pct < 0 || pct > 100) {
      return "Percentage must be between 0% and 100%.";
    }
    return null;
  }
  const ratioMatch = v.match(/^(\d+(?:\.\d+)?)\s*\/\s*(\d+(?:\.\d+)?)$/);
  if (ratioMatch) {
    const num = parseFloat(ratioMatch[1]);
    const scale = parseFloat(ratioMatch[2]);
    if (Number.isNaN(num) || Number.isNaN(scale) || scale <= 0 || num < 0 || num > scale) {
      return "Score must not exceed the grading scale.";
    }
    return null;
  }
  if (!/^\d+(?:\.\d+)?$/.test(v)) {
    return "CGPA / Score must be numeric (e.g., 8.8, 8.8/10, or 88%).";
  }
  const val = parseFloat(v);
  if (val < 0 || val > 100) {
    return "Score must be between 0 and 100 (or 0.0–10.0 for CGPA).";
  }
  return null;
}

export function validateEducationYear(raw: string, label: string): string | null {
  const v = raw.trim();
  if (!v) return null;
  if (!/^\d{4}$/.test(v)) {
    return `${label} must be a 4-digit year (e.g., 2024).`;
  }
  const yr = parseInt(v, 10);
  if (yr < 1950 || yr > 2035) {
    return `${label} must be between 1950 and 2035.`;
  }
  return null;
}

export function validateYearRange(startYear: string, endYear: string): string | null {
  const s = startYear.trim();
  const e = endYear.trim();
  if (/^\d{4}$/.test(s) && /^\d{4}$/.test(e) && parseInt(e, 10) < parseInt(s, 10)) {
    return "End Year cannot be earlier than Start Year.";
  }
  return null;
}

const MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** Convert "YYYY-MM" -> "Jun 2024" */
export function formatMonthYear(ym: string): string {
  const m = ym.trim().match(/^(\d{4})-(\d{2})$/);
  if (!m) return ym;
  const idx = parseInt(m[2], 10) - 1;
  if (idx < 0 || idx > 11) return ym;
  return `${MONTH_NAMES[idx]} ${m[1]}`;
}

/** Parse "Jun 2024" or "2024-06" -> "2024-06" for <input type="month"> */
export function toMonthInputValue(raw: string): string {
  const v = raw.trim();
  if (!v || /^present$/i.test(v)) return "";
  if (/^\d{4}-\d{2}$/.test(v)) return v;
  const m = v.match(/^([A-Za-z]{3})\s+(\d{4})$/);
  if (m) {
    const idx = MONTH_NAMES.findIndex((name) => name.toLowerCase() === m[1].toLowerCase());
    if (idx >= 0) {
      return `${m[2]}-${String(idx + 1).padStart(2, "0")}`;
    }
  }
  return "";
}

/** Parse a duration string like "May 2024 - Jul 2024" into start/end YYYY-MM values */
export function parseDurationToMonths(duration: string): { start: string; end: string; ongoing: boolean } {
  const parts = duration.split(/\s*[-–]\s*/);
  if (parts.length >= 2) {
    const start = toMonthInputValue(parts[0]);
    const endRaw = parts[1].replace(/\s*\(.*\)$/, "").trim();
    const ongoing = /^present$/i.test(endRaw);
    const end = ongoing ? "" : toMonthInputValue(endRaw);
    return { start, end, ongoing };
  }
  const single = toMonthInputValue(duration);
  return { start: single, end: "", ongoing: false };
}

/** Compute inclusive month difference and human-readable duration (e.g. "1 yr 3 mos") */
export function calculateDurationInfo(
  startYm: string,
  endYm: string,
  isPresent = false
): { months: number; label: string; error: string | null } {
  const start = toMonthInputValue(startYm);
  if (!start) return { months: 0, label: "", error: null };

  let end = "";
  if (isPresent) {
    const now = new Date();
    end = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
  } else {
    end = toMonthInputValue(endYm);
  }
  if (!end) return { months: 0, label: "", error: null };

  const [sy, sm] = start.split("-").map(Number);
  const [ey, em] = end.split("-").map(Number);
  const diff = (ey - sy) * 12 + (em - sm) + 1;
  if (diff <= 0) {
    return { months: 0, label: "", error: "End date cannot be earlier than start date." };
  }
  const years = Math.floor(diff / 12);
  const remMonths = diff % 12;
  const parts: string[] = [];
  if (years > 0) parts.push(`${years} ${years === 1 ? "yr" : "yrs"}`);
  if (remMonths > 0) parts.push(`${remMonths} ${remMonths === 1 ? "mo" : "mos"}`);
  return { months: diff, label: parts.join(" "), error: null };
}

export function formatDurationRange(startYm: string, endYm: string, isPresent = false): string {
  const startLabel = formatMonthYear(startYm);
  if (!startLabel) return "";
  if (isPresent) return `${startLabel} - Present`;
  const endLabel = formatMonthYear(endYm);
  if (!endLabel) return startLabel;
  return `${startLabel} - ${endLabel}`;
}

/**
 * Validate the entire ResumeBuilderFormState before generating. Returns first error message or null.
 */
export function validateResumeBuilderForm(form: ResumeBuilderFormState): string | null {
  if (!form.personal.full_name.trim() || !/[a-zA-Z]/.test(form.personal.full_name)) {
    return "Please enter a valid Full Name (must contain letters).";
  }
  if (!isValidEmail(form.personal.email)) {
    return "Please enter a valid Email Address (e.g., name@example.com).";
  }
  const phoneErr = validateResumePhone(form.personal.phone);
  if (phoneErr) return phoneErr;

  const linkedinErr = validateResumeUrl(form.personal.linkedin_url, "linkedin");
  if (linkedinErr) return linkedinErr;

  const githubErr = validateResumeUrl(form.personal.github_url, "github");
  if (githubErr) return githubErr;

  const portfolioErr = validateResumeUrl(form.personal.portfolio_url, "portfolio");
  if (portfolioErr) return portfolioErr;

  for (let i = 0; i < form.education.length; i++) {
    const ed = form.education[i];
    const prefix = `Education #${i + 1}`;
    const instErr = validateInstitution(ed.institution);
    if (instErr) return `${prefix}: ${instErr}`;
    const degErr = validateDegreeOrBranch(ed.degree, "Degree");
    if (degErr) return `${prefix}: ${degErr}`;
    const branchErr = validateDegreeOrBranch(ed.field_of_study, "Branch");
    if (branchErr) return `${prefix}: ${branchErr}`;
    const scoreErr = validateCgpaOrScore(ed.score);
    if (scoreErr) return `${prefix}: ${scoreErr}`;
    const syErr = validateEducationYear(ed.start_date, "Start Year");
    if (syErr) return `${prefix}: ${syErr}`;
    const eyErr = validateEducationYear(ed.end_date, "End Year");
    if (eyErr) return `${prefix}: ${eyErr}`;
    const yrRangeErr = validateYearRange(ed.start_date, ed.end_date);
    if (yrRangeErr) return `${prefix}: ${yrRangeErr}`;
  }

  for (let i = 0; i < form.experience.length; i++) {
    const ex = form.experience[i];
    const isPresent = /^present$/i.test(ex.end_date.trim());
    const info = calculateDurationInfo(ex.start_date, ex.end_date, isPresent);
    if (info.error) return `Experience #${i + 1}: ${info.error}`;
  }

  for (let i = 0; i < form.internships.length; i++) {
    const it = form.internships[i];
    const parsed = parseDurationToMonths(it.duration);
    const info = calculateDurationInfo(parsed.start, parsed.end, parsed.ongoing);
    if (info.error) return `Internship #${i + 1}: ${info.error}`;
  }

  for (let i = 0; i < form.projects.length; i++) {
    const pr = form.projects[i];
    const linkErr = validateResumeUrl(pr.link);
    if (linkErr) return `Project #${i + 1}: ${linkErr}`;
    const parsed = parseDurationToMonths(pr.duration);
    const info = calculateDurationInfo(parsed.start, parsed.end, parsed.ongoing);
    if (info.error) return `Project #${i + 1}: ${info.error}`;
  }

  for (let i = 0; i < form.certifications.length; i++) {
    const yrErr = validateEducationYear(form.certifications[i].year, "Year");
    if (yrErr) return `Certification #${i + 1}: ${yrErr}`;
  }

  return null;
}
