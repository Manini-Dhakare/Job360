"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  Ban,
  BrainCircuit,
  Briefcase,
  Calendar,
  ChevronDown,
  ExternalLink,
  Eye,
  Heart,
  LayoutGrid,
  List as ListIcon,
  MapPin,
  Search,
  Send,
  Sparkles,
  Trash2,
  Trophy,
} from "lucide-react";
import { apiClient } from "@/lib/api";
import { formatPostedTimestamp, safeExternalUrl } from "@/lib/utils";
import { Skeleton } from "@/components/ui/Feedback";

interface TrackerCard {
  app_id: string;
  job_id: string;
  title: string;
  company_name: string;
  source_name: string;
  source_url: string;
  location: string;
  status: string;
  notes?: string | null;
  applied_at: string;
}

type ColumnKey =
  | "WISHLIST"
  | "VIEWED"
  | "APPLIED"
  | "INTERVIEWING"
  | "OFFERED"
  | "REJECTED"
  | "ARCHIVE";

type FilterKey = "ALL" | ColumnKey;
type KanbanColumns = Record<ColumnKey, TrackerCard[]>;

const COLUMN_META: {
  key: ColumnKey;
  label: string;
  shortLabel: string;
  columnSurface: string;
  dotColor: string;
  countPill: string;
  statusPill: string;
}[] = [
  {
    key: "APPLIED",
    label: "Applied",
    shortLabel: "Applied",
    columnSurface: "bg-blue-50/55 border-blue-100/90",
    dotColor: "bg-blue-600",
    countPill: "bg-blue-100/80 text-blue-700 border-blue-200/80",
    statusPill: "bg-blue-50 text-blue-700 border-blue-200/80 hover:bg-blue-100/70",
  },
  {
    key: "INTERVIEWING",
    label: "Interviewing",
    shortLabel: "Interview",
    columnSurface: "bg-violet-50/55 border-violet-100/90",
    dotColor: "bg-violet-600",
    countPill: "bg-violet-100/80 text-violet-700 border-violet-200/80",
    statusPill: "bg-violet-50 text-violet-700 border-violet-200/80 hover:bg-violet-100/70",
  },
  {
    key: "OFFERED",
    label: "Offer Received",
    shortLabel: "Offer",
    columnSurface: "bg-emerald-50/55 border-emerald-100/90",
    dotColor: "bg-emerald-600",
    countPill: "bg-emerald-100/80 text-emerald-700 border-emerald-200/80",
    statusPill: "bg-emerald-50 text-emerald-700 border-emerald-200/80 hover:bg-emerald-100/70",
  },
  {
    key: "REJECTED",
    label: "Rejected",
    shortLabel: "Rejected",
    columnSurface: "bg-rose-50/55 border-rose-100/90",
    dotColor: "bg-rose-500",
    countPill: "bg-rose-100/80 text-rose-700 border-rose-200/80",
    statusPill: "bg-rose-50 text-rose-700 border-rose-200/80 hover:bg-rose-100/70",
  },
  {
    key: "WISHLIST",
    label: "Wishlisted",
    shortLabel: "Wishlist",
    columnSurface: "bg-indigo-50/50 border-indigo-100/90",
    dotColor: "bg-brand-indigo",
    countPill: "bg-indigo-100/80 text-brand-indigo border-indigo-200/80",
    statusPill: "bg-indigo-50 text-brand-indigo border-indigo-200/80 hover:bg-indigo-100/70",
  },
  {
    key: "VIEWED",
    label: "Viewed",
    shortLabel: "Viewed",
    columnSurface: "bg-sky-50/60 border-sky-100/90",
    dotColor: "bg-sky-500",
    countPill: "bg-sky-100/80 text-sky-700 border-sky-200/80",
    statusPill: "bg-sky-50 text-sky-700 border-sky-200/80 hover:bg-sky-100/70",
  },
  {
    key: "ARCHIVE",
    label: "Archive",
    shortLabel: "Archive",
    columnSurface: "bg-slate-100/75 border-slate-200/80",
    dotColor: "bg-slate-500",
    countPill: "bg-slate-200/80 text-slate-700 border-slate-300/80",
    statusPill: "bg-slate-100 text-slate-700 border-slate-200 hover:bg-slate-200/70",
  },
];

const EMPTY_COLUMNS: KanbanColumns = {
  WISHLIST: [],
  VIEWED: [],
  APPLIED: [],
  INTERVIEWING: [],
  OFFERED: [],
  REJECTED: [],
  ARCHIVE: [],
};

interface StatusPopoverOption<T extends string> {
  key: T;
  label: string;
  count?: number;
}

function parseNoteScores(notes?: string | null): {
  matchPct: number | null;
  atsPct: number | null;
} {
  if (!notes) return { matchPct: null, atsPct: null };
  const matchM = notes.match(/Best Match\s*(\d+)%/i);
  const atsM = notes.match(/ATS\s*(\d+)%/i);
  return {
    matchPct: matchM ? Number(matchM[1]) : null,
    atsPct: atsM ? Number(atsM[1]) : null,
  };
}

function StatusRadioPopover<T extends string>({
  buttonLabel,
  buttonClassName,
  wrapperClassName,
  options,
  value,
  onConfirm,
  align = "left",
}: {
  buttonLabel: string;
  buttonClassName?: string;
  wrapperClassName?: string;
  options: StatusPopoverOption<T>[];
  value: T;
  onConfirm: (nextValue: T) => void | Promise<void>;
  align?: "left" | "right";
}) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<T>(value);
  const [submitting, setSubmitting] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setDraft(value);
  }, [value]);

  useEffect(() => {
    if (!open) return;
    const handleOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, [open]);

  const handleConfirmClick = async () => {
    setSubmitting(true);
    try {
      await onConfirm(draft);
      setOpen(false);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className={wrapperClassName || "relative inline-block"} ref={containerRef}>
      <button
        type="button"
        onClick={() => {
          setDraft(value);
          setOpen((prev) => !prev);
        }}
        className={
          buttonClassName ||
          "inline-flex items-center gap-1.5 text-sm font-semibold text-brand-slate hover:text-brand-indigo transition cursor-pointer"
        }
      >
        <span>{buttonLabel}</span>
        <ChevronDown className="w-3.5 h-3.5 opacity-75 shrink-0" />
      </button>

      {open && (
        <div
          className={`absolute ${
            align === "right" ? "right-0" : "left-0"
          } mt-2 w-60 rounded-2xl bg-white border border-slate-200/90 shadow-2xl p-4 z-50 space-y-3`}
        >
          <p className="text-sm font-bold text-slate-900">Status</p>
          <div className="space-y-2">
            {options.map((opt) => {
              const selected = draft === opt.key;
              return (
                <button
                  key={opt.key}
                  type="button"
                  onClick={() => setDraft(opt.key)}
                  className="w-full flex items-center gap-3 text-left py-0.5 text-sm text-slate-800 hover:text-slate-950 transition cursor-pointer"
                >
                  <span
                    className={`w-5 h-5 rounded-full border flex items-center justify-center shrink-0 transition ${
                      selected ? "border-brand-indigo" : "border-slate-300"
                    }`}
                  >
                    {selected && (
                      <span className="w-2.5 h-2.5 rounded-full bg-brand-indigo" />
                    )}
                  </span>
                  <span className={selected ? "font-medium" : "font-normal"}>
                    {opt.label}
                    {typeof opt.count === "number" ? ` (${opt.count})` : ""}
                  </span>
                </button>
              );
            })}
          </div>
          <button
            type="button"
            disabled={submitting}
            onClick={handleConfirmClick}
            className="w-full py-2.5 rounded-xl bg-brand-indigo hover:bg-indigo-700 disabled:opacity-60 text-white font-semibold text-sm transition shadow-sm shadow-indigo-500/20 cursor-pointer"
          >
            {submitting ? "Updating..." : "Confirm"}
          </button>
        </div>
      )}
    </div>
  );
}

function MiniSparkline({ stroke }: { stroke: string }) {
  return (
    <svg
      viewBox="0 0 80 32"
      className="w-20 h-8 opacity-80 shrink-0"
      fill="none"
      aria-hidden="true"
    >
      <path
        d="M2 28 C 14 26, 18 17, 28 20 C 38 23, 44 10, 56 14 C 66 17, 70 6, 78 4"
        stroke={stroke}
        strokeWidth="2.2"
        strokeLinecap="round"
      />
    </svg>
  );
}

export default function TrackerPage() {
  const router = useRouter();
  const [columns, setColumns] = useState<KanbanColumns>(EMPTY_COLUMNS);
  const [loading, setLoading] = useState(true);
  const [deletingIds, setDeletingIds] = useState<Set<string>>(new Set());
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<FilterKey>("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [viewMode, setViewMode] = useState<"board" | "list">("board");

  const fetchKanban = async (showLoading = true) => {
    if (showLoading) setLoading(true);
    setErrorMsg(null);
    try {
      const res = await apiClient.get("/applications/kanban");
      const raw = res.data?.data || {};
      setColumns({
        WISHLIST: raw.WISHLIST || [],
        VIEWED: raw.VIEWED || [],
        APPLIED: raw.APPLIED || [],
        INTERVIEWING: raw.INTERVIEWING || [],
        OFFERED: raw.OFFERED || [],
        REJECTED: raw.REJECTED || [],
        ARCHIVE: raw.ARCHIVE || [],
      });
    } catch (err: any) {
      setErrorMsg(
        err?.response?.data?.error?.message ||
          "Unable to load tracked applications right now."
      );
    } finally {
      if (showLoading) setLoading(false);
    }
  };

  useEffect(() => {
    fetchKanban(true);
  }, []);

  const handleStatusChange = async (appId: string, newStatus: ColumnKey) => {
    setErrorMsg(null);
    const snapshot = columns;
    setColumns((prev) => {
      let movedCard: TrackerCard | null = null;
      const next: KanbanColumns = { ...prev };
      (Object.keys(prev) as ColumnKey[]).forEach((colKey) => {
        const filtered = (prev[colKey] || []).filter((c) => {
          if (c.app_id === appId) {
            movedCard = { ...c, status: newStatus };
            return false;
          }
          return true;
        });
        next[colKey] = filtered;
      });
      if (movedCard) {
        next[newStatus] = [movedCard, ...(next[newStatus] || [])];
      }
      return next;
    });
    try {
      await apiClient.patch(`/applications/${appId}/status`, { status: newStatus });
      await fetchKanban(false);
    } catch (err: any) {
      setColumns(snapshot);
      setErrorMsg(
        err?.response?.data?.error?.message || "Failed to update application status."
      );
    }
  };

  const handleDelete = async (appId: string) => {
    if (deletingIds.has(appId)) return;
    setErrorMsg(null);
    const snapshot = columns;
    setDeletingIds((prev) => new Set(prev).add(appId));
    setColumns((prev) => {
      const next: KanbanColumns = { ...prev };
      (Object.keys(prev) as ColumnKey[]).forEach((colKey) => {
        next[colKey] = (prev[colKey] || []).filter((c) => c.app_id !== appId);
      });
      return next;
    });
    try {
      await apiClient.delete(`/applications/${appId}`);
    } catch (err: any) {
      setColumns(snapshot);
      setErrorMsg(
        err?.response?.data?.error?.message || "Failed to delete application."
      );
    } finally {
      setDeletingIds((prev) => {
        const next = new Set(prev);
        next.delete(appId);
        return next;
      });
    }
  };

  const totalCount = Object.values(columns).reduce(
    (sum, list) => sum + (list?.length || 0),
    0
  );

  const filterOptions: StatusPopoverOption<FilterKey>[] = [
    { key: "ALL", label: "All", count: totalCount },
    ...COLUMN_META.map((m) => ({
      key: m.key as FilterKey,
      label: m.label,
      count: columns[m.key].length,
    })),
  ];

  const cardStatusOptions: StatusPopoverOption<ColumnKey>[] = COLUMN_META.map(
    (m) => ({ key: m.key, label: m.label })
  );

  const activeFilterLabel =
    filterOptions.find((opt) => opt.key === statusFilter)?.label || "All";

  const visibleColumns =
    statusFilter === "ALL"
      ? COLUMN_META
      : COLUMN_META.filter((c) => c.key === statusFilter);

  const filterCards = (list: TrackerCard[]) => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return list;
    return list.filter(
      (card) =>
        card.title.toLowerCase().includes(q) ||
        card.company_name.toLowerCase().includes(q) ||
        (card.location || "").toLowerCase().includes(q)
    );
  };

  const flatRows = useMemo(() => {
    const items: { card: TrackerCard; meta: (typeof COLUMN_META)[number] }[] = [];
    for (const meta of visibleColumns) {
      for (const card of filterCards(columns[meta.key] || [])) {
        items.push({ card, meta });
      }
    }
    return items;
  }, [columns, visibleColumns, searchQuery]);

  return (
    <div className="space-y-5">
      {/* Top Hero Header Banner */}
      <div className="relative overflow-hidden rounded-2xl border border-indigo-100/90 bg-gradient-to-r from-indigo-50/75 via-purple-50/60 to-indigo-100/75 px-5 py-5 sm:px-6 flex flex-wrap items-center justify-between gap-4 shadow-2xs">
        <div
          className="pointer-events-none absolute -right-10 -top-10 w-52 h-52 rounded-full bg-indigo-300/20 blur-2xl"
          aria-hidden="true"
        />
        <div className="relative flex items-center gap-4">
          <div className="w-12 h-12 rounded-2xl bg-gradient-to-br from-brand-indigo to-violet-600 text-white flex items-center justify-center shadow-md shadow-indigo-500/25 shrink-0">
            <Briefcase className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-2xl font-extrabold text-slate-900 tracking-tight">
              Application Tracker
            </h1>
            <p className="text-sm text-slate-600 mt-0.5">
              Track and manage all your job applications in one place.
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => router.push("/explore")}
          className="relative inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-gradient-to-r from-brand-indigo to-violet-600 hover:from-indigo-700 hover:to-violet-700 text-white text-sm font-semibold shadow-md shadow-indigo-500/25 transition cursor-pointer"
        >
          <Sparkles className="w-4 h-4" />
          <span>Add Application</span>
        </button>
      </div>

      {/* 6 Pastel KPI Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        <div className="rounded-2xl border border-blue-100 bg-gradient-to-br from-blue-50/85 via-white to-indigo-50/65 px-5 py-4 flex items-center justify-between gap-3 shadow-2xs">
          <div className="flex items-center gap-3.5 min-w-0">
            <div className="w-11 h-11 rounded-full bg-blue-100/90 text-blue-600 flex items-center justify-center shrink-0">
              <Send className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <p className="text-xs font-medium text-slate-600">Total Applications</p>
              <div className="flex items-baseline gap-2 mt-0.5">
                <span className="text-2xl font-extrabold text-slate-900 tabular-nums">
                  {totalCount}
                </span>
                <span className="text-xs font-semibold text-blue-600 tabular-nums">
                  {columns.APPLIED.length} applied
                </span>
              </div>
            </div>
          </div>
          <MiniSparkline stroke="#4F46E5" />
        </div>

        <div className="rounded-2xl border border-violet-100 bg-gradient-to-br from-violet-50/85 via-white to-purple-50/65 px-5 py-4 flex items-center justify-between gap-3 shadow-2xs">
          <div className="flex items-center gap-3.5 min-w-0">
            <div className="w-11 h-11 rounded-full bg-violet-100/90 text-violet-600 flex items-center justify-center shrink-0">
              <Calendar className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <p className="text-xs font-medium text-slate-600">Interviews</p>
              <div className="flex items-baseline gap-2 mt-0.5">
                <span className="text-2xl font-extrabold text-slate-900 tabular-nums">
                  {columns.INTERVIEWING.length}
                </span>
                <span className="text-xs font-semibold text-violet-600 tabular-nums">
                  active
                </span>
              </div>
            </div>
          </div>
          <MiniSparkline stroke="#7C3AED" />
        </div>

        <div className="rounded-2xl border border-emerald-100 bg-gradient-to-br from-emerald-50/85 via-white to-teal-50/65 px-5 py-4 flex items-center justify-between gap-3 shadow-2xs">
          <div className="flex items-center gap-3.5 min-w-0">
            <div className="w-11 h-11 rounded-full bg-emerald-100/90 text-emerald-600 flex items-center justify-center shrink-0">
              <Trophy className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <p className="text-xs font-medium text-slate-600">Offers</p>
              <div className="flex items-baseline gap-2 mt-0.5">
                <span className="text-2xl font-extrabold text-slate-900 tabular-nums">
                  {columns.OFFERED.length}
                </span>
                <span className="text-xs font-semibold text-emerald-600 tabular-nums">
                  received
                </span>
              </div>
            </div>
          </div>
          <MiniSparkline stroke="#10B981" />
        </div>

        <div className="rounded-2xl border border-rose-100 bg-gradient-to-br from-rose-50/85 via-white to-red-50/60 px-5 py-4 flex items-center justify-between gap-3 shadow-2xs">
          <div className="flex items-center gap-3.5 min-w-0">
            <div className="w-11 h-11 rounded-full bg-rose-100/90 text-rose-500 flex items-center justify-center shrink-0">
              <Ban className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <p className="text-xs font-medium text-slate-600">Rejected</p>
              <div className="flex items-baseline gap-2 mt-0.5">
                <span className="text-2xl font-extrabold text-slate-900 tabular-nums">
                  {columns.REJECTED.length}
                </span>
                <span className="text-xs font-semibold text-rose-500 tabular-nums">
                  closed
                </span>
              </div>
            </div>
          </div>
          <MiniSparkline stroke="#F43F5E" />
        </div>

        <div className="rounded-2xl border border-pink-100 bg-gradient-to-br from-pink-50/85 via-white to-indigo-50/55 px-5 py-4 flex items-center justify-between gap-3 shadow-2xs">
          <div className="flex items-center gap-3.5 min-w-0">
            <div className="w-11 h-11 rounded-full bg-pink-100/90 text-rose-500 flex items-center justify-center shrink-0">
              <Heart className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <p className="text-xs font-medium text-slate-600">Wishlisted</p>
              <div className="flex items-baseline gap-2 mt-0.5">
                <span className="text-2xl font-extrabold text-slate-900 tabular-nums">
                  {columns.WISHLIST.length}
                </span>
                <span className="text-xs font-semibold text-rose-500 tabular-nums">
                  saved
                </span>
              </div>
            </div>
          </div>
          <MiniSparkline stroke="#EC4899" />
        </div>

        <div className="rounded-2xl border border-sky-100 bg-gradient-to-br from-sky-50/85 via-white to-cyan-50/60 px-5 py-4 flex items-center justify-between gap-3 shadow-2xs">
          <div className="flex items-center gap-3.5 min-w-0">
            <div className="w-11 h-11 rounded-full bg-sky-100/90 text-sky-600 flex items-center justify-center shrink-0">
              <Eye className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <p className="text-xs font-medium text-slate-600">Viewed</p>
              <div className="flex items-baseline gap-2 mt-0.5">
                <span className="text-2xl font-extrabold text-slate-900 tabular-nums">
                  {columns.VIEWED.length}
                </span>
                <span className="text-xs font-semibold text-sky-600 tabular-nums">
                  visited
                </span>
              </div>
            </div>
          </div>
          <MiniSparkline stroke="#0EA5E9" />
        </div>
      </div>

      {/* Tabs, Search, Status Dropdown, Sort & View Controls Bar */}
      <div className="rounded-2xl bg-white border border-slate-200/80 px-4 py-3 flex flex-wrap items-center justify-between gap-3 shadow-2xs">
        {/* Left Navigation Tab */}
        <div className="flex items-center gap-1 sm:gap-2">
          <button
            type="button"
            onClick={() => setStatusFilter("ALL")}
            className={`inline-flex items-center gap-2 px-3 py-2 text-xs sm:text-sm font-semibold border-b-2 transition cursor-pointer ${
              statusFilter === "ALL"
                ? "border-brand-indigo text-brand-indigo"
                : "border-transparent text-slate-600 hover:text-slate-900"
            }`}
          >
            <LayoutGrid className="w-4 h-4" />
            <span>All Applications</span>
          </button>
        </div>

        {/* Right Search & Filter Controls */}
        <div className="flex flex-wrap items-center gap-2.5 flex-1 justify-end min-w-[260px]">
          <div className="relative flex-1 max-w-xs min-w-[180px]">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search by company or job title..."
              className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-200 bg-slate-50/70 focus:bg-white text-xs sm:text-sm focus:outline-none focus:ring-2 focus:ring-brand-indigo/25 focus:border-brand-indigo transition"
            />
          </div>

          <StatusRadioPopover<FilterKey>
            buttonLabel={`Status: ${activeFilterLabel}`}
            buttonClassName="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-white border border-slate-200 text-xs sm:text-sm font-medium text-slate-700 hover:bg-slate-50 transition cursor-pointer"
            options={filterOptions}
            value={statusFilter}
            onConfirm={(next) => setStatusFilter(next)}
            align="right"
          />

          <div className="inline-flex items-center p-0.5 rounded-xl bg-slate-100 border border-slate-200/80">
            <button
              type="button"
              onClick={() => setViewMode("board")}
              aria-label="Kanban board view"
              className={`p-1.5 rounded-lg transition cursor-pointer ${
                viewMode === "board"
                  ? "bg-brand-indigo text-white shadow-xs"
                  : "text-slate-500 hover:text-slate-800"
              }`}
            >
              <LayoutGrid className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => setViewMode("list")}
              aria-label="List view"
              className={`p-1.5 rounded-lg transition cursor-pointer ${
                viewMode === "list"
                  ? "bg-brand-indigo text-white shadow-xs"
                  : "text-slate-500 hover:text-slate-800"
              }`}
            >
              <ListIcon className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>

      {errorMsg && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-sm font-medium flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-3 xl:grid-cols-5 gap-4">
          {[1, 2, 3, 4, 5].map((i) => (
            <Skeleton key={i} className="h-80 rounded-2xl" />
          ))}
        </div>
      ) : viewMode === "list" ? (
        <div className="rounded-2xl bg-white border border-slate-200/90 overflow-hidden shadow-2xs">
          {flatRows.length === 0 ? (
            <div className="p-10 text-center text-sm text-brand-muted">
              No tracked applications match your current filter.
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {flatRows.map(({ card, meta }) => {
                const { matchPct, atsPct } = parseNoteScores(card.notes);
                const initial = (card.company_name || "C").trim().charAt(0).toUpperCase();
                return (
                  <div
                    key={card.app_id}
                    className="p-4 flex flex-wrap items-center justify-between gap-4 hover:bg-slate-50/70 transition"
                  >
                    <div className="flex items-center gap-3.5 min-w-0 flex-1">
                      <div className="w-10 h-10 rounded-xl bg-indigo-50 border border-indigo-100 text-brand-indigo font-extrabold text-sm flex items-center justify-center shrink-0">
                        {initial}
                      </div>
                      <div className="min-w-0">
                        <h3 className="text-sm font-bold text-slate-900 truncate">
                          {card.title}
                        </h3>
                        <p className="text-xs text-slate-500 flex flex-wrap items-center gap-2 mt-0.5">
                          <span className="font-medium text-slate-700">
                            {card.company_name}
                          </span>
                          <span>&bull;</span>
                          <span className="inline-flex items-center gap-1">
                            <MapPin className="w-3 h-3" />
                            {card.location || "India"}
                          </span>
                          <span>&bull;</span>
                          <span>{formatPostedTimestamp(card.applied_at)}</span>
                        </p>
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-2.5">
                      {matchPct !== null && (
                        <span className="px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200/80 tabular-nums">
                          {matchPct}% Match
                        </span>
                      )}
                      {atsPct !== null && (
                        <span className="px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-indigo-50 text-brand-indigo border border-indigo-200/80 tabular-nums">
                          ATS {atsPct}%
                        </span>
                      )}
                      <StatusRadioPopover<ColumnKey>
                        buttonLabel={meta.shortLabel}
                        buttonClassName={`inline-flex items-center gap-1.5 px-3 py-1 rounded-lg border text-xs font-semibold transition cursor-pointer ${meta.statusPill}`}
                        options={cardStatusOptions}
                        value={meta.key}
                        onConfirm={(next) => handleStatusChange(card.app_id, next)}
                        align="right"
                      />
                      <a
                        href={safeExternalUrl(card.source_url)}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="p-1.5 rounded-lg text-slate-400 hover:text-brand-indigo hover:bg-indigo-50 transition"
                        title="Open Portal"
                      >
                        <ExternalLink className="w-4 h-4" />
                      </a>
                      <button
                        type="button"
                        disabled={deletingIds.has(card.app_id)}
                        onClick={() => handleDelete(card.app_id)}
                        aria-label="Remove application"
                        className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 disabled:opacity-50 transition cursor-pointer"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      ) : (
        <div
          className={
            statusFilter === "ALL"
              ? "grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4 items-start"
              : "grid grid-cols-1 max-w-md"
          }
        >
          {visibleColumns.map((col) => {
            const cards = filterCards(columns[col.key] || []);
            return (
              <div
                key={col.key}
                className={`rounded-2xl border p-3.5 flex flex-col gap-3 h-[520px] ${col.columnSurface}`}
              >
                {/* Column Header */}
                <div className="flex items-center justify-between px-1 shrink-0">
                  <div className="flex items-center gap-2">
                    <span className={`w-2.5 h-2.5 rounded-full ${col.dotColor}`} />
                    <span className="text-sm font-bold text-slate-800">
                      {col.label}
                    </span>
                  </div>
                  <span
                    className={`text-xs font-bold px-2.5 py-0.5 rounded-full border tabular-nums ${col.countPill}`}
                  >
                    {cards.length}
                  </span>
                </div>

                {/* Scrollable Cards Window */}
                <div className="flex-1 overflow-y-auto pr-1 space-y-3">
                  {cards.length === 0 ? (
                    <div className="p-6 rounded-xl border border-dashed border-slate-300/80 text-center text-xs text-slate-500 bg-white/55">
                      No applications
                    </div>
                  ) : (
                    cards.map((card) => {
                      const initial = (card.company_name || "C")
                        .trim()
                        .charAt(0)
                        .toUpperCase();
                      const { matchPct, atsPct } = parseNoteScores(card.notes);

                      return (
                        <div
                          key={card.app_id}
                          className="p-3.5 rounded-2xl bg-white border border-slate-200/80 shadow-2xs hover:shadow-md transition space-y-2.5"
                        >
                          {/* Top Company Row */}
                          <div className="flex items-center justify-between gap-2">
                            <div className="flex items-center gap-2 min-w-0">
                              <div className="w-7 h-7 rounded-lg bg-indigo-50 border border-indigo-100 text-brand-indigo font-bold text-xs flex items-center justify-center shrink-0">
                                {initial}
                              </div>
                              <span className="text-xs font-medium text-slate-600 truncate">
                                {card.company_name}
                              </span>
                            </div>
                            <button
                              type="button"
                              disabled={deletingIds.has(card.app_id)}
                              onClick={() => handleDelete(card.app_id)}
                              title="Remove"
                              aria-label="Remove application"
                              className="p-1 rounded-md text-slate-400 hover:text-rose-600 hover:bg-rose-50 disabled:opacity-50 transition shrink-0 cursor-pointer"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </div>

                          {/* Title + Location */}
                          <div>
                            <h3 className="text-sm font-bold text-slate-900 leading-snug">
                              {card.title}
                            </h3>
                            <p className="text-xs text-slate-500 mt-1 flex items-center gap-1 truncate">
                              <MapPin className="w-3 h-3 text-slate-400 shrink-0" />
                              <span className="truncate">{card.location || "India"}</span>
                            </p>
                          </div>

                          {/* Match & ATS Pills (extracted from notes if present) */}
                          {matchPct !== null || atsPct !== null ? (
                            <div className="flex flex-wrap items-center gap-1.5">
                              {matchPct !== null && (
                                <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200/80 tabular-nums">
                                  {matchPct}% Match
                                </span>
                              )}
                              {atsPct !== null && (
                                <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-indigo-50 text-brand-indigo border border-indigo-200/80 tabular-nums">
                                  ATS {atsPct}%
                                </span>
                              )}
                            </div>
                          ) : card.notes ? (
                            <p className="text-[11px] text-slate-600 bg-slate-50 border border-slate-100 px-2.5 py-1.5 rounded-lg leading-relaxed">
                              {card.notes}
                            </p>
                          ) : null}

                          {/* Date + Stage Dropdown Pill */}
                          <div className="flex items-center justify-between gap-2 pt-1">
                            <span className="inline-flex items-center gap-1 text-[11px] text-slate-500 truncate">
                              <Calendar className="w-3 h-3 shrink-0 text-slate-400" />
                              <span className="truncate">
                                {formatPostedTimestamp(card.applied_at)}
                              </span>
                            </span>

                            <StatusRadioPopover<ColumnKey>
                              buttonLabel={col.shortLabel}
                              buttonClassName={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border text-[11px] font-semibold transition cursor-pointer ${col.statusPill}`}
                              options={cardStatusOptions}
                              value={col.key}
                              onConfirm={(next) => handleStatusChange(card.app_id, next)}
                              align="right"
                            />
                          </div>

                          {/* Footer Actions */}
                          <div className="flex items-center justify-between pt-2 border-t border-slate-100">
                            <a
                              href={safeExternalUrl(card.source_url)}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-500 hover:text-brand-indigo transition"
                            >
                              Portal <ExternalLink className="w-3 h-3" />
                            </a>
                            <button
                              type="button"
                              onClick={() =>
                                router.push(
                                  `/interview?company=${encodeURIComponent(card.company_name)}`
                                )
                              }
                              className="inline-flex items-center gap-1 text-[11px] font-semibold text-brand-indigo hover:underline cursor-pointer"
                            >
                              <BrainCircuit className="w-3 h-3" />
                              Prep
                            </button>
                          </div>
                        </div>
                      );
                    })
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
