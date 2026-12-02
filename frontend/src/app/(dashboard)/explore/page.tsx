"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  Bookmark,
  BrainCircuit,
  Building2,
  CheckCircle2,
  Clock,
  Compass,
  ExternalLink,
  Globe,
  Kanban,
  MapPin,
  RefreshCw,
  Search,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { apiClient } from "@/lib/api";
import { formatPostedTimestamp } from "@/lib/utils";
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

export default function ExplorePage() {
  const router = useRouter();
  const [jobs, setJobs] = useState<ExploreJob[]>([]);
  const [selected, setSelected] = useState<ExploreJob | null>(null);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);

  const [query, setQuery] = useState("");
  const [location, setLocation] = useState("");
  const [sourceFilter, setSourceFilter] = useState("");
  const [remoteOnly, setRemoteOnly] = useState(false);
  const [myRolesOnly, setMyRolesOnly] = useState(true);
  const [targetRoles, setTargetRoles] = useState<string[]>([]);
  const [sortBy, setSortBy] = useState<"best_match" | "ats_score" | "recent">("best_match");
  const [trackMessage, setTrackMessage] = useState<{
    text: string;
    isError?: boolean;
    showTrackerLink?: boolean;
  } | null>(null);
  const [initialized, setInitialized] = useState(false);
  const [appliedJobIds, setAppliedJobIds] = useState<Set<string>>(new Set());
  const [pendingApply, setPendingApply] = useState<PendingApplyJob | null>(null);
  const [confirmingApply, setConfirmingApply] = useState(false);

  const loadAppliedJobIds = async () => {
    try {
      const res = await apiClient.get("/applications/kanban");
      const cols = res.data?.data || {};
      const ids = new Set<string>();
      for (const key of ["APPLIED", "INTERVIEWING", "OFFERED"]) {
        for (const card of cols[key] || []) {
          if (card?.job_id) ids.add(card.job_id);
        }
      }
      setAppliedJobIds(ids);
    } catch {
      // Non-fatal if user has no tracked applications yet
    }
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

    document.addEventListener("visibilitychange", handleReturnToTab);
    window.addEventListener("focus", handleWindowFocus);
    return () => {
      document.removeEventListener("visibilitychange", handleReturnToTab);
      window.removeEventListener("focus", handleWindowFocus);
    };
  }, []);

  const fetchJobs = async (overrideQuery?: string, overrideLocation?: string) => {
    setLoading(true);
    try {
      const q = overrideQuery !== undefined ? overrideQuery : query;
      const loc = overrideLocation !== undefined ? overrideLocation : location;
      const params: Record<string, string | boolean> = {
        sort_by: sortBy,
        match_roles: myRolesOnly,
      };
      if (q.trim()) params.query = q.trim();
      if (loc.trim()) params.location = loc.trim();
      if (sourceFilter) params.source = sourceFilter;
      if (remoteOnly) params.remote = true;

      const res = await apiClient.get("/jobs/search", { params });
      const list: ExploreJob[] = res.data.data?.jobs || [];
      const roles: string[] = res.data.data?.target_roles || [];
      setTargetRoles(roles);
      setJobs(list);
      if (list.length > 0) {
        setSelected((prev) =>
          prev ? list.find((j) => j.job_id === prev.job_id) || list[0] : list[0]
        );
      } else {
        setSelected(null);
      }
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
      fetchJobs(q, loc);
      return;
    }
    fetchJobs();
  }, [sortBy, remoteOnly, sourceFilter, myRolesOnly]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    fetchJobs();
  };

  const handleSyncLive = async () => {
    setSyncing(true);
    try {
      const res = await apiClient.post("/jobs/sync", null, {
        params: { query: query.trim() || "Software Engineer" },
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
    status: "WISHLIST" | "APPLIED"
  ): Promise<boolean> => {
    try {
      await apiClient.post("/applications", {
        job_id: job.job_id,
        status,
        notes: `Applied via ${job.source_name} (Best Match ${Math.round(
          job.best_match_score
        )}%, ATS ${Math.round(job.ats_score)}%)`,
      });
      if (status === "APPLIED") {
        setAppliedJobIds((prev) => new Set(prev).add(job.job_id));
      }
      setTrackMessage({
        text:
          status === "APPLIED"
            ? `Logged "${job.title}" to Applied in Application Tracker!`
            : `Saved "${job.title}" to Wishlist in Tracker!`,
        showTrackerLink: status === "APPLIED",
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

  const handleApplyRedirect = (job: ExploreJob) => {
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
      window.open(job.source_url, "_blank", "noopener,noreferrer");
    }
  };

  const clearPendingApply = () => {
    if (typeof window !== "undefined") {
      window.localStorage.removeItem(PENDING_APPLY_STORAGE_KEY);
    }
    setPendingApply(null);
  };

  const handleConfirmPendingApply = async (choice: "APPLIED" | "WISHLIST" | "DISMISS") => {
    if (!pendingApply) return;
    if (choice === "DISMISS") {
      clearPendingApply();
      return;
    }
    setConfirmingApply(true);
    try {
      const saved = await handleTrackApplication(pendingApply, choice);
      if (saved) {
        clearPendingApply();
      }
    } finally {
      setConfirmingApply(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Explore India Jobs"
        badge={<Badge variant="indigo">{jobs.length} India Roles</Badge>}
        description="India-only jobs aggregated across Naukri, LinkedIn, Indeed, Foundit, Adzuna, Jooble, Greenhouse & Lever with posting time and guided apply tracking."
        actions={
          <Button
            variant="outline"
            onClick={handleSyncLive}
            loading={syncing}
          >
            <RefreshCw className={`w-4 h-4 ${syncing ? "hidden" : ""}`} />
            {syncing ? "Syncing India Portals..." : "Sync Live India Jobs"}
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
              onChange={(e) => setSourceFilter(e.target.value)}
              className="w-full px-3 py-2.5 rounded-xl border border-slate-200 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
            >
              <option value="">All India Portals</option>
              <option value="Naukri">Naukri</option>
              <option value="LinkedIn">LinkedIn India</option>
              <option value="Indeed">Indeed India</option>
              <option value="Foundit">Foundit</option>
              <option value="Adzuna">Adzuna India</option>
              <option value="Jooble">Jooble India</option>
              <option value="Greenhouse">Greenhouse ATS</option>
              <option value="Lever">Lever ATS</option>
              <option value="Company Career">Company Portals</option>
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
              <option value="ats_score">Sort: ATS Match %</option>
              <option value="recent">Sort: Most Recent</option>
            </select>
          </div>

          <div className="md:col-span-2 flex items-center justify-between gap-2">
            <label className="inline-flex items-center gap-2 text-xs font-semibold text-brand-slate cursor-pointer select-none">
              <input
                type="checkbox"
                checked={remoteOnly}
                onChange={(e) => setRemoteOnly(e.target.checked)}
                className="rounded border-slate-300 text-brand-indigo focus:ring-brand-indigo"
              />
              Remote
            </label>
            <Button type="submit" size="md">
              Search
            </Button>
          </div>
        </form>

        {targetRoles.length > 0 && (
          <div className="mt-3 pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1.5 text-xs text-brand-muted">
              <span className="font-semibold text-brand-slate">
                {myRolesOnly ? "Filtered for your registered roles:" : "Your registered roles:"}
              </span>
              {targetRoles.map((role) => (
                <Badge key={role} variant={myRolesOnly ? "indigo" : "default"}>
                  {role}
                </Badge>
              ))}
            </div>
            <button
              type="button"
              onClick={() => setMyRolesOnly((prev) => !prev)}
              className="text-xs font-semibold text-brand-indigo hover:underline cursor-pointer"
            >
              {myRolesOnly ? "Show all roles instead" : "Filter to my roles only"}
            </button>
          </div>
        )}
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
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-5 space-y-3">
            {[1, 2, 3, 4].map((n) => (
              <Skeleton key={n} className="h-28 w-full rounded-2xl" />
            ))}
          </div>
          <div className="lg:col-span-7">
            <Skeleton className="h-[460px] w-full rounded-2xl" />
          </div>
        </div>
      ) : jobs.length === 0 ? (
        <EmptyState
          icon={<Compass className="w-6 h-6" />}
          title="No jobs match your current filters"
          description="Try clearing your search filters or click Sync Live Portals to pull fresh opportunities."
          action={
            <Button variant="outline" onClick={handleSyncLive}>
              <RefreshCw className="w-4 h-4" />
              Sync Live Portals
            </Button>
          }
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left Column: Job Feed */}
          <div className="lg:col-span-5 space-y-3 lg:max-h-[74vh] lg:overflow-y-auto lg:pr-1">
            {jobs.map((job) => {
              const isSelected = selected?.job_id === job.job_id;
              return (
                <div
                  key={job.job_id}
                  onClick={() => setSelected(job)}
                  className={`p-4 rounded-2xl border bg-white cursor-pointer transition-all duration-150 space-y-3 ${
                    isSelected
                      ? "border-brand-indigo ring-2 ring-brand-indigo/15 shadow-saas"
                      : "border-slate-200/90 hover:border-indigo-200 shadow-2xs"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <h3 className="font-bold text-sm text-brand-slate leading-snug truncate">
                        {job.title}
                      </h3>
                      <p className="text-xs text-brand-muted mt-1 flex items-center gap-1.5 truncate">
                        <Building2 className="w-3.5 h-3.5 shrink-0 text-slate-400" />
                        <span className="font-medium text-slate-700">{job.company_name}</span>
                        <span>&bull;</span>
                        <span className="truncate">{job.location}</span>
                      </p>
                    </div>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        handleToggleSave(job);
                      }}
                      aria-label={job.is_saved ? "Unsave job" : "Save job"}
                      className={`p-2 rounded-xl border transition shrink-0 cursor-pointer ${
                        job.is_saved
                          ? "bg-indigo-50 border-indigo-200 text-brand-indigo"
                          : "border-slate-200 text-slate-400 hover:text-brand-slate hover:bg-slate-50"
                      }`}
                    >
                      <Bookmark className={`w-4 h-4 ${job.is_saved ? "fill-brand-indigo" : ""}`} />
                    </button>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <MatchScorePill score={job.best_match_score} />
                    <Badge variant="indigo" className="tabular-nums">
                      ATS: {Math.round(job.ats_score)}%
                    </Badge>
                    <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-slate-100 text-slate-600">
                      <Globe className="w-3 h-3" />
                      {job.source_name}
                    </span>
                    {appliedJobIds.has(job.job_id) && (
                      <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                        <CheckCircle2 className="w-3 h-3" />
                        Applied
                      </span>
                    )}
                  </div>

                  <div className="flex items-center gap-1.5 text-[11px] text-brand-muted">
                    <Clock className="w-3 h-3 shrink-0 text-slate-400" />
                    <span>Posted {formatPostedTimestamp(job.posted_at)}</span>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Right Column: Job Detail & ATS Match Drawer */}
          {selected && (
            <Card className="lg:col-span-7 p-6 space-y-6 lg:sticky lg:top-20">
              <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-100 pb-5">
                <div className="space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="indigo">{selected.source_name}</Badge>
                    {appliedJobIds.has(selected.job_id) && (
                      <Badge variant="emerald">Applied in Tracker</Badge>
                    )}
                  </div>
                  <h2 className="text-xl font-extrabold text-brand-slate tracking-tight">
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

                <div className="flex flex-wrap gap-2">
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
                    + Wishlist
                  </Button>
                </div>
              </div>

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
              <div className="space-y-2">
                <h4 className="text-sm font-bold text-brand-slate">Job Description</h4>
                <p className="text-sm text-slate-600 leading-relaxed whitespace-pre-line">
                  {selected.description}
                </p>
              </div>

              {/* Footer Actions */}
              <div className="pt-4 border-t border-slate-100 flex flex-wrap items-center justify-between gap-3">
                <button
                  onClick={() => router.push("/customizer")}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-700 hover:text-brand-indigo transition cursor-pointer"
                >
                  <SlidersHorizontal className="w-4 h-4" />
                  Tailor Resume in 2-Panel Customizer
                </button>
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
            </Card>
          )}
        </div>
      )}

      {/* Return-from-portal Apply Confirmation Modal */}
      {pendingApply && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="apply-confirm-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 backdrop-blur-xs p-4"
        >
          <Card className="w-full max-w-md p-6 space-y-5 shadow-2xl border border-slate-200">
            <div className="flex items-start justify-between gap-3">
              <div className="space-y-1">
                <Badge variant="indigo">{pendingApply.source_name}</Badge>
                <h3
                  id="apply-confirm-title"
                  className="text-lg font-extrabold text-brand-slate pt-1"
                >
                  Did you apply for this job?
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
              If you completed and submitted the form on{" "}
              <span className="font-semibold">{pendingApply.source_name}</span>, select{" "}
              <span className="font-semibold text-brand-slate">Yes, I applied</span> to move
              this role into the <span className="font-semibold">Applied</span> column of your
              Application Tracker.
            </p>

            <div className="flex flex-col sm:flex-row-reverse gap-2 pt-1">
              <Button
                variant="primary"
                loading={confirmingApply}
                onClick={() => handleConfirmPendingApply("APPLIED")}
                className="sm:flex-1"
              >
                <CheckCircle2 className="w-4 h-4" />
                Yes, I applied
              </Button>
              <Button
                variant="outline"
                disabled={confirmingApply}
                onClick={() => handleConfirmPendingApply("WISHLIST")}
              >
                Save to Wishlist
              </Button>
              <Button
                variant="ghost"
                disabled={confirmingApply}
                onClick={() => handleConfirmPendingApply("DISMISS")}
              >
                No
              </Button>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
