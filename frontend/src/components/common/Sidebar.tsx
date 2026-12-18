"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Compass,
  Building2,
  FileText,
  SlidersHorizontal,
  Kanban,
  TrendingUp,
  BrainCircuit,
  MessageSquare,
  Award,
  CreditCard,
  Shield,
  Sparkles,
  UserCircle,
  Settings,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useUIStore } from "@/stores/ui-store";
import { useUserStore } from "@/stores/user-store";

function svgProps(isActive: boolean) {
  return {
    viewBox: "0 0 24 24",
    stroke: "#1E293B",
    strokeWidth: 1.75,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
    className: cn(
      "w-5 h-5 shrink-0 transition-all duration-250 ease-in-out group-hover:scale-105 group-hover:fill-[#3B82F6]",
      isActive ? "fill-[#3B82F6] scale-105" : "fill-transparent"
    ),
    "aria-hidden": true as const,
  };
}

function ExploreBriefcaseIcon({ className }: { className?: string }) {
  const isActive = Boolean(className?.includes("text-brand-indigo"));
  return (
    <svg {...svgProps(isActive)}>
      <path d="M9 6V4.5A1.5 1.5 0 0 1 10.5 3h3A1.5 1.5 0 0 1 15 4.5V6" fill="none" />
      <rect x="3" y="6" width="18" height="14" rx="2.5" />
      <path d="M3 11h18" fill="none" />
      <circle cx="17" cy="15.5" r="3" />
      <path d="M19.2 17.7 21.5 20" fill="none" />
    </svg>
  );
}

function TrackerIcon({ className }: { className?: string }) {
  const isActive = Boolean(className?.includes("text-brand-indigo"));
  return (
    <svg {...svgProps(isActive)}>
      <rect x="3" y="4" width="18" height="13" rx="2" />
      <path d="M2 20h20" fill="none" />
      <path d="M7 13l3-3 3 2 4-4" fill="none" />
    </svg>
  );
}

function ReferralIcon({ className }: { className?: string }) {
  const isActive = Boolean(className?.includes("text-brand-indigo"));
  return (
    <svg {...svgProps(isActive)}>
      <circle cx="9" cy="8" r="3.5" />
      <path d="M3 19c0-3 2.7-5 6-5s6 2 6 5" />
      <path d="M16 11l3-3m0 0h-2.5m2.5 0v2.5" fill="none" />
    </svg>
  );
}

function ResumeIcon({ className }: { className?: string }) {
  const isActive = Boolean(className?.includes("text-brand-indigo"));
  return (
    <svg {...svgProps(isActive)}>
      <path d="M6 3h9l4 4v14H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z" />
      <path d="M8 11h8M8 15h6" fill="none" />
    </svg>
  );
}

function CustomizerIcon({ className }: { className?: string }) {
  const isActive = Boolean(className?.includes("text-brand-indigo"));
  return (
    <svg {...svgProps(isActive)}>
      <circle cx="12" cy="12" r="3.5" />
      <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.604.852.997 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
    </svg>
  );
}

function AgentIcon({ className }: { className?: string }) {
  const isActive = Boolean(className?.includes("text-brand-indigo"));
  return (
    <svg {...svgProps(isActive)}>
      <rect x="4" y="6" width="16" height="12" rx="4" />
      <path d="M12 3v3" fill="none" />
      <circle cx="9.5" cy="12" r="1" fill="#1E293B" />
      <circle cx="14.5" cy="12" r="1" fill="#1E293B" />
    </svg>
  );
}

function InterviewIcon({ className }: { className?: string }) {
  const isActive = Boolean(className?.includes("text-brand-indigo"));
  return (
    <svg {...svgProps(isActive)}>
      <path d="M4 5h16a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H9l-5 4v-4H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z" />
      <path d="M8 10h8M8 13h5" fill="none" />
    </svg>
  );
}

function AssessmentIcon({ className }: { className?: string }) {
  const isActive = Boolean(className?.includes("text-brand-indigo"));
  return (
    <svg {...svgProps(isActive)}>
      <rect x="5" y="4" width="14" height="17" rx="2" />
      <path d="M9 4V2h6v2" fill="none" />
      <path d="M9 11l2 2 4-4" fill="none" />
      <path d="M9 16h6" fill="none" />
    </svg>
  );
}

function ProfileIcon({ className }: { className?: string }) {
  const isActive = Boolean(className?.includes("text-brand-indigo"));
  return (
    <svg {...svgProps(isActive)}>
      <circle cx="12" cy="8" r="4" />
      <path d="M4 20c0-3.5 3.6-6 8-6s8 2.5 8 6" />
    </svg>
  );
}

function BillingIcon({ className }: { className?: string }) {
  const isActive = Boolean(className?.includes("text-brand-indigo"));
  return (
    <svg {...svgProps(isActive)}>
      <rect x="4" y="3" width="16" height="18" rx="2" />
      <path d="M8 8h8M8 12h8M8 16h5" fill="none" />
    </svg>
  );
}

function AdminIcon({ className }: { className?: string }) {
  const isActive = Boolean(className?.includes("text-brand-indigo"));
  return (
    <svg {...svgProps(isActive)}>
      <path d="M12 3l7 3v5c0 4.5-3 8.2-7 10-4-1.8-7-5.5-7-10V6l7-3z" />
    </svg>
  );
}

const NAV_GROUPS = [
  {
    label: "Discover & Apply",
    items: [
      { href: "/explore", label: "Jobs", icon: ExploreBriefcaseIcon },
      { href: "/tracker", label: "Tracker", icon: TrackerIcon },
      { href: "/agent", label: "Referral", icon: ReferralIcon },
    ],
  },
  {
    label: "AI Career Studio",
    items: [
      { href: "/resumes", label: "Resume", icon: ResumeIcon },
      { href: "/customizer", label: "2-Panel Customizer", icon: CustomizerIcon },
      { href: "/coaching", label: "Agent", icon: AgentIcon },
      { href: "/mock-interview", label: "Interviews", icon: InterviewIcon },
      { href: "/assessments", label: "Assessment", icon: AssessmentIcon },
    ],
  },
  {
    label: "Account & System",
    items: [
      { href: "/profile", label: "Profile", icon: ProfileIcon },
      { href: "/billing", label: "Billing & Credits", icon: BillingIcon },
      { href: "/admin", label: "Admin Governance", icon: AdminIcon },
    ],
  },
];

export function Sidebar() {
  const pathname = usePathname();
  const isSidebarOpen = useUIStore((s) => s.isSidebarOpen);
  const setSidebarOpen = useUIStore((s) => s.setSidebarOpen);
  const credits = useUserStore((s) => s.credits);

  const navContent = (
    <div className="flex flex-col h-full">
      <nav className="flex-1 p-4 pb-28 space-y-6 overflow-y-auto">
        {NAV_GROUPS.map((group) => (
          <div key={group.label} className="space-y-1">
            <p className="px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-2">
              {group.label}
            </p>
            {group.items.map((item) => {
              const Icon = item.icon;
              const isActive =
                pathname === item.href || pathname?.startsWith(item.href + "/");
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={() => {
                    if (typeof window !== "undefined" && window.innerWidth < 1024) {
                      setSidebarOpen(false);
                    }
                  }}
                  className={cn(
                    "group flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-all duration-150",
                    isActive
                      ? "bg-indigo-50/90 text-brand-indigo font-semibold shadow-2xs ring-1 ring-indigo-100"
                      : "text-slate-600 hover:bg-slate-50 hover:text-brand-slate"
                  )}
                >
                  <Icon
                    className={cn(
                      "w-4 h-4 shrink-0 transition-colors",
                      isActive
                        ? "text-brand-indigo"
                        : "text-slate-400 group-hover:text-slate-600"
                    )}
                  />
                  <span className="truncate">{item.label}</span>
                </Link>
              );
            })}
          </div>
        ))}
      </nav>

      <div className="p-4 border-t border-slate-100">
        <Link
          href="/billing"
          className="block p-3.5 rounded-xl bg-gradient-to-br from-slate-900 to-indigo-950 text-white hover:shadow-md transition-shadow"
        >
          <div className="flex items-center justify-between text-xs font-semibold">
            <span className="inline-flex items-center gap-1.5 text-indigo-200">
              <Sparkles className="w-3.5 h-3.5 text-amber-400" />
              AI Credits
            </span>
            <span className="tabular-nums text-amber-300 font-bold">
              {credits.balance} left
            </span>
          </div>
          <p className="text-[11px] text-slate-300 mt-1.5 leading-relaxed">
            Tailor resumes &amp; run mock interviews. Manage plan &rarr;
          </p>
        </Link>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop Sticky Sidebar */}
      <aside className="hidden lg:flex w-64 shrink-0 border-r border-slate-200/80 bg-white flex-col sticky top-16 h-[calc(100vh-4rem)]">
        {navContent}
      </aside>

      {/* Mobile Drawer Overlay */}
      {isSidebarOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-slate-900/40 backdrop-blur-xs"
            onClick={() => setSidebarOpen(false)}
          />
          <aside className="relative w-72 max-w-[85vw] bg-white h-full border-r border-slate-200 shadow-2xl z-10 flex flex-col">
            {navContent}
          </aside>
        </div>
      )}
    </>
  );
}
