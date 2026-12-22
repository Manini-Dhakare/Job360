"use client";

import React, { useEffect, useState } from "react";
import { Building2, Plus, RefreshCw, Search, X } from "lucide-react";
import { AdminShell } from "@/components/admin/AdminShell";
import { apiClient } from "@/lib/api-client";

interface CompanyItem {
  company_id: string;
  name: string;
  domain: string | null;
  industry_vertical: string;
  size_range: string;
  location: string;
  verification_status: "PENDING" | "APPROVED" | "REJECTED" | "SUSPENDED";
  verified_at: string | null;
  created_at: string | null;
}

export default function AdminCompaniesPage() {
  const [companies, setCompanies] = useState<CompanyItem[]>([]);
  const [counts, setCounts] = useState({ all: 0, pending: 0, approved: 0, rejected: 0 });
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);

  const [modalOpen, setModalOpen] = useState(false);
  const [cName, setCName] = useState("");
  const [cDomain, setCDomain] = useState("");
  const [cIndustry, setCIndustry] = useState("Product & SaaS");
  const [cSize, setCSize] = useState("50-200 employees");
  const [cLocation, setCLocation] = useState("Bengaluru");
  const [busy, setBusy] = useState(false);

  const loadCompanies = async (showLoading = true) => {
    if (showLoading) setLoading(true);
    try {
      const params = new URLSearchParams();
      if (statusFilter !== "ALL") params.set("status", statusFilter);
      if (search.trim()) params.set("search", search.trim());
      const res = await apiClient.get(`/admin/companies?${params.toString()}`);
      setCompanies(res.data?.data?.items || []);
      if (res.data?.data?.counts) setCounts(res.data.data.counts);
    } catch {
      setCompanies([]);
    } finally {
      if (showLoading) setLoading(false);
    }
  };

  useEffect(() => {
    loadCompanies(true);
  }, [statusFilter]);

  const handleStatus = async (companyId: string, nextStatus: string) => {
    setBusy(true);
    try {
      await apiClient.patch(`/admin/companies/${companyId}/status`, { status: nextStatus });
      await loadCompanies(false);
    } finally {
      setBusy(false);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await apiClient.post("/admin/companies", {
        name: cName,
        domain: cDomain || null,
        industry_vertical: cIndustry,
        size_range: cSize,
        location: cLocation,
      });
      setModalOpen(false);
      setCName("");
      setCDomain("");
      await loadCompanies(false);
    } finally {
      setBusy(false);
    }
  };

  return (
    <AdminShell
      title="Companies & Verification"
      subtitle="Approve, reject, or suspend LWD employer accounts before they access the Talent Pool"
      actions={
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => loadCompanies(false)}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-700 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="inline-flex items-center gap-1 rounded-lg bg-blue-600 hover:bg-blue-500 px-3 py-1.5 text-xs font-semibold text-white cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" /> Add Company
          </button>
        </div>
      }
    >
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div className="flex items-center gap-1.5 flex-wrap">
            {[
              { key: "ALL", label: `All (${counts.all})` },
              { key: "PENDING", label: `Pending (${counts.pending})` },
              { key: "APPROVED", label: `Approved (${counts.approved})` },
              { key: "REJECTED", label: `Rejected (${counts.rejected})` },
            ].map((pill) => (
              <button
                key={pill.key}
                type="button"
                onClick={() => setStatusFilter(pill.key)}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold cursor-pointer transition ${
                  statusFilter === pill.key
                    ? "bg-slate-900 text-white"
                    : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                }`}
              >
                {pill.label}
              </button>
            ))}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              loadCompanies();
            }}
            className="flex items-center gap-1.5"
          >
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search company or domain..."
                className="rounded-lg border border-slate-200 pl-8 pr-3 py-1.5 text-xs w-56"
              />
            </div>
            <button
              type="submit"
              className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white cursor-pointer"
            >
              Search
            </button>
          </form>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 text-[11px]">
                <th className="px-3 py-2.5 font-bold">Company</th>
                <th className="px-3 py-2.5 font-bold">Industry Vertical</th>
                <th className="px-3 py-2.5 font-bold">Location</th>
                <th className="px-3 py-2.5 font-bold">Verified At</th>
                <th className="px-3 py-2.5 font-bold">Status</th>
                <th className="px-3 py-2.5 font-bold text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={6} className="px-3 py-8 text-center text-slate-400">
                    Loading companies...
                  </td>
                </tr>
              ) : companies.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-3 py-10 text-center text-slate-400">
                    <Building2 className="w-6 h-6 mx-auto mb-2 text-slate-300" />
                    No LWD companies registered yet. Click &quot;Add Company&quot; or connect LWD.
                  </td>
                </tr>
              ) : (
                companies.map((c) => (
                  <tr key={c.company_id} className="hover:bg-slate-50/70">
                    <td className="px-3 py-2.5">
                      <div className="font-bold text-slate-900">{c.name}</div>
                      <div className="text-[11px] text-slate-500">{c.domain || "—"}</div>
                    </td>
                    <td className="px-3 py-2.5">
                      <div className="font-medium text-slate-800">{c.industry_vertical}</div>
                      <div className="text-[10px] text-slate-500">{c.size_range}</div>
                    </td>
                    <td className="px-3 py-2.5 text-slate-700">{c.location}</td>
                    <td className="px-3 py-2.5 text-slate-500">
                      {c.verified_at ? new Date(c.verified_at).toLocaleString("en-IN") : "Pending"}
                    </td>
                    <td className="px-3 py-2.5">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold ${
                          c.verification_status === "APPROVED"
                            ? "bg-emerald-50 text-emerald-700"
                            : c.verification_status === "PENDING"
                            ? "bg-amber-50 text-amber-700"
                            : "bg-rose-50 text-rose-700"
                        }`}
                      >
                        {c.verification_status}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 text-right space-x-1.5 whitespace-nowrap">
                      {c.verification_status !== "APPROVED" && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => handleStatus(c.company_id, "APPROVED")}
                          className="rounded-md bg-emerald-600 hover:bg-emerald-500 px-2.5 py-1 text-[11px] font-semibold text-white cursor-pointer"
                        >
                          Approve
                        </button>
                      )}
                      {c.verification_status !== "REJECTED" && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => handleStatus(c.company_id, "REJECTED")}
                          className="rounded-md border border-rose-200 bg-rose-50 hover:bg-rose-100 px-2.5 py-1 text-[11px] font-semibold text-rose-700 cursor-pointer"
                        >
                          Reject
                        </button>
                      )}
                      {c.verification_status === "APPROVED" && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => handleStatus(c.company_id, "SUSPENDED")}
                          className="rounded-md border border-slate-200 bg-white hover:bg-slate-50 px-2.5 py-1 text-[11px] font-semibold text-slate-700 cursor-pointer"
                        >
                          Suspend
                        </button>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4">
          <form
            onSubmit={handleCreate}
            className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl space-y-3 text-xs"
          >
            <div className="flex items-center justify-between border-b border-slate-200 pb-2.5">
              <h3 className="text-sm font-extrabold text-slate-900">Register LWD Company</h3>
              <button type="button" onClick={() => setModalOpen(false)} className="cursor-pointer">
                <X className="w-4 h-4 text-slate-400" />
              </button>
            </div>
            <div>
              <label className="font-semibold">Company Name</label>
              <input
                required
                value={cName}
                onChange={(e) => setCName(e.target.value)}
                placeholder="TechMatrix Solutions"
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="font-semibold">Domain</label>
                <input
                  value={cDomain}
                  onChange={(e) => setCDomain(e.target.value)}
                  placeholder="techmatrix.io"
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                />
              </div>
              <div>
                <label className="font-semibold">Location</label>
                <input
                  value={cLocation}
                  onChange={(e) => setCLocation(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                />
              </div>
              <div>
                <label className="font-semibold">Industry Vertical</label>
                <input
                  value={cIndustry}
                  onChange={(e) => setCIndustry(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                />
              </div>
              <div>
                <label className="font-semibold">Company Size</label>
                <input
                  value={cSize}
                  onChange={(e) => setCSize(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="rounded-lg border border-slate-200 px-4 py-1.5 font-semibold cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={busy}
                className="rounded-lg bg-blue-600 px-4 py-1.5 font-bold text-white cursor-pointer"
              >
                Add as Pending
              </button>
            </div>
          </form>
        </div>
      )}
    </AdminShell>
  );
}
