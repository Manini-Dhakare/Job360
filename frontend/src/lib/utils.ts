import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

/**
 * Utility for combining Tailwind classes with clsx and twMerge.
 */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

function parseUtcIso(iso: string): Date | null {
  const trimmed = iso.trim();
  if (!trimmed) return null;
  const hasTz = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(trimmed);
  const parsed = new Date(hasTz ? trimmed : `${trimmed}Z`);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

/**
 * Format a UTC ISO timestamp into an IST day + timing label (e.g., "2h ago • Today, 9:30 AM").
 */
export function formatPostedTimestamp(iso?: string | null): string {
  if (!iso) return "Recently posted";
  const date = parseUtcIso(iso);
  if (!date) return "Recently posted";

  const now = new Date();
  const diffMs = Math.max(0, now.getTime() - date.getTime());
  const diffMins = Math.floor(diffMs / 60000);
  const diffHours = Math.floor(diffMs / 3600000);
  const diffDays = Math.floor(diffMs / 86400000);

  const tz = "Asia/Kolkata";
  const timeStr = new Intl.DateTimeFormat("en-IN", {
    timeZone: tz,
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
  }).format(date);

  const dayKey = (d: Date) =>
    new Intl.DateTimeFormat("en-CA", {
      timeZone: tz,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).format(d);

  const yesterday = new Date(now.getTime() - 86400000);
  const dateKey = dayKey(date);

  if (dateKey === dayKey(now)) {
    if (diffMins < 5) return `Just now • Today, ${timeStr} IST`;
    if (diffHours < 1) return `${diffMins}m ago • Today, ${timeStr} IST`;
    return `${diffHours}h ago • Today, ${timeStr} IST`;
  }

  if (dateKey === dayKey(yesterday)) {
    return `Yesterday, ${timeStr} IST`;
  }

  const dayDate = new Intl.DateTimeFormat("en-IN", {
    timeZone: tz,
    weekday: "short",
    day: "numeric",
    month: "short",
  }).format(date);

  if (diffDays < 7) {
    return `${diffDays}d ago • ${dayDate}, ${timeStr}`;
  }
  return `${dayDate}, ${timeStr}`;
}

/**
 * Validate external URLs to allow only http(s) links and block javascript:/data: XSS schemes.
 */
export function safeExternalUrl(raw?: string | null): string | undefined {
  if (!raw) return undefined;
  const trimmed = raw.trim();
  if (!trimmed) return undefined;
  const normalized = /^www\./i.test(trimmed) ? `https://${trimmed}` : trimmed;
  try {
    const parsed = new URL(normalized);
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return parsed.href;
    }
  } catch {
    return undefined;
  }
  return undefined;
}

/**
 * Validate an email address strictly (requires valid local part, domain labels, and 2+ char TLD).
 */
export function isValidEmail(value: string): boolean {
  const email = value.trim();
  if (!email || email.length > 254 || /\s/.test(email)) return false;
  const parts = email.split("@");
  if (parts.length !== 2) return false;
  const [local, domain] = parts;
  if (!local || local.length > 64 || local.startsWith(".") || local.endsWith(".") || local.includes("..")) {
    return false;
  }
  if (!/^[a-zA-Z0-9._%+-]+$/.test(local)) return false;
  if (!domain || domain.length > 253 || !domain.includes(".") || domain.includes("..")) {
    return false;
  }
  const labels = domain.split(".");
  if (
    labels.some(
      (l) => !l || l.length > 63 || l.startsWith("-") || l.endsWith("-") || !/^[a-zA-Z0-9-]+$/.test(l)
    )
  ) {
    return false;
  }
  const tld = labels[labels.length - 1];
  return /^[a-zA-Z]{2,}$/.test(tld);
}

/**
 * Validate redirect paths to allow only safe same-origin relative routes (blocks //evil and external URLs).
 */
export function sanitizeNextPath(raw?: string | null, fallback: string = "/explore"): string {
  if (!raw) return fallback;
  const trimmed = raw.trim();
  if (!trimmed.startsWith("/") || trimmed.startsWith("//") || trimmed.startsWith("/\\")) {
    return fallback;
  }
  if (/[\r\n\x00]/.test(trimmed)) {
    return fallback;
  }
  return trimmed;
}
