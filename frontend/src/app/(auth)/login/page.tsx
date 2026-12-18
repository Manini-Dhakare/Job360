"use client";

import React, { useState, useEffect, Suspense } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Sparkles,
  ArrowRight,
  ArrowLeft,
  Lock,
  Mail,
  Phone,
  KeyRound,
  AlertCircle,
  AlertTriangle,
  Loader2,
  CheckCircle2,
  Eye,
  EyeOff,
  ShieldCheck,
  X,
} from "lucide-react";
import { apiClient } from "@/lib/api-client";
import { isValidEmail } from "@/lib/utils";
import { useUserStore } from "@/stores/user-store";

type LoginMode = "password" | "forgot-input" | "forgot-otp" | "create-new-password";
type OtpChannel = "email" | "phone";

function sanitizeNextPath(raw: string | null): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//")) return "/explore";
  return raw;
}

function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const justRegistered = searchParams.get("registered") === "true";
  const nextPath = sanitizeNextPath(searchParams.get("next"));

  const { setUser, setCredits } = useUserStore();

  const [mode, setMode] = useState<LoginMode>("password");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [emailError, setEmailError] = useState<string | null>(null);
  const [otpEmailError, setOtpEmailError] = useState<string | null>(null);
  const [showPasswordPopup, setShowPasswordPopup] = useState(false);
  const [infoMessage, setInfoMessage] = useState<string | null>(
    justRegistered
      ? "Account successfully created! Please sign in with your email and password to proceed."
      : null
  );

  // Forgot-password OTP state
  const [otpChannel, setOtpChannel] = useState<OtpChannel>("email");
  const [otpIdentifier, setOtpIdentifier] = useState("");
  const [otpCode, setOtpCode] = useState("");
  const [maskedDestination, setMaskedDestination] = useState("");
  const [resendCooldown, setResendCooldown] = useState(0);

  // Create new password state (after OTP verification)
  const [verifiedAuthData, setVerifiedAuthData] = useState<any>(null);
  const [newPassword, setNewPassword] = useState("");
  const [confirmNewPassword, setConfirmNewPassword] = useState("");
  const [showNewPassword, setShowNewPassword] = useState(false);
  const [showConfirmNewPassword, setShowConfirmNewPassword] = useState(false);

  useEffect(() => {
    if (resendCooldown <= 0) return;
    const timer = setTimeout(() => setResendCooldown((c) => c - 1), 1000);
    return () => clearTimeout(timer);
  }, [resendCooldown]);

  const completeAuthSession = (authData: any) => {
    const user = authData.user;
    const accessToken = authData.access_token;

    if (typeof window !== "undefined") {
      localStorage.setItem("job360_access_token", accessToken);
      localStorage.removeItem("job360_refresh_token");
      localStorage.setItem("job360_user", JSON.stringify(user));
    }

    setUser(user);
    setCredits({
      balance: user.credits_balance ?? user.credits ?? 5,
      lifetime_granted: 5,
      lifetime_consumed: 0,
    });

    router.push(nextPath);
  };

  const extractApiError = (err: any, fallback: string) => {
    if (err.message === "Network Error" || err.code === "ERR_NETWORK") {
      return "Network Error: Unable to connect to backend on port 8000. Please make sure the backend service is running.";
    }
    return (
      err.response?.data?.error?.message ||
      err.response?.data?.detail ||
      err.message ||
      fallback
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMessage(null);

    if (!isValidEmail(email)) {
      const msg = "Please enter a valid email address (e.g. name@example.com).";
      setEmailError(msg);
      setErrorMessage(msg);
      return;
    }

    if (password.length < 8) {
      setShowPasswordPopup(true);
      setErrorMessage("Password must contain at least 8 characters");
      return;
    }

    setIsLoading(true);

    try {
      const response = await apiClient.post("/auth/login", {
        email: email.trim(),
        password: password,
      });

      if (response.data?.success) {
        completeAuthSession(response.data.data);
      } else {
        setErrorMessage(
          response.data?.error?.message || "Invalid credentials. Please try again."
        );
      }
    } catch (err: any) {
      setErrorMessage(
        extractApiError(err, "Failed to sign in. Please verify your credentials.")
      );
    } finally {
      setIsLoading(false);
    }
  };

  const openForgotFlow = () => {
    setErrorMessage(null);
    setInfoMessage(null);
    setOtpCode("");
    setOtpChannel("email");
    setOtpIdentifier(email.trim());
    setMode("forgot-input");
  };

  const handleSelectChannel = (channel: OtpChannel) => {
    setOtpChannel(channel);
    setErrorMessage(null);
    setOtpIdentifier(channel === "email" ? email.trim() : "");
  };

  const handleSendOtp = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    setErrorMessage(null);

    const trimmed = otpIdentifier.trim();
    if (!trimmed) {
      setErrorMessage(
        otpChannel === "email"
          ? "Please enter your registered email address."
          : "Please enter your registered contact number."
      );
      return;
    }
    if (otpChannel === "email" && !isValidEmail(trimmed)) {
      const msg = "Please enter a valid email address (e.g. name@example.com).";
      setOtpEmailError(msg);
      setErrorMessage(msg);
      return;
    }

    setIsLoading(true);
    try {
      const response = await apiClient.post("/auth/forgot-password/send-otp", {
        channel: otpChannel,
        identifier: trimmed,
      });

      if (response.data?.success) {
        const data = response.data.data;
        setMaskedDestination(data.masked_destination || trimmed);
        setOtpCode("");
        setResendCooldown(30);
        setInfoMessage(
          otpChannel === "email"
            ? `OTP sent to your email (${data.masked_destination || trimmed}). Please check your inbox.`
            : `SMS OTP sent to your contact number (${data.masked_destination || trimmed}).`
        );
        setMode("forgot-otp");
      } else {
        setErrorMessage(
          response.data?.error?.message || "Unable to send OTP. Please try again."
        );
      }
    } catch (err: any) {
      setErrorMessage(extractApiError(err, "Unable to send OTP. Please try again."));
    } finally {
      setIsLoading(false);
    }
  };

  const handleVerifyOtpSignIn = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMessage(null);

    const cleanOtp = otpCode.replace(/\D/g, "");
    if (cleanOtp.length !== 6) {
      setErrorMessage("Please enter the 6-digit OTP.");
      return;
    }

    setIsLoading(true);
    try {
      const response = await apiClient.post("/auth/forgot-password/verify-otp", {
        channel: otpChannel,
        identifier: otpIdentifier.trim(),
        otp: cleanOtp,
      });

      if (response.data?.success) {
        const authData = response.data.data;
        if (typeof window !== "undefined" && authData?.access_token) {
          localStorage.setItem("job360_access_token", authData.access_token);
        }
        setVerifiedAuthData(authData);
        setNewPassword("");
        setConfirmNewPassword("");
        setErrorMessage(null);
        setInfoMessage(null);
        setMode("create-new-password");
      } else {
        setErrorMessage(
          response.data?.error?.message || "Invalid OTP. Please try again."
        );
      }
    } catch (err: any) {
      setErrorMessage(extractApiError(err, "Invalid or expired OTP. Please try again."));
    } finally {
      setIsLoading(false);
    }
  };

  const handleCreateNewPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMessage(null);

    if (newPassword.length < 8) {
      setErrorMessage("Password must be at least 8 characters long.");
      return;
    }
    if (newPassword !== confirmNewPassword) {
      setErrorMessage("Passwords do not match. Please re-enter.");
      return;
    }

    setIsLoading(true);
    try {
      const response = await apiClient.post("/auth/reset-password", {
        new_password: newPassword,
        confirm_password: confirmNewPassword,
      });

      if (response.data?.success && verifiedAuthData) {
        completeAuthSession(verifiedAuthData);
      } else {
        setErrorMessage(
          response.data?.error?.message || "Failed to update password. Please try again."
        );
      }
    } catch (err: any) {
      setErrorMessage(extractApiError(err, "Failed to update password. Please try again."));
    } finally {
      setIsLoading(false);
    }
  };

  const handleContinueWithoutChanging = () => {
    if (verifiedAuthData) {
      completeAuthSession(verifiedAuthData);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-b from-indigo-50/40 via-slate-50 to-slate-50 bg-grid-slate flex flex-col justify-center py-12 px-4 sm:px-6 lg:px-8 selection:bg-indigo-100 selection:text-indigo-900 relative">
      {showPasswordPopup && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-xs p-4">
          <div className="bg-white rounded-2xl shadow-2xl max-w-sm w-full p-6 text-center border border-slate-200 relative">
            <button
              onClick={() => setShowPasswordPopup(false)}
              className="absolute top-4 right-4 text-slate-400 hover:text-slate-600 transition"
              aria-label="Close"
            >
              <X className="w-5 h-5" />
            </button>
            <div className="w-12 h-12 rounded-full bg-amber-100 text-amber-600 flex items-center justify-center mx-auto mb-3">
              <AlertTriangle className="w-6 h-6" />
            </div>
            <h3 className="text-base font-bold text-brand-slate">Password Too Short</h3>
            <p className="mt-2 text-sm text-brand-slate font-medium bg-amber-50 py-2 px-3 rounded-xl border border-amber-200">
              Password must contain at least 8 characters
            </p>
            <button
              type="button"
              onClick={() => setShowPasswordPopup(false)}
              className="mt-5 w-full py-2.5 px-4 rounded-xl bg-brand-indigo hover:bg-indigo-700 text-white font-semibold text-sm shadow-sm transition cursor-pointer"
            >
              OK, Got it
            </button>
          </div>
        </div>
      )}

      <div className="sm:mx-auto sm:w-full sm:max-w-md text-center">
        <Link href="/" className="inline-flex items-center gap-2.5 group">
          <div className="relative w-10 h-10">
            <div className="absolute -inset-1.5 rounded-2xl bg-indigo-400/30 blur-lg pointer-events-none" />
            <div className="relative w-10 h-10 rounded-xl bg-gradient-to-tr from-brand-indigo to-indigo-500 flex items-center justify-center text-white shadow-md shadow-indigo-500/20 group-hover:scale-105 transition-transform">
              <Sparkles className="w-5 h-5" />
            </div>
          </div>
          <span className="font-extrabold text-2xl tracking-tight text-brand-slate">
            Job<span className="text-brand-indigo">360</span>
          </span>
        </Link>
        <h1 className="mt-5 text-2xl font-extrabold tracking-tight text-brand-slate">
          Welcome Back
        </h1>
        <p className="mt-1.5 text-sm text-brand-muted">
          New to Job360?{" "}
          <Link href="/register" className="font-semibold text-brand-indigo hover:text-indigo-700 transition">
            Create an account (5 free credits)
          </Link>
        </p>
      </div>

      <div className="mt-8 sm:mx-auto sm:w-full sm:max-w-md">
        <div className="bg-white py-8 px-6 shadow-saas-lg border border-slate-200/90 rounded-3xl sm:px-10">
          {infoMessage && (
            <div className="mb-5 flex items-start gap-2.5 p-3.5 rounded-xl bg-indigo-50 border border-indigo-200 text-xs text-indigo-900">
              <CheckCircle2 className="w-4 h-4 text-brand-indigo shrink-0 mt-0.5" />
              <span>{infoMessage}</span>
            </div>
          )}

          {errorMessage && (
            <div className="mb-5 flex items-start gap-2.5 p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800">
              <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
              <span className="leading-relaxed">{errorMessage}</span>
            </div>
          )}

          {mode === "password" && (
            <form onSubmit={handleSubmit} noValidate className="space-y-4">
              <div>
                <label className="block text-xs font-bold uppercase tracking-wider text-brand-slate">
                  Email Address
                </label>
                <div className="mt-1.5 relative rounded-xl">
                  <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                    <Mail className="h-4 w-4" />
                  </div>
                  <input
                    type="email"
                    required
                    placeholder="name@example.com"
                    value={email}
                    onChange={(e) => {
                      setEmail(e.target.value);
                      if (emailError) setEmailError(null);
                    }}
                    onBlur={() => {
                      if (email.trim() && !isValidEmail(email)) {
                        setEmailError("Please enter a valid email address (e.g. name@example.com).");
                      }
                    }}
                    disabled={isLoading}
                    className={`block w-full pl-10 pr-3.5 py-2.5 text-sm rounded-xl border bg-slate-50/50 focus:bg-white placeholder:text-slate-400 focus:outline-none focus:ring-2 transition ${
                      emailError
                        ? "border-rose-400 focus:ring-rose-500/30 focus:border-rose-500"
                        : "border-slate-200 focus:ring-brand-indigo/30 focus:border-brand-indigo"
                    }`}
                  />
                </div>
                {emailError && (
                  <p className="mt-1 text-[11px] font-medium text-rose-600">{emailError}</p>
                )}
              </div>

              <div>
                <div className="flex items-center justify-between">
                  <label className="block text-xs font-bold uppercase tracking-wider text-brand-slate">
                    Password
                  </label>
                  <span className="text-[11px] text-brand-muted">Min. 8 characters</span>
                </div>
                <div className="mt-1.5 relative rounded-xl">
                  <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                    <Lock className="h-4 w-4" />
                  </div>
                  <input
                    type={showPassword ? "text" : "password"}
                    required
                    placeholder="Enter your password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    onBlur={() => {
                      if (password.length > 0 && password.length < 8) {
                        setShowPasswordPopup(true);
                      }
                    }}
                    disabled={isLoading}
                    className="block w-full pl-10 pr-10 py-2.5 text-sm rounded-xl border border-slate-200 bg-slate-50/50 focus:bg-white placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-brand-indigo/30 focus:border-brand-indigo transition"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    className="absolute inset-y-0 right-0 pr-3.5 flex items-center text-slate-400 hover:text-slate-600 cursor-pointer"
                    aria-label={showPassword ? "Hide password" : "Show password"}
                  >
                    {showPassword ? <Eye className="h-4 w-4" /> : <EyeOff className="h-4 w-4" />}
                  </button>
                </div>
                <div className="mt-1.5 flex justify-end">
                  <button
                    type="button"
                    onClick={openForgotFlow}
                    disabled={isLoading}
                    className="text-xs font-semibold text-brand-indigo hover:text-indigo-700 transition cursor-pointer"
                  >
                    Forgot Password?
                  </button>
                </div>
              </div>

              <div className="pt-1">
                <button
                  type="submit"
                  disabled={isLoading}
                  className="w-full flex items-center justify-center gap-2 py-3 px-4 rounded-xl text-sm font-semibold text-white bg-brand-indigo hover:bg-indigo-700 disabled:opacity-60 disabled:cursor-not-allowed shadow-md shadow-indigo-500/20 transition cursor-pointer"
                >
                  {isLoading ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      <span>Signing in...</span>
                    </>
                  ) : (
                    <>
                      <span>Sign In</span>
                      <ArrowRight className="w-4 h-4" />
                    </>
                  )}
                </button>
              </div>
            </form>
          )}

          {mode === "forgot-input" && (
            <form onSubmit={handleSendOtp} noValidate className="space-y-4">
              <div>
                <h2 className="text-base font-bold text-brand-slate">
                  Forgot Password? Sign in with OTP
                </h2>
                <p className="mt-1 text-xs text-brand-muted">
                  Enter your registered email address to receive a 6-digit verification code.
                </p>
              </div>

              <div>
                <label className="block text-xs font-bold uppercase tracking-wider text-brand-slate">
                  Registered Email Address
                </label>
                <div className="mt-1.5 relative rounded-xl">
                  <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                    <Mail className="h-4 w-4" />
                  </div>
                  <input
                    type="email"
                    required
                    placeholder="name@example.com"
                    value={otpIdentifier}
                    onChange={(e) => {
                      setOtpIdentifier(e.target.value);
                      if (otpEmailError) setOtpEmailError(null);
                    }}
                    onBlur={() => {
                      if (otpIdentifier.trim() && !isValidEmail(otpIdentifier)) {
                        setOtpEmailError("Please enter a valid email address (e.g. name@example.com).");
                      }
                    }}
                    disabled={isLoading}
                    className={`block w-full pl-10 pr-3.5 py-2.5 text-sm rounded-xl border bg-slate-50/50 focus:bg-white placeholder:text-slate-400 focus:outline-none focus:ring-2 transition ${
                      otpEmailError
                        ? "border-rose-400 focus:ring-rose-500/30 focus:border-rose-500"
                        : "border-slate-200 focus:ring-brand-indigo/30 focus:border-brand-indigo"
                    }`}
                  />
                </div>
                {otpEmailError && (
                  <p className="mt-1 text-[11px] font-medium text-rose-600">{otpEmailError}</p>
                )}
              </div>

              <div className="pt-1 space-y-2.5">
                <button
                  type="submit"
                  disabled={isLoading}
                  className="w-full flex items-center justify-center gap-2 py-3 px-4 rounded-xl text-sm font-semibold text-white bg-brand-indigo hover:bg-indigo-700 disabled:opacity-60 disabled:cursor-not-allowed shadow-md shadow-indigo-500/20 transition cursor-pointer"
                >
                  {isLoading ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      <span>Sending OTP...</span>
                    </>
                  ) : (
                    <>
                      <span>Send OTP</span>
                      <ArrowRight className="w-4 h-4" />
                    </>
                  )}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setErrorMessage(null);
                    setInfoMessage(null);
                    setMode("password");
                  }}
                  disabled={isLoading}
                  className="w-full flex items-center justify-center gap-1.5 py-2 text-xs font-medium text-brand-muted hover:text-brand-indigo transition cursor-pointer"
                >
                  <ArrowLeft className="w-3.5 h-3.5" />
                  <span>Back to Password Sign In</span>
                </button>
              </div>
            </form>
          )}

          {mode === "forgot-otp" && (
            <form onSubmit={handleVerifyOtpSignIn} className="space-y-4">
              <div>
                <h2 className="text-base font-bold text-brand-slate">
                  Enter OTP to Sign In
                </h2>
                <p className="mt-1 text-xs text-brand-muted">
                  Enter the 6-digit OTP sent to{" "}
                  <span className="font-semibold text-brand-slate">{maskedDestination}</span>.
                </p>
              </div>

              <div>
                <label className="block text-xs font-bold uppercase tracking-wider text-brand-slate">
                  6-Digit OTP Code
                </label>
                <div className="mt-1.5 relative rounded-xl">
                  <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                    <KeyRound className="h-4 w-4" />
                  </div>
                  <input
                    type="text"
                    inputMode="numeric"
                    maxLength={6}
                    required
                    placeholder="Enter 6-digit OTP"
                    value={otpCode}
                    onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                    disabled={isLoading}
                    className="block w-full pl-10 pr-3.5 py-2.5 text-sm tracking-[0.25em] font-mono rounded-xl border border-slate-200 bg-slate-50/50 focus:bg-white placeholder:tracking-normal placeholder:font-sans placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-brand-indigo/30 focus:border-brand-indigo transition"
                  />
                </div>
              </div>

              <div className="pt-1 space-y-2.5">
                <button
                  type="submit"
                  disabled={isLoading}
                  className="w-full flex items-center justify-center gap-2 py-3 px-4 rounded-xl text-sm font-semibold text-white bg-brand-indigo hover:bg-indigo-700 disabled:opacity-60 disabled:cursor-not-allowed shadow-md shadow-indigo-500/20 transition cursor-pointer"
                >
                  {isLoading ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      <span>Verifying & Signing in...</span>
                    </>
                  ) : (
                    <>
                      <span>Verify & Sign In</span>
                      <ArrowRight className="w-4 h-4" />
                    </>
                  )}
                </button>

                <div className="flex items-center justify-between pt-1">
                  <button
                    type="button"
                    onClick={() => {
                      setErrorMessage(null);
                      setInfoMessage(null);
                      setMode("forgot-input");
                    }}
                    disabled={isLoading}
                    className="text-xs font-medium text-brand-muted hover:text-brand-indigo transition cursor-pointer"
                  >
                    &larr; Change {otpChannel === "email" ? "Email" : "Contact No"}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleSendOtp()}
                    disabled={isLoading || resendCooldown > 0}
                    className="text-xs font-semibold text-brand-indigo hover:text-indigo-700 disabled:text-slate-400 disabled:cursor-not-allowed transition cursor-pointer"
                  >
                    {resendCooldown > 0 ? `Resend in ${resendCooldown}s` : "Resend OTP"}
                  </button>
                </div>
              </div>
            </form>
          )}

          {mode === "create-new-password" && (
            <form onSubmit={handleCreateNewPassword} className="space-y-4">
              <div className="text-center">
                <div className="w-16 h-16 rounded-full bg-indigo-50 text-brand-indigo flex items-center justify-center mx-auto relative">
                  <Lock className="w-7 h-7" />
                  <span className="absolute -top-0.5 -right-1.5 flex flex-col gap-0.5 rotate-12 text-brand-indigo">
                    <span className="block w-2.5 h-0.5 rounded-full bg-brand-indigo -rotate-45" />
                    <span className="block w-3 h-0.5 rounded-full bg-brand-indigo" />
                    <span className="block w-2.5 h-0.5 rounded-full bg-brand-indigo rotate-45" />
                  </span>
                </div>
                <h2 className="mt-4 text-xl font-extrabold text-brand-slate">
                  Create New Password
                </h2>
                <p className="mt-1.5 text-xs text-brand-muted leading-relaxed">
                  Your OTP has been verified. Please set a new password to secure your account.
                </p>
              </div>

              <div>
                <label className="block text-xs font-bold text-brand-slate">
                  New Password <span className="text-rose-500">*</span>
                </label>
                <div className="mt-1.5 relative rounded-xl">
                  <input
                    type={showNewPassword ? "text" : "password"}
                    required
                    minLength={8}
                    placeholder="Enter new password"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    disabled={isLoading}
                    className="block w-full pl-3.5 pr-10 py-2.5 text-sm rounded-xl border border-slate-200 bg-slate-50/50 focus:bg-white placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-brand-indigo/30 focus:border-brand-indigo transition"
                  />
                  <button
                    type="button"
                    onClick={() => setShowNewPassword((v) => !v)}
                    className="absolute inset-y-0 right-0 pr-3 flex items-center text-slate-400 hover:text-slate-600 cursor-pointer"
                    aria-label={showNewPassword ? "Hide password" : "Show password"}
                  >
                    {showNewPassword ? <Eye className="h-4 w-4" /> : <EyeOff className="h-4 w-4" />}
                  </button>
                </div>
                <p className="mt-1.5 flex items-center gap-1.5 text-[11px] text-brand-muted">
                  <ShieldCheck className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                  <span>Password must be at least 8 characters long</span>
                </p>
              </div>

              <div>
                <label className="block text-xs font-bold text-brand-slate">
                  Confirm Password <span className="text-rose-500">*</span>
                </label>
                <div className="mt-1.5 relative rounded-xl">
                  <input
                    type={showConfirmNewPassword ? "text" : "password"}
                    required
                    minLength={8}
                    placeholder="Confirm new password"
                    value={confirmNewPassword}
                    onChange={(e) => setConfirmNewPassword(e.target.value)}
                    disabled={isLoading}
                    className="block w-full pl-3.5 pr-10 py-2.5 text-sm rounded-xl border border-slate-200 bg-slate-50/50 focus:bg-white placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-brand-indigo/30 focus:border-brand-indigo transition"
                  />
                  <button
                    type="button"
                    onClick={() => setShowConfirmNewPassword((v) => !v)}
                    className="absolute inset-y-0 right-0 pr-3 flex items-center text-slate-400 hover:text-slate-600 cursor-pointer"
                    aria-label={showConfirmNewPassword ? "Hide password" : "Show password"}
                  >
                    {showConfirmNewPassword ? <Eye className="h-4 w-4" /> : <EyeOff className="h-4 w-4" />}
                  </button>
                </div>
              </div>

              <div className="pt-2 space-y-2.5">
                <button
                  type="button"
                  onClick={handleContinueWithoutChanging}
                  disabled={isLoading}
                  className="w-full py-2.5 px-4 rounded-xl text-sm font-semibold text-brand-indigo bg-white border border-brand-indigo/60 hover:bg-indigo-50/60 disabled:opacity-60 disabled:cursor-not-allowed transition cursor-pointer"
                >
                  Continue without changing
                </button>
                <button
                  type="submit"
                  disabled={isLoading}
                  className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl text-sm font-semibold text-white bg-brand-indigo hover:bg-indigo-700 disabled:opacity-60 disabled:cursor-not-allowed shadow-md shadow-indigo-500/20 transition cursor-pointer"
                >
                  {isLoading ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      <span>Updating password...</span>
                    </>
                  ) : (
                    <>
                      <span>Continue</span>
                      <ArrowRight className="w-4 h-4" />
                    </>
                  )}
                </button>
              </div>
            </form>
          )}

          <div className="mt-6 text-center border-t border-slate-100 pt-4">
            <Link href="/" className="text-xs font-medium text-brand-muted hover:text-brand-indigo transition">
              &larr; Return to Home Page
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-slate-50 flex items-center justify-center text-sm text-brand-muted">
          Loading...
        </div>
      }
    >
      <LoginForm />
    </Suspense>
  );
}
