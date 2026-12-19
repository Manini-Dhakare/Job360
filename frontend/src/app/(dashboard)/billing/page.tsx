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

const RAZORPAY_PLANS = [
  {
    slug: "starter",
    name: "Starter Pack",
    priceInr: 199,
    credits: 25,
    cadence: "One-time top-up",
    badge: "Quick Top-Up",
    popular: false,
    features: [
      "25 AI Resume Customizations",
      "Unlimited Split Diff & ATS Audits",
      "PDF & DOCX Layout-Matched Exports",
    ],
  },
  {
    slug: "pro",
    name: "Pro Career",
    priceInr: 499,
    credits: 100,
    cadence: "per month",
    badge: "Most Popular",
    popular: true,
    features: [
      "100 AI Credits / month",
      "Priority AI Tailoring & Cover Letters",
      "AI Mock Interview Studio & Copilot",
    ],
  },
  {
    slug: "executive",
    name: "Executive",
    priceInr: 999,
    credits: 300,
    cadence: "per month",
    badge: "Best Value",
    popular: false,
    features: [
      "300 AI Credits / month",
      "Autonomous Job Scout & Outreach",
      "Dedicated Priority Processing",
    ],
  },
];

function loadRazorpayScript(): Promise<boolean> {
  return new Promise((resolve) => {
    if (typeof window === "undefined") return resolve(false);
    if ((window as unknown as { Razorpay?: unknown }).Razorpay) return resolve(true);
    const script = document.createElement("script");
    script.src = "https://checkout.razorpay.com/v1/checkout.js";
    script.onload = () => resolve(true);
    script.onerror = () => resolve(false);
    document.body.appendChild(script);
  });
}

export default function BillingPage() {
  const credits = useUserStore((s) => s.credits);
  const setCredits = useUserStore((s) => s.setCredits);

  const [transactions, setTransactions] = useState<CreditTx[]>([]);
  const [refilling, setRefilling] = useState(false);
  const [payingSlug, setPayingSlug] = useState<string | null>(null);
  const [plans, setPlans] = useState(RAZORPAY_PLANS);
  const [checkoutPlan, setCheckoutPlan] = useState<(typeof RAZORPAY_PLANS)[number] | null>(null);
  const [showPromoInput, setShowPromoInput] = useState(false);
  const [promoCode, setPromoCode] = useState("");
  const [promoLoading, setPromoLoading] = useState(false);
  const [promoError, setPromoError] = useState<string | null>(null);
  const [appliedPromo, setAppliedPromo] = useState<{
    code: string;
    subtotalInr: number;
    discountInr: number;
    finalInr: number;
  } | null>(null);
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
      try {
        const plansRes = await apiClient.get("/billing/plans");
        const apiPlans = plansRes.data?.data;
        if (Array.isArray(apiPlans) && apiPlans.length > 0) {
          setPlans(
            apiPlans.map((p: { slug: string; name: string; price_inr: number; credits: number; cadence: string; badge: string; popular: boolean; features: string[] }) => ({
              slug: p.slug,
              name: p.name,
              priceInr: p.price_inr,
              credits: p.credits,
              cadence: p.cadence,
              badge: p.badge,
              popular: p.popular,
              features: p.features || [],
            }))
          );
        }
      } catch {
        // Keep fallback plans if /billing/plans fails
      }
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

  const openCheckoutModal = (plan: (typeof RAZORPAY_PLANS)[number]) => {
    setCheckoutPlan(plan);
    setShowPromoInput(false);
    setPromoCode("");
    setPromoError(null);
    setAppliedPromo(null);
  };

  const handleApplyPromo = async () => {
    if (!checkoutPlan || !promoCode.trim()) return;
    setPromoLoading(true);
    setPromoError(null);
    try {
      const res = await apiClient.post("/billing/validate-coupon", {
        plan_slug: checkoutPlan.slug,
        coupon_code: promoCode.trim(),
      });
      const d = res.data?.data;
      if (d) {
        setAppliedPromo({
          code: d.coupon_code,
          subtotalInr: d.subtotal_inr ?? checkoutPlan.priceInr,
          discountInr: d.discount_inr,
          finalInr: d.final_inr,
        });
      }
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        "Invalid promotion code.";
      setPromoError(msg);
      setAppliedPromo(null);
    } finally {
      setPromoLoading(false);
    }
  };

  const handleRazorpayCheckout = async (planSlug: string, couponCode?: string) => {
    setPayingSlug(planSlug);
    setNotice(null);
    try {
      const loaded = await loadRazorpayScript();
      if (!loaded) {
        setNotice("Failed to load Razorpay Checkout. Please check your connection.");
        setPayingSlug(null);
        return;
      }
      const res = await apiClient.post("/billing/checkout", {
        plan_slug: planSlug,
        coupon_code: couponCode || undefined,
      });
      const order = res.data?.data;
      if (!order?.order_id || !order?.key_id) {
        setNotice("Could not initialize Razorpay order. Please try again.");
        setPayingSlug(null);
        return;
      }
      const RazorpayCtor = (window as unknown as { Razorpay: new (opts: Record<string, unknown>) => { open: () => void } }).Razorpay;
      const rzp = new RazorpayCtor({
        key: order.key_id,
        amount: order.amount,
        currency: order.currency || "INR",
        name: "Job360",
        description: `${order.plan_name || planSlug} Plan`,
        order_id: order.order_id,
        theme: { color: "#4f46e5" },
        handler: async (response: {
          razorpay_order_id: string;
          razorpay_payment_id: string;
          razorpay_signature: string;
        }) => {
          try {
            await apiClient.post("/billing/verify", {
              razorpay_order_id: response.razorpay_order_id,
              razorpay_payment_id: response.razorpay_payment_id,
              razorpay_signature: response.razorpay_signature,
              plan_slug: planSlug,
            });
            setNotice("Payment verified! Your credits have been added.");
            await loadBilling();
          } catch {
            setNotice("Payment verification failed. Contact support if debited.");
          } finally {
            setPayingSlug(null);
          }
        },
        modal: {
          ondismiss: () => setPayingSlug(null),
        },
      });
      rzp.open();
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        "Razorpay checkout could not be started.";
      setNotice(msg);
      setPayingSlug(null);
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

      {/* Razorpay Plans & Checkout */}
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-bold text-slate-900 flex items-center gap-2">
              <CreditCard className="w-5 h-5 text-brand-indigo" />
              Upgrade &amp; Buy AI Credits
            </h2>
            <p className="text-xs text-slate-500">
              Instant activation via Razorpay (UPI, Cards, NetBanking, Wallets)
            </p>
          </div>
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 px-3 py-1 rounded-full">
            <ShieldCheck className="w-3.5 h-3.5" />
            256-bit Secured by Razorpay
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
          {plans.map((plan) => (
            <div
              key={plan.slug}
              className={`rounded-2xl border p-6 flex flex-col justify-between transition ${
                plan.popular
                  ? "border-brand-indigo bg-indigo-50/30 shadow-md shadow-indigo-500/10"
                  : "border-slate-200 bg-white shadow-xs"
              }`}
            >
              <div>
                <div className="flex items-center justify-between gap-2 mb-3">
                  <span className="text-sm font-bold text-slate-900">{plan.name}</span>
                  <span
                    className={`text-[11px] font-bold px-2.5 py-0.5 rounded-full ${
                      plan.popular
                        ? "bg-brand-indigo text-white"
                        : "bg-slate-100 text-slate-700"
                    }`}
                  >
                    {plan.badge}
                  </span>
                </div>
                <div className="flex items-baseline gap-1.5 mb-1">
                  <span className="text-3xl font-extrabold text-slate-900">₹{plan.priceInr}</span>
                  <span className="text-xs text-slate-500">{plan.cadence}</span>
                </div>
                <div className="text-xs font-semibold text-brand-indigo mb-4">
                  +{plan.credits} AI Credits
                </div>
                <ul className="space-y-2 mb-6">
                  {plan.features.map((feat) => (
                    <li key={feat} className="flex items-start gap-2 text-xs text-slate-700">
                      <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                      <span>{feat}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <button
                type="button"
                disabled={payingSlug !== null}
                onClick={() => openCheckoutModal(plan)}
                className={`w-full py-2.5 px-4 rounded-xl text-sm font-semibold inline-flex items-center justify-center gap-2 transition cursor-pointer disabled:opacity-60 ${
                  plan.popular
                    ? "bg-brand-indigo text-white hover:bg-indigo-700 shadow-sm shadow-indigo-500/20"
                    : "bg-slate-900 text-white hover:bg-slate-800"
                }`}
              >
                {payingSlug === plan.slug ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    Opening Razorpay...
                  </>
                ) : (
                  <>
                    <Zap className="w-4 h-4" />
                    Pay ₹{plan.priceInr} with Razorpay
                  </>
                )}
              </button>
            </div>
          ))}
        </div>
      </div>

      {/* Price Summary & Promotion Code Modal */}
      {checkoutPlan && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 backdrop-blur-xs p-4">
          <div className="w-full max-w-md rounded-2xl overflow-hidden bg-white shadow-2xl border border-slate-200">
            <div className="bg-gradient-to-br from-indigo-600 via-violet-600 to-indigo-700 p-6 text-white">
              <div className="flex items-center justify-between mb-4">
                <div className="flex items-center gap-2.5">
                  <div className="w-8 h-8 rounded-lg bg-white/20 flex items-center justify-center font-black text-sm">
                    J
                  </div>
                  <span className="font-bold text-base">Job360</span>
                </div>
                <button
                  type="button"
                  onClick={() => setCheckoutPlan(null)}
                  className="text-white/80 hover:text-white text-sm font-semibold cursor-pointer"
                >
                  ✕
                </button>
              </div>
              <div className="rounded-xl bg-white text-slate-900 p-4 shadow-sm">
                <div className="text-xs font-medium text-slate-500">Price Summary</div>
                <div className="text-2xl font-extrabold mt-0.5">
                  ₹{appliedPromo ? appliedPromo.finalInr : checkoutPlan.priceInr}
                </div>
              </div>
            </div>

            <div className="p-6 space-y-4">
              <div className="flex items-start justify-between text-sm">
                <div>
                  <div className="font-semibold text-slate-900">{checkoutPlan.name}</div>
                  <div className="text-xs text-slate-500">
                    +{checkoutPlan.credits} AI Credits • {checkoutPlan.cadence}
                  </div>
                </div>
                <div className="font-semibold text-slate-900">
                  ₹{appliedPromo ? appliedPromo.subtotalInr : checkoutPlan.priceInr}
                </div>
              </div>

              <div className="border-t border-slate-200 pt-3 flex items-center justify-between text-sm">
                <span className="text-slate-600">Subtotal</span>
                <span className="font-medium text-slate-900">
                  ₹{appliedPromo ? appliedPromo.subtotalInr : checkoutPlan.priceInr}
                </span>
              </div>

              {!showPromoInput && !appliedPromo && (
                <button
                  type="button"
                  onClick={() => setShowPromoInput(true)}
                  className="inline-flex items-center px-3.5 py-2 rounded-lg bg-slate-100 hover:bg-slate-200 text-xs font-semibold text-slate-800 transition cursor-pointer"
                >
                  Add promotion code
                </button>
              )}

              {showPromoInput && !appliedPromo && (
                <div className="space-y-2">
                  <div className="flex gap-2">
                    <input
                      type="text"
                      value={promoCode}
                      onChange={(e) => setPromoCode(e.target.value.toUpperCase())}
                      placeholder="Enter coupon code"
                      className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-xs font-semibold uppercase focus:outline-none focus:ring-2 focus:ring-indigo-500"
                    />
                    <button
                      type="button"
                      disabled={promoLoading || !promoCode.trim()}
                      onClick={handleApplyPromo}
                      className="px-4 py-2 rounded-lg bg-slate-900 text-white text-xs font-semibold hover:bg-slate-800 disabled:opacity-50 cursor-pointer"
                    >
                      {promoLoading ? "..." : "Apply"}
                    </button>
                  </div>
                  {promoError && <p className="text-xs text-rose-600 font-medium">{promoError}</p>}
                </div>
              )}

              {appliedPromo && (
                <div className="flex items-center justify-between text-xs bg-emerald-50 border border-emerald-200 rounded-lg px-3 py-2 text-emerald-800 font-semibold">
                  <span>Promo ({appliedPromo.code}) applied</span>
                  <div className="flex items-center gap-2">
                    <span>-₹{appliedPromo.discountInr}</span>
                    <button
                      type="button"
                      onClick={() => {
                        setAppliedPromo(null);
                        setPromoCode("");
                      }}
                      className="text-emerald-700 underline cursor-pointer"
                    >
                      Remove
                    </button>
                  </div>
                </div>
              )}

              <div className="border-t border-slate-200 pt-3 flex items-center justify-between text-base font-bold text-slate-900">
                <span>Total due</span>
                <span>₹{appliedPromo ? appliedPromo.finalInr : checkoutPlan.priceInr}</span>
              </div>

              <button
                type="button"
                disabled={payingSlug !== null}
                onClick={() => {
                  const slug = checkoutPlan.slug;
                  const code = appliedPromo?.code;
                  setCheckoutPlan(null);
                  void handleRazorpayCheckout(slug, code);
                }}
                className="w-full py-3 rounded-xl bg-brand-indigo hover:bg-indigo-700 text-white text-sm font-semibold inline-flex items-center justify-center gap-2 transition cursor-pointer disabled:opacity-60"
              >
                <Zap className="w-4 h-4" />
                Proceed to Pay ₹{appliedPromo ? appliedPromo.finalInr : checkoutPlan.priceInr}
              </button>
            </div>
          </div>
        </div>
      )}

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
