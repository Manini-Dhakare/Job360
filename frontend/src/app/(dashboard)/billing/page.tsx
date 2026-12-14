"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  CheckCircle2,
  Coins,
  CreditCard,
  Loader2,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Zap,
} from "lucide-react";
import { apiClient } from "@/lib/api-client";
import { useUserStore } from "@/stores/user-store";
import { PageHeader } from "@/components/ui/Feedback";
import { Badge, Card } from "@/components/ui/Card";

interface CreditTx {
  tx_id: string;
  amount: number;
  tx_type: string;
  reason: string;
  created_at: string;
}

const INCLUDED_CAPABILITIES = [
  "Full 100% original resume layout & paragraph preservation",
  "Smart category-matched skill injection (Languages, Cloud, Tools)",
  "Whole-section & item-level AI editing (remove, replace, condense, restore)",
  "Side-by-Side Split Diff inspector (Before vs. After comparison)",
  "Live Candidate ATS Readiness Scorecard & keyword coverage audit",
  "Executive Style Presets, typography switcher & 1-Page Fit controls",
  "Layout-matched PDF & DOCX exports + 1-click Copy Text",
  "Recent Tailored Resumes history & automatic daily 5-credit refill",
];

export default function BillingPage() {
  const credits = useUserStore((s) => s.credits);
  const setCredits = useUserStore((s) => s.setCredits);

  const [transactions, setTransactions] = useState<CreditTx[]>([]);
  const [refilling, setRefilling] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const loadBilling = async () => {
    try {
      const [balRes, txRes] = await Promise.all([
        apiClient.get("/billing/balance"),
        apiClient.get("/billing/transactions"),
      ]);
      const bal = balRes.data?.data;
      if (bal) {
        setCredits({
          balance: bal.balance ?? 5,
          lifetime_granted: bal.lifetime_granted ?? 5,
          lifetime_consumed: bal.lifetime_consumed ?? 0,
        });
      }
      setTransactions(txRes.data?.data || []);
    } catch {
      // Keep store values if network fails
    }
  };

  useEffect(() => {
    loadBilling();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleRefillFree = async () => {
    setRefilling(true);
    setNotice(null);
    try {
      const res = await apiClient.post("/billing/refill-free");
      const data = res.data?.data;
      if (data) {
        setCredits({
          balance: data.balance,
          lifetime_granted: data.lifetime_granted,
          lifetime_consumed: data.lifetime_consumed,
        });
        setNotice(
          data.refilled_amount > 0
            ? `Added ${data.refilled_amount} free credits! You now have ${data.balance} credits.`
            : "Your free daily credits are already topped up."
        );
      }
      await loadBilling();
    } catch {
      setNotice("Could not refresh free credits right now.");
    } finally {
      setRefilling(false);
    }
  };

  return (
    <div className="space-y-8">
      <PageHeader
        title="AI Credits & Studio Access"
        badge={<Badge variant="emerald">All Advanced Features Unlocked</Badge>}
        description="Every candidate gets full access to all 2-Panel Customizer tools, Split Diff, ATS Scorecard, and PDF/DOCX exports."
      />

      {notice && (
        <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-xs font-semibold text-emerald-900 flex items-center justify-between gap-3">
          <span>{notice}</span>
          <Link
            href="/customizer"
            className="text-brand-indigo font-bold hover:underline shrink-0"
          >
            Open Customizer →
          </Link>
        </div>
      )}

      {/* Credit Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <Card className="p-5 flex items-center justify-between">
          <div>
            <p className="text-xs font-semibold text-brand-muted uppercase tracking-wider">
              Available Balance
            </p>
            <p className="text-3xl font-extrabold text-brand-slate tabular-nums mt-1">
              {credits.balance}
            </p>
          </div>
          <div className="w-11 h-11 rounded-2xl bg-amber-50 border border-amber-200 text-brand-amber flex items-center justify-center">
            <Coins className="w-5 h-5" />
          </div>
        </Card>

        <Card className="p-5 flex items-center justify-between">
          <div>
            <p className="text-xs font-semibold text-brand-muted uppercase tracking-wider">
              Lifetime Granted
            </p>
            <p className="text-3xl font-extrabold text-emerald-700 tabular-nums mt-1">
              {credits.lifetime_granted}
            </p>
          </div>
          <div className="w-11 h-11 rounded-2xl bg-emerald-50 border border-emerald-200 text-emerald-600 flex items-center justify-center">
            <Sparkles className="w-5 h-5" />
          </div>
        </Card>

        <Card className="p-5 flex items-center justify-between">
          <div>
            <p className="text-xs font-semibold text-brand-muted uppercase tracking-wider">
              Customizations Run
            </p>
            <p className="text-3xl font-extrabold text-brand-indigo tabular-nums mt-1">
              {credits.lifetime_consumed}
            </p>
          </div>
          <div className="w-11 h-11 rounded-2xl bg-indigo-50 border border-indigo-200 text-brand-indigo flex items-center justify-center">
            <CreditCard className="w-5 h-5" />
          </div>
        </Card>
      </div>

      {/* Main Studio & Refill Card */}
      <Card className="p-6 sm:p-8 bg-gradient-to-br from-slate-950 via-indigo-950 to-slate-900 text-white border border-indigo-400/35 space-y-6">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-white/10 pb-5">
          <div className="space-y-1.5">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-500/20 border border-emerald-400/40 text-emerald-200 text-[11px] font-bold uppercase tracking-wider">
              <Zap className="w-3 h-3" />
              Unified Candidate Studio
            </span>
            <h2 className="text-xl sm:text-2xl font-extrabold">
              Full Resume Optimization Suite + Free Daily Refills
            </h2>
            <p className="text-xs sm:text-sm text-slate-300 max-w-2xl">
              Generate tailored resumes with 5 daily starter credits. All in-session AI prompts,
              section edits, Split Diff inspections, and PDF/DOCX exports cost zero extra credits.
            </p>
          </div>

          <button
            type="button"
            disabled={refilling}
            onClick={handleRefillFree}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-gradient-to-r from-brand-indigo to-brand-emerald hover:opacity-95 text-white font-semibold text-sm shadow-md transition cursor-pointer disabled:opacity-50"
          >
            {refilling ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <RefreshCw className="w-4 h-4" />
            )}
            Refill 5 Free Credits
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs sm:text-sm">
          {INCLUDED_CAPABILITIES.map((cap) => (
            <div
              key={cap}
              className="flex items-start gap-2.5 p-3 rounded-xl bg-white/5 border border-white/10"
            >
              <CheckCircle2 className="w-4 h-4 text-brand-emerald shrink-0 mt-0.5" />
              <span className="text-slate-100">{cap}</span>
            </div>
          ))}
        </div>
      </Card>

      {/* Transaction Audit Trail */}
      {transactions.length > 0 && (
        <Card className="p-5 space-y-3">
          <h3 className="text-sm font-bold text-brand-slate">Recent Credit Activity</h3>
          <div className="divide-y divide-slate-100">
            {transactions.slice(0, 10).map((tx) => (
              <div
                key={tx.tx_id}
                className="py-2.5 flex items-center justify-between gap-3 text-xs"
              >
                <div>
                  <p className="font-semibold text-slate-800">{tx.reason}</p>
                  <p className="text-slate-400">
                    {new Date(tx.created_at).toLocaleString()}
                  </p>
                </div>
                <span
                  className={`font-bold tabular-nums px-2.5 py-0.5 rounded-full ${
                    tx.amount >= 0
                      ? "bg-emerald-50 text-emerald-700"
                      : "bg-amber-50 text-amber-800"
                  }`}
                >
                  {tx.amount >= 0 ? `+${tx.amount}` : tx.amount}
                </span>
              </div>
            ))}
          </div>
        </Card>
      )}

      <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200/80 text-xs text-brand-muted flex items-center gap-2.5">
        <ShieldCheck className="w-4 h-4 text-emerald-600 shrink-0" />
        <span>
          Accounts refresh up to 5 daily starter credits automatically whenever balance runs low.
        </span>
      </div>
    </div>
  );
}
