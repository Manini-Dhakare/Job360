"use client";

import React, { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  BrainCircuit,
  Building2,
  ChevronDown,
  Clock,
  ExternalLink,
  Kanban,
  Trash2,
} from "lucide-react";
import { apiClient } from "@/lib/api";
import { formatPostedTimestamp } from "@/lib/utils";
import { PageHeader, Skeleton } from "@/components/ui/Feedback";
import { Badge } from "@/components/ui/Card";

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

type MainStatusKey =
  | "APPLIED"
  | "INTERVIEWING"
  | "OFFERED"
  | "REJECTED"
  | "ARCHIVE";

type ColumnKey = "WISHLIST" | MainStatusKey;
type FilterKey = "ALL" | MainStatusKey;
type KanbanColumns = Record<ColumnKey, TrackerCard[]>;

const MAIN_STATUS_META: {
  key: MainStatusKey;
  label: string;
  badgeColor: string;
}[] = [
  { key: "APPLIED", label: "Applied", badgeColor: "bg-indigo-50 text-brand-indigo border-indigo-200" },
  { key: "INTERVIEWING", label: "Interviewing", badgeColor: "bg-amber-50 text-amber-800 border-amber-200" },
  { key: "OFFERED", label: "Offer Received", badgeColor: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  { key: "REJECTED", label: "Rejected", badgeColor: "bg-rose-50 text-rose-700 border-rose-200" },
  { key: "ARCHIVE", label: "Archive", badgeColor: "bg-slate-200/80 text-slate-700 border-slate-300" },
];

const ALL_COLUMN_META: {
  key: ColumnKey;
  label: string;
  badgeColor: string;
}[] = [
  ...MAIN_STATUS_META,
  { key: "WISHLIST", label: "Wishlist", badgeColor: "bg-slate-100 text-slate-700 border-slate-200" },
];

const EMPTY_COLUMNS: KanbanColumns = {
  WISHLIST: [],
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
        <ChevronDown className="w-4 h-4 text-slate-500" />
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

export default function TrackerPage() {
  const router = useRouter();
  const [columns, setColumns] = useState<KanbanColumns>(EMPTY_COLUMNS);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<FilterKey>("ALL");

  const fetchKanban = async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await apiClient.get("/applications/kanban");
      const raw = res.data?.data || {};
      setColumns({
        WISHLIST: raw.WISHLIST || [],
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
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchKanban();
  }, []);

  const handleStatusChange = async (appId: string, newStatus: MainStatusKey) => {
    setErrorMsg(null);
    try {
      await apiClient.patch(`/applications/${appId}/status`, { status: newStatus });
      await fetchKanban();
    } catch (err: any) {
      setErrorMsg(
        err?.response?.data?.error?.message || "Failed to update application status."
      );
    }
  };

  const handleDelete = async (appId: string) => {
    setErrorMsg(null);
    try {
      await apiClient.delete(`/applications/${appId}`);
      await fetchKanban();
    } catch (err: any) {
      setErrorMsg(
        err?.response?.data?.error?.message || "Failed to delete application."
      );
    }
  };

  const mainCount =
    columns.APPLIED.length +
    columns.INTERVIEWING.length +
    columns.OFFERED.length +
    columns.REJECTED.length +
    columns.ARCHIVE.length;

  const totalCount = mainCount + columns.WISHLIST.length;

  const filterOptions: StatusPopoverOption<FilterKey>[] = [
    { key: "ALL", label: "All", count: mainCount },
    { key: "APPLIED", label: "Applied", count: columns.APPLIED.length },
    { key: "INTERVIEWING", label: "Interviewing", count: columns.INTERVIEWING.length },
    { key: "OFFERED", label: "Offer Received", count: columns.OFFERED.length },
    { key: "REJECTED", label: "Rejected", count: columns.REJECTED.length },
    { key: "ARCHIVE", label: "Archive", count: columns.ARCHIVE.length },
  ];

  const cardStatusOptions: StatusPopoverOption<MainStatusKey>[] = MAIN_STATUS_META.map(
    (m) => ({ key: m.key, label: m.label })
  );

  const activeFilterLabel =
    filterOptions.find((opt) => opt.key === statusFilter)?.label || "All";

  const visibleColumns =
    statusFilter === "ALL"
      ? columns.WISHLIST.length > 0
        ? ALL_COLUMN_META
        : MAIN_STATUS_META
      : ALL_COLUMN_META.filter((c) => c.key === statusFilter);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Application Tracker"
        badge={
          <Badge variant="indigo">
            <Kanban className="w-3.5 h-3.5" />
            {totalCount} Tracked
          </Badge>
        }
        description="Track every job from Applied to Offer Received and move applications across stages."
      />

      {/* Upper Status Filter Bar matching Status: All ▼ popover */}
      <div className="flex items-center justify-between gap-4 border-b border-slate-200/80 pb-3">
        <StatusRadioPopover<FilterKey>
          buttonLabel={`Status: ${activeFilterLabel}`}
          buttonClassName="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white border border-slate-200 text-sm font-semibold text-brand-slate shadow-2xs hover:bg-slate-50 transition cursor-pointer"
          options={filterOptions}
          value={statusFilter}
          onConfirm={(next) => setStatusFilter(next)}
          align="left"
        />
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
      ) : (
        <div
          className={
            statusFilter === "ALL"
              ? `grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 ${
                  visibleColumns.length === 6 ? "xl:grid-cols-6" : "xl:grid-cols-5"
                } gap-4 items-start`
              : "grid grid-cols-1 max-w-2xl"
          }
        >
          {visibleColumns.map((col) => {
            const cards = columns[col.key] || [];
            const currentCardStatus: MainStatusKey =
              col.key === "WISHLIST" ? "APPLIED" : col.key;
            const currentStatusLabel =
              ALL_COLUMN_META.find((m) => m.key === col.key)?.label || "Applied";

            return (
              <div
                key={col.key}
                className="rounded-2xl bg-slate-100/75 border border-slate-200/80 p-3.5 space-y-3 min-h-[340px]"
              >
                <div className="flex items-center justify-between px-1">
                  <span className="text-xs font-bold uppercase tracking-wider text-brand-slate">
                    {col.label}
                  </span>
                  <span
                    className={`text-xs font-bold px-2.5 py-0.5 rounded-full border tabular-nums ${col.badgeColor}`}
                  >
                    {cards.length}
                  </span>
                </div>

                {cards.length === 0 ? (
                  <div className="p-5 rounded-xl border border-dashed border-slate-300 text-center text-xs text-brand-muted bg-white/40">
                    No applications
                  </div>
                ) : (
                  cards.map((card) => (
                    <div
                      key={card.app_id}
                      className="p-3.5 rounded-xl bg-white border border-slate-200/90 shadow-2xs hover:shadow-saas transition space-y-2.5"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <h3 className="text-sm font-bold text-brand-slate leading-snug">
                            {card.title}
                          </h3>
                          <p className="text-xs text-brand-muted mt-1 flex items-center gap-1 truncate">
                            <Building2 className="w-3 h-3 shrink-0" />
                            <span className="truncate">{card.company_name}</span>
                          </p>
                        </div>
                        <button
                          onClick={() => handleDelete(card.app_id)}
                          title="Remove"
                          aria-label="Remove application"
                          className="text-slate-400 hover:text-rose-600 transition shrink-0 cursor-pointer"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>

                      {card.notes && (
                        <p className="text-[11px] text-slate-600 bg-slate-50 border border-slate-100 p-2 rounded-lg leading-relaxed">
                          {card.notes}
                        </p>
                      )}

                      <div className="flex items-center gap-1 text-[11px] text-brand-muted">
                        <Clock className="w-3 h-3 shrink-0 text-slate-400" />
                        <span>{formatPostedTimestamp(card.applied_at)}</span>
                      </div>

                      <div className="pt-0.5">
                        <StatusRadioPopover<MainStatusKey>
                          buttonLabel={currentStatusLabel}
                          wrapperClassName="relative block w-full"
                          buttonClassName="w-full inline-flex items-center justify-between px-3 py-1.5 rounded-lg border border-slate-200 bg-slate-50 hover:bg-white text-xs font-semibold text-brand-slate transition cursor-pointer"
                          options={cardStatusOptions}
                          value={currentCardStatus}
                          onConfirm={(next) => handleStatusChange(card.app_id, next)}
                          align="left"
                        />
                      </div>

                      <div className="flex items-center justify-between pt-2 border-t border-slate-100">
                        <a
                          href={card.source_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 text-[11px] font-medium text-brand-muted hover:text-brand-slate"
                        >
                          Portal <ExternalLink className="w-3 h-3" />
                        </a>
                        <button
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
                  ))
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
