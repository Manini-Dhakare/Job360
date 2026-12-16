"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
  Lock,
  Mail,
  ShieldCheck,
} from "lucide-react";
import { apiClient } from "@/lib/api-client";
import { useUserStore } from "@/stores/user-store";

export default function AdminLoginPage() {
  const router = useRouter();
  const setUser = useUserStore((s) => s.setUser);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [totpCode, setTotpCode] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await apiClient.post("/admin/login", {
        email: email.trim(),
        password,
      });
      const data = res.data?.data;
      if (data?.access_token) {
        localStorage.setItem("job360_access_token", data.access_token);
      }
      if (data?.user) {
        setUser(data.user);
      }
      router.replace("/admin");
    } catch (err: any) {
      const statusCode = err?.response?.status;
      const msg =
        err?.response?.data?.error?.message ||
        err?.response?.data?.detail ||
        (!err?.response || (statusCode && statusCode >= 500)
          ? "Cannot reach backend API. Make sure the backend server (uvicorn) is running."
          : "Invalid administrator credentials or insufficient permissions.");
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="relative min-h-screen overflow-hidden bg-[#070a12] text-white flex flex-col justify-between">
      {/* Subtle Executive Glow */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top_left,_rgba(37,99,235,0.22),_transparent_55%),radial-gradient(ellipse_at_bottom_right,_rgba(16,185,129,0.12),_transparent_50%)]"
      />
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 opacity-[0.04]"
        style={{
          backgroundImage:
            "linear-gradient(to right, #ffffff 1px, transparent 1px), linear-gradient(to bottom, #ffffff 1px, transparent 1px)",
          backgroundSize: "36px 36px",
        }}
      />

      {/* Top Bar */}
      <header className="relative z-10 flex items-center justify-between px-6 sm:px-10 py-5">
        <Link
          href="/explore"
          className="inline-flex items-center gap-2 text-xs font-medium text-slate-400 hover:text-white transition"
        >
          <ArrowLeft className="w-4 h-4" />
          Back to Platform
        </Link>
        <div className="inline-flex items-center gap-2 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-[11px] font-semibold text-emerald-300">
          <ShieldCheck className="w-3.5 h-3.5" />
          Master Control Plane • RBAC + 2FA
        </div>
      </header>

      {/* Main Split Card */}
      <main className="relative z-10 mx-auto w-full max-w-5xl px-6 py-6 grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
        {/* Left Brand Column */}
        <div className="lg:col-span-6 space-y-6">
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-xl bg-gradient-to-br from-blue-600 to-indigo-600 flex items-center justify-center font-extrabold text-sm shadow-lg shadow-blue-600/30">
              L×J
            </div>
            <div>
              <div className="text-base font-extrabold tracking-tight text-white">
                LWD × JOB360
              </div>
              <div className="text-xs text-slate-400">Master Control Plane</div>
            </div>
          </div>

          <h1 className="text-3xl sm:text-4xl font-extrabold tracking-tight leading-tight">
            Unified Executive{" "}
            <span className="bg-gradient-to-r from-blue-400 via-indigo-300 to-emerald-300 bg-clip-text text-transparent">
              Governance &amp; Revenue
            </span>
          </h1>

          <p className="text-sm text-slate-400 leading-relaxed max-w-md">
            Single master sign-in for candidate management (
            <code className="rounded bg-white/10 px-1.5 py-0.5 text-blue-200 text-xs">
              J360-2026-xxxxx
            </code>
            ), subscriptions, billing &amp; GST, 3-tier job fetching, and immutable audit trails.
          </p>

          <div className="space-y-2.5 pt-1 text-xs text-slate-300">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
              <span>Role-verified access (non-admin accounts blocked with 403)</span>
            </div>
            <div className="flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
              <span>Rate-limited login protection (20 attempts / 15 min)</span>
            </div>
            <div className="flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
              <span>Every session &amp; action recorded in immutable audit logs</span>
            </div>
          </div>
        </div>

        {/* Right Glassmorphic Login Form */}
        <div className="lg:col-span-6">
          <div className="rounded-2xl border border-white/10 bg-[#0e1422]/90 p-7 sm:p-8 shadow-2xl backdrop-blur-xl">
            <div className="flex items-center justify-between mb-6">
              <div>
                <h2 className="text-xl font-bold text-white">Master Admin Sign In</h2>
                <p className="text-xs text-slate-400 mt-0.5">
                  Enter your administrator credentials to continue
                </p>
              </div>
              <span className="rounded-full bg-blue-500/15 border border-blue-400/30 px-2.5 py-1 text-[10px] font-bold text-blue-300">
                MASTER
              </span>
            </div>

            {error && (
              <div className="mb-5 flex items-start gap-2.5 rounded-xl border border-rose-500/40 bg-rose-500/10 px-3.5 py-3 text-xs text-rose-200">
                <AlertCircle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
                <span>{error}</span>
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1.5">
                  Administrator Email
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="admin@job360.in"
                    className="w-full rounded-xl border border-white/10 bg-[#070a12] pl-10 pr-4 py-2.5 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30 transition"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1.5">
                  Password
                </label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type={showPassword ? "text" : "password"}
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Enter administrator password"
                    className="w-full rounded-xl border border-white/10 bg-[#070a12] pl-10 pr-10 py-2.5 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30 transition"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white transition"
                    aria-label="Toggle password visibility"
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="text-xs font-semibold text-slate-300 flex items-center gap-1.5">
                    <KeyRound className="w-3.5 h-3.5 text-blue-400" />
                    6-Digit 2FA Code (TOTP)
                  </label>
                  <span className="text-[10px] text-slate-500">Optional if 2FA not enrolled</span>
                </div>
                <input
                  type="text"
                  inputMode="numeric"
                  maxLength={6}
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value.replace(/\D/g, ""))}
                  placeholder="482910"
                  className="w-full rounded-xl border border-white/10 bg-[#070a12] px-3.5 py-2.5 text-sm tracking-[0.25em] text-white placeholder-slate-600 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30 transition"
                />
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full mt-2 inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 disabled:opacity-60 px-4 py-3 text-sm font-bold text-white shadow-lg shadow-blue-600/30 transition cursor-pointer"
              >
                {loading ? "Verifying Master Session..." : "Sign In to Control Plane"}
                {!loading && <ArrowRight className="w-4 h-4" />}
              </button>
            </form>

            <div className="mt-5 pt-4 border-t border-white/10 flex items-center justify-between text-[11px] text-slate-500">
              <span>Rate Limit: 20 req / 15 min</span>
              <span className="text-emerald-400 font-semibold">JWT + Audit Trail Active</span>
            </div>
          </div>
        </div>
      </main>

      <footer className="relative z-10 px-6 sm:px-10 py-4 text-center text-[11px] text-slate-600">
        LWD × JOB360 Master Control Plane • Protected by Role-Based Access Control
      </footer>
    </div>
  );
}
