"use client";

import React, { useEffect, useState } from "react";
import { RefreshCw, ShieldCheck } from "lucide-react";
import { AdminShell } from "@/components/admin/AdminShell";
import { apiClient } from "@/lib/api-client";

interface SyncLogItem {
  sync_id: string;
  mode: string;
  trigger_type: string;
  status: string;
  fetched_count: number;
  created_count: number;
  updated_count: number;
  duration_ms: number;
  created_at: string | null;
}

export default function AdminSyncPage() {
  const [logs, setLogs] = useState<SyncLogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);

  const loadLogs = async (showLoading = true) => {
    if (showLoading) setLoading(true);
    try {
      const res = await apiClient.get("/admin/sync/logs");
      setLogs(res.data?.data?.items || []);
    } catch {
      setLogs([]);
    } finally {
      if (showLoading) setLoading(false);
    }
  };

  useEffect(() => {
    loadLogs(true);
  }, []);

  const handleTriggerSync = async () => {
    setSyncing(true);
    try {
      await apiClient.post("/admin/sync/trigger");
      await loadLogs(false);
    } finally {
      setSyncing(false);
    }
  };

  return (
    <AdminShell
      title="LWD ↔ Job360 Sync & Webhooks"
      subtitle="Server-to-server candidate bridge, 6-hour scheduler & HMAC-SHA256 webhooks"
      actions={
        <button
          type="button"
          disabled={syncing}
          onClick={handleTriggerSync}
          className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 px-3.5 py-2 text-xs font-semibold text-white shadow-sm cursor-pointer"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${syncing ? "animate-spin" : ""}`} />
          {syncing ? "Syncing..." : "Trigger Live Sync"}
        </button>
      }
    >
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-4">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-bold text-slate-900">Bridge Diagnostics</h2>
            <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-[10px] font-bold text-emerald-700">
              Healthy
            </span>
          </div>
          <div className="space-y-2 text-xs text-slate-600">
            <div className="flex justify-between border-b border-slate-100 pb-1.5">
              <span>Pipeline</span>
              <strong className="text-slate-900">Job360 ↔ LWD Portal</strong>
            </div>
            <div className="flex justify-between border-b border-slate-100 pb-1.5">
              <span>Auto-Sync Schedule</span>
              <strong className="text-slate-900">Every 6 hours (Cron)</strong>
            </div>
            <div className="flex justify-between">
              <span>Deduplication Key</span>
              <strong className="text-slate-900">Lowercase Email (job360 → hybrid)</strong>
            </div>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
              <ShieldCheck className="w-4 h-4 text-emerald-600" />
              Real-Time Webhook Endpoint
            </h2>
            <span className="rounded-full bg-blue-50 px-2.5 py-0.5 text-[10px] font-bold text-blue-700">
              HMAC-SHA256
            </span>
          </div>
          <div className="space-y-2 text-xs text-slate-600">
            <div className="flex justify-between border-b border-slate-100 pb-1.5">
              <span>Signature Header</span>
              <code className="text-[11px]">x-job360-signature</code>
            </div>
            <div className="flex justify-between border-b border-slate-100 pb-1.5">
              <span>Supported Events</span>
              <strong className="text-slate-900">created • updated • opted_out</strong>
            </div>
            <div className="flex justify-between">
              <span>Opt-Out Rule</span>
              <strong className="text-emerald-700">Preserves optedOutAt on sync</strong>
            </div>
          </div>
        </div>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="text-sm font-bold text-slate-900 mb-3">Recent Sync Activity Logs</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 text-[11px]">
                <th className="px-3 py-2 font-bold">Timestamp</th>
                <th className="px-3 py-2 font-bold">Mode</th>
                <th className="px-3 py-2 font-bold">Trigger</th>
                <th className="px-3 py-2 font-bold">Status</th>
                <th className="px-3 py-2 font-bold">Fetched</th>
                <th className="px-3 py-2 font-bold">Updated</th>
                <th className="px-3 py-2 font-bold">Duration</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={7} className="px-3 py-6 text-center text-slate-400">
                    Loading sync logs...
                  </td>
                </tr>
              ) : logs.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-3 py-6 text-center text-slate-400">
                    No sync runs recorded yet. Click &quot;Trigger Live Sync&quot; to run one.
                  </td>
                </tr>
              ) : (
                logs.map((log) => (
                  <tr key={log.sync_id}>
                    <td className="px-3 py-2 text-slate-600">
                      {log.created_at ? new Date(log.created_at).toLocaleString("en-IN") : "—"}
                    </td>
                    <td className="px-3 py-2 font-semibold">{log.mode}</td>
                    <td className="px-3 py-2">{log.trigger_type}</td>
                    <td className="px-3 py-2">
                      <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-bold text-emerald-700">
                        {log.status}
                      </span>
                    </td>
                    <td className="px-3 py-2 font-bold">{log.fetched_count}</td>
                    <td className="px-3 py-2 text-blue-700 font-semibold">+{log.updated_count}</td>
                    <td className="px-3 py-2 text-slate-500">{log.duration_ms} ms</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </AdminShell>
  );
}
