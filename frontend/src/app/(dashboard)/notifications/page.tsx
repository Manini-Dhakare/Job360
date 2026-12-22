"use client";

import React, { useState } from "react";
import { Bell, BellRing, Check, ExternalLink, Play, Trash2 } from "lucide-react";
import { apiClient } from "@/lib/api-client";
import { useUIStore } from "@/stores/ui-store";
import { PageHeader } from "@/components/ui/Feedback";
import { Badge, Card } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";

export default function NotificationsPage() {
  const notifications = useUIStore((s) => s.notifications);
  const addNotification = useUIStore((s) => s.addNotification);
  const markAllNotificationsRead = useUIStore((s) => s.markAllNotificationsRead);
  const clearNotifications = useUIStore((s) => s.clearNotifications);

  const [scanning, setScanning] = useState(false);
  const [browserPerm, setBrowserPerm] = useState<string>(() =>
    typeof window !== "undefined" && "Notification" in window
      ? Notification.permission
      : "unsupported"
  );

  const requestBrowserPermission = async () => {
    if (typeof window === "undefined" || !("Notification" in window)) return;
    const perm = await Notification.requestPermission();
    setBrowserPerm(perm);
  };

  const handleCheckMatches = async () => {
    setScanning(true);
    if (
      typeof window !== "undefined" &&
      "Notification" in window &&
      Notification.permission === "default"
    ) {
      const perm = await Notification.requestPermission();
      setBrowserPerm(perm);
    }
    try {
      const res = await apiClient.post("/agent/run-now", { notify_in_app: true });
      const notif = res.data?.data?.match_notification;
      if (notif) {
        addNotification({
          title: notif.title,
          message: notif.message,
          contactPhone: notif.contact_phone,
          sourceUrl: notif.source_url,
          jobs: notif.jobs || [],
        });
        if (
          typeof window !== "undefined" &&
          "Notification" in window &&
          Notification.permission === "granted"
        ) {
          new Notification(notif.title, { body: notif.message });
        }
      }
    } finally {
      setScanning(false);
    }
  };

  const unreadCount = notifications.filter((n) => !n.read).length;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Notifications"
        badge={
          unreadCount > 0 ? (
            <Badge variant="indigo">{unreadCount} Unread</Badge>
          ) : (
            <Badge variant="slate">All Caught Up</Badge>
          )
        }
        description="View your perfect job match alerts and manage browser notifications."
      />

      <Card className="p-5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-indigo-50 text-brand-indigo flex items-center justify-center">
            <BellRing className="w-5 h-5" />
          </div>
          <div>
            <p className="text-sm font-bold text-brand-slate">
              Perfect Job Match Alerts
            </p>
            <p className="text-xs text-brand-muted">
              Browser notifications:{" "}
              <span className="font-semibold text-brand-slate capitalize">
                {browserPerm}
              </span>
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {browserPerm === "default" && (
            <Button variant="outline" onClick={requestBrowserPermission}>
              <Bell className="w-4 h-4" />
              Enable Browser Alerts
            </Button>
          )}
          <Button onClick={handleCheckMatches} loading={scanning}>
            <Play className={`w-4 h-4 ${scanning ? "hidden" : ""}`} />
            {scanning ? "Checking Matches..." : "Check Perfect Matches Now"}
          </Button>
        </div>
      </Card>

      <Card className="overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-100 flex items-center justify-between">
          <span className="text-xs font-bold uppercase tracking-wider text-brand-slate">
            Recent Alerts ({notifications.length})
          </span>
          {notifications.length > 0 && (
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={markAllNotificationsRead}
                className="text-xs font-semibold text-brand-indigo hover:underline inline-flex items-center gap-1 cursor-pointer"
              >
                <Check className="w-3.5 h-3.5" /> Mark all read
              </button>
              <button
                type="button"
                onClick={clearNotifications}
                className="text-xs font-semibold text-slate-400 hover:text-rose-600 inline-flex items-center gap-1 cursor-pointer"
              >
                <Trash2 className="w-3.5 h-3.5" /> Clear
              </button>
            </div>
          )}
        </div>

        {notifications.length === 0 ? (
          <div className="p-10 text-center space-y-2">
            <Bell className="w-8 h-8 text-slate-300 mx-auto" />
            <p className="text-sm font-semibold text-brand-slate">
              No notifications yet
            </p>
            <p className="text-xs text-brand-muted max-w-md mx-auto">
              Click &ldquo;Check Perfect Matches Now&rdquo; above or run the Job-Hunter Agent to receive instant match alerts here.
            </p>
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {notifications.map((item) => (
              <div
                key={item.id}
                className={`p-4 flex items-start justify-between gap-4 ${
                  item.read ? "bg-white" : "bg-indigo-50/40"
                }`}
              >
                <div className="space-y-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-bold text-brand-slate">
                      {item.title}
                    </span>
                    {!item.read && (
                      <span className="w-2 h-2 rounded-full bg-brand-indigo" />
                    )}
                  </div>
                  <p className="text-xs text-slate-600 leading-relaxed">
                    {item.message}
                  </p>
                  <p className="text-[11px] text-slate-400">
                    {new Date(item.createdAt).toLocaleString()}
                  </p>
                  {item.jobs && item.jobs.length > 0 && (
                    <div className="pt-2 space-y-1.5">
                      {item.jobs.map((job) => (
                        <div key={`${item.id}-${job.title}`} className="flex items-center justify-between gap-2">
                          <span className="text-[11px] text-slate-600 truncate">
                            {job.title} · {job.company_name}
                          </span>
                          {job.source_url && (
                            <a
                              href={job.source_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="shrink-0 text-[11px] font-bold text-emerald-700 hover:underline"
                            >
                              Apply Now
                            </a>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
                {item.sourceUrl && (
                  <a
                    href={item.sourceUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700 transition shrink-0"
                  >
                    Apply Now <ExternalLink className="w-3.5 h-3.5" />
                  </a>
                )}
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
