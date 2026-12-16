"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Briefcase,
  Building2,
  CreditCard,
  FileCheck2,
  IndianRupee,
  LayoutDashboard,
  Lock,
  LogOut,
  Menu,
  RefreshCw,
  Search,
  ShieldCheck,
  TrendingUp,
  Users,
  X,
} from "lucide-react";
import { apiClient } from "@/lib/api-client";

interface AdminUser {
  user_id: string;
  email: string;
  role: string;
}

const NAV_GROUPS = [
  {
    group: "OVERVIEW",
    items: [
      { href: "/admin", label: "Dashboard", icon: LayoutDashboard, exact: true },
      { href: "/admin/revenue", label: "Revenue", icon: TrendingUp, exact: false },
    ],
  },
  {
    group: "GOVERNANCE",
    items: [
      { href: "/admin/students", label: "Candidates", icon: Users, exact: false },
      { href: "/admin/companies", label: "Companies", icon: Building2, exact: false },
      { href: "/admin/subscriptions", label: "Subscriptions", icon: CreditCard, exact: false },
    ],
  },
  {
    group: "PLATFORM",
    items: [
      { href: "/admin/jobs", label: "Job Fetcher", icon: Briefcase, exact: false },
      { href: "/admin/sync", label: "LWD Sync", icon: RefreshCw, exact: false },
    ],
  },
  {
    group: "FINANCE",
    items: [{ href: "/admin/revenue?tab=payments", label: "Billing & Coupons", icon: IndianRupee, exact: false }],
  },
  {
    group: "SECURITY",
    items: [
      { href: "/admin/settings", label: "RBAC Access", icon: Lock, exact: true },
      { href: "/admin/settings#audit", label: "Audit Logs", icon: FileCheck2, exact: false, dot: true },
    ],
  },
];

export function AdminShell({
  title,
  subtitle,
  actions,
  children,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [admin, setAdmin] = useState<AdminUser | null>(null);
  const [checking, setChecking] = useState(true);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [quickSearch, setQuickSearch] = useState("");

  useEffect(() => {
    let active = true;
    apiClient
      .get("/admin/me")
      .then((res) => {
        if (active) {
          setAdmin(res.data?.data || null);
          setChecking(false);
        }
      })
      .catch(() => {
        if (active) {
          router.replace("/admin/login");
        }
      });
    return () => {
      active = false;
    };
  }, [router]);

  const handleLogout = async () => {
    try {
      await apiClient.post("/admin/logout");
    } catch {
      // ignore
    }
    localStorage.removeItem("job360_access_token");
    router.replace("/admin/login");
  };

  if (checking) {
    return (
      <div className="min-h-screen bg-[#0b0f19] flex items-center justify-center text-slate-300 text-sm">
        <div className="flex items-center gap-3">
          <ShieldCheck className="w-5 h-5 text-blue-400 animate-pulse" />
          <span>Verifying Master Control Plane session...</span>
        </div>
      </div>
    );
  }

  const SidebarContent = (
    <div className="flex h-full flex-col justify-between bg-[#0b0f19] text-slate-300 px-3.5 py-4 border-r border-white/5">
      <div className="space-y-4">
        {/* Brand Emblem */}
        <div className="flex items-center justify-between px-1">
          <Link href="/admin" className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-blue-600 to-indigo-600 flex items-center justify-center text-white font-extrabold text-xs shadow-md shadow-blue-600/30">
              L×J
            </div>
            <div>
              <div className="text-xs font-extrabold tracking-wide text-white">
                LWD × JOB360
              </div>
              <div className="text-[10px] text-slate-400">Master Control Plane</div>
            </div>
          </Link>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            className="lg:hidden text-slate-400 hover:text-white"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Sidebar Quick Search */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (quickSearch.trim()) {
              router.push(`/admin/students`);
            }
          }}
          className="relative"
        >
          <Search className="w-3.5 h-3.5 text-slate-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
          <input
            value={quickSearch}
            onChange={(e) => setQuickSearch(e.target.value)}
            placeholder="Search..."
            className="w-full rounded-lg border border-white/10 bg-white/5 pl-8 pr-8 py-1.5 text-xs text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none"
          />
          <span className="absolute right-2 top-1/2 -translate-y-1/2 text-[10px] text-slate-500 font-mono">
            ⌘K
          </span>
        </form>

        {/* Grouped Navigation */}
        <nav className="space-y-3.5">
          {NAV_GROUPS.map((grp) => (
            <div key={grp.group}>
              <div className="px-2.5 mb-1 text-[10px] font-bold tracking-wider text-slate-500 uppercase">
                {grp.group}
              </div>
              <div className="space-y-0.5">
                {grp.items.map((item) => {
                  const Icon = item.icon;
                  const cleanHref = item.href.split("?")[0].split("#")[0];
                  const isActive = item.exact
                    ? pathname === cleanHref
                    : pathname === cleanHref && !item.href.includes("?");
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      onClick={() => setMobileOpen(false)}
                      className={`flex items-center justify-between rounded-lg px-2.5 py-2 text-xs font-medium transition ${
                        isActive
                          ? "bg-blue-600/20 text-white border border-blue-500/30 font-semibold"
                          : "text-slate-400 hover:bg-white/5 hover:text-slate-100"
                      }`}
                    >
                      <span className="flex items-center gap-2.5">
                        <Icon
                          className={`w-3.5 h-3.5 ${
                            isActive ? "text-blue-400" : "text-slate-500"
                          }`}
                        />
                        <span>{item.label}</span>
                      </span>
                      {"dot" in item && item.dot && (
                        <span className="inline-flex items-center gap-1 text-[10px] text-emerald-400 font-semibold">
                          <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                          Live
                        </span>
                      )}
                    </Link>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>
      </div>

      {/* Bottom Master Admin Card */}
      <div className="pt-3 border-t border-white/10 space-y-2.5">
        <div className="flex items-center gap-2.5 px-1">
          <div className="w-8 h-8 rounded-full bg-slate-800 border border-white/10 flex items-center justify-center text-[11px] font-bold text-white shrink-0">
            ML
          </div>
          <div className="min-w-0">
            <div className="text-xs font-bold text-white truncate">Master Admin</div>
            <div className="text-[10px] text-slate-400 truncate">
              {admin?.email || "master@job360.in"}
            </div>
          </div>
        </div>
        <button
          type="button"
          onClick={handleLogout}
          className="w-full flex items-center justify-center gap-1.5 rounded-lg border border-white/10 bg-white/5 hover:bg-rose-500/20 px-2.5 py-1.5 text-[11px] font-semibold text-slate-300 hover:text-white transition cursor-pointer"
        >
          <LogOut className="w-3.5 h-3.5" />
          Sign Out
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#f4f6f9] flex">
      <aside className="hidden lg:block w-56 shrink-0 sticky top-0 h-screen">
        {SidebarContent}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="w-60 h-full shadow-2xl">{SidebarContent}</div>
          <div className="flex-1 bg-slate-950/60" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      <div className="flex-1 min-w-0 p-4 sm:p-6">
        <div className="max-w-7xl mx-auto space-y-4">
          <header className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <button
                type="button"
                onClick={() => setMobileOpen(true)}
                className="lg:hidden rounded-lg border border-slate-200 bg-white p-1.5 text-slate-600 hover:bg-slate-100"
                aria-label="Open menu"
              >
                <Menu className="w-4 h-4" />
              </button>
              <div>
                <h1 className="text-xl font-extrabold text-slate-900 tracking-tight">
                  {title}
                </h1>
                {subtitle && <p className="text-xs text-slate-500">{subtitle}</p>}
              </div>
            </div>
            {actions && <div className="flex items-center gap-2 flex-wrap">{actions}</div>}
          </header>

          <main>{children}</main>
        </div>
      </div>
    </div>
  );
}
