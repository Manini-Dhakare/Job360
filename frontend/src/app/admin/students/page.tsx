"use client";

import React, { useEffect, useState } from "react";
import { Download, Search } from "lucide-react";
import { AdminShell } from "@/components/admin/AdminShell";
import { apiClient } from "@/lib/api-client";

interface StudentRow {
  user_id: string;
  student_reg_id: string | null;
  email: string;
  masked_email?: string;
  masked_phone?: string;
  full_name: string;
  target_role: string | null;
  status: "ACTIVE" | "INACTIVE" | "BANNED";
  plan_tier: string;
  ltv_inr?: number;
  credits_balance: number;
  source?: string;
  notice_period_days?: number;
  consent_status?: string;
  created_at: string | null;
}

interface StudentDetail {
  user_id: string;
  student_reg_id: string | null;
  email: string;
  masked_email?: string;
  masked_phone?: string;
  status: string;
  created_at: string | null;
  privacy?: {
    source: string;
    notice_period_days: number;
    consent_status: string;
    discoverable_by_employers: boolean;
    visibility_consent_given: boolean;
    opted_out_at: string | null;
    authorized_employers_count: number;
  };
  profile: {
    full_name: string | null;
    phone: string | null;
    headline: string | null;
    bio?: string | null;
    yoe?: number | null;
    target_role: string | null;
    location: string | null;
    remote_pref?: string;
    skills: string[];
  };
  resumes?: {
    resume_id: string;
    title: string;
    file_url: string;
    is_primary: boolean;
    created_at: string | null;
  }[];
  applications?: {
    app_id: string;
    job_title: string;
    company_name: string;
    status: string;
    applied_at: string | null;
  }[];
  subscription: {
    tier: string;
    status: string;
    current_period_end: string | null;
  };
  credits: {
    balance: number;
    lifetime_granted: number;
    lifetime_consumed: number;
  };
  stats: {
    resumes_count: number;
    applications_count: number;
  };
  recent_credit_transactions: {
    tx_id: string;
    amount: number;
    tx_type: string;
    reason: string;
    created_at: string;
  }[];
}

const FILTER_PILLS = [
  { key: "ALL", label: "All" },
  { key: "ACTIVE", label: "Active" },
  { key: "PAID", label: "Paid" },
  { key: "BANNED", label: "Blocked" },
] as const;

export default function AdminStudentsPage() {
  const [students, setStudents] = useState<StudentRow[]>([]);
  const [total, setTotal] = useState(0);
  const [search, setSearch] = useState("");
  const [activeFilter, setActiveFilter] = useState<string>("ALL");
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<StudentDetail | null>(null);

  const [editing, setEditing] = useState(false);
  const [editName, setEditName] = useState("");
  const [editRole, setEditRole] = useState("");
  const [editLocation, setEditLocation] = useState("");

  const [showCreditBox, setShowCreditBox] = useState(false);
  const [creditAmount, setCreditAmount] = useState(10);
  const [creditReason, setCreditReason] = useState("Admin bonus grant");
  const [unmasked, setUnmasked] = useState<{ email: string; phone: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const openDetail = async (userId: string) => {
    try {
      const res = await apiClient.get(`/admin/students/${userId}`);
      const detail: StudentDetail | null = res.data?.data || null;
      setSelected(detail);
      setEditing(false);
      setUnmasked(null);
      if (detail) {
        setEditName(detail.profile.full_name || "");
        setEditRole(detail.profile.target_role || "");
        setEditLocation(detail.profile.location || "");
      }
    } catch {
      setSelected(null);
    }
  };

  const loadStudents = async (autoSelectFirst = true, showLoading = true) => {
    if (showLoading) setLoading(true);
    try {
      const params = new URLSearchParams();
      if (search.trim()) params.set("search", search.trim());
      if (activeFilter === "ACTIVE" || activeFilter === "BANNED") {
        params.set("status", activeFilter);
      } else if (activeFilter === "PAID") {
        params.set("plan", "PAID");
      }
      const res = await apiClient.get(`/admin/students?${params.toString()}`);
      const items: StudentRow[] = res.data?.data?.items || [];
      setStudents(items);
      setTotal(res.data?.data?.total || items.length);
      if (autoSelectFirst && items.length > 0) {
        await openDetail(items[0].user_id);
      } else if (items.length === 0) {
        setSelected(null);
      }
    } catch {
      setStudents([]);
    } finally {
      if (showLoading) setLoading(false);
    }
  };

  useEffect(() => {
    loadStudents(true, true);
  }, [activeFilter]);

  const toggleStatus = async (userId: string, nextStatus: "ACTIVE" | "BANNED") => {
    setBusy(true);
    try {
      await apiClient.patch(`/admin/students/${userId}/status`, {
        status: nextStatus,
        reason: nextStatus === "BANNED" ? "Blocked by administrator" : "Reactivated by administrator",
      });
      await loadStudents(false, false);
      if (selected?.user_id === userId) {
        await openDetail(userId);
      }
    } finally {
      setBusy(false);
    }
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setBusy(true);
    try {
      await apiClient.patch(`/admin/students/${selected.user_id}`, {
        full_name: editName,
        target_role: editRole,
        location: editLocation,
      });
      await loadStudents(false, false);
      await openDetail(selected.user_id);
    } finally {
      setBusy(false);
    }
  };

  const handleUnmask = async (userId: string) => {
    setBusy(true);
    try {
      const res = await apiClient.post(`/admin/students/${userId}/unmask`);
      setUnmasked(res.data?.data || null);
    } finally {
      setBusy(false);
    }
  };

  const handlePrivacyUpdate = async (userId: string, body: Record<string, any>) => {
    setBusy(true);
    try {
      await apiClient.patch(`/admin/students/${userId}/privacy`, body);
      await loadStudents(false, false);
      await openDetail(userId);
    } finally {
      setBusy(false);
    }
  };

  const handleAdjustCredits = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setBusy(true);
    try {
      await apiClient.post("/admin/credits/adjust", {
        user_id: selected.user_id,
        amount: Number(creditAmount),
        reason: creditReason,
      });
      setShowCreditBox(false);
      await loadStudents(false, false);
      await openDetail(selected.user_id);
    } finally {
      setBusy(false);
    }
  };

  const handleExportCsv = () => {
    const header = ["Student Reg ID", "Name", "Email", "Phone", "Plan", "LTV (INR)", "Credits", "Status"];
    const rows = students.map((s) => [
      s.student_reg_id || "",
      s.full_name,
      s.email,
      s.masked_phone || "Not provided",
      s.plan_tier,
      String(s.ltv_inr ?? 0),
      String(s.credits_balance),
      s.status,
    ]);
    const csv = [header, ...rows]
      .map((r) => r.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(","))
      .join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "job360_students.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleDownloadIndividual = () => {
    if (!selected) return;
    const rows: string[][] = [
      ["Field", "Value"],
      ["Student Reg ID", selected.student_reg_id || ""],
      ["Full Name", selected.profile.full_name || ""],
      ["Email", unmasked ? unmasked.email : selected.masked_email || selected.email],
      ["Phone", unmasked ? unmasked.phone : selected.masked_phone || selected.profile.phone || "Not provided"],
      ["Target Role", selected.profile.target_role || ""],
      ["Location", selected.profile.location || ""],
      ["Experience (YOE)", selected.profile.yoe != null ? String(selected.profile.yoe) : ""],
      ["Source", selected.privacy?.source || "job360"],
      ["LWD Consent", selected.privacy?.consent_status || "AWAITING"],
      ["Subscription Tier", `${selected.subscription.tier} (${selected.subscription.status})`],
      ["Credits Balance", `${selected.credits.balance} / ${selected.credits.lifetime_granted}`],
      ["Skills", (selected.profile.skills || []).join("; ")],
      ["Uploaded Resumes", (selected.resumes || []).map((r) => `${r.title} (${r.file_url})`).join("; ")],
      ["Applications", (selected.applications || []).map((a) => `${a.job_title} @ ${a.company_name} [${a.status}]`).join("; ")],
    ];
    const csv = rows
      .map((r) => r.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(","))
      .join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${selected.student_reg_id || "student"}_complete_data.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const tierPrice = (tier: string) =>
    tier === "PRO" ? 799 : tier === "UNLIMITED" ? 2499 : 0;

  return (
    <AdminShell
      title={`Students (${total.toLocaleString("en-IN")})`}
      actions={
        <div className="flex items-center gap-1.5 flex-wrap">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              loadStudents(true);
            }}
            className="relative"
          >
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search J360-001, name, email"
              className="rounded-md border border-slate-200 bg-white pl-8 pr-2.5 py-1 text-[11px] text-slate-800 focus:border-[#4f46e5] focus:outline-none w-52"
            />
          </form>

          {FILTER_PILLS.map((pill) => (
            <button
              key={pill.key}
              type="button"
              onClick={() => setActiveFilter(pill.key)}
              className={`rounded-md border px-2.5 py-1 text-[11px] font-semibold transition cursor-pointer ${
                activeFilter === pill.key
                  ? "bg-[#4f46e5] text-white border-[#4f46e5]"
                  : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
              }`}
            >
              {pill.label}
            </button>
          ))}

          <button
            type="button"
            onClick={handleExportCsv}
            className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white hover:bg-slate-50 px-2.5 py-1 text-[11px] font-semibold text-slate-700 cursor-pointer"
          >
            <Download className="w-3 h-3" />
            Export CSV
          </button>
        </div>
      }
    >
      {/* 2-Column Split Layout matching PDF Page 3 */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-3.5 items-start">
        {/* Left: Registered Students Table */}
        <div className="lg:col-span-7 rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-xs font-bold text-[#1e1b4b]">Registered Students</h2>
            <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-[10px] font-bold text-indigo-700">
              Unique Student Reg ID
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 text-[11px]">
                  <th className="px-2.5 py-2 font-bold">Reg ID</th>
                  <th className="px-2.5 py-2 font-bold">Name &amp; Email</th>
                  <th className="px-2.5 py-2 font-bold">Phone No</th>
                  <th className="px-2.5 py-2 font-bold">Plan</th>
                  <th className="px-2.5 py-2 font-bold">Status</th>
                  <th className="px-2.5 py-2 font-bold">View</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {loading ? (
                  <tr>
                    <td colSpan={6} className="px-3 py-8 text-center text-slate-400">
                      Loading students...
                    </td>
                  </tr>
                ) : students.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-3 py-8 text-center text-slate-400">
                      No students found.
                    </td>
                  </tr>
                ) : (
                  students.map((stu) => {
                    const isSelected = selected?.user_id === stu.user_id;
                    return (
                      <tr
                        key={stu.user_id}
                        className={isSelected ? "bg-[#eef2ff]" : "hover:bg-slate-50/70"}
                      >
                        <td className="px-2.5 py-2.5 font-mono text-[11px] font-bold text-[#312e81] whitespace-nowrap">
                          {stu.student_reg_id || "—"}
                        </td>
                        <td className="px-2.5 py-2.5">
                          <div className="font-bold text-slate-900">{stu.full_name}</div>
                          <div className="text-[11px] text-slate-500">
                            {stu.masked_email || stu.email} •{" "}
                            <span className="uppercase font-semibold text-blue-700">
                              {stu.source || "job360"}
                            </span>
                          </div>
                        </td>
                        <td className="px-2.5 py-2.5 font-mono text-[11px] text-slate-700 whitespace-nowrap">
                          {stu.masked_phone || "—"}
                        </td>
                        <td className="px-2.5 py-2.5">
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                              stu.plan_tier === "FREE"
                                ? "bg-slate-100 text-slate-600"
                                : "bg-indigo-50 text-indigo-700"
                            }`}
                          >
                            {stu.plan_tier}
                          </span>
                        </td>
                        <td className="px-2.5 py-2.5">
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                              stu.status === "ACTIVE"
                                ? "bg-emerald-50 text-emerald-700"
                                : stu.status === "BANNED"
                                ? "bg-rose-50 text-rose-700"
                                : "bg-amber-50 text-amber-700"
                            }`}
                          >
                            {stu.status === "BANNED" ? "Blocked" : stu.status}
                          </span>
                        </td>
                        <td className="px-2.5 py-2.5">
                          {stu.status === "BANNED" ? (
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => toggleStatus(stu.user_id, "ACTIVE")}
                              className="rounded-md border border-rose-200 bg-rose-50 hover:bg-rose-100 px-2.5 py-1 text-[11px] font-semibold text-rose-700 cursor-pointer"
                            >
                              Unblock
                            </button>
                          ) : (
                            <button
                              type="button"
                              onClick={() => openDetail(stu.user_id)}
                              className={`rounded-md px-2.5 py-1 text-[11px] font-semibold cursor-pointer ${
                                isSelected
                                  ? "bg-[#4f46e5] text-white"
                                  : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                              }`}
                            >
                              Open
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Right: Inline Student Profile Card (matching PDF Page 3) */}
        <div className="lg:col-span-5 rounded-xl border border-indigo-200 border-l-[3px] border-l-[#4f46e5] bg-white p-4 space-y-3">
          {!selected ? (
            <div className="py-12 text-center text-xs text-slate-400">
              Select a student from the list to inspect their profile.
            </div>
          ) : (
            <>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="text-sm font-bold text-[#1e1b4b]">
                    {selected.profile.full_name || selected.email.split("@")[0]} •{" "}
                    <span className="font-mono text-xs text-rose-700 bg-slate-100 px-1.5 py-0.5 rounded">
                      {selected.student_reg_id || "—"}
                    </span>
                  </h3>
                  <p className="text-[11px] text-slate-500 mt-1">
                    {selected.profile.target_role || "Candidate"} •{" "}
                    {selected.profile.location || "Location not set"} • Joined:{" "}
                    {selected.created_at
                      ? new Date(selected.created_at).toLocaleDateString("en-IN")
                      : "—"}
                  </p>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    onClick={handleDownloadIndividual}
                    className="inline-flex items-center gap-1 rounded-md border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 px-2 py-1 text-[11px] font-semibold text-indigo-700 cursor-pointer"
                    title="Download individual student data"
                  >
                    <Download className="w-3 h-3" />
                    Data
                  </button>
                  <button
                    type="button"
                    onClick={() => setEditing((v) => !v)}
                    className="rounded-md border border-slate-200 bg-white hover:bg-slate-50 px-2.5 py-1 text-[11px] font-semibold text-slate-700 cursor-pointer"
                  >
                    {editing ? "Cancel" : "Edit"}
                  </button>
                  {selected.status !== "BANNED" ? (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => toggleStatus(selected.user_id, "BANNED")}
                      className="rounded-md border border-rose-200 bg-rose-50 hover:bg-rose-100 px-2.5 py-1 text-[11px] font-semibold text-rose-700 cursor-pointer"
                    >
                      Block
                    </button>
                  ) : (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => toggleStatus(selected.user_id, "ACTIVE")}
                      className="rounded-md border border-emerald-200 bg-emerald-50 hover:bg-emerald-100 px-2.5 py-1 text-[11px] font-semibold text-emerald-700 cursor-pointer"
                    >
                      Activate
                    </button>
                  )}
                </div>
              </div>

              {editing && (
                <form
                  onSubmit={handleSaveProfile}
                  className="rounded-lg border border-slate-200 bg-slate-50 p-3 space-y-2 text-xs"
                >
                  <input
                    value={editName}
                    onChange={(e) => setEditName(e.target.value)}
                    placeholder="Full Name"
                    className="w-full rounded-md border border-slate-200 bg-white px-2.5 py-1.5"
                  />
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      value={editRole}
                      onChange={(e) => setEditRole(e.target.value)}
                      placeholder="Target Role"
                      className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5"
                    />
                    <input
                      value={editLocation}
                      onChange={(e) => setEditLocation(e.target.value)}
                      placeholder="Location"
                      className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5"
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={busy}
                    className="rounded-md bg-[#4f46e5] px-3 py-1.5 text-[11px] font-semibold text-white cursor-pointer"
                  >
                    Save Changes
                  </button>
                </form>
              )}

              <div className="grid grid-cols-2 gap-2.5">
                <div className="rounded-lg border border-slate-200 p-2.5">
                  <div className="text-[11px] text-slate-500">Revenue (LTV)</div>
                  <div className="text-lg font-extrabold text-emerald-600">
                    ₹{tierPrice(selected.subscription.tier).toLocaleString("en-IN")}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-200 p-2.5">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] text-slate-500">Credits Left</span>
                    <button
                      type="button"
                      onClick={() => setShowCreditBox((v) => !v)}
                      className="text-[10px] font-bold text-[#4f46e5] hover:underline cursor-pointer"
                    >
                      {showCreditBox ? "Close" : "Adjust"}
                    </button>
                  </div>
                  <div className="text-lg font-extrabold text-[#4f46e5]">
                    {selected.credits.balance} / {selected.credits.lifetime_granted}
                  </div>
                </div>
              </div>

              {showCreditBox && (
                <form
                  onSubmit={handleAdjustCredits}
                  className="rounded-lg border border-indigo-200 bg-indigo-50/50 p-2.5 flex items-center gap-2 text-xs"
                >
                  <input
                    type="number"
                    value={creditAmount}
                    onChange={(e) => setCreditAmount(Number(e.target.value))}
                    className="w-16 rounded-md border border-slate-200 bg-white px-2 py-1"
                  />
                  <input
                    value={creditReason}
                    onChange={(e) => setCreditReason(e.target.value)}
                    className="flex-1 rounded-md border border-slate-200 bg-white px-2 py-1"
                    placeholder="Reason"
                  />
                  <button
                    type="submit"
                    disabled={busy}
                    className="rounded-md bg-[#4f46e5] px-2.5 py-1 text-[11px] font-semibold text-white cursor-pointer"
                  >
                    Apply
                  </button>
                </form>
              )}

              <div className="space-y-1 text-xs text-slate-700">
                <div className="flex items-center justify-between rounded-lg bg-slate-50 px-2.5 py-1.5">
                  <div>
                    <strong>Contact (Masked):</strong>{" "}
                    {unmasked ? (
                      <span className="text-emerald-700 font-semibold">
                        {unmasked.email} • {unmasked.phone}
                      </span>
                    ) : (
                      <span>
                        {selected.masked_email || selected.email} • {selected.masked_phone || "••••"}
                      </span>
                    )}
                  </div>
                  {!unmasked && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => handleUnmask(selected.user_id)}
                      className="rounded border border-blue-200 bg-blue-50 px-2 py-0.5 text-[10px] font-bold text-blue-700 cursor-pointer"
                    >
                      Unmask
                    </button>
                  )}
                </div>
                <div className="flex items-center justify-between pt-1">
                  <span>
                    <strong>LWD Consent:</strong>{" "}
                    <span className="font-bold text-indigo-700">
                      {selected.privacy?.consent_status || "AWAITING"}
                    </span>{" "}
                    • Notice:{" "}
                    <strong>
                      {selected.privacy?.notice_period_days
                        ? `${selected.privacy.notice_period_days}d`
                        : "Immediate"}
                    </strong>
                  </span>
                  <div className="space-x-1">
                    {selected.privacy?.consent_status !== "CONSENTED" &&
                      selected.privacy?.consent_status !== "OPTED_OUT" && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() =>
                            handlePrivacyUpdate(selected.user_id, { visibility_consent_given: true })
                          }
                          className="rounded border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[10px] font-bold text-emerald-700 cursor-pointer"
                        >
                          Grant Consent
                        </button>
                      )}
                    {selected.privacy?.consent_status !== "OPTED_OUT" && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => handlePrivacyUpdate(selected.user_id, { opt_out: true })}
                        className="rounded border border-rose-200 bg-rose-50 px-2 py-0.5 text-[10px] font-bold text-rose-700 cursor-pointer"
                      >
                        Opt Out
                      </button>
                    )}
                  </div>
                </div>
                <div>
                  <strong>Skills:</strong>{" "}
                  {selected.profile.skills && selected.profile.skills.length > 0
                    ? selected.profile.skills.join(", ")
                    : "Not added yet"}
                </div>
                <div>
                  <strong>Resumes ({selected.stats.resumes_count}):</strong>
                  {selected.resumes && selected.resumes.length > 0 ? (
                    <div className="mt-1 space-y-1">
                      {selected.resumes.map((r) => (
                        <div
                          key={r.resume_id}
                          className="flex items-center justify-between rounded-md bg-slate-50 px-2.5 py-1 text-[11px]"
                        >
                          <span className="truncate font-medium text-slate-800">
                            {r.title} {r.is_primary ? "⭐" : ""}
                          </span>
                          <a
                            href={`/api/v1/admin/resumes/${r.resume_id}/download`}
                            target="_blank"
                            rel="noreferrer"
                            className="text-[#4f46e5] font-bold hover:underline shrink-0 ml-2"
                          >
                            ⬇ Resume
                          </a>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <span className="text-slate-400"> None uploaded</span>
                  )}
                </div>
                <div>
                  <strong>Applications ({selected.stats.applications_count}):</strong>
                  {selected.applications && selected.applications.length > 0 ? (
                    <div className="mt-1 space-y-1">
                      {selected.applications.slice(0, 4).map((a) => (
                        <div
                          key={a.app_id}
                          className="flex items-center justify-between rounded-md bg-slate-50 px-2.5 py-1 text-[11px]"
                        >
                          <span className="truncate text-slate-800">
                            {a.job_title} • {a.company_name}
                          </span>
                          <span className="rounded bg-indigo-50 px-1.5 py-0.5 text-[10px] font-bold text-indigo-700 shrink-0 ml-2">
                            {a.status}
                          </span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <span className="text-slate-400"> 0 tracked</span>
                  )}
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-[11px]">
                  <thead>
                    <tr className="bg-slate-50 border-b border-slate-200 text-slate-600">
                      <th className="px-2 py-1.5 font-bold">Date</th>
                      <th className="px-2 py-1.5 font-bold">Activity / Reason</th>
                      <th className="px-2 py-1.5 font-bold">Credits</th>
                      <th className="px-2 py-1.5 font-bold">Type</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {selected.recent_credit_transactions.length === 0 ? (
                      <tr>
                        <td colSpan={4} className="px-2 py-3 text-center text-slate-400">
                          No credit activity yet.
                        </td>
                      </tr>
                    ) : (
                      selected.recent_credit_transactions.slice(0, 4).map((tx) => (
                        <tr key={tx.tx_id}>
                          <td className="px-2 py-1.5 text-slate-500">
                            {new Date(tx.created_at).toLocaleDateString("en-IN")}
                          </td>
                          <td className="px-2 py-1.5 text-slate-800 truncate max-w-[140px]">
                            {tx.reason}
                          </td>
                          <td className="px-2 py-1.5 font-bold">
                            {tx.amount >= 0 ? `+${tx.amount}` : tx.amount}
                          </td>
                          <td className="px-2 py-1.5">
                            <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-bold text-emerald-700">
                              {tx.tx_type}
                            </span>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>
      </div>
    </AdminShell>
  );
}
