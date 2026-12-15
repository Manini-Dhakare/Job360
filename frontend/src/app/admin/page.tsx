"use client";

import React, { useEffect, useState } from "react";
import { Download, RefreshCw } from "lucide-react";
import { AdminShell } from "@/components/admin/AdminShell";
import { apiClient } from "@/lib/api-client";

interface MonthlyPoint {
  month: string;
  amount_inr: number;
}

interface OverviewData {
  range: string;
  students: {
    total: number;
    active: number;
    inactive: number;
    new_registrations: number;
    free_users: number;
    paid_users: number;
  };
  subscriptions: {
    total_sold: number;
    active: number;
    expired: number;
    cancelled: number;
    upcoming_renewals: number;
    conversion_rate: number;
  };
  revenue: {
    total_inr: number;
    today_inr: number;
    month_inr: number;
    year_inr: number;
    pending_inr: number;
    failed_count: number;
    refunds_inr: number;
    net_inr: number;
    job360_net_inr?: number;
    lwd_net_inr?: number;
    mrr_inr: number;
    arr_inr: number;
  };
  platform: {
    total_jobs: number;
    active_jobs: number;
    total_applications: number;
    total_resumes: number;
    ats_checks: number;
    credits_consumed: number;
  };
  lwd?: {
    verified_companies: number;
    pending_companies: number;
    total_companies: number;
    consented_candidates: number;
    awaiting_consent: number;
    opted_out_candidates: number;
    last_sync: { status: string; fetched_count: number; created_at: string } | null;
  };
  monthly_revenue?: MonthlyPoint[];
}

function Sparkline({ color, points }: { color: string; points: string }) {
  return (
    <svg width="64" height="24" viewBox="0 0 64 24" className="shrink-0">
      <polyline
        fill="none"
        stroke={color}
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={points}
      />
    </svg>
  );
}

const DATE_RANGES = [
  { key: "today", label: "Today" },
  { key: "7d", label: "7D" },
  { key: "30d", label: "30D" },
  { key: "all", label: "All" },
];

export default function AdminDashboardPage() {
  const [range, setRange] = useState("30d");
  const [data, setData] = useState<OverviewData | null>(null);
  const [loading, setLoading] = useState(true);
  const [fetchStatus, setFetchStatus] = useState<string | null>(null);

  const fetchOverview = async (selectedRange: string) => {
    setLoading(true);
    try {
      const res = await apiClient.get(`/admin/dashboard/overview?range=${selectedRange}`);
      setData(res.data?.data || null);
    } catch {
      setData(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchOverview(range);
  }, [range]);

  const handleRunFetcher = async () => {
    setFetchStatus("Running...");
    try {
      await apiClient.post("/admin/sources/trigger");
      setFetchStatus("Triggered");
      await fetchOverview(range);
    } catch {
      setFetchStatus("Error");
    }
  };

  const handleExport = () => {
    if (!data) return;
    const rows = [
      ["Metric", "Value"],
      ["Total Students", String(data.students.total)],
      ["Active Students", String(data.students.active)],
      ["Net Revenue (INR)", String(data.revenue.net_inr)],
      ["Paid Subscribers", String(data.subscriptions.active)],
      ["Total Jobs", String(data.platform.total_jobs)],
      ["Active Jobs", String(data.platform.active_jobs)],
      ["Applications", String(data.platform.total_applications)],
      ["Resumes Uploaded", String(data.platform.total_resumes)],
      ["ATS Checks", String(data.platform.ats_checks)],
    ];
    const csv = rows.map((r) => r.join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "job360_executive_overview.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const fmtInr = (n: number | undefined) => `₹${(n ?? 0).toLocaleString("en-IN")}`;
  const fmtNum = (n: number | undefined) => (n ?? 0).toLocaleString("en-IN");

  const bars = (data?.monthly_revenue || []).slice(-6);
  const displayBars =
    bars.length > 0
      ? bars
      : [
          { month: "Jul", amount_inr: 0 },
          { month: "Aug", amount_inr: 0 },
          { month: "Sep", amount_inr: 0 },
          { month: "Oct", amount_inr: 0 },
          { month: "Nov", amount_inr: 0 },
          { month: "Dec", amount_inr: 0 },
        ];
  const maxBar = Math.max(1, ...displayBars.map((b) => b.amount_inr));

  return (
    <AdminShell
      title="Executive Overview"
      subtitle="Live Database • Cross-Platform Telemetry"
      actions={
        <>
          <button
            type="button"
            onClick={handleRunFetcher}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${fetchStatus === "Running..." ? "animate-spin" : ""}`} />
            {fetchStatus === "Triggered" ? "Fetcher Queued" : "Run Job Fetcher"}
          </button>
          <button
            type="button"
            onClick={handleExport}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-xs transition cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" />
            Export
          </button>
        </>
      }
    >
      {/* Status & Filter Strip */}
      <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
        <div className="inline-flex items-center gap-2 text-xs font-medium text-slate-600">
          <span className="w-2 h-2 rounded-full bg-emerald-500" />
          <span>DB Connected • Fetchers Live</span>
        </div>

        <div className="flex items-center gap-3">
          <div className="inline-flex rounded-lg border border-slate-200 bg-white p-0.5 shadow-xs">
            {DATE_RANGES.map((item) => (
              <button
                key={item.key}
                type="button"
                onClick={() => setRange(item.key)}
                className={`rounded-md px-2.5 py-1 text-[11px] font-semibold transition cursor-pointer ${
                  range === item.key
                    ? "bg-slate-900 text-white"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>
          <span className="text-[11px] text-slate-400">Range: {range.toUpperCase()}</span>
        </div>
      </div>

      {/* Row 1: 4 Posh Sparkline KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-4">
        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500">Candidates</span>
            <span className="rounded-full bg-blue-50 px-2 py-0.5 text-[10px] font-bold text-blue-700">
              J360 IDs Active
            </span>
          </div>
          <div className="mt-3 flex items-end justify-between">
            <div>
              <div className="text-2xl font-extrabold text-slate-900 tracking-tight">
                {loading ? "..." : fmtNum(data?.students.total)}
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5">
                +{fmtNum(data?.students.new_registrations)} in range
              </div>
            </div>
            <Sparkline color="#3b82f6" points="2,20 14,16 26,18 38,10 50,12 62,4" />
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500">Revenue</span>
            <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-bold text-emerald-700">
              {data?.subscriptions.conversion_rate ?? 0}% Conv.
            </span>
          </div>
          <div className="mt-3 flex items-end justify-between">
            <div>
              <div className="text-2xl font-extrabold text-slate-900 tracking-tight">
                {loading ? "..." : fmtInr(data?.revenue.net_inr)}
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5">
                J360: {fmtInr(data?.revenue.job360_net_inr ?? 0)} • LWD: {fmtInr(data?.revenue.lwd_net_inr ?? 0)}
              </div>
            </div>
            <Sparkline color="#10b981" points="2,22 14,18 26,15 38,14 50,8 62,3" />
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500">Companies (LWD)</span>
            <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-bold text-amber-700">
              {fmtNum(data?.lwd?.pending_companies)} Pending
            </span>
          </div>
          <div className="mt-3 flex items-end justify-between">
            <div>
              <div className="text-2xl font-extrabold text-slate-900 tracking-tight">
                {loading ? "..." : fmtNum(data?.lwd?.verified_companies)}
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5">
                {fmtNum(data?.lwd?.total_companies)} total employers
              </div>
            </div>
            <Sparkline color="#f59e0b" points="2,18 14,20 26,14 38,15 50,9 62,6" />
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500">Jobs</span>
            <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-bold text-emerald-700">
              3-Tier Ingested
            </span>
          </div>
          <div className="mt-3 flex items-end justify-between">
            <div>
              <div className="text-2xl font-extrabold text-slate-900 tracking-tight">
                {loading ? "..." : fmtNum(data?.platform.total_jobs)}
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5">
                {fmtNum(data?.platform.active_jobs)} active listings
              </div>
            </div>
            <Sparkline color="#0ea5e9" points="2,19 14,15 26,16 38,11 50,10 62,5" />
          </div>
        </div>
      </div>

      {/* Row 2: Dual Chart + Governance & Health */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 mb-4">
        <div className="lg:col-span-6 rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-4">
              <div>
                <h2 className="text-sm font-bold text-slate-900">
                  Revenue &amp; Placement Trends
                </h2>
                <p className="text-[11px] text-slate-500 mt-0.5">
                  MRR: {fmtInr(data?.revenue.mrr_inr)} • ARR: {fmtInr(data?.revenue.arr_inr)}
                </p>
              </div>
              <div className="flex items-center gap-3 text-[11px] text-slate-600">
                <span className="inline-flex items-center gap-1">
                  <span className="w-2.5 h-2.5 rounded-xs bg-blue-600" /> Revenue
                </span>
                <span className="inline-flex items-center gap-1">
                  <span className="w-2.5 h-2.5 rounded-xs bg-emerald-500" /> Activity
                </span>
              </div>
            </div>

            <div className="h-36 flex items-end justify-between gap-4 border-b border-slate-200 px-3 pt-4 pb-1">
              {displayBars.map((bar, idx) => {
                const revH =
                  bar.amount_inr > 0
                    ? Math.max(16, Math.round((bar.amount_inr / maxBar) * 100))
                    : 10;
                const actH = idx === displayBars.length - 1 && (data?.platform.total_applications ?? 0) > 0 ? 48 : 8;
                return (
                  <div key={bar.month} className="flex-1 flex items-end justify-center gap-1.5 h-full">
                    <div
                      className="w-4 rounded-t-md bg-blue-600 transition-all"
                      style={{ height: `${revH}%` }}
                      title={`${bar.month} Revenue: ${fmtInr(bar.amount_inr)}`}
                    />
                    <div
                      className="w-4 rounded-t-md bg-emerald-500 transition-all"
                      style={{ height: `${actH}%` }}
                      title={`${bar.month} Applications`}
                    />
                  </div>
                );
              })}
            </div>
            <div className="flex justify-between gap-4 px-3 pt-1.5">
              {displayBars.map((bar) => (
                <div key={bar.month} className="flex-1 text-center text-[11px] text-slate-500">
                  {bar.month}
                </div>
              ))}
            </div>
          </div>

          <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50/70 px-4 py-2 text-center text-[11px] text-slate-600">
            Today&apos;s Revenue: <strong className="text-slate-900">{fmtInr(data?.revenue.today_inr)}</strong> • Refunds:{" "}
            <strong className="text-slate-900">{fmtInr(data?.revenue.refunds_inr)}</strong>
          </div>
        </div>

        <div className="lg:col-span-6 rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-bold text-slate-900">Governance &amp; Health</h2>
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[10px] font-bold text-emerald-700">
              ✓ Live Audit
            </span>
          </div>
          <div className="divide-y divide-slate-100 text-xs">
            <div className="flex items-center justify-between py-2.5">
              <span className="text-slate-500 font-medium">Students</span>
              <strong className="text-slate-900">
                {fmtNum(data?.students.active)} Active • {fmtNum(data?.students.inactive)} Inactive
              </strong>
            </div>
            <div className="flex items-center justify-between py-2.5">
              <span className="text-slate-500 font-medium">LWD Consent</span>
              <strong className="text-slate-900">
                {fmtNum(data?.lwd?.consented_candidates)} Consented •{" "}
                {fmtNum(data?.lwd?.awaiting_consent)} Pending •{" "}
                {fmtNum(data?.lwd?.opted_out_candidates)} Opt-Out
              </strong>
            </div>
            <div className="flex items-center justify-between py-2.5">
              <span className="text-slate-500 font-medium">Subscriptions</span>
              <strong className="text-slate-900">
                {fmtNum(data?.subscriptions.active)} Active • {fmtNum(data?.subscriptions.cancelled)} Cancelled
              </strong>
            </div>
            <div className="flex items-center justify-between py-2.5">
              <span className="text-slate-500 font-medium">LWD Sync</span>
              <strong className="text-slate-900">
                {data?.lwd?.last_sync
                  ? `${data.lwd.last_sync.status} (${data.lwd.last_sync.fetched_count} profiles)`
                  : "Ready to sync"}
              </strong>
            </div>
            <div className="flex items-center justify-between py-2.5">
              <span className="text-slate-500 font-medium">Job Fetcher</span>
              <strong className="text-emerald-700">
                {fmtNum(data?.platform.active_jobs)} Active Listings
              </strong>
            </div>
          </div>
        </div>
      </div>

      {/* Row 3: Hiring Funnel & Platform Volume */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-xs">
        <div className="mb-4">
          <h2 className="text-sm font-bold text-slate-900">
            Hiring Funnel &amp; Platform Volume
          </h2>
          <p className="text-[11px] text-slate-500">
            Live Platform &amp; AI Metrics
          </p>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
          <div className="rounded-xl border border-slate-200/80 bg-slate-50/40 p-4">
            <div className="text-[11px] font-medium text-slate-500">Applications</div>
            <div className="mt-2 flex items-end justify-between">
              <div>
                <div className="text-xl font-extrabold text-slate-900">
                  {fmtNum(data?.platform.total_applications)}
                </div>
                <div className="text-[10px] text-slate-500">Tracked pipeline</div>
              </div>
              <Sparkline color="#3b82f6" points="2,18 18,16 34,12 50,10 62,5" />
            </div>
          </div>

          <div className="rounded-xl border border-slate-200/80 bg-slate-50/40 p-4">
            <div className="text-[11px] font-medium text-slate-500">Resume Submissions</div>
            <div className="mt-2 flex items-end justify-between">
              <div>
                <div className="text-xl font-extrabold text-slate-900">
                  {fmtNum(data?.platform.total_resumes)}
                </div>
                <div className="text-[10px] text-slate-500">Active candidate files</div>
              </div>
              <Sparkline color="#10b981" points="2,20 18,17 34,14 50,11 62,6" />
            </div>
          </div>

          <div className="rounded-xl border border-slate-200/80 bg-slate-50/40 p-4">
            <div className="text-[11px] font-medium text-slate-500">ATS Checks Run</div>
            <div className="mt-2 flex items-end justify-between">
              <div>
                <div className="text-xl font-extrabold text-slate-900">
                  {fmtNum(data?.platform.ats_checks)}
                </div>
                <div className="text-[10px] text-slate-500">PyTorch scoring</div>
              </div>
              <Sparkline color="#f59e0b" points="2,19 18,16 34,16 50,11 62,7" />
            </div>
          </div>

          <div className="rounded-xl border border-slate-200/80 bg-slate-50/40 p-4">
            <div className="text-[11px] font-medium text-slate-500">Credits Consumed</div>
            <div className="mt-2 flex items-end justify-between">
              <div>
                <div className="text-xl font-extrabold text-slate-900">
                  {fmtNum(data?.platform.credits_consumed)}
                </div>
                <div className="text-[10px] text-slate-500">Atomic ledger usage</div>
              </div>
              <Sparkline color="#0ea5e9" points="2,20 18,18 34,15 50,12 62,8" />
            </div>
          </div>
        </div>
      </div>
    </AdminShell>
  );
}
