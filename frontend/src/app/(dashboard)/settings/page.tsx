"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import {
  FileText,
  LogOut,
  ShieldCheck,
  ChevronRight,
  X,
  CheckCircle2,
  AlertTriangle,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { apiClient, setStoredToken } from "@/lib/api";
import { useUserStore } from "@/stores/user-store";

export default function SettingsPage() {
  const router = useRouter();
  const user = useUserStore((s) => s.user);
  const setUser = useUserStore((s) => s.setUser);
  const setCredits = useUserStore((s) => s.setCredits);
  const setResumeAtsScore = useUserStore((s) => s.setResumeAtsScore);

  const [showResetModal, setShowResetModal] = useState(false);
  const [showDeleteModal, setShowDeleteModal] = useState(false);
  const [showPrivacyModal, setShowPrivacyModal] = useState(false);

  const [isEditingEmail, setIsEditingEmail] = useState(false);
  const [emailInput, setEmailInput] = useState(user?.email || "");
  const [emailLoading, setEmailLoading] = useState(false);
  const [emailStatus, setEmailStatus] = useState<{
    type: "success" | "error";
    message: string;
  } | null>(null);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [resetStatus, setResetStatus] = useState<{
    type: "success" | "error";
    message: string;
  } | null>(null);
  const [resetLoading, setResetLoading] = useState(false);

  const [deleteConfirmText, setDeleteConfirmText] = useState("");
  const [deleteLoading, setDeleteLoading] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const handleLogout = async () => {
    try {
      await apiClient.post("/auth/logout");
    } catch {
      // Ignore network errors during logout
    }
    setStoredToken(null);
    setUser(null);
    setCredits({ balance: 0, lifetime_granted: 0, lifetime_consumed: 0 });
    setResumeAtsScore(null);
    router.push("/login");
  };

  const handleUpdateEmail = async (e: React.FormEvent) => {
    e.preventDefault();
    setEmailStatus(null);
    const trimmed = emailInput.trim();
    if (!trimmed || !trimmed.includes("@")) {
      setEmailStatus({
        type: "error",
        message: "Please enter a valid email address.",
      });
      return;
    }

    setEmailLoading(true);
    try {
      await apiClient.patch("/auth/me", { email: trimmed });
      if (user) {
        setUser({ ...user, email: trimmed });
      }
      setEmailStatus({
        type: "success",
        message: "Email updated successfully.",
      });
      setIsEditingEmail(false);
    } catch (err: any) {
      setEmailStatus({
        type: "error",
        message:
          err?.response?.data?.detail ||
          "Unable to update email right now. Please try again.",
      });
    } finally {
      setEmailLoading(false);
    }
  };

  const handleResetPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setResetStatus(null);

    if (newPassword.length < 8) {
      setResetStatus({
        type: "error",
        message: "New password must be at least 8 characters.",
      });
      return;
    }
    if (newPassword !== confirmPassword) {
      setResetStatus({
        type: "error",
        message: "New passwords do not match.",
      });
      return;
    }

    setResetLoading(true);
    try {
      await apiClient.post("/auth/change-password", {
        current_password: currentPassword,
        new_password: newPassword,
      });
      setResetStatus({
        type: "success",
        message: "Password updated successfully.",
      });
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setTimeout(() => {
        setShowResetModal(false);
        setResetStatus(null);
      }, 1200);
    } catch (err: any) {
      setResetStatus({
        type: "error",
        message:
          err?.response?.data?.detail ||
          "Unable to update password. Please check your current password.",
      });
    } finally {
      setResetLoading(false);
    }
  };

  const handleDeleteAccount = async () => {
    if (deleteConfirmText !== "DELETE") return;
    setDeleteLoading(true);
    setDeleteError(null);
    try {
      await apiClient.delete("/auth/me");
      setStoredToken(null);
      setUser(null);
      setCredits({ balance: 0, lifetime_granted: 0, lifetime_consumed: 0 });
      setResumeAtsScore(null);
      router.push("/login");
    } catch (err: any) {
      setDeleteError(
        err?.response?.data?.detail ||
          "Unable to delete account right now. Please try again."
      );
    } finally {
      setDeleteLoading(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto py-4 sm:py-6">
      <div className="rounded-2xl border border-slate-200 bg-slate-50/70 shadow-saas-lg overflow-hidden flex flex-col md:flex-row min-h-[560px]">
        {/* Left Sidebar (LinkedIn-style) */}
        <aside className="w-full md:w-64 border-b md:border-b-0 md:border-r border-slate-200 p-4 flex flex-col justify-between bg-white">
          <div>
            <div className="flex items-center gap-3 px-3 py-2.5 mb-3">
              <div className="w-9 h-9 rounded-full bg-indigo-50 border border-indigo-100 text-brand-indigo flex items-center justify-center text-xs font-bold shrink-0">
                {user?.email ? user.email.slice(0, 2).toUpperCase() : "U"}
              </div>
              <div className="min-w-0">
                <p className="text-base font-bold text-slate-900 leading-tight">
                  Settings
                </p>
                <p className="text-xs text-slate-500 truncate">
                  {user?.email || "Account"}
                </p>
              </div>
            </div>

            <button
              type="button"
              className="w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-semibold bg-emerald-50/80 text-emerald-800 border-l-4 border-emerald-600 transition"
            >
              <ShieldCheck className="w-4 h-4 shrink-0 text-emerald-700" />
              <span>Sign in &amp; security</span>
            </button>
          </div>

          <div className="pt-4 mt-6 border-t border-slate-100 space-y-1">
            <button
              type="button"
              onClick={() => setShowPrivacyModal(true)}
              className="w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium text-slate-700 hover:bg-slate-100 transition cursor-pointer"
            >
              <FileText className="w-4 h-4 shrink-0 text-slate-500" />
              <span>Privacy Policy</span>
            </button>
            <button
              type="button"
              onClick={handleLogout}
              className="w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium text-slate-700 hover:bg-rose-50 hover:text-rose-600 transition cursor-pointer"
            >
              <LogOut className="w-4 h-4 shrink-0" />
              <span>Sign out</span>
            </button>
          </div>
        </aside>

        {/* Right Content Area (LinkedIn-style grouped cards) */}
        <section className="flex-1 p-5 sm:p-8 relative space-y-6">
          <div className="flex items-center justify-between">
            <div>
              <h1 className="text-xl font-bold text-slate-900">
                Sign in &amp; security
              </h1>
              <p className="text-xs text-slate-500 mt-0.5">
                Manage your email, password, and account access
              </p>
            </div>
            <button
              type="button"
              onClick={() => router.push("/explore")}
              aria-label="Close settings"
              className="w-9 h-9 rounded-xl flex items-center justify-center text-slate-500 hover:bg-slate-200/70 hover:text-slate-900 transition cursor-pointer"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          {/* Card 1: Account access */}
          <div className="rounded-xl border border-slate-200 bg-white divide-y divide-slate-100 overflow-hidden">
            <div className="px-5 py-3.5 bg-slate-50/60">
              <h2 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                Account access
              </h2>
            </div>

            {/* Email addresses */}
            <div className="p-5 space-y-3">
              <div
                onClick={() => {
                  if (!isEditingEmail) {
                    setEmailInput(user?.email || "");
                    setEmailStatus(null);
                    setIsEditingEmail(true);
                  }
                }}
                className={cn(
                  "flex items-center justify-between gap-4",
                  !isEditingEmail && "cursor-pointer group"
                )}
              >
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-slate-900">
                    Email addresses
                  </p>
                  <p className="text-xs text-slate-500 mt-0.5 truncate">
                    {user?.email || "Not signed in"}
                  </p>
                </div>
                {!isEditingEmail && (
                  <span className="inline-flex items-center gap-1 text-xs font-semibold text-slate-600 group-hover:text-slate-900 shrink-0">
                    Change
                    <ChevronRight className="w-4 h-4 text-slate-400 group-hover:text-slate-700" />
                  </span>
                )}
              </div>

              {isEditingEmail && (
                <form
                  onSubmit={handleUpdateEmail}
                  className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5 pt-1"
                >
                  <input
                    type="email"
                    required
                    value={emailInput}
                    onChange={(e) => setEmailInput(e.target.value)}
                    placeholder="Enter new email"
                    className="flex-1 px-3.5 py-2 rounded-xl border border-slate-200 bg-white text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-brand-indigo"
                  />
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        setIsEditingEmail(false);
                        setEmailStatus(null);
                      }}
                      className="px-3.5 py-2 rounded-xl border border-slate-200 text-sm font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      disabled={emailLoading}
                      className="px-4 py-2 rounded-xl bg-brand-indigo text-white text-sm font-semibold hover:bg-indigo-600 disabled:opacity-50 cursor-pointer"
                    >
                      {emailLoading ? "Saving..." : "Save"}
                    </button>
                  </div>
                </form>
              )}

              {emailStatus && (
                <div
                  className={cn(
                    "flex items-center gap-2 text-xs font-medium px-3 py-2 rounded-xl",
                    emailStatus.type === "success"
                      ? "bg-emerald-50 text-emerald-700"
                      : "bg-rose-50 text-rose-700"
                  )}
                >
                  {emailStatus.type === "success" ? (
                    <CheckCircle2 className="w-4 h-4 shrink-0" />
                  ) : (
                    <AlertTriangle className="w-4 h-4 shrink-0" />
                  )}
                  <span>{emailStatus.message}</span>
                </div>
              )}
            </div>

            {/* Change password */}
            <button
              type="button"
              onClick={() => {
                setResetStatus(null);
                setShowResetModal(true);
              }}
              className="w-full p-5 flex items-center justify-between gap-4 text-left hover:bg-slate-50/70 transition cursor-pointer group"
            >
              <div>
                <p className="text-sm font-semibold text-slate-900">
                  Change password
                </p>
                <p className="text-xs text-slate-500 mt-0.5">
                  Choose a unique password to protect your account
                </p>
              </div>
              <span className="inline-flex items-center gap-1 text-xs font-semibold text-slate-600 group-hover:text-slate-900 shrink-0">
                Change
                <ChevronRight className="w-4 h-4 text-slate-400 group-hover:text-slate-700" />
              </span>
            </button>
          </div>

          {/* Card 2: Account management */}
          <div className="rounded-xl border border-slate-200 bg-white divide-y divide-slate-100 overflow-hidden">
            <div className="px-5 py-3.5 bg-slate-50/60">
              <h2 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                Account management
              </h2>
            </div>

            <button
              type="button"
              onClick={() => {
                setDeleteConfirmText("");
                setDeleteError(null);
                setShowDeleteModal(true);
              }}
              className="w-full p-5 flex items-center justify-between gap-4 text-left hover:bg-rose-50/40 transition cursor-pointer group"
            >
              <div>
                <p className="text-sm font-semibold text-rose-600">
                  Close account
                </p>
                <p className="text-xs text-slate-500 mt-0.5">
                  Permanently delete your Job360 account and all associated data
                </p>
              </div>
              <span className="inline-flex items-center gap-1 text-xs font-semibold text-rose-600 shrink-0">
                Close
                <ChevronRight className="w-4 h-4 text-rose-400" />
              </span>
            </button>
          </div>
        </section>
      </div>

      {/* Reset Password Modal */}
      {showResetModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="w-full max-w-md rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-950 p-6 shadow-xl">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-bold text-slate-900 dark:text-zinc-100">
                Reset Password
              </h2>
              <button
                type="button"
                onClick={() => setShowResetModal(false)}
                className="p-1.5 rounded-lg text-slate-500 dark:text-zinc-400 hover:bg-slate-100 dark:hover:bg-zinc-900"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleResetPassword} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-zinc-300 mb-1.5">
                  Current Password
                </label>
                <input
                  type="password"
                  required
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 text-sm text-slate-900 dark:text-zinc-100 focus:outline-none focus:ring-2 focus:ring-brand-indigo"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-zinc-300 mb-1.5">
                  New Password
                </label>
                <input
                  type="password"
                  required
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 text-sm text-slate-900 dark:text-zinc-100 focus:outline-none focus:ring-2 focus:ring-brand-indigo"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-zinc-300 mb-1.5">
                  Confirm New Password
                </label>
                <input
                  type="password"
                  required
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 text-sm text-slate-900 dark:text-zinc-100 focus:outline-none focus:ring-2 focus:ring-brand-indigo"
                />
              </div>

              {resetStatus && (
                <div
                  className={cn(
                    "flex items-center gap-2 text-xs font-medium px-3 py-2.5 rounded-xl",
                    resetStatus.type === "success"
                      ? "bg-emerald-50 dark:bg-emerald-950/50 text-emerald-700 dark:text-emerald-300"
                      : "bg-rose-50 dark:bg-rose-950/50 text-rose-700 dark:text-rose-300"
                  )}
                >
                  {resetStatus.type === "success" ? (
                    <CheckCircle2 className="w-4 h-4 shrink-0" />
                  ) : (
                    <AlertTriangle className="w-4 h-4 shrink-0" />
                  )}
                  <span>{resetStatus.message}</span>
                </div>
              )}

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowResetModal(false)}
                  className="px-4 py-2 rounded-xl border border-slate-200 dark:border-zinc-800 text-sm font-semibold text-slate-700 dark:text-zinc-300 hover:bg-slate-50 dark:hover:bg-zinc-900"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={resetLoading}
                  className="px-4 py-2 rounded-xl bg-brand-indigo text-white text-sm font-semibold hover:bg-indigo-600 disabled:opacity-50"
                >
                  {resetLoading ? "Updating..." : "Update Password"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Delete Account Modal */}
      {showDeleteModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="w-full max-w-md rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-950 p-6 shadow-xl">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-lg font-bold text-rose-600 dark:text-rose-400">
                Delete Account
              </h2>
              <button
                type="button"
                onClick={() => setShowDeleteModal(false)}
                className="p-1.5 rounded-lg text-slate-500 dark:text-zinc-400 hover:bg-slate-100 dark:hover:bg-zinc-900"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <p className="text-sm text-slate-600 dark:text-zinc-400 mb-4">
              This action is permanent and cannot be undone. Type{" "}
              <span className="font-bold text-slate-900 dark:text-zinc-100">
                DELETE
              </span>{" "}
              to confirm.
            </p>
            <input
              type="text"
              value={deleteConfirmText}
              onChange={(e) => setDeleteConfirmText(e.target.value)}
              placeholder="Type DELETE"
              className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 text-sm text-slate-900 dark:text-zinc-100 focus:outline-none focus:ring-2 focus:ring-rose-500 mb-3"
            />
            {deleteError && (
              <p className="text-xs text-rose-600 dark:text-rose-400 mb-3">
                {deleteError}
              </p>
            )}
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowDeleteModal(false)}
                className="px-4 py-2 rounded-xl border border-slate-200 dark:border-zinc-800 text-sm font-semibold text-slate-700 dark:text-zinc-300 hover:bg-slate-50 dark:hover:bg-zinc-900"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={deleteConfirmText !== "DELETE" || deleteLoading}
                onClick={handleDeleteAccount}
                className="px-4 py-2 rounded-xl bg-rose-600 text-white text-sm font-semibold hover:bg-rose-700 disabled:opacity-50"
              >
                {deleteLoading ? "Deleting..." : "Delete Account"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Privacy Policy Modal */}
      {showPrivacyModal && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/65 backdrop-blur-xs p-4"
          onClick={() => setShowPrivacyModal(false)}
        >
          <div
            className="w-full max-w-2xl max-h-[85vh] flex flex-col rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-950 shadow-2xl overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-950">
              <div>
                <h2 className="text-lg font-bold text-slate-900 dark:text-zinc-100">
                  Job360 Privacy Policy
                </h2>
                <p className="text-xs text-slate-500 dark:text-zinc-400">
                  Last updated December 18, 2026
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowPrivacyModal(false)}
                aria-label="Close privacy policy"
                className="p-1.5 rounded-lg text-slate-500 dark:text-zinc-400 hover:bg-slate-100 dark:hover:bg-zinc-900 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="overflow-y-auto px-6 py-5 space-y-5 text-sm text-slate-600 dark:text-zinc-300 leading-relaxed">
              <p>
                This Privacy Notice for <strong>Job360</strong> describes how
                we collect, use, store, and protect your personal information
                when you use our AI Career Workspace (Explore Jobs, Resume
                Studio, 2-Panel Customizer, AI Career Copilot, Mock Interview
                Studio, Skill Assessments, Application Tracker, and Referral
                &amp; Outreach).
              </p>

              <div>
                <h3 className="font-semibold text-slate-900 dark:text-zinc-100 mb-1">
                  1. Information We Collect
                </h3>
                <p>
                  We collect information you provide directly (name, email,
                  password, resumes, cover letters, skills, job preferences,
                  mock interview responses, and copilot chats) as well as
                  technical diagnostics (IP address, browser/device info, and
                  usage logs) to keep Job360 secure and reliable. Payment data
                  is handled securely by our payment processor; we never store
                  full card numbers.
                </p>
              </div>

              <div>
                <h3 className="font-semibold text-slate-900 dark:text-zinc-100 mb-1">
                  2. How We Process Your Information
                </h3>
                <p>
                  We process your data to authenticate your account, deliver
                  AI-powered job matching, resume tailoring, mock interviews,
                  and career coaching, manage AI Credits, prevent fraud, and
                  improve platform performance.
                </p>
              </div>

              <div>
                <h3 className="font-semibold text-slate-900 dark:text-zinc-100 mb-1">
                  3. Sharing &amp; AI Service Providers
                </h3>
                <p>
                  We do not sell your personal information. We share data only
                  with trusted cloud hosting, AI/ML processing, and payment
                  providers under strict data-processing agreements, or with
                  employers when you choose to apply or share your profile. AI
                  assessments do not make automated hiring decisions.
                </p>
              </div>

              <div>
                <h3 className="font-semibold text-slate-900 dark:text-zinc-100 mb-1">
                  4. Cookies, Theme Preferences &amp; Security
                </h3>
                <p>
                  We use essential cookies and local storage (including your
                  session token and Light/Black theme preference) to run
                  Job360 smoothly. We apply technical and organizational
                  safeguards to protect your data.
                </p>
              </div>

              <div>
                <h3 className="font-semibold text-slate-900 dark:text-zinc-100 mb-1">
                  5. Your Rights &amp; Account Deletion
                </h3>
                <p>
                  You can access, update, or permanently delete your Job360
                  account and all associated data at any time from{" "}
                  <strong>Login &amp; Security &rarr; Delete my account</strong>
                  , or contact{" "}
                  <span className="text-brand-indigo dark:text-indigo-400">
                    legal@job360.ai
                  </span>
                  .
                </p>
              </div>
            </div>

            <div className="flex items-center justify-end px-6 py-4 border-t border-slate-200 dark:border-zinc-800 bg-slate-50/70 dark:bg-zinc-900/50">
              <button
                type="button"
                onClick={() => setShowPrivacyModal(false)}
                className="px-4 py-2 rounded-xl bg-slate-900 dark:bg-zinc-100 text-white dark:text-zinc-900 text-sm font-semibold cursor-pointer"
              >
                I Understand
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
