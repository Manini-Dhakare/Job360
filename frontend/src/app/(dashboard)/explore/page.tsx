"use client";

import React, { useEffect, useRef, useState } from "react";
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
  Sparkles,
  X,
} from "lucide-react";
import { apiClient } from "@/lib/api";
import { formatPostedTimestamp, safeExternalUrl } from "@/lib/utils";
import { MatchScorePill } from "@/components/common/MatchScorePill";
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
  best_match_score: number;
  job_match_score: number;
  resume_match_score: number;
  ats_score: number;
  matched_skills: string[];
  missing_skills: string[];
}

const GLOBAL_REMOTE_SOURCES = new Set([
  "Global Remote",
  "Internshala Remote",
  "Himalayas Remote",
  "Wellfound Remote",
  "Jobspresso",
  "Indeed India Remote",
  "IIMJobs Remote",
  "Job Hai Remote",
  "We Work Remotely",
  "DailyRemote",
  "Adzuna Remote",
  "Hirist Remote",
  "Jobicy Remote",
  "Greenhouse Remote ATS",
  "WorkIndia Remote",
  "Arbeitnow Remote",
  "Careerjet India Remote",
  "SmartRecruiters Remote",
  "LinkedIn Remote",
  "Ashby Remote",
  "Unstop Remote",
  "RemoteOK",
  "Jobgether",
  "TimesJobs Remote",
  "Naukri Remote",
  "Foundit Remote",
  "Lever Remote",
  "Glassdoor Remote",
  "CATS Remote",
  "Workable Remote",
  "Cutshort Remote",
  "Working Nomads Remote",
  "Remotive Remote",
  "Workday Remote",
  "Michael Page Remote",
  "NoDesk",
  "Other Remote Portals",
]);

const INTERNATIONAL_SOURCES = new Set([
  "All International",
  "International TimesJobs",
  "Arbeitnow International",
  "Other International Portals",
]);

interface PortalOptionItem {
  value: string;
  label: string;
  count: number;
}

interface PortalSourcesSummary {
  total_active: number;
  all_jobs_count?: number;
  all_india_count: number;
  all_remote_count: number;
  all_international_count?: number;
  india_portals: PortalOptionItem[];
  remote_portals: PortalOptionItem[];
  international_portals?: PortalOptionItem[];
}

const DEFAULT_INDIA_PORTALS: PortalOptionItem[] = [
  { value: "Naukri", label: "Naukri", count: 0 },
  { value: "WorkIndia", label: "WorkIndia", count: 0 },
  { value: "Job Hai", label: "Job Hai", count: 0 },
  { value: "Apna", label: "Apna", count: 0 },
  { value: "Careerjet India", label: "Careerjet India", count: 0 },
  { value: "IIMJobs", label: "IIMJobs", count: 0 },
  { value: "LinkedIn India", label: "LinkedIn India", count: 0 },
  { value: "Foundit", label: "Foundit", count: 0 },
  { value: "Adzuna India", label: "Adzuna India", count: 0 },
  { value: "Indeed India", label: "Indeed India", count: 0 },
  { value: "Hirist", label: "Hirist", count: 0 },
  { value: "Glassdoor", label: "Glassdoor", count: 0 },
  { value: "Internshala", label: "Internshala", count: 0 },
  { value: "Unstop", label: "Unstop", count: 0 },
  { value: "SmartRecruiters ATS", label: "SmartRecruiters ATS", count: 0 },
  { value: "Greenhouse ATS", label: "Greenhouse ATS", count: 0 },
  { value: "Workday ATS", label: "Workday ATS", count: 0 },
  { value: "Wellfound", label: "Wellfound", count: 0 },
  { value: "Apprenticeship India", label: "Apprenticeship India", count: 0 },
  { value: "Freshersworld", label: "Freshersworld", count: 0 },
  { value: "Michael Page", label: "Michael Page India", count: 0 },
  { value: "Placement India", label: "Placement India", count: 0 },
  { value: "Lever ATS", label: "Lever ATS", count: 0 },
  { value: "Randstad", label: "Randstad India", count: 0 },
  { value: "CATS", label: "CATS", count: 0 },
  { value: "Workable ATS", label: "Workable ATS", count: 0 },
  { value: "Cutshort", label: "Cutshort", count: 0 },
  { value: "Shine", label: "Shine", count: 0 },
  { value: "Vahan", label: "Vahan", count: 0 },
  { value: "Ashby ATS", label: "Ashby ATS", count: 0 },
  { value: "TeamLease", label: "TeamLease", count: 0 },
  { value: "YC Work at a Startup", label: "YC Work at a Startup", count: 0 },
  { value: "SimplyHired", label: "SimplyHired", count: 0 },
  { value: "Recruitee ATS", label: "Recruitee ATS", count: 0 },
  { value: "Recruiterbox", label: "Recruiterbox", count: 0 },
  { value: "CIEL HR", label: "CIEL HR", count: 0 },
  { value: "ManpowerGroup", label: "ManpowerGroup Services India", count: 0 },
  { value: "Instahyre", label: "Instahyre", count: 0 },
  { value: "Manatal", label: "Manatal", count: 0 },
  { value: "Quikr", label: "QuikrJobs", count: 0 },
  { value: "Jooble", label: "Jooble India", count: 0 },
  { value: "Sulekha", label: "Sulekha", count: 0 },
  { value: "TimesJobs", label: "TimesJobs", count: 0 },
  { value: "Company Career", label: "Company Portals & Direct Sites", count: 0 },
];

const DEFAULT_REMOTE_PORTALS: PortalOptionItem[] = [
  { value: "Internshala Remote", label: "Internshala (Remote)", count: 0 },
  { value: "Himalayas Remote", label: "Himalayas (Remote)", count: 0 },
  { value: "Wellfound Remote", label: "Wellfound (Remote)", count: 0 },
  { value: "Jobspresso", label: "Jobspresso", count: 0 },
  { value: "Indeed India Remote", label: "Indeed India (Remote)", count: 0 },
  { value: "IIMJobs Remote", label: "IIMJobs (Remote)", count: 0 },
  { value: "Job Hai Remote", label: "Job Hai (Remote)", count: 0 },
  { value: "We Work Remotely", label: "We Work Remotely", count: 0 },
  { value: "DailyRemote", label: "DailyRemote", count: 0 },
  { value: "Adzuna Remote", label: "Adzuna (Remote)", count: 0 },
  { value: "Hirist Remote", label: "Hirist (Remote)", count: 0 },
  { value: "Jobicy Remote", label: "Jobicy (Remote)", count: 0 },
  { value: "Greenhouse Remote ATS", label: "Greenhouse ATS (Remote)", count: 0 },
  { value: "WorkIndia Remote", label: "WorkIndia (Remote)", count: 0 },
  { value: "Arbeitnow Remote", label: "Arbeitnow (Remote)", count: 0 },
  { value: "Careerjet India Remote", label: "Careerjet India (Remote)", count: 0 },
  { value: "SmartRecruiters Remote", label: "SmartRecruiters ATS (Remote)", count: 0 },
  { value: "LinkedIn Remote", label: "LinkedIn India (Remote)", count: 0 },
  { value: "Ashby Remote", label: "Ashby ATS (Remote)", count: 0 },
  { value: "Unstop Remote", label: "Unstop (Remote)", count: 0 },
  { value: "RemoteOK", label: "RemoteOK", count: 0 },
  { value: "Jobgether", label: "Jobgether", count: 0 },
  { value: "TimesJobs Remote", label: "TimesJobs (Remote)", count: 0 },
  { value: "Naukri Remote", label: "Naukri (Remote)", count: 0 },
  { value: "Foundit Remote", label: "Foundit (Remote)", count: 0 },
  { value: "Lever Remote", label: "Lever ATS (Remote)", count: 0 },
  { value: "Glassdoor Remote", label: "Glassdoor (Remote)", count: 0 },
  { value: "CATS Remote", label: "CATS (Remote)", count: 0 },
  { value: "Workable Remote", label: "Workable ATS (Remote)", count: 0 },
  { value: "Cutshort Remote", label: "Cutshort (Remote)", count: 0 },
  { value: "Working Nomads Remote", label: "Working Nomads", count: 0 },
  { value: "Remotive Remote", label: "Remotive", count: 0 },
  { value: "Workday Remote", label: "Workday ATS (Remote)", count: 0 },
  { value: "Michael Page Remote", label: "Michael Page India (Remote)", count: 0 },
  { value: "NoDesk", label: "NoDesk", count: 0 },
  { value: "Other Remote Portals", label: "Other Remote Portals", count: 0 },
];

const DEFAULT_INTERNATIONAL_PORTALS: PortalOptionItem[] = [
  { value: "International TimesJobs", label: "International TimesJobs", count: 0 },
  { value: "Arbeitnow International", label: "Arbeitnow (International)", count: 0 },
  { value: "Other International Portals", label: "Other International Portals", count: 0 },
];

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

export default function ExplorePage() {
  const router = useRouter();
  const [jobs, setJobs] = useState<ExploreJob[]>([]);
  const [selected, setSelected] = useState<ExploreJob | null>(null);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);

  const [query, setQuery] = useState("");
  const [location, setLocation] = useState("");
  const [sourceFilter, setSourceFilter] = useState("All Jobs");
  const [remoteOnly, setRemoteOnly] = useState(false);
  const [myRolesOnly, setMyRolesOnly] = useState(false);
  const [targetRoles, setTargetRoles] = useState<string[]>([]);
  const [dismissedRoles, setDismissedRoles] = useState<string[]>([]);
  const [customSkills, setCustomSkills] = useState<string[]>([]);
  const [showSkillInput, setShowSkillInput] = useState(false);
  const [skillInput, setSkillInput] = useState("");
  const [page, setPage] = useState(1);
  const [totalJobs, setTotalJobs] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [portalSummary, setPortalSummary] = useState<PortalSourcesSummary | null>(null);
  const [sortBy, setSortBy] = useState<"best_match" | "ats_score" | "recent">("best_match");
  const [viewMode, setViewMode] = useState<"grid" | "list" | "compact">("grid");
  const [trackMessage, setTrackMessage] = useState<{
    text: string;
    isError?: boolean;
    showTrackerLink?: boolean;
  } | null>(null);
  const [initialized, setInitialized] = useState(false);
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

  const fetchPortalSources = async () => {
    try {
      const res = await apiClient.get("/jobs/sources");
      const summary: PortalSourcesSummary | undefined = res.data?.data;
      if (summary && Array.isArray(summary.india_portals)) {
        setPortalSummary(summary);
      }
    } catch {
      // Fall back cleanly to static portal definitions
    }
  };

  useEffect(() => {
    loadAppliedJobIds();
    checkPendingApply();
    void fetchPortalSources();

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
    overridePage?: number
  ) => {
    setLoading(true);
    try {
      const q = overrideQuery !== undefined ? overrideQuery : query;
      const loc = overrideLocation !== undefined ? overrideLocation : location;
      const activePage = overridePage !== undefined ? overridePage : page;
      const visibleTargetRoles = targetRoles.filter((r) => !dismissedRoles.includes(r));
      const params: Record<string, string | number | boolean> = {
        sort_by: sortBy,
        match_roles: myRolesOnly,
        page: activePage,
        page_size: 20,
      };
      if (myRolesOnly && dismissedRoles.length > 0 && visibleTargetRoles.length > 0) {
        params.roles = visibleTargetRoles.join(", ");
      }
      if (q.trim()) params.query = q.trim();
      if (loc.trim()) params.location = loc.trim();
      if (sourceFilter) params.source = sourceFilter;
      const isAllJobsPortal = sourceFilter === "All Jobs";
      const isGlobalRemotePortal = GLOBAL_REMOTE_SOURCES.has(sourceFilter);
      const isInternationalPortal = INTERNATIONAL_SOURCES.has(sourceFilter);
      if (isAllJobsPortal) {
        params.india_only = false;
      } else if (isInternationalPortal) {
        params.remote = false;
        params.india_only = false;
      } else if (remoteOnly || isGlobalRemotePortal) {
        params.remote = true;
        params.india_only = false;
      } else {
        params.remote = false;
      }

      const res = await apiClient.get("/jobs/search", { params });
      const payload = res.data.data || {};
      const list: ExploreJob[] = payload.jobs || [];
      const roles: string[] = payload.target_roles || [];
      setTargetRoles(roles);
      setTotalJobs(payload.total ?? list.length);
      setTotalPages(payload.total_pages ?? 1);
      if (payload.page && payload.page !== page) {
        setPage(payload.page);
      }
      setJobs(list);
      setSelected((prev) => (prev ? list.find((j) => j.job_id === prev.job_id) || null : null));
    } catch (err: unknown) {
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
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!initialized && typeof window !== "undefined") {
      const sp = new URLSearchParams(window.location.search);
      const q = sp.get("query") || "";
      const loc = sp.get("location") || "";
      if (q) setQuery(q);
      if (loc) setLocation(loc);
      setInitialized(true);
      fetchJobs(q, loc, 1);
      return;
    }
    setPage(1);
    fetchJobs(undefined, undefined, 1);
  }, [sortBy, remoteOnly, sourceFilter, myRolesOnly, dismissedRoles]);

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
    const isRemoteSync =
      GLOBAL_REMOTE_SOURCES.has(sourceFilter) || (remoteOnly && !sourceFilter);
    try {
      const syncParams: Record<string, string> = {};
      if (query.trim()) syncParams.query = query.trim();
      if (isRemoteSync) {
        syncParams.scope = "remote_global";
        syncParams.source = sourceFilter || "Global Remote";
      } else if (sourceFilter && sourceFilter !== "All Jobs") {
        syncParams.source = sourceFilter;
      }
      const res = await apiClient.post("/jobs/sync", null, {
        params: Object.keys(syncParams).length > 0 ? syncParams : undefined,
      });
      const inserted = res.data?.data?.inserted ?? 0;
      await Promise.all([fetchJobs(), fetchPortalSources()]);
      setTrackMessage({
        text:
          inserted > 0
            ? `Synced ${inserted} new ${isRemoteSync ? "remote" : "India"} job${inserted === 1 ? "" : "s"} across portals.`
            : `${isRemoteSync ? "Remote" : "India"} portals are up to date — no new duplicates added.`,
      });
      setTimeout(() => setTrackMessage(null), 4000);
    } catch {
      setTrackMessage({
        text: "Failed to sync live jobs. Make sure the backend server is running on port 8000.",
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

  const visibleTargetRoles = targetRoles.filter((r) => !dismissedRoles.includes(r));
  const isAllJobsMode = sourceFilter === "All Jobs";
  const isInternationalMode = INTERNATIONAL_SOURCES.has(sourceFilter);
  const isRemoteMode =
    !isAllJobsMode &&
    !isInternationalMode &&
    (GLOBAL_REMOTE_SOURCES.has(sourceFilter) || (remoteOnly && !sourceFilter));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Explore India Jobs"
        badge={
          <Badge variant="indigo">
            {totalJobs.toLocaleString()}{" "}
            {isAllJobsMode
              ? "Total Roles"
              : isInternationalMode
              ? "International Roles"
              : isRemoteMode
              ? "Remote Roles"
              : "India Roles"}
          </Badge>
        }
        description="Normalized multi-portal jobs across Naukri, WorkIndia, Job Hai, Apna, Careerjet India, IIMJobs, LinkedIn India, Foundit, Adzuna India, Indeed India, Internshala, Hirist, Glassdoor, Wellfound, SmartRecruiters, Workday, Greenhouse, Lever, Apprenticeship India, Placement India, Michael Page India, Randstad India, Freshersworld, Vahan, TeamLease, Global Remote & Company Portals."
        actions={
          <Button
            variant="outline"
            onClick={handleSyncLive}
            loading={syncing}
          >
            <RefreshCw className={`w-4 h-4 ${syncing ? "hidden" : ""}`} />
            {syncing
              ? isRemoteMode
                ? "Syncing Remote Portals..."
                : "Syncing India Portals..."
              : isRemoteMode
              ? "Sync Live Remote Jobs"
              : "Sync Live India Jobs"}
          </Button>
        }
      />

      {/* Search & Filters */}
      <Card className="p-4">
        <form
          onSubmit={handleSearchSubmit}
          className="grid grid-cols-1 md:grid-cols-12 gap-3 items-center"
        >
          <div className="md:col-span-4 relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Role, skill, or company..."
              className="w-full pl-10 pr-3 py-2.5 rounded-xl border border-slate-200 bg-slate-50/50 focus:bg-white text-sm focus:outline-none focus:ring-2 focus:ring-brand-indigo/30 focus:border-brand-indigo transition"
            />
          </div>

          <div className="md:col-span-2 relative">
            <MapPin className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
            <input
              type="text"
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              placeholder="Location..."
              className="w-full pl-10 pr-3 py-2.5 rounded-xl border border-slate-200 bg-slate-50/50 focus:bg-white text-sm focus:outline-none focus:ring-2 focus:ring-brand-indigo/30 focus:border-brand-indigo transition"
            />
          </div>

          <div className="md:col-span-2">
            <select
              value={sourceFilter}
              onChange={(e) => {
                const nextSource = e.target.value;
                setSourceFilter(nextSource);
                if (GLOBAL_REMOTE_SOURCES.has(nextSource)) {
                  setRemoteOnly(true);
                  setMyRolesOnly(false);
                } else {
                  setRemoteOnly(false);
                  setMyRolesOnly(false);
                }
              }}
              className="w-full px-3 py-2.5 rounded-xl border border-slate-200 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
            >
              <optgroup label="All Portals (Remote + Non-Remote)">
                <option value="All Jobs">
                  {portalSummary
                    ? `All Jobs — Remote + Non-Remote (${(
                        portalSummary.all_jobs_count ?? portalSummary.total_active
                      ).toLocaleString()})`
                    : "All Jobs — Remote + Non-Remote"}
                </option>
              </optgroup>
              <optgroup label="All India Portals (Non Remote)">
                <option value="">
                  {portalSummary
                    ? `All India Portals (${portalSummary.all_india_count.toLocaleString()})`
                    : "All India Portals"}
                </option>
                {(portalSummary
                  ? portalSummary.india_portals.filter((p) => p.count > 0)
                  : DEFAULT_INDIA_PORTALS
                ).map((portal) => (
                  <option key={`in-${portal.value}`} value={portal.value}>
                    {portalSummary
                      ? `${portal.label} (${portal.count.toLocaleString()})`
                      : portal.label}
                  </option>
                ))}
              </optgroup>
              <optgroup label="All Global Remote">
                <option value="Global Remote">
                  {portalSummary
                    ? `All Global Remote (${portalSummary.all_remote_count.toLocaleString()})`
                    : "All Global Remote"}
                </option>
                {(portalSummary
                  ? portalSummary.remote_portals.filter((p) => p.count > 0)
                  : DEFAULT_REMOTE_PORTALS
                ).map((portal) => (
                  <option key={`rem-${portal.value}`} value={portal.value}>
                    {portalSummary
                      ? `${portal.label} (${portal.count.toLocaleString()})`
                      : portal.label}
                  </option>
                ))}
              </optgroup>
              <optgroup label="All International (Non-Remote)">
                <option value="All International">
                  {portalSummary
                    ? `All International (${(
                        portalSummary.all_international_count ?? 0
                      ).toLocaleString()})`
                    : "All International"}
                </option>
                {(portalSummary?.international_portals
                  ? portalSummary.international_portals.filter((p) => p.count > 0)
                  : DEFAULT_INTERNATIONAL_PORTALS
                ).map(
                  (portal) => (
                    <option key={`intl-${portal.value}`} value={portal.value}>
                      {portalSummary
                        ? `${portal.label} (${portal.count.toLocaleString()})`
                        : portal.label}
                    </option>
                  )
                )}
              </optgroup>
            </select>
          </div>

          <div className="md:col-span-2">
            <select
              value={sortBy}
              onChange={(e) =>
                setSortBy(e.target.value as "best_match" | "ats_score" | "recent")
              }
              className="w-full px-3 py-2.5 rounded-xl border border-slate-200 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
            >
              <option value="best_match">Sort: Best Match %</option>
              <option value="ats_score">Sort: CV Alignment %</option>
              <option value="recent">Sort: Most Recent</option>
            </select>
          </div>

          <div className="md:col-span-2 flex items-center justify-between gap-2">
            <label className="inline-flex items-center gap-2 text-xs font-semibold text-brand-slate cursor-pointer select-none">
              <input
                type="checkbox"
                checked={remoteOnly}
                onChange={(e) => {
                  const nextRemote = e.target.checked;
                  setRemoteOnly(nextRemote);
                  if (nextRemote) {
                    if (!GLOBAL_REMOTE_SOURCES.has(sourceFilter)) {
                      setSourceFilter("Global Remote");
                    }
                    setMyRolesOnly(false);
                  } else if (GLOBAL_REMOTE_SOURCES.has(sourceFilter)) {
                    setSourceFilter("All Jobs");
                  }
                }}
                className="rounded border-slate-300 text-brand-indigo focus:ring-brand-indigo"
              />
              Remote
            </label>
            <Button type="submit" size="md">
              Search
            </Button>
          </div>
        </form>

        <div className="mt-3 pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2 min-w-0">
            {visibleTargetRoles.length > 0 ? (
              <>
                <div className="flex flex-wrap items-center gap-1.5 text-xs text-brand-muted">
                  <span className="font-semibold text-brand-slate">
                    {myRolesOnly ? "Filtered for your registered roles:" : "Your registered roles:"}
                  </span>
                  {visibleTargetRoles.map((role) => (
                    <Badge key={role} variant={myRolesOnly ? "indigo" : "default"}>
                      <span className="inline-flex items-center gap-1">
                        {role}
                        <button
                          type="button"
                          aria-label={`Remove ${role}`}
                          onClick={() => {
                            const nextDismissed = [...dismissedRoles, role];
                            const remaining = targetRoles.filter((r) => !nextDismissed.includes(r));
                            setDismissedRoles(nextDismissed);
                            if (remaining.length === 0) setMyRolesOnly(false);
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
                Showing {jobs.length.toLocaleString()} of {totalJobs.toLocaleString()} matching{" "}
                {isAllJobsMode
                  ? "all"
                  : isInternationalMode
                  ? "international"
                  : isRemoteMode
                  ? "remote"
                  : "India"}{" "}
                jobs
              </span>
            )}
          </div>

          <div
            role="group"
            aria-label="Job display view mode"
            className="inline-flex items-center p-1 rounded-xl bg-slate-100 border border-slate-200/80 gap-1 shrink-0"
          >
            <button
              type="button"
              onClick={() => setViewMode("grid")}
              aria-label="Grid View"
              className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
                viewMode === "grid"
                  ? "bg-brand-indigo text-white shadow-xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <LayoutGrid className="w-3.5 h-3.5" />
              <span>Grid View</span>
            </button>
            <button
              type="button"
              onClick={() => setViewMode("list")}
              aria-label="List View"
              className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
                viewMode === "list"
                  ? "bg-brand-indigo text-white shadow-xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <ListIcon className="w-3.5 h-3.5" />
              <span>List View</span>
            </button>
            <button
              type="button"
              onClick={() => setViewMode("compact")}
              aria-label="Compact View"
              className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
                viewMode === "compact"
                  ? "bg-brand-indigo text-white shadow-xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <Rows3 className="w-3.5 h-3.5" />
              <span>Compact View</span>
            </button>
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
            <Skeleton key={n} className="h-64 w-full rounded-2xl" />
          ))}
        </div>
      ) : jobs.length === 0 ? (
        <EmptyState
          icon={<Compass className="w-6 h-6" />}
          title="No jobs match your current filters"
          description="Try clearing your search filters or click Sync Live India Jobs to pull fresh opportunities."
          action={
            <Button variant="outline" onClick={handleSyncLive}>
              <RefreshCw className="w-4 h-4" />
              Sync Live India Jobs
            </Button>
          }
        />
      ) : (
        <div className="space-y-6">
          {viewMode === "grid" ? (
            /* 3-Column Job Card Grid (Screenshot 1 format) */
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
              {jobs.map((job) => {
                const isSelected = selected?.job_id === job.job_id;
                const salaryLabel = formatInrSalary(job.salary_min, job.salary_max);
                const companyInitial = (job.company_name || "C").trim().charAt(0).toUpperCase();
                const isApplied = appliedJobIds.has(job.job_id);
                const isViewed = !isApplied && viewedJobIds.has(job.job_id);

                return (
                  <div
                    key={job.job_id}
                    onClick={() => handleSelectJob(job)}
                    className={`group rounded-2xl border p-5 cursor-pointer transition-all duration-200 flex flex-col justify-between gap-4 hover:-translate-y-1 ${
                      isSelected
                        ? "bg-brand-indigo text-white border-brand-indigo shadow-xl -translate-y-0.5"
                        : "bg-white text-brand-slate border-slate-200/90 hover:border-indigo-300 hover:shadow-xl shadow-2xs"
                    }`}
                  >
                    {/* Top Row: Avatar + Date Pill + Bookmark */}
                    <div className="space-y-3.5">
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2.5 min-w-0">
                          <div
                            className={`w-10 h-10 rounded-full flex items-center justify-center font-extrabold text-sm shrink-0 ${
                              isSelected
                                ? "bg-white text-brand-indigo"
                                : "bg-brand-indigo text-white group-hover:bg-indigo-700 transition-colors"
                            }`}
                          >
                            {companyInitial}
                          </div>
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
                        <h3 className="text-lg font-extrabold leading-snug line-clamp-2">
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
                          <span>{job.is_remote ? "Remote" : "On-site"}</span>
                          <span>&bull;</span>
                          <span>{job.min_yoe > 0 ? `${job.min_yoe}+ yrs` : "Entry / Any"}</span>
                          <span>&bull;</span>
                          <span className="truncate">{job.source_name}</span>
                        </div>
                        <p
                          className={`text-xs font-semibold truncate ${
                            isSelected ? "text-white" : "text-slate-700"
                          }`}
                        >
                          {salaryLabel ? `${salaryLabel}  •  ${job.location}` : job.location}
                        </p>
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
                );
              })}
            </div>
          ) : viewMode === "list" ? (
            /* Full-Width List View */
            <div className="space-y-3">
              {jobs.map((job) => {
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
                      <div
                        className={`w-11 h-11 rounded-full flex items-center justify-center font-extrabold text-sm shrink-0 ${
                          isSelected ? "bg-white text-brand-indigo" : "bg-brand-indigo text-white"
                        }`}
                      >
                        {companyInitial}
                      </div>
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
                        <h3 className="text-base font-extrabold leading-snug">{job.title}</h3>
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
                );
              })}
            </div>
          ) : (
            /* High-Density Compact View */
            <div className="rounded-2xl bg-white border border-slate-200/90 divide-y divide-slate-100 overflow-hidden shadow-2xs">
              {jobs.map((job) => {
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
                      <div className="w-7 h-7 rounded-full bg-brand-indigo text-white text-xs font-bold flex items-center justify-center shrink-0">
                        {companyInitial}
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2 min-w-0">
                          <h3 className="text-sm font-bold text-slate-900 truncate">
                            {job.title}
                          </h3>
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
                Page {page.toLocaleString()} of {totalPages.toLocaleString()} (
                {totalJobs.toLocaleString()} jobs)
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
              className="w-full max-w-3xl min-w-0"
            >
              <Card className="w-full max-h-[90vh] flex flex-col overflow-hidden shadow-2xl border border-slate-200">
            <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-100 px-6 pt-6 pb-5 shrink-0">
              <div className="space-y-1.5 pr-2 min-w-0 max-w-full">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="indigo">{selected.source_name}</Badge>
                  {appliedJobIds.has(selected.job_id) && (
                    <Badge variant="emerald">Applied in Tracker</Badge>
                  )}
                  {!appliedJobIds.has(selected.job_id) &&
                    viewedJobIds.has(selected.job_id) && (
                      <Badge variant="default">Viewed in Tracker</Badge>
                    )}
                </div>
                <h2 className="text-xl font-extrabold text-brand-slate tracking-tight [overflow-wrap:anywhere]">
                  {selected.title}
                </h2>
                <p className="text-sm text-brand-muted">
                  <span className="font-medium text-slate-700">{selected.company_name}</span>{" "}
                  &bull; {selected.location}
                  {selected.is_remote ? " • Remote" : ""}
                </p>
                <p className="text-xs text-brand-muted flex items-center gap-1.5 pt-0.5">
                  <Clock className="w-3.5 h-3.5 text-slate-400" />
                  <span>Posted {formatPostedTimestamp(selected.posted_at)}</span>
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="primary"
                  onClick={() => handleApplyRedirect(selected)}
                >
                  {appliedJobIds.has(selected.job_id)
                    ? "Re-open Portal"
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
                  className="p-2 rounded-xl text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition cursor-pointer"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>
            </div>

            <div className="flex-1 min-h-0 overflow-y-auto overflow-x-hidden px-6 py-5 space-y-6">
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
                  {Math.round(selected.ats_score)}%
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
            <div className="space-y-2 min-w-0">
              <h4 className="text-sm font-bold text-brand-slate">Job Description</h4>
              <p className="text-sm text-slate-600 leading-relaxed whitespace-pre-line [overflow-wrap:anywhere] max-w-full">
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
            </div>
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
    </div>
  );
}
