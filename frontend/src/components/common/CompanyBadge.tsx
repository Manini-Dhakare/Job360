"use client";

import React, { useState } from "react";
import { cn } from "@/lib/utils";

const COMPANY_DOMAINS: Record<string, string> = {
  amazon: "amazon.com",
  google: "google.com",
  microsoft: "microsoft.com",
  swiggy: "swiggy.com",
  flipkart: "flipkart.com",
  atlassian: "atlassian.com",
  meta: "meta.com",
  facebook: "facebook.com",
  apple: "apple.com",
  netflix: "netflix.com",
  uber: "uber.com",
  razorpay: "razorpay.com",
  zomato: "zomato.com",
  cred: "cred.club",
  phonepe: "phonepe.com",
  paytm: "paytm.com",
  adobe: "adobe.com",
  salesforce: "salesforce.com",
  oracle: "oracle.com",
  ibm: "ibm.com",
  infosys: "infosys.com",
  tcs: "tcs.com",
  wipro: "wipro.com",
  accenture: "accenture.com",
};

const BRAND_COLORS: Record<string, string> = {
  amazon: "bg-amber-500 text-slate-950",
  google: "bg-blue-600 text-white",
  microsoft: "bg-sky-600 text-white",
  swiggy: "bg-orange-500 text-white",
  flipkart: "bg-yellow-400 text-blue-950",
  atlassian: "bg-blue-700 text-white",
  meta: "bg-indigo-600 text-white",
  facebook: "bg-blue-600 text-white",
  apple: "bg-slate-900 text-white",
  netflix: "bg-red-600 text-white",
  uber: "bg-zinc-900 text-white",
  razorpay: "bg-blue-800 text-white",
  zomato: "bg-rose-600 text-white",
  cred: "bg-neutral-900 text-white",
  phonepe: "bg-purple-700 text-white",
  paytm: "bg-cyan-500 text-white",
  adobe: "bg-red-600 text-white",
  salesforce: "bg-sky-500 text-white",
  oracle: "bg-red-700 text-white",
  ibm: "bg-blue-900 text-white",
  infosys: "bg-sky-700 text-white",
  tcs: "bg-indigo-800 text-white",
  wipro: "bg-violet-700 text-white",
  accenture: "bg-purple-600 text-white",
};

const FALLBACK_PALETTE = [
  "bg-indigo-600 text-white",
  "bg-emerald-600 text-white",
  "bg-violet-600 text-white",
  "bg-rose-600 text-white",
  "bg-amber-600 text-white",
  "bg-cyan-600 text-white",
  "bg-fuchsia-600 text-white",
  "bg-teal-600 text-white",
  "bg-sky-600 text-white",
  "bg-orange-600 text-white",
];

function getCompanyDomain(companyName: string): string {
  const normalized = companyName.trim().toLowerCase();
  for (const [brand, domain] of Object.entries(COMPANY_DOMAINS)) {
    if (normalized.includes(brand)) {
      return domain;
    }
  }
  const slug = normalized.replace(/[^a-z0-9]/g, "");
  return slug ? `${slug}.com` : "";
}

function getCompanyColorClass(companyName: string): string {
  const normalized = companyName.trim().toLowerCase();
  for (const [brand, colorClass] of Object.entries(BRAND_COLORS)) {
    if (normalized.includes(brand)) {
      return colorClass;
    }
  }

  let hash = 0;
  for (let i = 0; i < normalized.length; i++) {
    hash = (hash * 31 + normalized.charCodeAt(i)) >>> 0;
  }
  return FALLBACK_PALETTE[hash % FALLBACK_PALETTE.length];
}

interface CompanyBadgeProps {
  companyName?: string;
  size?: "sm" | "md" | "lg";
  isSelected?: boolean;
  className?: string;
}

const SIZE_CLASSES: Record<"sm" | "md" | "lg", string> = {
  sm: "w-7 h-7 text-xs font-bold",
  md: "w-10 h-10 text-sm font-extrabold",
  lg: "w-11 h-11 text-sm font-extrabold",
};

const IMG_PADDING: Record<"sm" | "md" | "lg", string> = {
  sm: "p-1",
  md: "p-1.5",
  lg: "p-1.5",
};

export function CompanyBadge({
  companyName = "C",
  size = "md",
  isSelected = false,
  className,
}: CompanyBadgeProps) {
  const [imgFailed, setImgFailed] = useState(false);
  const trimmed = companyName.trim() || "C";
  const initial = trimmed.charAt(0).toUpperCase();
  const domain = getCompanyDomain(trimmed);
  const logoUrl = domain
    ? `https://www.google.com/s2/favicons?domain=${encodeURIComponent(domain)}&sz=128`
    : "";

  if (logoUrl && !imgFailed) {
    return (
      <div
        className={cn(
          "rounded-full bg-white border border-slate-200 flex items-center justify-center shrink-0 overflow-hidden",
          SIZE_CLASSES[size],
          isSelected && "ring-2 ring-white/80",
          className
        )}
        aria-hidden="true"
      >
        <img
          src={logoUrl}
          alt={trimmed}
          className="w-full h-full object-cover"
          loading="lazy"
          onError={() => setImgFailed(true)}
        />
      </div>
    );
  }

  const colorClass = getCompanyColorClass(trimmed);

  return (
    <div
      className={cn(
        "rounded-full flex items-center justify-center shrink-0 transition-colors",
        SIZE_CLASSES[size],
        colorClass,
        isSelected && "ring-2 ring-white/80",
        className
      )}
      aria-hidden="true"
    >
      {initial}
    </div>
  );
}
