"use client";

import React, { useEffect, useState } from "react";
import { Download, Play, Plus, Search, Trash2, X } from "lucide-react";
import { AdminShell } from "@/components/admin/AdminShell";
import { apiClient } from "@/lib/api-client";

const TABS = ["All Jobs", "Fetcher Health", "Applications"] as const;

interface JobItem {
  job_id: string;
  title: string;
  company_name: string;
  location: string;
  source_platform: string;
  status: "ACTIVE" | "CLOSED";
  applications_count: number;
  posted_at: string | null;
}

interface SourceItem {
  source: string;
  job_count: number;
  status: string;
}

interface AppItem {
  app_id: string;
  student_reg_id: string | null;
  email: string;
  job_title: string;
  company_name: string;
  status: string;
  applied_at: string | null;
}

export default function AdminJobsPage() {
  const [tab, setTab] = useState<(typeof TABS)[number]>("All Jobs");

  const [jobs, setJobs] = useState<JobItem[]>([]);
  const [jobsTotal, setJobsTotal] = useState(0);
  const [jobPage, setJobPage] = useState(1);
  const [jobLimit, setJobLimit] = useState(25);
  const [jobSearch, setJobSearch] = useState("");
  const [jobStatus, setJobStatus] = useState("ALL");

  const [sources, setSources] = useState<SourceItem[]>([]);
  const [sourceSearch, setSourceSearch] = useState("");
  const [fetchMsg, setFetchMsg] = useState<string | null>(null);

  const [apps, setApps] = useState<AppItem[]>([]);
  const [appsTotal, setAppsTotal] = useState(0);
  const [appSearch, setAppSearch] = useState("");

  // Add Job Modal
  const [jobModal, setJobModal] = useState(false);
  const [jTitle, setJTitle] = useState("");
  const [jCompany, setJCompany] = useState("");
  const [jLocation, setJLocation] = useState("Remote");
  const [jUrl, setJUrl] = useState("https://job360.in/jobs");
  const [jDesc, setJDesc] = useState("");
  const [jError, setJError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const loadJobs = async (targetPage = jobPage, targetLimit = jobLimit) => {
    try {
      const params = new URLSearchParams({
        page: String(targetPage),
        limit: String(targetLimit),
      });
      if (jobSearch.trim()) params.set("search", jobSearch.trim());
      if (jobStatus !== "ALL") params.set("status", jobStatus);
      const res = await apiClient.get(`/admin/jobs?${params.toString()}`);
      setJobs(res.data?.data?.items || []);
      setJobsTotal(res.data?.data?.total || 0);
    } catch {
      setJobs([]);
    }
  };

  const loadSources = async () => {
    try {
      const res = await apiClient.get("/admin/sources/health");
      setSources(res.data?.data?.sources || []);
    } catch {
      setSources([]);
    }
  };

  const loadApps = async () => {
    try {
      const params = new URLSearchParams();
      if (appSearch.trim()) params.set("search", appSearch.trim());
      const res = await apiClient.get(`/admin/applications?${params.toString()}`);
      setApps(res.data?.data?.items || []);
      setAppsTotal(res.data?.data?.total || 0);
    } catch {
      setApps([]);
    }
  };

  useEffect(() => {
    loadJobs(jobPage, jobLimit);
  }, [jobStatus, jobPage, jobLimit]);

  useEffect(() => {
    loadSources();
    loadApps();
  }, []);

  const handleAddJob = async (e: React.FormEvent) => {
    e.preventDefault();
    setJError(null);
    setBusy(true);
    try {
      await apiClient.post("/admin/jobs", {
        title: jTitle,
        company_name: jCompany,
        location: jLocation,
        source_url: jUrl,
        description: jDesc,
        is_remote: jLocation.toLowerCase().includes("remote"),
      });
      setJobModal(false);
      setJTitle("");
      setJCompany("");
      setJDesc("");
      await loadJobs();
      await loadSources();
    } catch (err: any) {
      setJError(err?.response?.data?.error?.message || "Failed to create job.");
    } finally {
      setBusy(false);
    }
  };

  const handleToggleJobStatus = async (job: JobItem) => {
    const next = job.status === "ACTIVE" ? "CLOSED" : "ACTIVE";
    const snapshot = jobs;
    setJobs((prev) => prev.map((j) => (j.job_id === job.job_id ? { ...j, status: next } : j)));
    try {
      await apiClient.patch(`/admin/jobs/${job.job_id}/status`, { status: next });
    } catch {
      setJobs(snapshot);
    }
  };

  const handleDeleteJob = async (jobId: string) => {
    const snapshot = jobs;
    setJobs((prev) => prev.filter((j) => j.job_id !== jobId));
    setJobsTotal((t) => Math.max(0, t - 1));
    try {
      await apiClient.delete(`/admin/jobs/${jobId}`);
      await loadSources();
    } catch {
      setJobs(snapshot);
      await loadJobs();
    }
  };

  const handleTriggerFetch = async () => {
    setFetchMsg(null);
    setBusy(true);
    try {
      const res = await apiClient.post("/admin/sources/trigger");
      setFetchMsg(res.data?.data?.message || "Job fetch triggered.");
    } finally {
      setBusy(false);
    }
  };

  const exportCsv = (filename: string, headers: string[], rows: string[][]) => {
    const csv = [headers, ...rows]
      .map((r) => r.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(","))
      .join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const filteredSources = sources.filter((s) =>
    s.source.toLowerCase().includes(sourceSearch.trim().toLowerCase())
  );
  const totalIndexed = sources.reduce((acc, s) => acc + s.job_count, 0);

  return (
    <AdminShell
      title="Jobs & Fetching"
      subtitle="All Jobs, 3-Tier Fetcher Health & Student Applications"
      actions={
        <div className="flex items-center gap-1.5 flex-wrap">
          <button
            type="button"
            disabled={busy}
            onClick={handleTriggerFetch}
            className="inline-flex items-center gap-1 rounded-md bg-[#4f46e5] hover:bg-indigo-500 px-3 py-1 text-[11px] font-bold text-white cursor-pointer"
          >
            <Play className="w-3 h-3" /> Fetch Jobs Now
          </button>
          <button
            type="button"
            onClick={() => {
              setJError(null);
              setJobModal(true);
            }}
            className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white hover:bg-slate-50 px-3 py-1 text-[11px] font-bold text-slate-700 cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" /> Add Job
          </button>
        </div>
      }
    >
      {/* 3 Tabs matching PDF Page 6 */}
      <div className="flex items-center gap-1.5 flex-wrap border-b border-slate-200 pb-2.5 mb-3.5">
        <button
          type="button"
          onClick={() => setTab("All Jobs")}
          className={`rounded-lg px-3 py-1.5 text-xs font-bold transition cursor-pointer ${
            tab === "All Jobs"
              ? "bg-[#4f46e5] text-white shadow-sm"
              : "bg-white border border-slate-200 text-slate-600 hover:bg-slate-50"
          }`}
        >
          1. All Jobs ({jobsTotal.toLocaleString("en-IN")})
        </button>
        <button
          type="button"
          onClick={() => setTab("Fetcher Health")}
          className={`rounded-lg px-3 py-1.5 text-xs font-bold transition cursor-pointer ${
            tab === "Fetcher Health"
              ? "bg-[#4f46e5] text-white shadow-sm"
              : "bg-white border border-slate-200 text-slate-600 hover:bg-slate-50"
          }`}
        >
          2. Fetcher Health ({sources.length} Sources)
        </button>
        <button
          type="button"
          onClick={() => setTab("Applications")}
          className={`rounded-lg px-3 py-1.5 text-xs font-bold transition cursor-pointer ${
            tab === "Applications"
              ? "bg-[#4f46e5] text-white shadow-sm"
              : "bg-white border border-slate-200 text-slate-600 hover:bg-slate-50"
          }`}
        >
          3. Applications ({appsTotal.toLocaleString("en-IN")})
        </button>
      </div>

      {fetchMsg && (
        <div className="mb-3.5 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2 text-xs font-semibold text-emerald-800">
          {fetchMsg}
        </div>
      )}

      {/* TAB 1: ALL JOBS */}
      {tab === "All Jobs" && (
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                setJobPage(1);
                loadJobs(1, jobLimit);
              }}
              className="flex items-center gap-1.5"
            >
              <div className="relative">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
                <input
                  value={jobSearch}
                  onChange={(e) => setJobSearch(e.target.value)}
                  placeholder="Search job title, company..."
                  className="rounded-md border border-slate-200 pl-8 pr-3 py-1 text-xs w-56"
                />
              </div>
              <button
                type="submit"
                className="rounded-md bg-slate-900 px-2.5 py-1 text-[11px] font-semibold text-white cursor-pointer"
              >
                Search
              </button>
            </form>

            <div className="flex items-center gap-1.5">
              {["ALL", "ACTIVE", "CLOSED"].map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => {
                    setJobPage(1);
                    setJobStatus(st);
                  }}
                  className={`rounded-md border px-2.5 py-1 text-[11px] font-semibold cursor-pointer ${
                    jobStatus === st
                      ? "bg-[#4f46e5] text-white border-[#4f46e5]"
                      : "bg-white text-slate-600 border-slate-200"
                  }`}
                >
                  {st}
                </button>
              ))}
              <button
                type="button"
                onClick={() =>
                  exportCsv(
                    "job360_jobs.csv",
                    ["Title", "Company", "Location", "Source", "Applications", "Status"],
                    jobs.map((j) => [
                      j.title,
                      j.company_name,
                      j.location,
                      j.source_platform,
                      String(j.applications_count),
                      j.status,
                    ])
                  )
                }
                className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white hover:bg-slate-50 px-2.5 py-1 text-[11px] font-semibold text-slate-700 cursor-pointer"
              >
                <Download className="w-3 h-3" /> Export CSV
              </button>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 text-[11px]">
                  <th className="px-2.5 py-2 font-bold">Job Title</th>
                  <th className="px-2.5 py-2 font-bold">Company</th>
                  <th className="px-2.5 py-2 font-bold">Location</th>
                  <th className="px-2.5 py-2 font-bold">Source</th>
                  <th className="px-2.5 py-2 font-bold">Apps</th>
                  <th className="px-2.5 py-2 font-bold">Status</th>
                  <th className="px-2.5 py-2 font-bold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {jobs.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-3 py-6 text-center text-slate-400">
                      No jobs found.
                    </td>
                  </tr>
                ) : (
                  jobs.map((job) => (
                    <tr key={job.job_id} className="hover:bg-slate-50/70">
                      <td className="px-2.5 py-2 font-bold text-slate-900">{job.title}</td>
                      <td className="px-2.5 py-2 text-slate-700">{job.company_name}</td>
                      <td className="px-2.5 py-2 text-slate-500">{job.location}</td>
                      <td className="px-2.5 py-2 text-slate-600">{job.source_platform}</td>
                      <td className="px-2.5 py-2 font-semibold">{job.applications_count}</td>
                      <td className="px-2.5 py-2">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                            job.status === "ACTIVE"
                              ? "bg-emerald-50 text-emerald-700"
                              : "bg-slate-100 text-slate-500"
                          }`}
                        >
                          {job.status}
                        </span>
                      </td>
                      <td className="px-2.5 py-2 text-right space-x-1.5 whitespace-nowrap">
                        <button
                          type="button"
                          onClick={() => handleToggleJobStatus(job)}
                          className="rounded border border-slate-200 bg-white hover:bg-slate-50 px-2 py-0.5 text-[10px] font-semibold cursor-pointer"
                        >
                          {job.status === "ACTIVE" ? "Close" : "Activate"}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteJob(job.job_id)}
                          className="rounded border border-rose-200 bg-rose-50 hover:bg-rose-100 p-1 text-rose-700 cursor-pointer align-middle"
                          title="Delete job"
                        >
                          <Trash2 className="w-3 h-3" />
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {/* Pagination Footer */}
          <div className="mt-3 pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
            <div>
              Showing{" "}
              <strong>
                {jobsTotal === 0 ? 0 : (jobPage - 1) * jobLimit + 1}–
                {Math.min(jobPage * jobLimit, jobsTotal)}
              </strong>{" "}
              of <strong>{jobsTotal.toLocaleString("en-IN")}</strong> jobs
            </div>
            <div className="flex items-center gap-2">
              <select
                value={jobLimit}
                onChange={(e) => {
                  setJobPage(1);
                  setJobLimit(Number(e.target.value));
                }}
                className="rounded-md border border-slate-200 bg-white px-2 py-1 text-[11px]"
              >
                <option value={25}>25 / page</option>
                <option value={50}>50 / page</option>
                <option value={100}>100 / page</option>
              </select>
              <button
                type="button"
                disabled={jobPage <= 1}
                onClick={() => setJobPage((p) => Math.max(1, p - 1))}
                className="rounded-md border border-slate-200 bg-white hover:bg-slate-50 disabled:opacity-40 px-2.5 py-1 text-[11px] font-semibold cursor-pointer"
              >
                Previous
              </button>
              <span className="text-[11px] font-semibold">
                Page {jobPage} of {Math.max(1, Math.ceil(jobsTotal / jobLimit))}
              </span>
              <button
                type="button"
                disabled={jobPage * jobLimit >= jobsTotal}
                onClick={() => setJobPage((p) => p + 1)}
                className="rounded-md border border-slate-200 bg-white hover:bg-slate-50 disabled:opacity-40 px-2.5 py-1 text-[11px] font-semibold cursor-pointer"
              >
                Next
              </button>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: FETCHER HEALTH (Clean Summary + Compact Table) */}
      {tab === "Fetcher Health" && (
        <div className="space-y-3.5">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <div className="text-[11px] text-slate-500">Active Job Sources</div>
              <div className="text-2xl font-extrabold text-[#1e1b4b] mt-0.5">
                {sources.length}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <div className="text-[11px] text-slate-500">Total Indexed Jobs</div>
              <div className="text-2xl font-extrabold text-[#4f46e5] mt-0.5">
                {totalIndexed.toLocaleString("en-IN")}
              </div>
            </div>
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-4">
              <div className="text-[11px] text-emerald-700 font-semibold">Pipeline Status</div>
              <div className="text-2xl font-extrabold text-emerald-700 mt-0.5">HEALTHY</div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-xs font-bold text-[#1e1b4b]">Job Source Breakdown</h2>
              <input
                value={sourceSearch}
                onChange={(e) => setSourceSearch(e.target.value)}
                placeholder="Filter source..."
                className="rounded-md border border-slate-200 px-3 py-1 text-xs w-48"
              />
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 text-[11px]">
                    <th className="px-3 py-2 font-bold">Source Platform</th>
                    <th className="px-3 py-2 font-bold">Indexed Jobs</th>
                    <th className="px-3 py-2 font-bold">Health</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredSources.map((src) => (
                    <tr key={src.source} className="hover:bg-slate-50/70">
                      <td className="px-3 py-2 font-semibold text-slate-900">{src.source}</td>
                      <td className="px-3 py-2 font-bold">{src.job_count.toLocaleString("en-IN")}</td>
                      <td className="px-3 py-2">
                        <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-bold text-emerald-700">
                          {src.status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 3: APPLICATIONS */}
      {tab === "Applications" && (
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                loadApps();
              }}
              className="flex items-center gap-1.5"
            >
              <input
                value={appSearch}
                onChange={(e) => setAppSearch(e.target.value)}
                placeholder="Search Student Reg ID, job, company..."
                className="rounded-md border border-slate-200 px-3 py-1 text-xs w-64"
              />
              <button
                type="submit"
                className="rounded-md bg-slate-900 px-2.5 py-1 text-[11px] font-semibold text-white cursor-pointer"
              >
                Search
              </button>
            </form>
            <button
              type="button"
              onClick={() =>
                exportCsv(
                  "job360_applications.csv",
                  ["Student Reg ID", "Email", "Job Title", "Company", "Status", "Applied At"],
                  apps.map((a) => [
                    a.student_reg_id || "",
                    a.email,
                    a.job_title,
                    a.company_name,
                    a.status,
                    a.applied_at || "",
                  ])
                )
              }
              className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white hover:bg-slate-50 px-2.5 py-1 text-[11px] font-semibold text-slate-700 cursor-pointer"
            >
              <Download className="w-3 h-3" /> Export CSV
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 text-[11px]">
                  <th className="px-2.5 py-2 font-bold">Student Reg ID</th>
                  <th className="px-2.5 py-2 font-bold">Job Role</th>
                  <th className="px-2.5 py-2 font-bold">Company</th>
                  <th className="px-2.5 py-2 font-bold">Status</th>
                  <th className="px-2.5 py-2 font-bold">Applied Date</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {apps.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-3 py-6 text-center text-slate-400">
                      No applications tracked yet.
                    </td>
                  </tr>
                ) : (
                  apps.map((a) => (
                    <tr key={a.app_id} className="hover:bg-slate-50/70">
                      <td className="px-2.5 py-2">
                        <div className="font-mono text-[11px] font-bold text-[#312e81]">
                          {a.student_reg_id || "—"}
                        </div>
                        <div className="text-[10px] text-slate-500">{a.email}</div>
                      </td>
                      <td className="px-2.5 py-2 font-semibold text-slate-900">{a.job_title}</td>
                      <td className="px-2.5 py-2 text-slate-700">{a.company_name}</td>
                      <td className="px-2.5 py-2">
                        <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-[10px] font-bold text-indigo-700">
                          {a.status}
                        </span>
                      </td>
                      <td className="px-2.5 py-2 text-slate-500">
                        {a.applied_at ? new Date(a.applied_at).toLocaleDateString("en-IN") : "—"}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {/* Pagination Footer */}
          <div className="mt-3 pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
            <div>
              Showing{" "}
              <strong>
                {jobsTotal === 0 ? 0 : (jobPage - 1) * jobLimit + 1}–
                {Math.min(jobPage * jobLimit, jobsTotal)}
              </strong>{" "}
              of <strong>{jobsTotal.toLocaleString("en-IN")}</strong> jobs
            </div>
            <div className="flex items-center gap-2">
              <select
                value={jobLimit}
                onChange={(e) => {
                  setJobPage(1);
                  setJobLimit(Number(e.target.value));
                }}
                className="rounded-md border border-slate-200 bg-white px-2 py-1 text-[11px]"
              >
                <option value={25}>25 / page</option>
                <option value={50}>50 / page</option>
                <option value={100}>100 / page</option>
              </select>
              <button
                type="button"
                disabled={jobPage <= 1}
                onClick={() => setJobPage((p) => Math.max(1, p - 1))}
                className="rounded-md border border-slate-200 bg-white hover:bg-slate-50 disabled:opacity-40 px-2.5 py-1 text-[11px] font-semibold cursor-pointer"
              >
                Previous
              </button>
              <span className="text-[11px] font-semibold">
                Page {jobPage} of {Math.max(1, Math.ceil(jobsTotal / jobLimit))}
              </span>
              <button
                type="button"
                disabled={jobPage * jobLimit >= jobsTotal}
                onClick={() => setJobPage((p) => p + 1)}
                className="rounded-md border border-slate-200 bg-white hover:bg-slate-50 disabled:opacity-40 px-2.5 py-1 text-[11px] font-semibold cursor-pointer"
              >
                Next
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Add Job Modal */}
      {jobModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4">
          <form
            onSubmit={handleAddJob}
            className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl space-y-3 text-xs"
          >
            <div className="flex items-center justify-between border-b border-slate-200 pb-2.5">
              <h3 className="text-sm font-extrabold text-[#1e1b4b]">Add Job Manually</h3>
              <button type="button" onClick={() => setJobModal(false)} className="cursor-pointer">
                <X className="w-4 h-4 text-slate-400" />
              </button>
            </div>
            {jError && (
              <div className="rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 text-rose-700">
                {jError}
              </div>
            )}
            <div>
              <label className="font-semibold">Job Title</label>
              <input
                required
                value={jTitle}
                onChange={(e) => setJTitle(e.target.value)}
                placeholder="Backend Engineer (Python)"
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="font-semibold">Company Name</label>
                <input
                  required
                  value={jCompany}
                  onChange={(e) => setJCompany(e.target.value)}
                  placeholder="Razorpay"
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                />
              </div>
              <div>
                <label className="font-semibold">Location</label>
                <input
                  required
                  value={jLocation}
                  onChange={(e) => setJLocation(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                />
              </div>
            </div>
            <div>
              <label className="font-semibold">Apply / Source URL</label>
              <input
                required
                value={jUrl}
                onChange={(e) => setJUrl(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
              />
            </div>
            <div>
              <label className="font-semibold">Description</label>
              <textarea
                rows={3}
                required
                value={jDesc}
                onChange={(e) => setJDesc(e.target.value)}
                placeholder="Job responsibilities and required skills..."
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
              <button
                type="button"
                onClick={() => setJobModal(false)}
                className="rounded-lg border border-slate-200 px-4 py-1.5 font-semibold cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={busy}
                className="rounded-lg bg-[#4f46e5] px-4 py-1.5 font-bold text-white cursor-pointer"
              >
                Create Job
              </button>
            </div>
          </form>
        </div>
      )}
    </AdminShell>
  );
}
