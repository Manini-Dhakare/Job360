"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useUserStore } from "@/stores/user-store";
import { AnimatePresence, motion } from "framer-motion";
import {
  AlertCircle,
  ArrowRight,
  BadgeCheck,
  Bookmark,
  BrainCircuit,
  Building2,
  CheckCircle2,
  ChevronDown,
  Clock,
  Compass,
  ExternalLink,
  Heart,
  Kanban,
  LayoutGrid,
  List as ListIcon,
  MapPin,
  Plus,
  RefreshCw,
  Rows3,
  Search,
  SlidersHorizontal,
  Sparkles,
  X,
} from "lucide-react";
import { apiClient } from "@/lib/api";
import { formatPostedTimestamp, safeExternalUrl } from "@/lib/utils";
import { MatchScorePill } from "@/components/common/MatchScorePill";
import { CompanyBadge } from "@/components/common/CompanyBadge";
import { PageHeader, Skeleton, EmptyState } from "@/components/ui/Feedback";
import { Button } from "@/components/ui/Button";
import { Badge, Card } from "@/components/ui/Card";

const PENDING_APPLY_STORAGE_KEY = "job360_pending_apply";

interface PendingApplyJob {
  job_id: string;
  title: string;
  company_name: string;
  source_name: string;
  best_match_score: number;
  ats_score: number;
  opened_at: number;
}

interface ExploreJob {
  job_id: string;
  title: string;
  company_name: string;
  source_name: string;
  source_url: string;
  location: string;
  is_remote: boolean;
  min_yoe: number;
  salary_min?: number | null;
  salary_max?: number | null;
  description: string;
  posted_at?: string;
  is_saved: boolean;
  job_track?: "IT" | "NON_IT";
  best_match_score: number;
  job_match_score: number;
  resume_match_score: number;
  ats_score: number;
  matched_skills: string[];
  missing_skills: string[];
  is_walkin?: boolean;
}

function formatInrSalary(min?: number | null, max?: number | null): string | null {
  const fmt = (val: number) => {
    if (val >= 100000) return `₹${(val / 100000).toFixed(val % 100000 === 0 ? 0 : 1)}L`;
    if (val >= 1000) return `₹${Math.round(val / 1000)}K`;
    return `₹${val}`;
  };
  if (min && max && max > min) return `${fmt(min)} - ${fmt(max)}`;
  if (min) return `${fmt(min)}+`;
  if (max) return `Up to ${fmt(max)}`;
  return null;
}

type FreshnessFilter = "" | "24h" | "2d" | "3d" | "7d" | "15d" | "30d";
type JobTrackFilter = "" | "it" | "non_it";

const DATE_POSTED_OPTIONS: { value: FreshnessFilter; label: string }[] = [
  { value: "", label: "Any time" },
  { value: "24h", label: "Past 24 hours" },
  { value: "2d", label: "Past 2 days" },
  { value: "3d", label: "Past 3 days" },
  { value: "7d", label: "Past week" },
  { value: "15d", label: "Past 15 days" },
  { value: "30d", label: "Past month" },
];

export default function ExplorePage() {
  const router = useRouter();
  const resumeAtsScore = useUserStore((s) => s.resumeAtsScore);
  const [jobs, setJobs] = useState<ExploreJob[]>([]);
  const [selected, setSelected] = useState<ExploreJob | null>(null);
  const [safetyReminderJob, setSafetyReminderJob] = useState<ExploreJob | null>(null);
  const [easyApplyJob, setEasyApplyJob] = useState<ExploreJob | null>(null);
  const [applyEmail, setApplyEmail] = useState<string>("");
  const [applyCountryCode, setApplyCountryCode] = useState<string>("India (+91)");
  const [applyPhone, setApplyPhone] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);

  const [query, setQuery] = useState("");
  const [location, setLocation] = useState("");
  const [sourceFilter, setSourceFilter] = useState("");
  const [freshness, setFreshness] = useState<FreshnessFilter>("");
  const [jobTrack, setJobTrack] = useState<JobTrackFilter>("");
  const [datePostedOpen, setDatePostedOpen] = useState(false);
  const datePostedRef = useRef<HTMLDivElement>(null);
  const requestSeqRef = useRef(0);
  const [remoteOnly, setRemoteOnly] = useState(false);
  const [myRolesOnly, setMyRolesOnly] = useState(true);
  const [targetRoles, setTargetRoles] = useState<string[]>([]);
  const [customSkills, setCustomSkills] = useState<string[]>([]);
  const [showSkillInput, setShowSkillInput] = useState(false);
  const [skillInput, setSkillInput] = useState("");
  const [page, setPage] = useState(1);
  const [totalJobs, setTotalJobs] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [sortBy, setSortBy] = useState<"best_match" | "ats_score" | "recent" | "salary">("best_match");
  const [minMatch, setMinMatch] = useState<number>(0);
  const [quickChip, setQuickChip] = useState<"all" | "top_match" | "remote" | "applied" | "saved">("all");
  const [lastSyncedAt, setLastSyncedAt] = useState<Date>(() => new Date());
  const [, setNowTick] = useState<number>(Date.now());
  const [showScrollTop, setShowScrollTop] = useState(false);
  const [copiedLink, setCopiedLink] = useState(false);
  const searchInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const onScroll = () => setShowScrollTop(window.scrollY > 400);
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    const interval = setInterval(() => setNowTick(Date.now()), 30000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const isTyping =
        target?.tagName === "INPUT" ||
        target?.tagName === "TEXTAREA" ||
        target?.tagName === "SELECT" ||
        target?.isContentEditable;

      if (e.key === "/" && !isTyping) {
        e.preventDefault();
        searchInputRef.current?.focus();
      } else if (e.key === "Escape") {
        setSelected(null);
        setDatePostedOpen(false);
      }
    };
    const onPointerDown = (e: MouseEvent) => {
      if (datePostedRef.current && !datePostedRef.current.contains(e.target as Node)) {
        setDatePostedOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    document.addEventListener("mousedown", onPointerDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("mousedown", onPointerDown);
    };
  }, []);
  const [viewMode, setViewMode] = useState<"grid" | "list" | "compact">("grid");
  const [trackMessage, setTrackMessage] = useState<{
    text: string;
    isError?: boolean;
    showTrackerLink?: boolean;
  } | null>(null);
  const [initialized, setInitialized] = useState(false);
  const [initialJobId, setInitialJobId] = useState<string | null>(null);
  const [detailTab, setDetailTab] = useState<"details" | "company">("details");
  const [appliedJobIds, setAppliedJobIds] = useState<Set<string>>(new Set());
  const [viewedJobIds, setViewedJobIds] = useState<Set<string>>(new Set());
  const [trackedOtherIds, setTrackedOtherIds] = useState<Set<string>>(new Set());
  const [pendingApply, setPendingApply] = useState<PendingApplyJob | null>(null);
  const [confirmingApply, setConfirmingApply] = useState(false);
  const kanbanLoadPromiseRef = useRef<Promise<{
    appliedIds: Set<string>;
    viewedIds: Set<string>;
    otherIds: Set<string>;
  }> | null>(null);

  const loadAppliedJobIds = () => {
    const promise = (async () => {
      const appliedIds = new Set<string>();
      const viewedIds = new Set<string>();
      const otherIds = new Set<string>();
      try {
        const res = await apiClient.get("/applications/kanban");
        const cols = res.data?.data || {};
        for (const key of ["APPLIED", "INTERVIEWING", "OFFERED"]) {
          for (const card of cols[key] || []) {
            if (card?.job_id) appliedIds.add(card.job_id);
          }
        }
        for (const card of cols.VIEWED || []) {
          if (card?.job_id) viewedIds.add(card.job_id);
        }
        for (const key of ["WISHLIST", "REJECTED", "ARCHIVE"]) {
          for (const card of cols[key] || []) {
            if (card?.job_id) otherIds.add(card.job_id);
          }
        }
        setAppliedJobIds(appliedIds);
        setViewedJobIds(viewedIds);
        setTrackedOtherIds(otherIds);
      } catch {
        // Non-fatal if user has no tracked applications yet
      }
      return { appliedIds, viewedIds, otherIds };
    })();
    kanbanLoadPromiseRef.current = promise;
    return promise;
  };

  const checkPendingApply = () => {
    if (typeof window === "undefined") return;
    try {
      const raw = window.localStorage.getItem(PENDING_APPLY_STORAGE_KEY);
      if (!raw) return;
      const parsed = JSON.parse(raw) as PendingApplyJob;
      if (parsed?.job_id) {
        setPendingApply(parsed);
      }
    } catch {
      window.localStorage.removeItem(PENDING_APPLY_STORAGE_KEY);
    }
  };

  useEffect(() => {
    loadAppliedJobIds();
    checkPendingApply();

    const handleReturnToTab = () => {
      if (document.visibilityState === "visible") {
        checkPendingApply();
      }
    };
    const handleWindowFocus = () => checkPendingApply();

    const handleEscapeKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setSelected(null);
      }
    };

    document.addEventListener("visibilitychange", handleReturnToTab);
    window.addEventListener("focus", handleWindowFocus);
    window.addEventListener("keydown", handleEscapeKey);
    return () => {
      document.removeEventListener("visibilitychange", handleReturnToTab);
      window.removeEventListener("focus", handleWindowFocus);
      window.removeEventListener("keydown", handleEscapeKey);
    };
  }, []);

  const fetchJobs = async (
    overrideQuery?: string,
    overrideLocation?: string,
    overridePage?: number,
    overrideFreshness?: string,
    overrideJobTrack?: string
  ) => {
    const reqId = ++requestSeqRef.current;
    setLoading(true);
    try {
      const q = overrideQuery !== undefined ? overrideQuery : query;
      const loc = overrideLocation !== undefined ? overrideLocation : location;
      const activePage = overridePage !== undefined ? overridePage : page;
      const activeFreshness = overrideFreshness !== undefined ? overrideFreshness : freshness;
      const activeJobTrack = overrideJobTrack !== undefined ? overrideJobTrack : jobTrack;
      const params: Record<string, string | number | boolean> = {
        sort_by: sortBy === "salary" ? "best_match" : sortBy,
        match_roles: myRolesOnly,
        page: activePage,
        page_size: 20,
      };
      if (q.trim()) params.query = q.trim();
      if (loc.trim()) params.location = loc.trim();
      if (sourceFilter) params.source = sourceFilter;
      if (activeFreshness) params.freshness = activeFreshness;
      if (activeJobTrack) params.job_track = activeJobTrack;
      if (remoteOnly) params.remote = true;

      const res = await apiClient.get("/jobs/search", { params });
      if (reqId !== requestSeqRef.current) return;
      const payload = res.data.data || {};
      const list: ExploreJob[] = payload.jobs || [];
      const roles: string[] = payload.target_roles || [];
      setTargetRoles(roles);
      setTotalJobs(payload.total ?? list.length);
      setTotalPages(payload.total_pages ?? 1);
      if (payload.page && payload.page !== page) {
        setPage(payload.page);
      }
      const urlJobId =
        typeof window !== "undefined"
          ? new URLSearchParams(window.location.search).get("job_id") ||
            new URLSearchParams(window.location.search).get("jobId")
          : initialJobId;

      let directJob: ExploreJob | null = null;
      if (urlJobId) {
        directJob = list.find((j) => j.job_id === urlJobId) || null;
        if (!directJob) {
          try {
            const jobRes = await apiClient.get(`/jobs/${encodeURIComponent(urlJobId)}`);
            const fetched = jobRes?.data?.data ?? jobRes?.data;
            if (fetched?.job_id) {
              directJob = fetched as ExploreJob;
            }
          } catch {
            // ignore if job_id not found
          }
        }
      }

      if (reqId !== requestSeqRef.current) return;
      setJobs(list);
      setSelected((prev) => {
        if (prev) {
          return list.find((j) => j.job_id === prev.job_id) || prev;
        }
        if (urlJobId) {
          return directJob || list[0] || null;
        }
        if (q.trim() && list.length > 0) {
          return list[0];
        }
        return null;
      });
    } catch (err: unknown) {
      if (reqId !== requestSeqRef.current) return;
      setJobs([]);
      setSelected(null);
      const axiosErr = err as { response?: { status?: number; data?: { detail?: string; message?: string } }; message?: string };
      const detail = axiosErr?.response?.data?.detail || axiosErr?.response?.data?.message;
      const status = axiosErr?.response?.status;
      const message = axiosErr?.response
        ? detail
          ? `Backend error (${status}): ${detail}`
          : `Backend error (${status ?? "unknown"}): ${axiosErr?.message || "Request failed"}`
        : "Unable to reach the backend server. Make sure uvicorn is running on port 8000.";
      setTrackMessage({
        text: message,
        isError: true,
      });
    } finally {
      if (reqId === requestSeqRef.current) {
        setLoading(false);
      }
    }
  };

  useEffect(() => {
    if (!initialized && typeof window !== "undefined") {
      const sp = new URLSearchParams(window.location.search);
      const q = sp.get("query") || "";
      const loc = sp.get("location") || "";
      const jid = sp.get("job_id") || sp.get("jobId");
      const urlFreshness = sp.get("freshness") || "";
      const validFreshness = ["24h", "2d", "3d", "7d", "15d", "30d"].includes(urlFreshness)
        ? (urlFreshness as FreshnessFilter)
        : "";
      const urlTrack = (sp.get("job_track") || "").toLowerCase();
      const validTrack: JobTrackFilter =
        urlTrack === "it" || urlTrack === "non_it" ? (urlTrack as JobTrackFilter) : "";
      if (q) setQuery(q);
      if (loc) setLocation(loc);
      if (validFreshness) setFreshness(validFreshness);
      if (validTrack) setJobTrack(validTrack);
      if (jid) setInitialJobId(jid);
      setInitialized(true);
      fetchJobs(q, loc, 1, validFreshness, validTrack);
      return;
    }
    setPage(1);
    fetchJobs(undefined, undefined, 1);
  }, [sortBy, remoteOnly, sourceFilter, myRolesOnly, freshness, jobTrack]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setPage(1);
    fetchJobs(undefined, undefined, 1);
  };

  const handlePageChange = (nextPage: number) => {
    if (nextPage < 1 || nextPage > totalPages || nextPage === page) return;
    setPage(nextPage);
    fetchJobs(undefined, undefined, nextPage);
  };

  const handleSyncLive = async () => {
    setSyncing(true);
    try {
      const syncParams = query.trim() ? { query: query.trim() } : undefined;
      const res = await apiClient.post("/jobs/sync", null, {
        params: syncParams,
      });
      const inserted = res.data?.data?.inserted ?? 0;
      await fetchJobs();
      setTrackMessage({
        text:
          inserted > 0
            ? `Synced ${inserted} new India job${inserted === 1 ? "" : "s"} across portals.`
            : "India portals are up to date — no new duplicates added.",
      });
      setTimeout(() => setTrackMessage(null), 4000);
    } catch (err: unknown) {
      const axiosErr = err as { response?: { status?: number; data?: { detail?: string; message?: string } }; message?: string };
      const detail = axiosErr?.response?.data?.detail || axiosErr?.response?.data?.message;
      const status = axiosErr?.response?.status;
      const text = axiosErr?.response
        ? detail
          ? `Failed to sync live jobs (${status}): ${detail}`
          : `Failed to sync live jobs (${status ?? "unknown"}): ${axiosErr?.message || "Server timed out or returned an error."}`
        : "Failed to sync live jobs. Unable to reach the backend server.";
      setTrackMessage({
        text,
        isError: true,
      });
    } finally {
      setSyncing(false);
    }
  };

  const handleToggleSave = async (job: ExploreJob) => {
    if (job.is_saved) {
      await apiClient.delete(`/jobs/${job.job_id}/save`);
    } else {
      await apiClient.post(`/jobs/${job.job_id}/save`);
    }
    setJobs((prev) =>
      prev.map((j) => (j.job_id === job.job_id ? { ...j, is_saved: !j.is_saved } : j))
    );
    if (selected?.job_id === job.job_id) {
      setSelected({ ...selected, is_saved: !selected.is_saved });
    }
  };

  const handleTrackApplication = async (
    job: Pick<
      ExploreJob,
      "job_id" | "title" | "source_name" | "best_match_score" | "ats_score"
    >,
    status: "WISHLIST" | "VIEWED" | "APPLIED"
  ): Promise<boolean> => {
    try {
      const actionVerb =
        status === "APPLIED"
          ? "Applied via"
          : status === "VIEWED"
          ? "Viewed on"
          : "Wishlisted from";
      await apiClient.post("/applications", {
        job_id: job.job_id,
        status,
        notes: `${actionVerb} ${job.source_name} (Best Match ${Math.round(
          job.best_match_score
        )}%, ATS ${Math.round(job.ats_score)}%)`,
      });
      if (status === "APPLIED") {
        setAppliedJobIds((prev) => new Set(prev).add(job.job_id));
        setViewedJobIds((prev) => {
          const next = new Set(prev);
          next.delete(job.job_id);
          return next;
        });
        setTrackedOtherIds((prev) => {
          const next = new Set(prev);
          next.delete(job.job_id);
          return next;
        });
      } else if (status === "VIEWED") {
        setViewedJobIds((prev) => new Set(prev).add(job.job_id));
        setAppliedJobIds((prev) => {
          const next = new Set(prev);
          next.delete(job.job_id);
          return next;
        });
        setTrackedOtherIds((prev) => {
          const next = new Set(prev);
          next.delete(job.job_id);
          return next;
        });
      } else {
        setTrackedOtherIds((prev) => new Set(prev).add(job.job_id));
        setViewedJobIds((prev) => {
          const next = new Set(prev);
          next.delete(job.job_id);
          return next;
        });
        setAppliedJobIds((prev) => {
          const next = new Set(prev);
          next.delete(job.job_id);
          return next;
        });
      }
      setTrackMessage({
        text:
          status === "APPLIED"
            ? `Logged "${job.title}" to Applied in Application Tracker!`
            : status === "VIEWED"
            ? `Moved "${job.title}" to Viewed in Application Tracker!`
            : `Saved "${job.title}" to Wishlisted in Application Tracker!`,
        showTrackerLink: true,
      });
      setTimeout(() => setTrackMessage(null), 5000);
      return true;
    } catch (err: any) {
      const detail =
        err?.response?.data?.error?.message ||
        err?.response?.data?.detail ||
        "Unable to save application to tracker.";
      setTrackMessage({ text: detail, isError: true });
      setTimeout(() => setTrackMessage(null), 4000);
      return false;
    }
  };

  const logViewedJob = async (
    job: ExploreJob,
    notePrefix: string,
    skipIfWishlisted: boolean
  ) => {
    const initialSets = kanbanLoadPromiseRef.current
      ? await kanbanLoadPromiseRef.current
      : null;
    const isApplied =
      appliedJobIds.has(job.job_id) ||
      Boolean(initialSets?.appliedIds.has(job.job_id));
    const isOther =
      trackedOtherIds.has(job.job_id) ||
      Boolean(initialSets?.otherIds.has(job.job_id));
    const alreadyViewed =
      viewedJobIds.has(job.job_id) ||
      Boolean(initialSets?.viewedIds.has(job.job_id));

    if (isApplied || alreadyViewed || (skipIfWishlisted && isOther)) {
      return;
    }

    try {
      const res = await apiClient.post("/applications", {
        job_id: job.job_id,
        status: "VIEWED",
        notes: `${notePrefix} ${job.source_name} (Best Match ${Math.round(
          job.best_match_score
        )}%, ATS ${Math.round(job.ats_score)}%)`,
      });
      const savedStatus = res.data?.data?.status;
      if (savedStatus === "VIEWED") {
        setViewedJobIds((prev) => new Set(prev).add(job.job_id));
      }
    } catch {
      // Non-fatal background viewed log
    }
  };

  const handleSelectJob = (job: ExploreJob) => {
    setSelected(job);
    void logViewedJob(job, "Viewed profile from", true);
  };

  const handleApplyRedirect = (job: ExploreJob) => {
    void logViewedJob(job, "Visited", true);
    const payload: PendingApplyJob = {
      job_id: job.job_id,
      title: job.title,
      company_name: job.company_name,
      source_name: job.source_name,
      best_match_score: job.best_match_score,
      ats_score: job.ats_score,
      opened_at: Date.now(),
    };
    if (typeof window !== "undefined") {
      window.localStorage.setItem(PENDING_APPLY_STORAGE_KEY, JSON.stringify(payload));
      if (job.source_name === "LWD" && (!job.source_url || job.source_url.includes("/jobs/"))) {
        setPendingApply(payload);
      } else {
        const safeUrl = safeExternalUrl(job.source_url);
        if (safeUrl) {
          window.open(safeUrl, "_blank", "noopener,noreferrer");
        }
      }
    }
  };

  const clearPendingApply = () => {
    if (typeof window !== "undefined") {
      window.localStorage.removeItem(PENDING_APPLY_STORAGE_KEY);
    }
    setPendingApply(null);
  };

  const handleConfirmPendingApply = async (choice: "APPLIED" | "VIEWED" | "DISMISS") => {
    if (!pendingApply) return;
    const targetStatus = choice === "DISMISS" ? "VIEWED" : choice;
    setConfirmingApply(true);
    try {
      const saved = await handleTrackApplication(pendingApply, targetStatus);
      if (saved || choice === "DISMISS") {
        clearPendingApply();
        setSelected(null);
      }
    } finally {
      setConfirmingApply(false);
    }
  };

  return (
    <div className="space-y-2 -mt-2 sm:-mt-3">
      <PageHeader
        title="Explore India Jobs"
        badge={<Badge variant="indigo">{totalJobs} India Roles</Badge>}
        actions={
          <>
            <Link
              href="/resumes"
              title="Active Resume ATS Score (consistent across all companies)"
              className="inline-flex items-center gap-2.5 px-3 py-1.5 rounded-xl bg-indigo-50 border border-indigo-200/80 text-brand-indigo text-xs font-bold tabular-nums hover:bg-indigo-100/70 transition"
            >
              {resumeAtsScore !== null ? (
                <>
                  {(() => {
                    const pct = Math.max(0, Math.min(100, Math.round(resumeAtsScore)));
                    const size = 42;
                    const strokeWidth = 4;
                    const r = (size - strokeWidth) / 2;
                    const c = 2 * Math.PI * r;
                    const offset = c - (pct / 100) * c;
                    return (
                      <span
                        className="relative inline-flex items-center justify-center shrink-0"
                        style={{ width: size, height: size }}
                      >
                        <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="-rotate-90">
                          <circle
                            cx={size / 2}
                            cy={size / 2}
                            r={r}
                            fill="none"
                            stroke="currentColor"
                            strokeWidth={strokeWidth}
                            className="text-indigo-200/80"
                          />
                          <circle
                            cx={size / 2}
                            cy={size / 2}
                            r={r}
                            fill="none"
                            stroke="currentColor"
                            strokeWidth={strokeWidth}
                            strokeDasharray={c}
                            strokeDashoffset={offset}
                            strokeLinecap="round"
                            className="text-brand-indigo transition-all duration-500 ease-out"
                          />
                        </svg>
                        <span className="absolute inset-0 flex items-center justify-center text-[11px] font-extrabold text-brand-indigo leading-none">
                          {pct}
                          <span className="text-[8px] font-bold">%</span>
                        </span>
                      </span>
                    );
                  })()}
                  <span>ATS Score</span>
                </>
              ) : (
                <>
                  <span className="w-2 h-2 rounded-full bg-brand-indigo" />
                  <span>ATS Score: Upload Resume</span>
                </>
              )}
            </Link>
            <div className="flex items-center gap-2.5">
              <span className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-50 border border-emerald-200/80 text-[11px] font-semibold text-emerald-700">
                <span className="relative flex h-2 w-2">
                  <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
                  <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500" />
                </span>
                {(() => {
                  const mins = Math.floor((Date.now() - lastSyncedAt.getTime()) / 60000);
                  return mins < 1 ? "Live • Just now" : `Live • ${mins}m ago`;
                })()}
              </span>
              <Button
                variant="outline"
                onClick={async () => {
                  await handleSyncLive();
                  setLastSyncedAt(new Date());
                }}
                loading={syncing}
              >
                <RefreshCw className={`w-4 h-4 ${syncing ? "hidden" : ""}`} />
                {syncing ? "Syncing India Portals..." : "Sync Live India Jobs"}
              </Button>
            </div>
          </>
        }
      />

      {/* Search & Filters */}
      <Card className="p-3 sticky top-16 z-20 bg-white/95 backdrop-blur-md shadow-sm -mt-1">
        <form
          onSubmit={handleSearchSubmit}
          className="flex flex-col md:flex-row md:flex-wrap xl:flex-nowrap gap-2 items-stretch md:items-center"
        >
          <div className="flex-1 min-w-[200px] relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-2.5" />
            <input
              ref={searchInputRef}
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Role, skill, or company... (press /)"
              className="w-full pl-10 pr-3 py-2 rounded-xl border border-slate-200 bg-slate-50/50 focus:bg-white text-sm focus:outline-none focus:ring-2 focus:ring-brand-indigo/30 focus:border-brand-indigo transition"
            />
          </div>

          <div className="w-full md:w-36 xl:w-40 relative shrink-0">
            <MapPin className="w-4 h-4 text-slate-400 absolute left-3.5 top-2.5" />
            <input
              type="text"
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              placeholder="Location..."
              className="w-full pl-10 pr-3 py-2 rounded-xl border border-slate-200 bg-slate-50/50 focus:bg-white text-sm focus:outline-none focus:ring-2 focus:ring-brand-indigo/30 focus:border-brand-indigo transition"
            />
          </div>

          <div className="w-full md:w-40 shrink-0">
            <select
              value={sourceFilter}
              onChange={(e) => setSourceFilter(e.target.value)}
              className="w-full px-2.5 py-2 rounded-xl border border-slate-200 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
            >
              <option value="">All India Portals</option>
              <option value="Naukri">Naukri (Apify)</option>
              <option value="LinkedIn">LinkedIn (Apify)</option>
              <option value="We Work Remotely">We Work Remotely</option>
              <option value="Indeed">Indeed India</option>
              <option value="Foundit">Foundit</option>
              <option value="Adzuna">Adzuna India</option>
              <option value="Careerjet">Careerjet India</option>
              <option value="Jooble">Jooble India</option>
              <option value="Greenhouse">Greenhouse ATS</option>
              <option value="Lever">Lever ATS</option>
              <option value="Ashby">Ashby ATS</option>
              <option value="SmartRecruiters">SmartRecruiters ATS</option>
              <option value="Workday">Workday ATS</option>
              <option value="Jobicy">Jobicy</option>
              <option value="RemoteOK">RemoteOK</option>
              <option value="Remotive">Remotive</option>
              <option value="Arbeitnow">Arbeitnow</option>
              <option value="Company Career">Company Portals</option>
            </select>
          </div>

          <div ref={datePostedRef} className="w-full md:w-44 relative shrink-0">
            {(() => {
              const selectedLabel =
                DATE_POSTED_OPTIONS.find((opt) => opt.value === freshness)?.label ?? "Any time";
              return (
                <>
                  <button
                    type="button"
                    aria-label="Date Posted filter"
                    aria-haspopup="listbox"
                    aria-expanded={datePostedOpen}
                    onClick={() => setDatePostedOpen((prev) => !prev)}
                    className={`w-full flex items-center justify-between gap-2 px-2.5 py-2 rounded-xl border text-sm bg-white transition cursor-pointer focus:outline-none focus:ring-2 focus:ring-brand-indigo/30 ${
                      freshness
                        ? "border-emerald-400 text-slate-900 font-medium bg-emerald-50/40"
                        : "border-slate-200 text-slate-700 hover:bg-slate-50"
                    }`}
                  >
                    <span className="flex items-center gap-1.5 min-w-0 truncate">
                      <Clock className={`w-3.5 h-3.5 shrink-0 ${freshness ? "text-emerald-600" : "text-slate-400"}`} />
                      <span className="truncate">{freshness ? selectedLabel : "Date Posted"}</span>
                    </span>
                    <ChevronDown
                      className={`w-3.5 h-3.5 shrink-0 text-slate-400 transition-transform ${
                        datePostedOpen ? "rotate-180" : ""
                      }`}
                    />
                  </button>

                  {datePostedOpen && (
                    <div
                      role="radiogroup"
                      aria-label="Date Posted"
                      className="absolute left-0 mt-2 w-56 rounded-xl border border-slate-200 bg-white shadow-xl p-3 z-40"
                    >
                      <p className="text-sm font-semibold text-slate-900 px-1 pb-2">
                        Date Posted
                      </p>
                      <div className="space-y-0.5">
                        {DATE_POSTED_OPTIONS.map((opt) => {
                          const isActive = freshness === opt.value;
                          return (
                            <button
                              key={opt.value || "any"}
                              type="button"
                              role="radio"
                              aria-checked={isActive}
                              onClick={() => {
                                setFreshness(opt.value);
                                setDatePostedOpen(false);
                              }}
                              className={`w-full flex items-center gap-2.5 px-1.5 py-1.5 rounded-lg text-left text-sm transition cursor-pointer ${
                                isActive
                                  ? "text-slate-900 font-semibold bg-emerald-50/70"
                                  : "text-slate-700 hover:bg-slate-50"
                              }`}
                            >
                              <span
                                className={`w-4 h-4 rounded-full border-2 flex items-center justify-center shrink-0 transition ${
                                  isActive
                                    ? "border-emerald-600 bg-emerald-600/10"
                                    : "border-slate-300 bg-white"
                                }`}
                              >
                                {isActive && (
                                  <span className="w-2 h-2 rounded-full bg-emerald-600" />
                                )}
                              </span>
                              <span>{opt.label}</span>
                            </button>
                          );
                        })}
                      </div>
                      <div className="mt-2.5 pt-2 border-t border-slate-100 px-1">
                        <p className="text-xs text-slate-500">
                          Selected:{" "}
                          <span className="font-medium text-slate-700">
                            {selectedLabel}
                          </span>
                        </p>
                      </div>
                    </div>
                  )}
                </>
              );
            })()}
          </div>

          <div className="w-full md:w-44 shrink-0">
            <select
              value={sortBy}
              onChange={(e) =>
                setSortBy(e.target.value as "best_match" | "ats_score" | "recent" | "salary")
              }
              className="w-full px-2.5 py-2 rounded-xl border border-slate-200 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
            >
              <option value="best_match">Sort: Best Match %</option>
              <option value="ats_score">Sort: ATS Match %</option>
              <option value="recent">Sort: Most Recent</option>
              <option value="salary">Sort: Highest Salary</option>
            </select>
          </div>

          <div className="w-full md:w-24 shrink-0">
            <select
              value={minMatch}
              onChange={(e) => setMinMatch(Number(e.target.value))}
              aria-label="Minimum Match Percentage"
              className="w-full px-2 py-2 rounded-xl border border-slate-200 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
            >
              <option value={0}>Any %</option>
              <option value={40}>40%+</option>
              <option value={70}>70%+</option>
            </select>
          </div>

          <div className="w-full md:w-auto shrink-0">
            <Button type="submit" size="sm" className="w-full md:w-auto">
              Search
            </Button>
          </div>
        </form>

        {/* One-Click Filter Chips + IT/Non-IT Track + View Mode */}
        <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            <div
              role="group"
              aria-label="IT and Non-IT job filter"
              className="inline-flex items-center rounded-full bg-slate-100 p-0.5 border border-slate-200 mr-1"
            >
              {(
                [
                  { id: "", label: "All Tracks" },
                  { id: "it", label: "IT Jobs" },
                  { id: "non_it", label: "Non-IT Jobs" },
                ] as { id: JobTrackFilter; label: string }[]
              ).map((track) => {
                const active = jobTrack === track.id;
                return (
                  <button
                    key={track.id || "all"}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setJobTrack(track.id)}
                    className={`px-3 py-1 rounded-full text-xs font-semibold transition cursor-pointer ${
                      active
                        ? "bg-brand-indigo text-white shadow-xs"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    {track.label}
                  </button>
                );
              })}
            </div>
            <span className="hidden sm:inline-block h-4 w-px bg-slate-200 mx-0.5" aria-hidden="true" />
            {[
              { id: "all", label: "All" },
              { id: "top_match", label: "70%+ Match" },
              { id: "remote", label: "Remote" },
              { id: "applied", label: "Applied" },
              { id: "saved", label: "Saved" },
            ].map((chip) => {
              const active = quickChip === chip.id;
              return (
                <button
                  key={chip.id}
                  type="button"
                  onClick={() =>
                    setQuickChip(
                      chip.id as "all" | "top_match" | "remote" | "applied" | "saved"
                    )
                  }
                  className={`px-3 py-1 rounded-full text-xs font-semibold transition border ${
                    active
                      ? "bg-brand-indigo text-white border-brand-indigo shadow-xs"
                      : "bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100"
                  }`}
                >
                  {chip.label}
                </button>
              );
            })}
          </div>

          <select
            value={viewMode}
            onChange={(e) => setViewMode(e.target.value as "grid" | "list" | "compact")}
            aria-label="Job display view mode"
            className="px-3 py-1.5 rounded-xl text-xs font-semibold bg-white border border-slate-200 text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-brand-indigo/30 cursor-pointer shrink-0"
          >
            <option value="grid">View: Grid</option>
            <option value="list">View: List</option>
            <option value="compact">View: Compact</option>
          </select>
        </div>

        <div className="mt-2 pt-2 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2 min-w-0">
            {targetRoles.length > 0 ? (
              <>
                <div className="flex flex-wrap items-center gap-1.5 text-xs text-brand-muted">
                  <span className="font-semibold text-brand-slate">
                    {myRolesOnly ? "Filtered for your registered roles:" : "Your registered roles:"}
                  </span>
                  {targetRoles.map((role) => (
                    <Badge key={role} variant={myRolesOnly ? "indigo" : "default"}>
                      <span className="inline-flex items-center gap-1">
                        {role}
                        <button
                          type="button"
                          aria-label={`Remove ${role}`}
                          onClick={() => {
                            const next = targetRoles.filter((r) => r !== role);
                            setTargetRoles(next);
                            if (next.length === 0) setMyRolesOnly(false);
                          }}
                          className="ml-0.5 rounded-full p-0.5 hover:bg-black/10 transition cursor-pointer"
                        >
                          <X className="w-3 h-3" />
                        </button>
                      </span>
                    </Badge>
                  ))}
                  {customSkills.map((skill) => (
                    <Badge key={skill} variant="indigo">
                      <span className="inline-flex items-center gap-1">
                        {skill}
                        <button
                          type="button"
                          aria-label={`Remove ${skill}`}
                          onClick={() => setCustomSkills((prev) => prev.filter((s) => s !== skill))}
                          className="ml-0.5 rounded-full p-0.5 hover:bg-black/10 transition cursor-pointer"
                        >
                          <X className="w-3 h-3" />
                        </button>
                      </span>
                    </Badge>
                  ))}
                  {showSkillInput ? (
                    <span className="inline-flex items-center gap-1">
                      <input
                        type="text"
                        value={skillInput}
                        onChange={(e) => setSkillInput(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") {
                            e.preventDefault();
                            const trimmed = skillInput.trim();
                            if (trimmed && !customSkills.includes(trimmed)) {
                              setCustomSkills((prev) => [...prev, trimmed]);
                              setQuery((prev) => (prev ? `${prev} ${trimmed}` : trimmed));
                            }
                            setSkillInput("");
                            setShowSkillInput(false);
                          }
                        }}
                        placeholder="e.g. Software Engineer"
                        autoFocus
                        className="h-6 w-32 rounded-lg border border-indigo-300 bg-white px-2 text-xs text-brand-slate focus:outline-none focus:ring-1 focus:ring-brand-indigo"
                      />
                      <button
                        type="button"
                        onClick={() => {
                          const trimmed = skillInput.trim();
                          if (trimmed && !customSkills.includes(trimmed)) {
                            setCustomSkills((prev) => [...prev, trimmed]);
                            setQuery((prev) => (prev ? `${prev} ${trimmed}` : trimmed));
                          }
                          setSkillInput("");
                          setShowSkillInput(false);
                        }}
                        className="h-6 px-2 rounded-lg bg-brand-indigo text-white text-xs font-semibold hover:bg-indigo-700 cursor-pointer"
                      >
                        Add
                      </button>
                      <button
                        type="button"
                        aria-label="Cancel add skill"
                        onClick={() => {
                          setSkillInput("");
                          setShowSkillInput(false);
                        }}
                        className="p-0.5 text-slate-400 hover:text-slate-600 cursor-pointer"
                      >
                        <X className="w-3.5 h-3.5" />
                      </button>
                    </span>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setShowSkillInput(true)}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full border border-dashed border-indigo-300 text-xs font-semibold text-brand-indigo hover:bg-indigo-50 transition cursor-pointer"
                    >
                      <Plus className="w-3 h-3" />
                      Add job
                    </button>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => setMyRolesOnly((prev) => !prev)}
                  className="text-xs font-semibold text-brand-indigo hover:underline cursor-pointer"
                >
                  {myRolesOnly ? "Show all roles instead" : "Filter to my roles only"}
                </button>
              </>
            ) : (
              <span className="text-xs text-brand-muted">
                Showing {jobs.length} of {totalJobs} matching India jobs
              </span>
            )}
          </div>

        </div>
      </Card>

      {trackMessage && (
        <div
          className={`p-3.5 rounded-xl border text-sm font-medium flex flex-wrap items-center justify-between gap-2 ${
            trackMessage.isError
              ? "bg-rose-50 border-rose-200 text-rose-800"
              : "bg-emerald-50 border-emerald-200 text-emerald-800"
          }`}
        >
          <div className="flex items-center gap-2">
            {trackMessage.isError ? (
              <AlertCircle className="w-4 h-4 shrink-0" />
            ) : (
              <CheckCircle2 className="w-4 h-4 shrink-0" />
            )}
            <span>{trackMessage.text}</span>
          </div>
          {trackMessage.showTrackerLink && (
            <button
              onClick={() => router.push("/tracker")}
              className="inline-flex items-center gap-1.5 text-xs font-bold text-emerald-900 underline hover:text-emerald-700 cursor-pointer"
            >
              <Kanban className="w-3.5 h-3.5" />
              View in Applied Tracker
            </button>
          )}
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
          {[1, 2, 3, 4, 5, 6].map((n) => (
            <div
              key={n}
              className="rounded-2xl border border-slate-200/90 bg-white p-5 flex flex-col justify-between gap-4 h-64"
            >
              <div className="space-y-3.5">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <Skeleton className="w-10 h-10 rounded-full" />
                    <Skeleton className="h-6 w-28 rounded-full" />
                  </div>
                  <Skeleton className="w-8 h-8 rounded-full" />
                </div>
                <div className="space-y-2">
                  <Skeleton className="h-3 w-24 rounded" />
                  <Skeleton className="h-5 w-4/5 rounded" />
                  <Skeleton className="h-3 w-3/5 rounded" />
                </div>
                <div className="flex gap-1.5 pt-1">
                  <Skeleton className="h-5 w-14 rounded-md" />
                  <Skeleton className="h-5 w-16 rounded-md" />
                  <Skeleton className="h-5 w-12 rounded-md" />
                </div>
              </div>
              <div className="pt-3.5 border-t border-slate-100 flex items-center justify-between">
                <Skeleton className="h-6 w-24 rounded-full" />
                <Skeleton className="h-8 w-20 rounded-full" />
              </div>
            </div>
          ))}
        </div>
      ) : jobs.filter((j) => {
          if (minMatch > 0 && j.best_match_score < minMatch) return false;
          if (quickChip === "top_match" && j.best_match_score < 70) return false;
          if (quickChip === "remote" && !j.is_remote) return false;
          if (quickChip === "applied" && !appliedJobIds.has(j.job_id)) return false;
          return true;
        }).length === 0 ? (
        <EmptyState
          icon={<Compass className="w-6 h-6" />}
          title="No jobs match your current filters"
          description="Try resetting your filters or sync fresh opportunities from India portals."
          action={
            <div className="flex flex-wrap items-center justify-center gap-2">
              {(query || location || sourceFilter || freshness || jobTrack || remoteOnly || minMatch > 0 || quickChip !== "all") && (
                <Button
                  variant="primary"
                  onClick={() => {
                    setQuery("");
                    setLocation("");
                    setSourceFilter("");
                    setFreshness("");
                    setJobTrack("");
                    setRemoteOnly(false);
                    setMinMatch(0);
                    setQuickChip("all");
                  }}
                >
                  Reset Filters
                </Button>
              )}
              <Button variant="outline" onClick={handleSyncLive}>
                <RefreshCw className="w-4 h-4" />
                Sync Live India Jobs
              </Button>
            </div>
          }
        />
      ) : (
        <div className="space-y-6">
          {viewMode === "grid" ? (
            /* 3-Column Job Card Grid (Screenshot 1 format) */
            <motion.div
              key={quickChip}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.2, ease: "easeOut" }}
              className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5"
            >
              {jobs
                .filter((j) => {
                  if (minMatch > 0 && j.best_match_score < minMatch) return false;
                  if (quickChip === "top_match" && j.best_match_score < 70) return false;
                  if (quickChip === "remote" && !j.is_remote) return false;
                  if (quickChip === "applied" && !appliedJobIds.has(j.job_id)) return false;
                  if (quickChip === "saved" && !j.is_saved) return false;
                  return true;
                })
                .sort((a, b) => {
                  if (sortBy === "salary") {
                    const salA = a.salary_max || a.salary_min || 0;
                    const salB = b.salary_max || b.salary_min || 0;
                    return salB - salA;
                  }
                  return 0;
                })
                .map((job) => {
                const isSelected = selected?.job_id === job.job_id;
                const salaryLabel = formatInrSalary(job.salary_min, job.salary_max);
                const companyInitial = (job.company_name || "C").trim().charAt(0).toUpperCase();
                const isApplied = appliedJobIds.has(job.job_id);
                const isViewed = !isApplied && viewedJobIds.has(job.job_id);

                return (
                  <div
                    key={job.job_id}
                    onClick={() => handleSelectJob(job)}
                    className={`group rounded-2xl border p-5 cursor-pointer transition-all duration-200 flex flex-col justify-between gap-4 hover:-translate-y-1.5 ${
                      isSelected
                        ? "bg-brand-indigo text-white border-brand-indigo shadow-xl -translate-y-0.5"
                        : "bg-white text-brand-slate border-slate-200/70 shadow-[0_2px_10px_-3px_rgba(15,23,42,0.06)] hover:border-indigo-400 hover:shadow-[0_12px_28px_-6px_rgba(79,70,229,0.16)]"
                    }`}
                  >
                    {/* Top Row: Avatar + Date Pill + Bookmark */}
                    <div className="space-y-3.5">
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2.5 min-w-0">
                          <CompanyBadge
                            companyName={job.company_name}
                            size="md"
                            isSelected={isSelected}
                          />
                          <span
                            className={`inline-flex items-center gap-1 px-3 py-1 rounded-full text-[11px] font-medium border truncate ${
                              isSelected
                                ? "bg-indigo-700/80 border-indigo-400/50 text-white"
                                : "bg-slate-50 border-slate-200 text-slate-600"
                            }`}
                          >
                            {formatPostedTimestamp(job.posted_at)}
                          </span>
                        </div>

                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            handleToggleSave(job);
                          }}
                          aria-label={job.is_saved ? "Unsave job" : "Save job"}
                          className={`w-9 h-9 rounded-full border flex items-center justify-center transition shrink-0 cursor-pointer ${
                            job.is_saved
                              ? "bg-indigo-50 border-indigo-200 text-brand-indigo"
                              : isSelected
                              ? "border-indigo-300/60 text-white hover:bg-indigo-700"
                              : "border-slate-200 text-brand-indigo/70 hover:text-brand-indigo hover:bg-indigo-50"
                          }`}
                        >
                          <Bookmark className={`w-4 h-4 ${job.is_saved ? "fill-brand-indigo" : ""}`} />
                        </button>
                      </div>

                      {/* Company + Verified + Job Title */}
                      <div className="space-y-1">
                        <p
                          className={`text-xs font-semibold flex items-center gap-1.5 ${
                            isSelected ? "text-indigo-100" : "text-slate-600"
                          }`}
                        >
                          <span className="truncate">{job.company_name}</span>
                          <BadgeCheck className={`w-4 h-4 shrink-0 ${isSelected ? "text-emerald-300" : "text-emerald-500"}`} />
                        </p>
                        <h3 className="text-lg font-extrabold tracking-tight leading-snug line-clamp-2">
                          {job.title}
                        </h3>
                      </div>

                      {/* Compact Tags + Salary / Location */}
                      <div className="space-y-1.5">
                        <div
                          className={`flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs ${
                            isSelected ? "text-indigo-100" : "text-brand-muted"
                          }`}
                        >
                          <span
                            className={`px-2 py-0.5 rounded-md text-[11px] font-semibold ${
                              isSelected
                                ? "bg-indigo-700/70 text-indigo-100"
                                : job.is_remote
                                  ? "bg-sky-50 text-sky-700 border border-sky-200/70"
                                  : "bg-slate-100 text-slate-600"
                            }`}
                          >
                            {job.is_remote ? "Remote" : "On-site"}
                          </span>
                          <span
                            className={`px-2 py-0.5 rounded-md text-[11px] font-medium ${
                              isSelected
                                ? "bg-indigo-700/70 text-indigo-100"
                                : "bg-slate-100 text-slate-600"
                            }`}
                          >
                            {job.min_yoe > 0 ? `${job.min_yoe}+ yrs` : "Entry / Any"}
                          </span>
                          {salaryLabel && (
                            <span
                              className={`px-2 py-0.5 rounded-md text-[11px] font-semibold tabular-nums ${
                                isSelected
                                  ? "bg-indigo-700/70 text-white"
                                  : "bg-emerald-50 text-emerald-700 border border-emerald-200/70"
                              }`}
                            >
                              {salaryLabel}
                            </span>
                          )}
                        </div>
                        <p
                          className={`text-xs font-medium truncate ${
                            isSelected ? "text-indigo-100" : "text-slate-500"
                          }`}
                        >
                          {job.location} &bull; {job.source_name}
                        </p>

                        {job.matched_skills && job.matched_skills.length > 0 && (
                          <div className="flex flex-wrap items-center gap-1 pt-1">
                            {job.matched_skills.slice(0, 3).map((skill) => (
                              <span
                                key={skill}
                                className={`px-2 py-0.5 rounded-md text-[10px] font-medium ${
                                  isSelected
                                    ? "bg-indigo-700/70 text-indigo-100"
                                    : "bg-emerald-50 text-emerald-700 border border-emerald-200/70"
                                }`}
                              >
                                {skill}
                              </span>
                            ))}
                            {job.matched_skills.length > 3 && (
                              <span
                                className={`px-1.5 py-0.5 rounded-md text-[10px] font-medium ${
                                  isSelected ? "text-indigo-200" : "text-slate-500"
                                }`}
                              >
                                +{job.matched_skills.length - 3} more
                              </span>
                            )}
                          </div>
                        )}
                      </div>
                    </div>

                    {/* Card Footer: Match/ATS & Details Pill Button */}
                    <div
                      className={`pt-3.5 border-t flex items-center justify-between gap-2 ${
                        isSelected ? "border-indigo-400/40" : "border-slate-100"
                      }`}
                    >
                      <div className="flex flex-wrap items-center gap-1.5">
                        <MatchScorePill score={job.best_match_score} />
                        {isApplied && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                            <CheckCircle2 className="w-3 h-3" />
                            Applied
                          </span>
                        )}
                        {isViewed && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-sky-50 text-sky-700 border border-sky-200">
                            Viewed
                          </span>
                        )}
                      </div>

                      <div className="flex items-center gap-1.5 shrink-0">
                        <Link
                          href={`/resumes?job_id=${encodeURIComponent(job.job_id)}`}
                          onClick={(e) => e.stopPropagation()}
                          className={`px-2.5 py-1.5 rounded-full text-xs font-semibold transition-all md:opacity-0 md:group-hover:opacity-100 ${
                            isSelected
                              ? "text-indigo-100 hover:bg-indigo-700/60"
                              : "text-slate-600 hover:text-brand-indigo hover:bg-indigo-50"
                          }`}
                        >
                          Tailor
                        </Link>
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            handleSelectJob(job);
                          }}
                        className={`px-4 py-1.5 rounded-full text-xs font-semibold transition shrink-0 cursor-pointer ${
                          isSelected
                            ? "bg-white text-brand-indigo hover:bg-indigo-50"
                            : "bg-brand-indigo text-white hover:bg-indigo-700"
                        }`}
                      >
                        Details
                      </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </motion.div>
          ) : viewMode === "list" ? (
            /* Full-Width List View */
            <div className="space-y-3">
              {jobs
                .filter((j) => {
                  if (minMatch > 0 && j.best_match_score < minMatch) return false;
                  if (quickChip === "top_match" && j.best_match_score < 70) return false;
                  if (quickChip === "remote" && !j.is_remote) return false;
                  if (quickChip === "applied" && !appliedJobIds.has(j.job_id)) return false;
                  if (quickChip === "saved" && !j.is_saved) return false;
                  return true;
                })
                .sort((a, b) => {
                  if (sortBy === "salary") {
                    const salA = a.salary_max || a.salary_min || 0;
                    const salB = b.salary_max || b.salary_min || 0;
                    return salB - salA;
                  }
                  return 0;
                })
                .map((job) => {
                const isSelected = selected?.job_id === job.job_id;
                const salaryLabel = formatInrSalary(job.salary_min, job.salary_max);
                const companyInitial = (job.company_name || "C").trim().charAt(0).toUpperCase();
                const isApplied = appliedJobIds.has(job.job_id);
                const isViewed = !isApplied && viewedJobIds.has(job.job_id);

                return (
                  <div
                    key={job.job_id}
                    onClick={() => handleSelectJob(job)}
                    className={`rounded-2xl border p-4 sm:p-5 cursor-pointer transition-all duration-200 flex flex-col md:flex-row md:items-center justify-between gap-4 hover:-translate-y-0.5 ${
                      isSelected
                        ? "bg-brand-indigo text-white border-brand-indigo shadow-lg"
                        : "bg-white text-brand-slate border-slate-200/90 hover:border-indigo-300 hover:shadow-lg shadow-2xs"
                    }`}
                  >
                    <div className="flex items-start gap-3.5 min-w-0 flex-1">
                      <CompanyBadge
                        companyName={job.company_name}
                        size="lg"
                        isSelected={isSelected}
                      />
                      <div className="min-w-0 space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={`text-xs font-semibold inline-flex items-center gap-1 ${
                              isSelected ? "text-indigo-100" : "text-slate-600"
                            }`}
                          >
                            {job.company_name}
                            <BadgeCheck className={`w-3.5 h-3.5 ${isSelected ? "text-emerald-300" : "text-emerald-500"}`} />
                          </span>
                          {job.is_walkin && (
                            <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-bold bg-amber-100 text-amber-800 border border-amber-200">
                              Walk-in
                            </span>
                          )}
                          <span
                            className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-medium border ${
                              isSelected
                                ? "bg-indigo-700/80 border-indigo-400/50 text-white"
                                : "bg-slate-50 border-slate-200 text-slate-600"
                            }`}
                          >
                            {formatPostedTimestamp(job.posted_at)}
                          </span>
                        </div>
                        <h3 className="text-base font-extrabold tracking-tight leading-snug">{job.title}</h3>
                        <p
                          className={`text-xs flex flex-wrap items-center gap-x-2.5 gap-y-1 ${
                            isSelected ? "text-indigo-100" : "text-brand-muted"
                          }`}
                        >
                          <span>{job.is_remote ? "Remote" : "On-site"}</span>
                          <span>&bull;</span>
                          <span>{job.min_yoe > 0 ? `${job.min_yoe}+ yrs` : "Entry / Any"}</span>
                          <span>&bull;</span>
                          <span>{job.source_name}</span>
                          <span>&bull;</span>
                          <span className={`font-semibold ${isSelected ? "text-white" : "text-slate-700"}`}>
                            {salaryLabel ? `${salaryLabel}  •  ${job.location}` : job.location}
                          </span>
                        </p>
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 shrink-0">
                      <MatchScorePill score={job.best_match_score} />
                      {isApplied && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                          <CheckCircle2 className="w-3 h-3" />
                          Applied
                        </span>
                      )}
                      {isViewed && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-sky-50 text-sky-700 border border-sky-200">
                          Viewed
                        </span>
                      )}
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          handleToggleSave(job);
                        }}
                        aria-label={job.is_saved ? "Unsave job" : "Save job"}
                        className={`w-8 h-8 rounded-full border flex items-center justify-center transition cursor-pointer ${
                          job.is_saved
                            ? "bg-indigo-50 border-indigo-200 text-brand-indigo"
                            : isSelected
                            ? "border-indigo-300/60 text-white hover:bg-indigo-700"
                            : "border-slate-200 text-brand-indigo/70 hover:text-brand-indigo hover:bg-indigo-50"
                        }`}
                      >
                        <Bookmark className={`w-4 h-4 ${job.is_saved ? "fill-brand-indigo" : ""}`} />
                      </button>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <Link
                          href={`/resumes?job_id=${encodeURIComponent(job.job_id)}`}
                          onClick={(e) => e.stopPropagation()}
                          className={`px-2.5 py-1.5 rounded-full text-xs font-semibold transition-all md:opacity-0 md:group-hover:opacity-100 ${
                            isSelected
                              ? "text-indigo-100 hover:bg-indigo-700/60"
                              : "text-slate-600 hover:text-brand-indigo hover:bg-indigo-50"
                          }`}
                        >
                          Tailor
                        </Link>
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            handleSelectJob(job);
                          }}
                        className={`px-4 py-1.5 rounded-full text-xs font-semibold transition cursor-pointer ${
                          isSelected
                            ? "bg-white text-brand-indigo hover:bg-indigo-50"
                            : "bg-brand-indigo text-white hover:bg-indigo-700"
                        }`}
                      >
                        Details
                      </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            /* High-Density Compact View */
            <div className="rounded-2xl bg-white border border-slate-200/90 divide-y divide-slate-100 overflow-hidden shadow-2xs">
              {jobs
                .filter((j) => {
                  if (minMatch > 0 && j.best_match_score < minMatch) return false;
                  if (quickChip === "top_match" && j.best_match_score < 70) return false;
                  if (quickChip === "remote" && !j.is_remote) return false;
                  if (quickChip === "applied" && !appliedJobIds.has(j.job_id)) return false;
                  if (quickChip === "saved" && !j.is_saved) return false;
                  return true;
                })
                .sort((a, b) => {
                  if (sortBy === "salary") {
                    const salA = a.salary_max || a.salary_min || 0;
                    const salB = b.salary_max || b.salary_min || 0;
                    return salB - salA;
                  }
                  return 0;
                })
                .map((job) => {
                const isSelected = selected?.job_id === job.job_id;
                const companyInitial = (job.company_name || "C").trim().charAt(0).toUpperCase();
                const isApplied = appliedJobIds.has(job.job_id);
                const isViewed = !isApplied && viewedJobIds.has(job.job_id);

                return (
                  <div
                    key={job.job_id}
                    onClick={() => handleSelectJob(job)}
                    className={`px-4 py-2.5 cursor-pointer transition flex flex-wrap sm:flex-nowrap items-center justify-between gap-3 ${
                      isSelected
                        ? "bg-indigo-50/90 text-brand-slate"
                        : "hover:bg-slate-50/80 text-brand-slate"
                    }`}
                  >
                    <div className="flex items-center gap-3 min-w-0 flex-1">
                      <CompanyBadge
                        companyName={job.company_name}
                        size="sm"
                      />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2 min-w-0">
                          <h3 className="text-sm font-bold tracking-tight text-slate-900 truncate">
                            {job.title}
                          </h3>
                          {job.is_walkin && (
                            <span className="shrink-0 inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-100 text-amber-800">
                              Walk-in
                            </span>
                          )}
                          <span className="text-xs font-medium text-slate-500 truncate hidden md:inline">
                            &bull; {job.company_name}
                          </span>
                        </div>
                        <p className="text-[11px] text-slate-500 flex flex-wrap items-center gap-1.5 truncate">
                          <span className="md:hidden font-medium">{job.company_name} &bull;</span>
                          <span>{job.location}</span>
                          <span>&bull;</span>
                          <span>{job.source_name}</span>
                          <span>&bull;</span>
                          <span>{formatPostedTimestamp(job.posted_at)}</span>
                        </p>
                      </div>
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      <MatchScorePill score={job.best_match_score} />
                      {isApplied && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                          Applied
                        </span>
                      )}
                      {isViewed && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-sky-50 text-sky-700 border border-sky-200">
                          Viewed
                        </span>
                      )}
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          handleToggleSave(job);
                        }}
                        aria-label={job.is_saved ? "Unsave job" : "Save job"}
                        className="p-1.5 rounded-full text-brand-indigo/75 hover:text-brand-indigo hover:bg-indigo-50 transition cursor-pointer"
                      >
                        <Bookmark className={`w-3.5 h-3.5 ${job.is_saved ? "fill-brand-indigo" : ""}`} />
                      </button>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <Link
                          href={`/resumes?job_id=${encodeURIComponent(job.job_id)}`}
                          onClick={(e) => e.stopPropagation()}
                          className={`px-2.5 py-1.5 rounded-full text-xs font-semibold transition-all md:opacity-0 md:group-hover:opacity-100 ${
                            isSelected
                              ? "text-indigo-100 hover:bg-indigo-700/60"
                              : "text-slate-600 hover:text-brand-indigo hover:bg-indigo-50"
                          }`}
                        >
                          Tailor
                        </Link>
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            handleSelectJob(job);
                          }}
                        className="px-3 py-1 rounded-full bg-brand-indigo text-white hover:bg-indigo-700 text-[11px] font-semibold transition cursor-pointer"
                      >
                        Details
                      </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {totalPages > 1 && (
            <div className="flex items-center justify-between pt-2">
              <Button
                variant="outline"
                size="sm"
                disabled={page <= 1}
                onClick={() => handlePageChange(page - 1)}
              >
                Previous
              </Button>
              <span className="text-xs font-semibold text-brand-muted tabular-nums">
                Page {page} of {totalPages}
              </span>
              <Button
                variant="outline"
                size="sm"
                disabled={page >= totalPages}
                onClick={() => handlePageChange(page + 1)}
              >
                Next
              </Button>
            </div>
          )}
        </div>
      )}

      {/* Job Detail & Apply Modal Window (Screenshot 2 format) */}
      <AnimatePresence>
        {selected && (
          <motion.div
            key="job-detail-modal"
            role="dialog"
            aria-modal="true"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.16 }}
            onClick={(e) => {
              if (e.target === e.currentTarget) setSelected(null);
            }}
            className="fixed inset-0 z-40 flex items-center justify-center bg-slate-950/55 backdrop-blur-xs p-4"
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.94, y: 16 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.96, y: 10 }}
              transition={{ type: "spring", stiffness: 360, damping: 28 }}
              className="w-full max-w-3xl"
            >
              <Card className="relative w-full max-h-[90vh] overflow-y-auto p-6 pb-0 space-y-6 shadow-2xl border border-slate-200">
            <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-100 pb-5">
              <div className="space-y-1.5 pr-2">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="indigo">{selected.source_name}</Badge>
                  {selected.is_walkin && <Badge variant="amber">Walk-in Drive</Badge>}
                  {appliedJobIds.has(selected.job_id) && (
                    <Badge variant="emerald">Applied in Tracker</Badge>
                  )}
                  {!appliedJobIds.has(selected.job_id) &&
                    viewedJobIds.has(selected.job_id) && (
                      <Badge variant="default">Viewed in Tracker</Badge>
                    )}
                </div>
                <div className="flex items-start gap-3">
                  <div className="w-11 h-11 rounded-xl bg-indigo-50 border border-indigo-100 text-brand-indigo flex items-center justify-center font-extrabold text-lg shrink-0">
                    {(selected.company_name || "J").slice(0, 1).toUpperCase()}
                  </div>
                  <div>
                    <h2 className="text-xl font-extrabold text-brand-slate tracking-tight">
                      {selected.title}
                    </h2>
                    <p className="text-sm text-brand-muted">
                      <span className="font-semibold text-slate-700">{selected.company_name}</span>{" "}
                      &bull; {selected.location}
                      {selected.is_remote ? " • Remote" : ""}
                    </p>
                    <p className="text-xs text-brand-muted flex items-center gap-1.5 pt-0.5">
                      <Clock className="w-3.5 h-3.5 text-slate-400" />
                      <span>Posted {formatPostedTimestamp(selected.posted_at)}</span>
                    </p>
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="primary"
                  onClick={() => handleApplyRedirect(selected)}
                >
                  {appliedJobIds.has(selected.job_id)
                    ? "Applied ✓"
                    : "Apply on Portal"}
                  <ExternalLink className="w-4 h-4" />
                </Button>
                <Button
                  variant="outline"
                  onClick={() => handleTrackApplication(selected, "WISHLIST")}
                >
                  <Heart
                    className={`w-4 h-4 ${
                      trackedOtherIds.has(selected.job_id)
                        ? "fill-rose-500 text-rose-500"
                        : "text-rose-500"
                    }`}
                  />
                  Wishlist
                </Button>
                <button
                  type="button"
                  onClick={() =>
                    router.push(`/customizer?job_id=${encodeURIComponent(selected.job_id)}`)
                  }
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-brand-indigo hover:bg-indigo-700 text-white text-xs sm:text-sm font-semibold shadow-sm shadow-indigo-500/25 transition cursor-pointer"
                >
                  <Sparkles className="w-4 h-4" />
                  Improve My Resume for This Job
                  <ArrowRight className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  onClick={() => setSelected(null)}
                  aria-label="Close job details"
                  className="absolute top-5 right-5 p-2 rounded-xl text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition cursor-pointer"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>
            </div>

            {/* Job Details / About Company Tabs (Naukri style) */}
            <div className="flex items-center gap-6 border-b border-slate-200">
              <button
                type="button"
                onClick={() => setDetailTab("details")}
                className={`pb-2.5 text-sm font-bold border-b-2 transition cursor-pointer ${
                  detailTab === "details"
                    ? "border-brand-indigo text-brand-indigo"
                    : "border-transparent text-slate-500 hover:text-slate-700"
                }`}
              >
                Job Details
              </button>
              <button
                type="button"
                onClick={() => setDetailTab("company")}
                className={`pb-2.5 text-sm font-bold border-b-2 transition cursor-pointer ${
                  detailTab === "company"
                    ? "border-brand-indigo text-brand-indigo"
                    : "border-transparent text-slate-500 hover:text-slate-700"
                }`}
              >
                About Company
              </button>
            </div>

            {detailTab === "company" ? (
              <div className="p-5 rounded-2xl bg-slate-50 border border-slate-200/80 space-y-4">
                <div className="flex items-center gap-3">
                  <div className="w-12 h-12 rounded-xl bg-indigo-50 border border-indigo-100 text-brand-indigo flex items-center justify-center font-extrabold text-xl">
                    {(selected.company_name || "J").slice(0, 1).toUpperCase()}
                  </div>
                  <div>
                    <h3 className="text-base font-extrabold text-brand-slate">
                      {selected.company_name}
                    </h3>
                    <p className="text-xs text-brand-muted">
                      Source: {selected.source_name} &bull; {selected.location}
                    </p>
                  </div>
                </div>
                <p className="text-sm text-slate-600 leading-relaxed">
                  Apply directly on {selected.company_name}&apos;s official career portal for the{" "}
                  <span className="font-semibold text-brand-slate">{selected.title}</span> position.
                </p>
                <Button
                  variant="primary"
                  onClick={() => handleApplyRedirect(selected)}
                >
                  Apply Now on {selected.company_name}
                  <ExternalLink className="w-4 h-4" />
                </Button>
              </div>
            ) : (
              <>
            {/* Best Match & ATS Breakdown */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="p-3.5 rounded-2xl bg-emerald-50/80 border border-emerald-200/80">
                <p className="text-[11px] font-semibold text-emerald-800 uppercase tracking-wider">
                  Best Match
                </p>
                <p className="text-2xl font-extrabold text-emerald-700 tabular-nums mt-0.5">
                  {Math.round(selected.best_match_score)}%
                </p>
              </div>
              <div className="p-3.5 rounded-2xl bg-indigo-50/80 border border-indigo-200/80">
                <p className="text-[11px] font-semibold text-indigo-800 uppercase tracking-wider">
                  ATS Score
                </p>
                <p className="text-2xl font-extrabold text-brand-indigo tabular-nums mt-0.5">
                  {resumeAtsScore !== null
                    ? Math.round(resumeAtsScore)
                    : Math.round(selected.ats_score)}
                  %
                </p>
              </div>
              <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200/80">
                <p className="text-[11px] font-semibold text-brand-muted uppercase tracking-wider">
                  Role Fit
                </p>
                <p className="text-2xl font-extrabold text-brand-slate tabular-nums mt-0.5">
                  {Math.round(selected.job_match_score)}%
                </p>
              </div>
              <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200/80">
                <p className="text-[11px] font-semibold text-brand-muted uppercase tracking-wider">
                  CV Alignment
                </p>
                <p className="text-2xl font-extrabold text-brand-slate tabular-nums mt-0.5">
                  {Math.round(selected.resume_match_score)}%
                </p>
              </div>
            </div>

            {/* Matched & Missing Skills */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="p-4 rounded-2xl bg-emerald-50/40 border border-emerald-200/70 space-y-2.5">
                <h4 className="text-xs font-bold uppercase tracking-wider text-emerald-800 flex items-center gap-1.5">
                  <CheckCircle2 className="w-4 h-4" />
                  Matched Skills ({selected.matched_skills.length})
                </h4>
                <div className="flex flex-wrap gap-1.5">
                  {selected.matched_skills.length === 0 ? (
                    <span className="text-xs text-brand-muted">
                      Upload a resume in Resume Studio to see matched skills.
                    </span>
                  ) : (
                    selected.matched_skills.map((s) => (
                      <span
                        key={s}
                        className="px-2.5 py-0.5 rounded-lg bg-white border border-emerald-200 text-emerald-800 text-xs font-medium"
                      >
                        {s}
                      </span>
                    ))
                  )}
                </div>
              </div>

              <div className="p-4 rounded-2xl bg-amber-50/40 border border-amber-200/70 space-y-2.5">
                <h4 className="text-xs font-bold uppercase tracking-wider text-amber-800 flex items-center gap-1.5">
                  <AlertCircle className="w-4 h-4" />
                  Missing ATS Keywords ({selected.missing_skills.length})
                </h4>
                <div className="flex flex-wrap gap-1.5">
                  {selected.missing_skills.length === 0 ? (
                    <span className="text-xs text-emerald-700 font-medium">
                      Great! No major skill gaps detected.
                    </span>
                  ) : (
                    selected.missing_skills.map((s) => (
                      <span
                        key={s}
                        className="px-2.5 py-0.5 rounded-lg bg-white border border-amber-200 text-amber-800 text-xs font-medium"
                      >
                        {s}
                      </span>
                    ))
                  )}
                </div>
              </div>
            </div>

            {/* Job Description */}
            <div className="space-y-2">
              <h4 className="text-sm font-bold text-brand-slate">Job Description</h4>
              <p className="text-sm text-slate-600 leading-relaxed whitespace-pre-line">
                {selected.description}
              </p>
            </div>

            {/* Footer Actions */}
            <div className="pt-4 border-t border-slate-100 flex flex-wrap items-center justify-end gap-3">
              <button
                onClick={() =>
                  router.push(
                    `/interview?company=${encodeURIComponent(selected.company_name)}`
                  )
                }
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-brand-indigo hover:underline cursor-pointer"
              >
                <BrainCircuit className="w-4 h-4" />
                Open {selected.company_name} Interview Prep
              </button>
            </div>

            {/* Sticky Bottom Action Bar */}
            <div className="sticky bottom-0 z-10 -mx-6 mt-4 px-6 py-3.5 bg-white/95 backdrop-blur-md border-t border-slate-200 rounded-b-2xl flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Button
                  variant="outline"
                  onClick={() => handleTrackApplication(selected, "WISHLIST")}
                >
                  <Heart
                    className={`w-4 h-4 ${
                      trackedOtherIds.has(selected.job_id)
                        ? "fill-rose-500 text-rose-500"
                        : "text-rose-500"
                    }`}
                  />
                  Wishlist
                </Button>
                <Button
                  variant="outline"
                  onClick={() => {
                    const urlToCopy = selected.source_url || window.location.href;
                    navigator.clipboard?.writeText(urlToCopy);
                    setCopiedLink(true);
                    setTimeout(() => setCopiedLink(false), 2000);
                  }}
                >
                  {copiedLink ? "Copied!" : "Copy Link"}
                </Button>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() =>
                    router.push(`/customizer?job_id=${encodeURIComponent(selected.job_id)}`)
                  }
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 text-brand-indigo text-xs sm:text-sm font-semibold transition cursor-pointer"
                >
                  <Sparkles className="w-4 h-4" />
                  Tailor Resume
                </button>
                <Button
                  variant="primary"
                  onClick={() => handleApplyRedirect(selected)}
                >
                  {appliedJobIds.has(selected.job_id) ? "Re-open Portal" : "Apply on Portal"}
                  <ExternalLink className="w-4 h-4" />
                </Button>
              </div>
            </div>
              </>
            )}
              </Card>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Return-from-portal Apply Confirmation Modal */}
      <AnimatePresence>
        {pendingApply && (
          <motion.div
            key="apply-confirm-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="apply-confirm-title"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.16 }}
            onClick={(e) => {
              if (e.target === e.currentTarget && !confirmingApply) {
                void handleConfirmPendingApply("DISMISS");
              }
            }}
            className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 backdrop-blur-xs p-4"
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.92, y: 16 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.95, y: 10 }}
              transition={{ type: "spring", stiffness: 380, damping: 28 }}
              className="w-full max-w-md"
            >
              <Card className="w-full p-6 space-y-5 shadow-2xl border border-slate-200">
            <div className="flex items-start justify-between gap-3">
              <div className="space-y-1">
                <Badge variant="indigo">{pendingApply.source_name}</Badge>
                <h3
                  id="apply-confirm-title"
                  className="text-lg font-extrabold text-brand-slate pt-1"
                >
                  Have you applied for this job?
                </h3>
              </div>
              <button
                onClick={() => handleConfirmPendingApply("DISMISS")}
                aria-label="Close modal"
                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 space-y-1">
              <p className="text-sm font-bold text-brand-slate">{pendingApply.title}</p>
              <p className="text-xs text-brand-muted flex items-center gap-1.5">
                <Building2 className="w-3.5 h-3.5 text-slate-400" />
                {pendingApply.company_name}
              </p>
            </div>

            <p className="text-xs text-slate-600 leading-relaxed">
              Select <span className="font-semibold text-brand-slate">Yes</span> to move
              this role into <span className="font-semibold">Applied</span>, or{" "}
              <span className="font-semibold text-brand-slate">No</span> to automatically
              move it to <span className="font-semibold">Viewed</span> in your Application Tracker.
            </p>

            <div className="flex flex-col sm:flex-row-reverse gap-2 pt-1">
              <Button
                variant="primary"
                loading={confirmingApply}
                onClick={() => handleConfirmPendingApply("APPLIED")}
                className="sm:flex-1"
              >
                <CheckCircle2 className="w-4 h-4" />
                Yes
              </Button>
              <Button
                variant="outline"
                disabled={confirmingApply}
                onClick={() => handleConfirmPendingApply("VIEWED")}
                className="sm:flex-1"
              >
                No
              </Button>
              </div>
              </Card>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
      {showScrollTop && (
        <button
          type="button"
          onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
          aria-label="Back to top"
          className="fixed bottom-6 right-6 z-30 w-10 h-10 rounded-full bg-brand-indigo text-white shadow-lg shadow-indigo-500/30 hover:bg-indigo-700 hover:-translate-y-0.5 transition-all flex items-center justify-center cursor-pointer text-base font-bold"
        >
          ↑
        </button>
      )}
    </div>
  );
}
