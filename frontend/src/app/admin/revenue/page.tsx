"use client";

import React, { useEffect, useState } from "react";
import { Copy, Download, Pencil, Plus, Trash2, X } from "lucide-react";
import { AdminShell } from "@/components/admin/AdminShell";
import { apiClient } from "@/lib/api-client";

const TABS = [
  "1. Revenue & Reports",
  "2. Payments & Refunds",
  "3. Coupons",
  "4. Credits",
] as const;

interface RevenueSummary {
  gross_inr: number;
  refunds_inr: number;
  gst_inr: number;
  gateway_fees_inr: number;
  net_inr: number;
  job360_net_inr?: number;
  lwd_net_inr?: number;
  plan_breakdown: { plan: string; count: number; gross_inr: number; net_inr: number }[];
}

interface PaymentItem {
  tx_id: string;
  gateway_payment_id: string;
  source?: string;
  student_reg_id: string | null;
  email: string;
  payer_name?: string;
  plan_name: string;
  gross_amount: number;
  tax_gst_amount: number;
  gateway_fee: number;
  net_amount: number;
  gateway: string;
  method: string;
  status: string;
  invoice_no: string;
  paid_at: string | null;
}

interface CouponItem {
  coupon_id: string;
  code: string;
  discount_type: "PERCENT" | "FIXED";
  discount_value: number;
  eligible_plans: string;
  min_purchase: number;
  max_uses: number;
  used_count: number;
  revenue_impact: number;
  expires_at: string | null;
  is_active: boolean;
}

interface CreditOverview {
  totals: { issued: number; consumed: number; remaining: number };
  recent_transactions: {
    tx_id: string;
    student_reg_id: string | null;
    email: string;
    amount: number;
    tx_type: string;
    reason: string;
    created_at: string | null;
  }[];
}

export default function AdminRevenuePage() {
  const [tab, setTab] = useState<(typeof TABS)[number]>(TABS[0]);
  const [summary, setSummary] = useState<RevenueSummary>({
    gross_inr: 0,
    refunds_inr: 0,
    gst_inr: 0,
    gateway_fees_inr: 0,
    net_inr: 0,
    plan_breakdown: [],
  });
  const [payments, setPayments] = useState<PaymentItem[]>([]);
  const [payStatus, setPayStatus] = useState("ALL");
  const [sourceFilter, setSourceFilter] = useState<"ALL" | "JOB360" | "LWD">("ALL");
  const [coupons, setCoupons] = useState<CouponItem[]>([]);
  const [credits, setCredits] = useState<CreditOverview>({
    totals: { issued: 0, consumed: 0, remaining: 0 },
    recent_transactions: [],
  });

  // Modals & Forms
  const [couponModal, setCouponModal] = useState(false);
  const [cCode, setCCode] = useState("");
  const [cType, setCType] = useState<"PERCENT" | "FIXED">("PERCENT");
  const [cValue, setCValue] = useState(20);
  const [cPlans, setCPlans] = useState("All Paid");
  const [cMin, setCMin] = useState(0);
  const [cMaxUses, setCMaxUses] = useState(200);
  const [cExpiry, setCExpiry] = useState("");
  const [cError, setCError] = useState<string | null>(null);

  const [payModal, setPayModal] = useState(false);
  const [pSource, setPSource] = useState<"JOB360" | "LWD">("JOB360");
  const [pStudent, setPStudent] = useState("");
  const [pPlan, setPPlan] = useState("Premium");
  const [pAmount, setPAmount] = useState(799);
  const [pGateway, setPGateway] = useState<"RAZORPAY" | "STRIPE">("RAZORPAY");
  const [pMethod, setPMethod] = useState("UPI");
  const [pError, setPError] = useState<string | null>(null);

  const [adjStudent, setAdjStudent] = useState("");
  const [adjAmount, setAdjAmount] = useState(10);
  const [adjReason, setAdjReason] = useState("Admin credit adjustment");
  const [adjMessage, setAdjMessage] = useState<string | null>(null);

  const [busy, setBusy] = useState(false);

  const loadAll = async () => {
    try {
      const [sumRes, payRes, coupRes, credRes] = await Promise.all([
        apiClient.get(`/admin/revenue/summary?source=${sourceFilter}`),
        apiClient.get(`/admin/payments?status=${payStatus}&source=${sourceFilter}`),
        apiClient.get("/admin/coupons"),
        apiClient.get("/admin/credits/overview"),
      ]);
      if (sumRes.data?.data) setSummary(sumRes.data.data);
      setPayments(payRes.data?.data?.items || []);
      setCoupons(coupRes.data?.data?.items || []);
      if (credRes.data?.data) setCredits(credRes.data.data);
    } catch {
      // handled gracefully
    }
  };

  useEffect(() => {
    loadAll();
  }, [payStatus, sourceFilter]);

  const fmtInr = (n: number) => `₹${(n || 0).toLocaleString("en-IN")}`;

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

  const handleDownloadReport = (reportType: string) => {
    let filtered = payments;
    if (reportType === "refunds") filtered = payments.filter((p) => p.status === "REFUNDED");
    if (reportType === "failed") filtered = payments.filter((p) => p.status === "FAILED");
    exportCsv(
      `job360_${reportType}_report.csv`,
      ["Invoice", "Tx ID", "Student Reg ID", "Email", "Plan", "Gross", "GST", "Fee", "Net", "Gateway", "Status", "Date"],
      filtered.map((p) => [
        p.invoice_no,
        p.gateway_payment_id,
        p.student_reg_id || "",
        p.email,
        p.plan_name,
        String(p.gross_amount),
        String(p.tax_gst_amount),
        String(p.gateway_fee),
        String(p.net_amount),
        `${p.gateway} (${p.method})`,
        p.status,
        p.paid_at || "",
      ])
    );
  };

  const handleCreateCoupon = async (e: React.FormEvent) => {
    e.preventDefault();
    setCError(null);
    setBusy(true);
    try {
      await apiClient.post("/admin/coupons", {
        code: cCode.trim().toUpperCase(),
        discount_type: cType,
        discount_value: Number(cValue),
        eligible_plans: cPlans,
        min_purchase: Number(cMin),
        max_uses: Number(cMaxUses),
        expires_at: cExpiry || null,
      });
      setCouponModal(false);
      setCCode("");
      await loadAll();
    } catch (err: any) {
      setCError(err?.response?.data?.error?.message || "Failed to create coupon.");
    } finally {
      setBusy(false);
    }
  };

  const handleToggleCoupon = async (id: string) => {
    await apiClient.patch(`/admin/coupons/${id}/toggle`);
    await loadAll();
  };

  const handleDeleteCoupon = async (id: string) => {
    await apiClient.delete(`/admin/coupons/${id}`);
    await loadAll();
  };

  const handleRecordPayment = async (e: React.FormEvent) => {
    e.preventDefault();
    setPError(null);
    setBusy(true);
    try {
      await apiClient.post("/admin/payments/record", {
        student_identifier: pStudent.trim(),
        source: pSource,
        plan_name: pPlan,
        gross_amount: Number(pAmount),
        gateway: pGateway,
        method: pMethod,
        status: "SUCCESSFUL",
      });
      setPayModal(false);
      setPStudent("");
      await loadAll();
    } catch (err: any) {
      setPError(err?.response?.data?.error?.message || "Failed to record payment.");
    } finally {
      setBusy(false);
    }
  };

  const handleRefund = async (txId: string) => {
    await apiClient.post(`/admin/payments/${txId}/refund`);
    await loadAll();
  };

  const handleAdjustCredit = async (e: React.FormEvent) => {
    e.preventDefault();
    setAdjMessage(null);
    setBusy(true);
    try {
      const stuRes = await apiClient.get(
        `/admin/students?search=${encodeURIComponent(adjStudent.trim())}&limit=1`
      );
      const first = stuRes.data?.data?.items?.[0];
      if (!first) {
        setAdjMessage("Student not found. Enter a valid Student Reg ID or email.");
        return;
      }
      await apiClient.post("/admin/credits/adjust", {
        user_id: first.user_id,
        amount: Number(adjAmount),
        reason: adjReason,
      });
      setAdjMessage(`Updated credits for ${first.student_reg_id || first.email}.`);
      setAdjStudent("");
      await loadAll();
    } catch (err: any) {
      setAdjMessage(err?.response?.data?.error?.message || "Adjustment failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <AdminShell
      title="Revenue & Billing"
      subtitle="Gross Collections, Refunds, GST, Gateway Fees, Net Revenue, Coupons & Credits"
      actions={
        <div className="flex items-center gap-1.5 flex-wrap">
          {(["ALL", "JOB360", "LWD"] as const).map((src) => (
            <button
              key={src}
              type="button"
              onClick={() => setSourceFilter(src)}
              className={`rounded-md border px-2.5 py-1 text-[11px] font-bold transition cursor-pointer ${
                sourceFilter === src
                  ? "bg-slate-900 text-white border-slate-900"
                  : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
              }`}
            >
              {src === "ALL" ? "All Revenue" : src}
            </button>
          ))}
          <button
            type="button"
            onClick={() => handleDownloadReport("all_payments")}
            className="inline-flex items-center gap-1 rounded-md bg-[#4f46e5] hover:bg-indigo-500 px-3 py-1 text-[11px] font-bold text-white cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" /> Export Ledger CSV
          </button>
        </div>
      }
    >
      {/* 4 Tabs */}
      <div className="flex items-center gap-1.5 flex-wrap border-b border-slate-200 pb-2.5 mb-3.5">
        {TABS.map((item) => (
          <button
            key={item}
            type="button"
            onClick={() => setTab(item)}
            className={`rounded-lg px-3 py-1.5 text-xs font-bold transition cursor-pointer ${
              tab === item
                ? "bg-[#4f46e5] text-white shadow-sm"
                : "bg-white border border-slate-200 text-slate-600 hover:bg-slate-50"
            }`}
          >
            {item}
          </button>
        ))}
      </div>

      {/* Top 4 Financial KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 mb-3.5">
        <div className="rounded-xl border border-slate-200 bg-white px-4 py-3.5">
          <div className="text-[11px] text-slate-500">Gross Collections</div>
          <div className="mt-0.5 text-2xl font-extrabold text-[#1e1b4b]">
            {fmtInr(summary.gross_inr)}
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white px-4 py-3.5">
          <div className="text-[11px] text-slate-500">Refunds Returned</div>
          <div className="mt-0.5 text-2xl font-extrabold text-rose-600">
            -{fmtInr(summary.refunds_inr)}
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white px-4 py-3.5">
          <div className="text-[11px] text-slate-500">GST (18%) + Gateway Fees</div>
          <div className="mt-0.5 text-2xl font-extrabold text-amber-600">
            {fmtInr(summary.gst_inr + summary.gateway_fees_inr)}
          </div>
          <div className="text-[10px] text-slate-500">
            GST: {fmtInr(summary.gst_inr)} • Fees: {fmtInr(summary.gateway_fees_inr)}
          </div>
        </div>
        <div className="rounded-xl border border-emerald-300 bg-emerald-50/40 px-4 py-3.5">
          <div className="text-[11px] text-emerald-700 font-semibold">Net Revenue (Job360 + LWD)</div>
          <div className="mt-0.5 text-2xl font-extrabold text-emerald-700">
            {fmtInr(summary.net_inr)}
          </div>
          <div className="text-[10px] text-emerald-800 mt-0.5">
            Job360: {fmtInr(summary.job360_net_inr || 0)} • LWD: {fmtInr(summary.lwd_net_inr || 0)}
          </div>
        </div>
      </div>

      {/* TAB 1: REVENUE & REPORTS */}
      {tab === "1. Revenue & Reports" && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-3.5">
          <div className="lg:col-span-6 rounded-xl border border-slate-200 bg-white p-4">
            <h2 className="text-xs font-bold text-[#1e1b4b] mb-3">Plan-Wise Revenue Breakdown</h2>
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 text-[11px]">
                  <th className="px-2.5 py-2 font-bold">Plan</th>
                  <th className="px-2.5 py-2 font-bold">Sales</th>
                  <th className="px-2.5 py-2 font-bold">Gross</th>
                  <th className="px-2.5 py-2 font-bold">Net</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {summary.plan_breakdown.length === 0 ? (
                  <tr>
                    <td colSpan={4} className="px-3 py-6 text-center text-slate-400">
                      No verified payments recorded yet.
                    </td>
                  </tr>
                ) : (
                  summary.plan_breakdown.map((row) => (
                    <tr key={row.plan}>
                      <td className="px-2.5 py-2 font-bold">{row.plan}</td>
                      <td className="px-2.5 py-2">{row.count}</td>
                      <td className="px-2.5 py-2">{fmtInr(row.gross_inr)}</td>
                      <td className="px-2.5 py-2 font-bold text-emerald-700">{fmtInr(row.net_inr)}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          <div className="lg:col-span-6 rounded-xl border border-slate-200 bg-white p-4">
            <h2 className="text-xs font-bold text-[#1e1b4b] mb-3">Download Financial Reports (CSV)</h2>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-xs">
              {[
                { key: "daily", label: "Daily Revenue" },
                { key: "monthly", label: "Monthly Revenue" },
                { key: "plan_wise", label: "Plan-Wise Revenue" },
                { key: "tax_gst", label: "Tax / GST Report" },
                { key: "refunds", label: "Refund Report" },
                { key: "failed", label: "Failed Payments" },
              ].map((rep) => (
                <button
                  key={rep.key}
                  type="button"
                  onClick={() => handleDownloadReport(rep.key)}
                  className="rounded-lg border border-slate-200 bg-slate-50 hover:bg-indigo-50 hover:border-indigo-200 p-3 text-left transition cursor-pointer"
                >
                  <div className="font-bold text-slate-900">{rep.label}</div>
                  <div className="text-[10px] text-[#4f46e5] font-semibold mt-1">
                    ⬇ Download CSV
                  </div>
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: PAYMENTS & REFUNDS */}
      {tab === "2. Payments & Refunds" && (
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <div className="flex items-center gap-1.5 flex-wrap">
              {["ALL", "SUCCESSFUL", "PENDING", "FAILED", "REFUNDED"].map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => setPayStatus(st)}
                  className={`rounded-md border px-2.5 py-1 text-[11px] font-semibold cursor-pointer ${
                    payStatus === st
                      ? "bg-[#4f46e5] text-white border-[#4f46e5]"
                      : "bg-white text-slate-600 border-slate-200"
                  }`}
                >
                  {st}
                </button>
              ))}
            </div>
            <button
              type="button"
              onClick={() => {
                setPError(null);
                setPayModal(true);
              }}
              className="inline-flex items-center gap-1 rounded-md bg-[#4f46e5] hover:bg-indigo-500 px-3 py-1 text-[11px] font-bold text-white cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" /> Record Payment
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 text-[11px]">
                  <th className="px-2.5 py-2 font-bold">Tx ID / Invoice</th>
                  <th className="px-2.5 py-2 font-bold">Student Reg ID</th>
                  <th className="px-2.5 py-2 font-bold">Plan</th>
                  <th className="px-2.5 py-2 font-bold">Gross</th>
                  <th className="px-2.5 py-2 font-bold">GST</th>
                  <th className="px-2.5 py-2 font-bold">Gateway</th>
                  <th className="px-2.5 py-2 font-bold">Status</th>
                  <th className="px-2.5 py-2 font-bold">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {payments.length === 0 ? (
                  <tr>
                    <td colSpan={8} className="px-3 py-6 text-center text-slate-400">
                      No payment transactions found. Click &quot;Record Payment&quot; to log one.
                    </td>
                  </tr>
                ) : (
                  payments.map((p) => (
                    <tr key={p.tx_id} className="hover:bg-slate-50/70">
                      <td className="px-2.5 py-2">
                        <div className="font-mono text-[11px] font-bold text-slate-800">
                          {p.gateway_payment_id}
                        </div>
                        <div className="text-[10px] text-slate-500">{p.invoice_no}</div>
                      </td>
                      <td className="px-2.5 py-2">
                        <div className="flex items-center gap-1.5">
                          <span
                            className={`rounded px-1.5 py-0.5 text-[9px] font-bold ${
                              p.source === "LWD"
                                ? "bg-blue-50 text-blue-700"
                                : "bg-indigo-50 text-indigo-700"
                            }`}
                          >
                            {p.source || "JOB360"}
                          </span>
                          <span className="font-mono text-[11px] font-bold text-[#312e81]">
                            {p.student_reg_id || p.payer_name || "—"}
                          </span>
                        </div>
                        <div className="text-[10px] text-slate-500">{p.email}</div>
                      </td>
                      <td className="px-2.5 py-2 font-semibold">{p.plan_name}</td>
                      <td className="px-2.5 py-2 font-bold">{fmtInr(p.gross_amount)}</td>
                      <td className="px-2.5 py-2 text-slate-500">{fmtInr(p.tax_gst_amount)}</td>
                      <td className="px-2.5 py-2">
                        {p.method} • {p.gateway}
                      </td>
                      <td className="px-2.5 py-2">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                            p.status === "SUCCESSFUL"
                              ? "bg-emerald-50 text-emerald-700"
                              : p.status === "REFUNDED"
                              ? "bg-slate-100 text-slate-600"
                              : p.status === "FAILED"
                              ? "bg-rose-50 text-rose-700"
                              : "bg-amber-50 text-amber-700"
                          }`}
                        >
                          {p.status}
                        </span>
                      </td>
                      <td className="px-2.5 py-2">
                        {p.status === "SUCCESSFUL" && (
                          <button
                            type="button"
                            onClick={() => handleRefund(p.tx_id)}
                            className="rounded border border-rose-200 bg-rose-50 hover:bg-rose-100 px-2 py-0.5 text-[10px] font-semibold text-rose-700 cursor-pointer"
                          >
                            Refund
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
      )}

      {/* TAB 3: COUPONS (100% WORKABLE) */}
      {tab === "3. Coupons" && (
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-xs font-bold text-[#1e1b4b]">
              Promotional Coupons &amp; Discount Codes ({coupons.length})
            </h2>
            <button
              type="button"
              onClick={() => {
                setCError(null);
                setCouponModal(true);
              }}
              className="inline-flex items-center gap-1 rounded-md bg-[#4f46e5] hover:bg-indigo-500 px-3 py-1.5 text-[11px] font-bold text-white cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" /> Create Coupon
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 text-[11px]">
                  <th className="px-2.5 py-2 font-bold">Code</th>
                  <th className="px-2.5 py-2 font-bold">Discount</th>
                  <th className="px-2.5 py-2 font-bold">Eligible Plans</th>
                  <th className="px-2.5 py-2 font-bold">Usage</th>
                  <th className="px-2.5 py-2 font-bold">Expiry</th>
                  <th className="px-2.5 py-2 font-bold">Status</th>
                  <th className="px-2.5 py-2 font-bold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {coupons.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-3 py-6 text-center text-slate-400">
                      No coupons created yet. Click &quot;Create Coupon&quot; to add one.
                    </td>
                  </tr>
                ) : (
                  coupons.map((c) => (
                    <tr key={c.coupon_id} className="hover:bg-slate-50/70">
                      <td className="px-2.5 py-2 font-mono font-bold text-[#312e81]">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => navigator.clipboard?.writeText(c.code)}
                            className="rounded border border-slate-200 bg-white hover:bg-slate-50 p-0.5 text-slate-500 hover:text-slate-800 cursor-pointer"
                            title="Copy coupon code"
                          >
                            <Copy className="w-3 h-3" />
                          </button>
                          <span>{c.code}</span>
                        </div>
                      </td>
                      <td className="px-2.5 py-2 font-semibold">
                        {c.discount_type === "PERCENT"
                          ? `${c.discount_value}% Off`
                          : `₹${c.discount_value} Fixed`}
                      </td>
                      <td className="px-2.5 py-2 text-slate-600">{c.eligible_plans}</td>
                      <td className="px-2.5 py-2 font-semibold">
                        {c.used_count} / {c.max_uses}
                      </td>
                      <td className="px-2.5 py-2 text-slate-500">
                        {c.expires_at
                          ? new Date(c.expires_at).toLocaleDateString("en-IN")
                          : "No expiry"}
                      </td>
                      <td className="px-2.5 py-2">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                            c.is_active
                              ? "bg-emerald-50 text-emerald-700"
                              : "bg-slate-100 text-slate-500"
                          }`}
                        >
                          {c.is_active ? "Active" : "Disabled"}
                        </span>
                      </td>
                      <td className="px-2.5 py-2 text-right space-x-1.5">
                        <button
                          type="button"
                          onClick={() => handleToggleCoupon(c.coupon_id)}
                          className="rounded border border-slate-200 bg-white hover:bg-slate-50 px-2 py-0.5 text-[10px] font-semibold cursor-pointer"
                        >
                          {c.is_active ? "Disable" : "Enable"}
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setCCode(c.code);
                            setCType(c.discount_type as "PERCENT" | "FIXED");
                            setCValue(c.discount_value);
                            setCPlans(c.eligible_plans || "All Paid");
                            setCMaxUses(c.max_uses);
                            setCExpiry(c.expires_at ? c.expires_at.slice(0, 10) : "");
                            setCError(null);
                            setCouponModal(true);
                          }}
                          className="rounded border border-slate-200 bg-white hover:bg-slate-50 p-1 text-slate-600 hover:text-slate-900 cursor-pointer align-middle"
                          title="Edit coupon"
                        >
                          <Pencil className="w-3 h-3" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteCoupon(c.coupon_id)}
                          className="rounded border border-rose-200 bg-rose-50 hover:bg-rose-100 p-1 text-rose-700 cursor-pointer align-middle"
                          title="Delete coupon"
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
        </div>
      )}

      {/* TAB 4: CREDITS */}
      {tab === "4. Credits" && (
        <div className="space-y-3.5">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <div className="text-[11px] text-slate-500">Total Credits Issued</div>
              <div className="text-2xl font-extrabold text-[#1e1b4b] mt-0.5">
                {credits.totals.issued.toLocaleString("en-IN")}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <div className="text-[11px] text-slate-500">Credits Consumed</div>
              <div className="text-2xl font-extrabold text-amber-600 mt-0.5">
                {credits.totals.consumed.toLocaleString("en-IN")}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <div className="text-[11px] text-slate-500">Remaining Balance</div>
              <div className="text-2xl font-extrabold text-[#4f46e5] mt-0.5">
                {credits.totals.remaining.toLocaleString("en-IN")}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-3.5">
            <form
              onSubmit={handleAdjustCredit}
              className="lg:col-span-4 rounded-xl border border-slate-200 bg-white p-4 space-y-2.5 text-xs"
            >
              <h2 className="font-bold text-[#1e1b4b]">Manual Credit Adjustment (Audit Logged)</h2>
              {adjMessage && (
                <div className="rounded-md bg-indigo-50 px-2.5 py-1.5 text-[11px] text-indigo-800">
                  {adjMessage}
                </div>
              )}
              <input
                required
                value={adjStudent}
                onChange={(e) => setAdjStudent(e.target.value)}
                placeholder="Student Reg ID (J360-2026-...) or email"
                className="w-full rounded-lg border border-slate-200 px-3 py-1.5"
              />
              <div className="grid grid-cols-3 gap-2">
                <input
                  type="number"
                  required
                  value={adjAmount}
                  onChange={(e) => setAdjAmount(Number(e.target.value))}
                  className="rounded-lg border border-slate-200 px-2.5 py-1.5"
                />
                <input
                  required
                  value={adjReason}
                  onChange={(e) => setAdjReason(e.target.value)}
                  placeholder="Reason"
                  className="col-span-2 rounded-lg border border-slate-200 px-2.5 py-1.5"
                />
              </div>
              <button
                type="submit"
                disabled={busy}
                className="w-full rounded-lg bg-[#4f46e5] hover:bg-indigo-500 py-2 font-bold text-white cursor-pointer"
              >
                Apply Credit Adjustment
              </button>
            </form>

            <div className="lg:col-span-8 rounded-xl border border-slate-200 bg-white p-4">
              <h2 className="text-xs font-bold text-[#1e1b4b] mb-3">Recent Credit Audit Trail</h2>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 text-[11px]">
                      <th className="px-2.5 py-2 font-bold">Student Reg ID</th>
                      <th className="px-2.5 py-2 font-bold">Type</th>
                      <th className="px-2.5 py-2 font-bold">Amount</th>
                      <th className="px-2.5 py-2 font-bold">Reason</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {credits.recent_transactions.map((tx) => (
                      <tr key={tx.tx_id}>
                        <td className="px-2.5 py-2 font-mono text-[11px] font-bold text-[#312e81]">
                          {tx.student_reg_id || tx.email}
                        </td>
                        <td className="px-2.5 py-2">
                          <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-bold text-emerald-700">
                            {tx.tx_type}
                          </span>
                        </td>
                        <td className="px-2.5 py-2 font-bold">
                          {tx.amount >= 0 ? `+${tx.amount}` : tx.amount}
                        </td>
                        <td className="px-2.5 py-2 text-slate-600">{tx.reason}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Create Coupon Modal */}
      {couponModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4">
          <form
            onSubmit={handleCreateCoupon}
            className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl space-y-3 text-xs"
          >
            <div className="flex items-center justify-between border-b border-slate-200 pb-2.5">
              <h3 className="text-sm font-extrabold text-[#1e1b4b]">Create Coupon Code</h3>
              <button type="button" onClick={() => setCouponModal(false)} className="cursor-pointer">
                <X className="w-4 h-4 text-slate-400" />
              </button>
            </div>
            {cError && (
              <div className="rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 text-rose-700">
                {cError}
              </div>
            )}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="font-semibold">Coupon Code</label>
                <input
                  required
                  value={cCode}
                  onChange={(e) => setCCode(e.target.value.toUpperCase())}
                  placeholder="LAUNCH50"
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 font-mono uppercase"
                />
              </div>
              <div>
                <label className="font-semibold">Discount Type</label>
                <select
                  value={cType}
                  onChange={(e) => setCType(e.target.value as "PERCENT" | "FIXED")}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                >
                  <option value="PERCENT">Percentage (%)</option>
                  <option value="FIXED">Fixed Amount (₹)</option>
                </select>
              </div>
              <div>
                <label className="font-semibold">Discount Value</label>
                <input
                  type="number"
                  min={1}
                  required
                  value={cValue}
                  onChange={(e) => setCValue(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                />
              </div>
              <div>
                <label className="font-semibold">Eligible Plans</label>
                <select
                  value={cPlans}
                  onChange={(e) => setCPlans(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 bg-white"
                >
                  <option value="All Paid">All Paid</option>
                  <option value="Basic">Basic</option>
                  <option value="Premium">Premium</option>
                  <option value="Pro">Pro</option>
                </select>
              </div>
              <div>
                <label className="font-semibold">Max Uses</label>
                <input
                  type="number"
                  min={1}
                  value={cMaxUses}
                  onChange={(e) => setCMaxUses(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                />
              </div>
            </div>
            <div>
              <label className="font-semibold">Expiry Date (Optional)</label>
              <input
                type="date"
                value={cExpiry}
                onChange={(e) => setCExpiry(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
              <button
                type="button"
                onClick={() => setCouponModal(false)}
                className="rounded-lg border border-slate-200 px-4 py-1.5 font-semibold cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={busy}
                className="rounded-lg bg-[#4f46e5] px-4 py-1.5 font-bold text-white cursor-pointer"
              >
                Save Coupon
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Record Payment Modal */}
      {payModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4">
          <form
            onSubmit={handleRecordPayment}
            className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl space-y-3 text-xs"
          >
            <div className="flex items-center justify-between border-b border-slate-200 pb-2.5">
              <h3 className="text-sm font-extrabold text-[#1e1b4b]">Record Payment Transaction</h3>
              <button type="button" onClick={() => setPayModal(false)} className="cursor-pointer">
                <X className="w-4 h-4 text-slate-400" />
              </button>
            </div>
            {pError && (
              <div className="rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 text-rose-700">
                {pError}
              </div>
            )}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="font-semibold">Revenue Source</label>
                <select
                  value={pSource}
                  onChange={(e) => setPSource(e.target.value as "JOB360" | "LWD")}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                >
                  <option value="JOB360">Job360 (Student)</option>
                  <option value="LWD">LWD (Company / Employer)</option>
                </select>
              </div>
              <div>
                <label className="font-semibold">
                  {pSource === "LWD" ? "Company Name" : "Student Reg ID or Email"}
                </label>
                <input
                  required
                  value={pStudent}
                  onChange={(e) => setPStudent(e.target.value)}
                  placeholder={pSource === "LWD" ? "Techmatrix" : "J360-001 or email"}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="font-semibold">Plan Name</label>
                <input
                  required
                  value={pPlan}
                  onChange={(e) => setPPlan(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                />
              </div>
              <div>
                <label className="font-semibold">Gross Amount (₹)</label>
                <input
                  type="number"
                  min={1}
                  required
                  value={pAmount}
                  onChange={(e) => setPAmount(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                />
              </div>
              <div>
                <label className="font-semibold">Gateway</label>
                <select
                  value={pGateway}
                  onChange={(e) => setPGateway(e.target.value as "RAZORPAY" | "STRIPE")}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                >
                  <option value="RAZORPAY">Razorpay</option>
                  <option value="STRIPE">Stripe</option>
                </select>
              </div>
              <div>
                <label className="font-semibold">Payment Method</label>
                <input
                  value={pMethod}
                  onChange={(e) => setPMethod(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
              <button
                type="button"
                onClick={() => setPayModal(false)}
                className="rounded-lg border border-slate-200 px-4 py-1.5 font-semibold cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={busy}
                className="rounded-lg bg-[#4f46e5] px-4 py-1.5 font-bold text-white cursor-pointer"
              >
                Record Payment
              </button>
            </div>
          </form>
        </div>
      )}
    </AdminShell>
  );
}
