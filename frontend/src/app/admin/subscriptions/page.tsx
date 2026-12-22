"use client";

import React, { useEffect, useState } from "react";
import { Check, Pencil, Plus, Star, X } from "lucide-react";
import { AdminShell } from "@/components/admin/AdminShell";
import { apiClient } from "@/lib/api-client";

interface PlanItem {
  plan_id: string;
  name: string;
  slug: string;
  price_inr: number;
  duration_label: string;
  duration_days: number;
  discount_pct: number;
  credits_quota: number;
  ats_limit: number;
  resume_limit: number;
  job_alerts: string;
  features: string[];
  is_popular: boolean;
  is_active: boolean;
}

interface SubItem {
  sub_id: string;
  user_id: string;
  student_reg_id: string | null;
  student_name: string;
  email: string;
  tier: string;
  status: string;
  current_period_end: string | null;
}

interface SubAnalytics {
  most_popular_plan: string;
  renewal_rate: number;
  churn_rate: number;
  free_pct: number;
  paid_pct: number;
}

export default function AdminSubscriptionsPage() {
  const [plans, setPlans] = useState<PlanItem[]>([]);
  const [subs, setSubs] = useState<SubItem[]>([]);
  const [counts, setCounts] = useState({ active: 0, expired: 0, cancelled: 0 });
  const [analytics, setAnalytics] = useState<SubAnalytics>({
    most_popular_plan: "Premium",
    renewal_rate: 0,
    churn_rate: 0,
    free_pct: 100,
    paid_pct: 0,
  });
  const [statusFilter, setStatusFilter] = useState<string>("ALL");
  const [loading, setLoading] = useState(true);

  // Create / Edit Plan Modal State
  const [modalOpen, setModalOpen] = useState(false);
  const [editingPlan, setEditingPlan] = useState<PlanItem | null>(null);
  const [formName, setFormName] = useState("");
  const [formPrice, setFormPrice] = useState(299);
  const [formDurationLabel, setFormDurationLabel] = useState("month");
  const [formDurationDays, setFormDurationDays] = useState(30);
  const [formDiscount, setFormDiscount] = useState(0);
  const [formCredits, setFormCredits] = useState(40);
  const [formAtsLimit, setFormAtsLimit] = useState(25);
  const [formResumeLimit, setFormResumeLimit] = useState(5);
  const [formJobAlerts, setFormJobAlerts] = useState("Daily");
  const [formFeaturesText, setFormFeaturesText] = useState("");
  const [formPopular, setFormPopular] = useState(false);
  const [formActive, setFormActive] = useState(true);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const loadAll = async (showLoading = true) => {
    if (showLoading) setLoading(true);
    try {
      const subUrl =
        statusFilter !== "ALL"
          ? `/admin/subscriptions?status=${statusFilter}`
          : "/admin/subscriptions";
      const [plansRes, subsRes] = await Promise.all([
        apiClient.get("/admin/plans"),
        apiClient.get(subUrl),
      ]);
      setPlans(plansRes.data?.data?.items || []);
      setSubs(subsRes.data?.data?.items || []);
      if (subsRes.data?.data?.counts) setCounts(subsRes.data.data.counts);
      if (subsRes.data?.data?.analytics) setAnalytics(subsRes.data.data.analytics);
    } catch {
      // handled gracefully
    } finally {
      if (showLoading) setLoading(false);
    }
  };

  useEffect(() => {
    loadAll(true);
  }, [statusFilter]);

  const openCreateModal = () => {
    setFormError(null);
    setEditingPlan(null);
    setFormName("");
    setFormPrice(499);
    setFormDurationLabel("month");
    setFormDurationDays(30);
    setFormDiscount(0);
    setFormCredits(60);
    setFormAtsLimit(50);
    setFormResumeLimit(10);
    setFormJobAlerts("Instant");
    setFormFeaturesText("60 AI Credits / month\n50 ATS Score Checks\n10 Resume Upload Slots\nInstant Job Alerts");
    setFormPopular(false);
    setFormActive(true);
    setModalOpen(true);
  };

  const openEditModal = (plan: PlanItem) => {
    setFormError(null);
    setEditingPlan(plan);
    setFormName(plan.name);
    setFormPrice(plan.price_inr);
    setFormDurationLabel(plan.duration_label);
    setFormDurationDays(plan.duration_days);
    setFormDiscount(plan.discount_pct);
    setFormCredits(plan.credits_quota);
    setFormAtsLimit(plan.ats_limit);
    setFormResumeLimit(plan.resume_limit);
    setFormJobAlerts(plan.job_alerts);
    setFormFeaturesText((plan.features || []).join("\n"));
    setFormPopular(plan.is_popular);
    setFormActive(plan.is_active);
    setModalOpen(true);
  };

  const handleSavePlan = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setSaving(true);
    const payload = {
      name: formName,
      price_inr: Number(formPrice),
      duration_label: formDurationLabel,
      duration_days: Number(formDurationDays),
      discount_pct: Number(formDiscount),
      credits_quota: Number(formCredits),
      ats_limit: Number(formAtsLimit),
      resume_limit: Number(formResumeLimit),
      job_alerts: formJobAlerts,
      features: formFeaturesText
        .split("\n")
        .map((line) => line.trim())
        .filter(Boolean),
      is_popular: formPopular,
      is_active: formActive,
    };
    try {
      if (editingPlan) {
        await apiClient.patch(`/admin/plans/${editingPlan.plan_id}`, payload);
      } else {
        await apiClient.post("/admin/plans", payload);
      }
      setModalOpen(false);
      await loadAll(false);
    } catch (err: any) {
      setFormError(
        err?.response?.data?.error?.message ||
          err?.response?.data?.detail ||
          "Could not save plan. Please check the backend server and try again."
      );
    } finally {
      setSaving(false);
    }
  };

  const handleExtend = async (subId: string) => {
    await apiClient.post(`/admin/subscriptions/${subId}/extend`, { days: 30 });
    await loadAll(false);
  };

  const handleChangeTier = async (subId: string, currentTier: string) => {
    const nextTier = currentTier === "PRO" ? "UNLIMITED" : "PRO";
    await apiClient.post(`/admin/subscriptions/${subId}/change-plan`, { tier: nextTier });
    await loadAll(false);
  };

  const handleCancel = async (subId: string) => {
    await apiClient.post(`/admin/subscriptions/${subId}/cancel`);
    await loadAll(false);
  };

  return (
    <AdminShell
      title="Subscription Plans & Student Subscriptions"
      actions={
        <div className="flex items-center gap-1.5 flex-wrap">
          {[
            { key: "ALL", label: "All Plans" },
            { key: "ACTIVE", label: `Active (${counts.active})` },
            { key: "PAST_DUE", label: `Expired (${counts.expired})` },
            { key: "CANCELED", label: `Cancelled (${counts.cancelled})` },
          ].map((pill) => (
            <button
              key={pill.key}
              type="button"
              onClick={() => setStatusFilter(pill.key)}
              className={`rounded-md border px-2.5 py-1 text-[11px] font-semibold transition cursor-pointer ${
                statusFilter === pill.key
                  ? "bg-[#4f46e5] text-white border-[#4f46e5]"
                  : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
              }`}
            >
              {pill.label}
            </button>
          ))}
          <button
            type="button"
            onClick={openCreateModal}
            className="inline-flex items-center gap-1 rounded-md bg-[#4f46e5] hover:bg-indigo-500 px-3 py-1 text-[11px] font-bold text-white cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" /> Create Plan
          </button>
        </div>
      }
    >
      {/* Row 1: Card-Wise Plans with Plan Features */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 mb-3.5">
        {loading && plans.length === 0 ? (
          <div className="col-span-4 rounded-xl border border-slate-200 bg-white p-6 text-center text-xs text-slate-400">
            Loading subscription plans...
          </div>
        ) : (
          plans.map((plan) => (
            <div
              key={plan.plan_id}
              className={`rounded-xl border bg-white p-4 flex flex-col justify-between ${
                plan.is_popular
                  ? "border-[#4f46e5] ring-1 ring-[#4f46e5]/30"
                  : "border-slate-200"
              }`}
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-bold text-[#1e1b4b] flex items-center gap-1">
                    {plan.name}
                    {plan.is_popular && <Star className="w-3.5 h-3.5 text-amber-500 fill-amber-400" />}
                  </span>
                  <div className="flex items-center gap-1">
                    {plan.discount_pct > 0 && (
                      <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-[10px] font-bold text-indigo-700">
                        {plan.discount_pct}% Off
                      </span>
                    )}
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                        plan.is_active
                          ? "bg-emerald-50 text-emerald-700"
                          : "bg-slate-100 text-slate-500"
                      }`}
                    >
                      {plan.is_active ? "Active" : "Inactive"}
                    </span>
                  </div>
                </div>

                <div className="mt-2 text-2xl font-extrabold text-[#1e1b4b]">
                  ₹{plan.price_inr.toLocaleString("en-IN")}
                  <span className="text-xs font-medium text-slate-500">
                    /{plan.duration_label}
                  </span>
                </div>

                <div className="mt-1.5 text-[11px] text-slate-500 border-b border-slate-100 pb-2.5">
                  {plan.credits_quota} Credits •{" "}
                  {plan.ats_limit < 0 ? "Unlimited" : plan.ats_limit} ATS •{" "}
                  {plan.resume_limit < 0 ? "Unlimited" : plan.resume_limit} Resumes • Alerts:{" "}
                  {plan.job_alerts}
                </div>

                {/* Card-Wise Plan Features */}
                <ul className="mt-2.5 space-y-1.5 text-[11px] text-slate-700">
                  {(plan.features || []).map((feat, idx) => (
                    <li key={idx} className="flex items-start gap-1.5">
                      <Check className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                      <span>{feat}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <button
                type="button"
                onClick={() => openEditModal(plan)}
                className="mt-4 w-full inline-flex items-center justify-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 py-1.5 text-[11px] font-semibold text-slate-700 cursor-pointer"
              >
                <Pencil className="w-3 h-3" /> Edit Plan &amp; Features
              </button>
            </div>
          ))
        )}
      </div>

      {/* Row 2: 2-Column Split (Student Subscriptions + Subscription Analytics) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-3.5">
        <div className="lg:col-span-8 rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-xs font-bold text-[#1e1b4b]">Student Subscriptions</h2>
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[10px] font-bold text-slate-600">
              Linked by Student Reg ID
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 text-[11px]">
                  <th className="px-2.5 py-2 font-bold">Student Reg ID</th>
                  <th className="px-2.5 py-2 font-bold">Student</th>
                  <th className="px-2.5 py-2 font-bold">Plan</th>
                  <th className="px-2.5 py-2 font-bold">Renewal</th>
                  <th className="px-2.5 py-2 font-bold">Status</th>
                  <th className="px-2.5 py-2 font-bold">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {subs.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-3 py-6 text-center text-slate-400">
                      No student subscriptions found.
                    </td>
                  </tr>
                ) : (
                  subs.map((sub) => (
                    <tr key={sub.sub_id} className="hover:bg-slate-50/70">
                      <td className="px-2.5 py-2 font-mono text-[11px] font-bold text-[#312e81]">
                        {sub.student_reg_id || "—"}
                      </td>
                      <td className="px-2.5 py-2">
                        <div className="font-semibold text-slate-900">{sub.student_name}</div>
                        <div className="text-[10px] text-slate-500">{sub.email}</div>
                      </td>
                      <td className="px-2.5 py-2 font-semibold">{sub.tier}</td>
                      <td className="px-2.5 py-2 text-slate-600">
                        {sub.current_period_end
                          ? new Date(sub.current_period_end).toLocaleDateString("en-IN")
                          : "—"}
                      </td>
                      <td className="px-2.5 py-2">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                            sub.status === "ACTIVE"
                              ? "bg-emerald-50 text-emerald-700"
                              : sub.status === "CANCELED"
                              ? "bg-rose-50 text-rose-700"
                              : "bg-amber-50 text-amber-700"
                          }`}
                        >
                          {sub.status}
                        </span>
                      </td>
                      <td className="px-2.5 py-2 space-x-1 whitespace-nowrap">
                        <button
                          type="button"
                          onClick={() => handleExtend(sub.sub_id)}
                          className="rounded border border-slate-200 bg-white hover:bg-slate-50 px-2 py-0.5 text-[10px] font-semibold cursor-pointer"
                        >
                          Extend
                        </button>
                        <button
                          type="button"
                          onClick={() => handleChangeTier(sub.sub_id, sub.tier)}
                          className="rounded border border-slate-200 bg-white hover:bg-slate-50 px-2 py-0.5 text-[10px] font-semibold cursor-pointer"
                        >
                          Change
                        </button>
                        {sub.status !== "CANCELED" && (
                          <button
                            type="button"
                            onClick={() => handleCancel(sub.sub_id)}
                            className="rounded border border-rose-200 bg-rose-50 hover:bg-rose-100 px-2 py-0.5 text-[10px] font-semibold text-rose-700 cursor-pointer"
                          >
                            Cancel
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

        <div className="lg:col-span-4 rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-xs font-bold text-[#1e1b4b]">Subscription Analytics</h2>
            <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-[10px] font-bold text-indigo-700">
              KPIs
            </span>
          </div>
          <div className="space-y-2.5 text-xs">
            <div className="flex justify-between border-b border-dashed border-slate-200 pb-1.5">
              <span className="text-slate-600">Most Popular Plan</span>
              <strong className="text-slate-900">{analytics.most_popular_plan}</strong>
            </div>
            <div className="flex justify-between border-b border-dashed border-slate-200 pb-1.5">
              <span className="text-slate-600">Renewal Rate</span>
              <strong className="text-emerald-600">{analytics.renewal_rate}%</strong>
            </div>
            <div className="flex justify-between border-b border-dashed border-slate-200 pb-1.5">
              <span className="text-slate-600">Churn Rate</span>
              <strong className="text-rose-600">{analytics.churn_rate}%</strong>
            </div>
            <div className="flex justify-between border-b border-dashed border-slate-200 pb-1.5">
              <span className="text-slate-600">Free vs Paid Ratio</span>
              <strong className="text-slate-900">
                {analytics.free_pct}% / {analytics.paid_pct}%
              </strong>
            </div>
          </div>
        </div>
      </div>

      {/* Create / Edit Plan Modal */}
      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4">
          <form
            onSubmit={handleSavePlan}
            className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-2xl space-y-3 max-h-[90vh] overflow-y-auto"
          >
            <div className="flex items-center justify-between border-b border-slate-200 pb-3">
              <h3 className="text-sm font-extrabold text-[#1e1b4b]">
                {editingPlan ? `Edit Plan: ${editingPlan.name}` : "Create Subscription Plan"}
              </h3>
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="text-slate-400 hover:text-slate-700 cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {formError && (
              <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                {formError}
              </div>
            )}

            <div className="grid grid-cols-2 gap-3 text-xs">
              <div>
                <label className="font-semibold text-slate-700">Plan Name</label>
                <input
                  required
                  value={formName}
                  onChange={(e) => setFormName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                />
              </div>
              <div>
                <label className="font-semibold text-slate-700">Price (₹ INR)</label>
                <input
                  type="number"
                  min={0}
                  required
                  value={formPrice}
                  onChange={(e) => setFormPrice(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                />
              </div>
              <div>
                <label className="font-semibold text-slate-700">Duration Label</label>
                <input
                  value={formDurationLabel}
                  onChange={(e) => setFormDurationLabel(e.target.value)}
                  placeholder="month / quarter / year"
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                />
              </div>
              <div>
                <label className="font-semibold text-slate-700">Discount %</label>
                <input
                  type="number"
                  min={0}
                  max={90}
                  value={formDiscount}
                  onChange={(e) => setFormDiscount(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                />
              </div>
              <div>
                <label className="font-semibold text-slate-700">Credits Quota</label>
                <input
                  type="number"
                  min={0}
                  value={formCredits}
                  onChange={(e) => setFormCredits(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                />
              </div>
              <div>
                <label className="font-semibold text-slate-700">ATS Limit (-1 = Unlimited)</label>
                <input
                  type="number"
                  min={-1}
                  value={formAtsLimit}
                  onChange={(e) => setFormAtsLimit(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                />
              </div>
              <div>
                <label className="font-semibold text-slate-700">Resume Limit (-1 = Unlimited)</label>
                <input
                  type="number"
                  min={-1}
                  value={formResumeLimit}
                  onChange={(e) => setFormResumeLimit(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                />
              </div>
              <div>
                <label className="font-semibold text-slate-700">Job Alerts</label>
                <input
                  value={formJobAlerts}
                  onChange={(e) => setFormJobAlerts(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                />
              </div>
            </div>

            <div className="text-xs">
              <label className="font-semibold text-slate-700">
                Plan Features (one feature per line)
              </label>
              <textarea
                rows={4}
                value={formFeaturesText}
                onChange={(e) => setFormFeaturesText(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
              />
            </div>

            <div className="flex items-center gap-5 text-xs">
              <label className="flex items-center gap-1.5 font-semibold text-slate-700">
                <input
                  type="checkbox"
                  checked={formPopular}
                  onChange={(e) => setFormPopular(e.target.checked)}
                />
                Mark as Popular
              </label>
              <label className="flex items-center gap-1.5 font-semibold text-slate-700">
                <input
                  type="checkbox"
                  checked={formActive}
                  onChange={(e) => setFormActive(e.target.checked)}
                />
                Active
              </label>
            </div>

            <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="rounded-lg border border-slate-200 px-4 py-1.5 text-xs font-semibold text-slate-700 cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={saving}
                className="rounded-lg bg-[#4f46e5] hover:bg-indigo-500 px-4 py-1.5 text-xs font-bold text-white cursor-pointer"
              >
                {saving ? "Saving..." : "Save Plan"}
              </button>
            </div>
          </form>
        </div>
      )}
    </AdminShell>
  );
}
