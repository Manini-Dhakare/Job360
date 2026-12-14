"use client";

import React, { useMemo, useState } from "react";
import {
  Check,
  MessageSquare,
  Pencil,
  Plus,
  Search,
  Trash2,
  X,
} from "lucide-react";

export interface CoachingSessionSummary {
  session_id: string;
  title: string;
  topic: string;
  message_count: number;
  updated_at: string | null;
}

interface ChatHistorySidebarProps {
  sessions: CoachingSessionSummary[];
  activeSessionId: string | null;
  loading: boolean;
  isOpen: boolean;
  onCloseMobile: () => void;
  onNewChat: () => void;
  onSelectSession: (sessionId: string) => void;
  onRenameSession: (sessionId: string, newTitle: string) => Promise<void>;
  onDeleteSession: (sessionId: string) => Promise<void>;
}

type DateGroup = "Today" | "Yesterday" | "Previous 7 Days" | "Older";

function getDateGroup(iso: string | null): DateGroup {
  if (!iso) return "Older";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return "Older";

  const now = new Date();
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const startOfItem = new Date(dt.getFullYear(), dt.getMonth(), dt.getDate());
  const diffDays = Math.round(
    (startOfToday.getTime() - startOfItem.getTime()) / (1000 * 60 * 60 * 24)
  );

  if (diffDays <= 0) return "Today";
  if (diffDays === 1) return "Yesterday";
  if (diffDays <= 7) return "Previous 7 Days";
  return "Older";
}

export function ChatHistorySidebar({
  sessions,
  activeSessionId,
  loading,
  isOpen,
  onCloseMobile,
  onNewChat,
  onSelectSession,
  onRenameSession,
  onDeleteSession,
}: ChatHistorySidebarProps) {
  const [search, setSearch] = useState("");
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);

  const groupedSessions = useMemo(() => {
    const q = search.trim().toLowerCase();
    const filtered = q
      ? sessions.filter((s) => s.title.toLowerCase().includes(q))
      : sessions;

    const buckets: Record<DateGroup, CoachingSessionSummary[]> = {
      Today: [],
      Yesterday: [],
      "Previous 7 Days": [],
      Older: [],
    };
    for (const s of filtered) {
      buckets[getDateGroup(s.updated_at)].push(s);
    }
    return buckets;
  }, [sessions, search]);

  const startRename = (s: CoachingSessionSummary) => {
    setRenamingId(s.session_id);
    setRenameValue(s.title);
  };

  const commitRename = async (sessionId: string) => {
    const trimmed = renameValue.trim();
    if (!trimmed) {
      setRenamingId(null);
      return;
    }
    setBusyId(sessionId);
    try {
      await onRenameSession(sessionId, trimmed);
    } finally {
      setBusyId(null);
      setRenamingId(null);
    }
  };

  const handleDelete = async (sessionId: string) => {
    setBusyId(sessionId);
    try {
      await onDeleteSession(sessionId);
    } finally {
      setBusyId(null);
    }
  };

  if (!isOpen) return null;

  const groupOrder: DateGroup[] = [
    "Today",
    "Yesterday",
    "Previous 7 Days",
    "Older",
  ];
  const hasAny = groupOrder.some((g) => groupedSessions[g].length > 0);

  return (
    <>
      <div
        className="fixed inset-0 bg-slate-900/30 z-20 lg:hidden"
        onClick={onCloseMobile}
      />
      <aside className="absolute lg:static inset-y-0 left-0 z-30 w-72 shrink-0 bg-slate-50/95 lg:bg-slate-50/70 border-r border-slate-200/80 flex flex-col">
        <div className="p-3 border-b border-slate-200/70 space-y-2.5 bg-white/80">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => {
                onNewChat();
                onCloseMobile();
              }}
              className="flex-1 flex items-center justify-center gap-2 px-3 py-2 rounded-xl bg-brand-indigo text-white text-xs font-semibold hover:bg-indigo-700 transition cursor-pointer shadow-xs"
            >
              <Plus className="w-3.5 h-3.5" />
              New Chat
            </button>
            <button
              type="button"
              onClick={onCloseMobile}
              className="lg:hidden p-2 rounded-xl border border-slate-200 text-slate-500 hover:bg-slate-100 cursor-pointer"
              aria-label="Close chat history"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search chats..."
              className="w-full pl-8 pr-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs text-brand-slate focus:outline-none focus:ring-2 focus:ring-brand-indigo/25"
            />
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-2.5 space-y-4">
          {loading ? (
            <div className="px-2 py-4 text-xs text-brand-muted">
              Loading chat history...
            </div>
          ) : !hasAny ? (
            <div className="px-2 py-6 text-center text-xs text-brand-muted">
              {search.trim()
                ? "No matching chats found."
                : "Your past career chats will appear here."}
            </div>
          ) : (
            groupOrder.map((group) => {
              const items = groupedSessions[group];
              if (items.length === 0) return null;
              return (
                <div key={group} className="space-y-1">
                  <p className="px-2.5 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                    {group}
                  </p>
                  {items.map((s) => {
                    const isActive = s.session_id === activeSessionId;
                    const isRenaming = renamingId === s.session_id;
                    const isBusy = busyId === s.session_id;
                    return (
                      <div
                        key={s.session_id}
                        className={`group flex items-center gap-1.5 px-2.5 py-2 rounded-xl text-xs transition ${
                          isActive
                            ? "bg-indigo-50 text-brand-indigo font-semibold border border-indigo-200/70"
                            : "text-brand-slate hover:bg-white hover:shadow-2xs border border-transparent"
                        }`}
                      >
                        <MessageSquare className="w-3.5 h-3.5 shrink-0 opacity-70" />
                        {isRenaming ? (
                          <div className="flex-1 flex items-center gap-1 min-w-0">
                            <input
                              type="text"
                              autoFocus
                              value={renameValue}
                              onChange={(e) => setRenameValue(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === "Enter") {
                                  e.preventDefault();
                                  commitRename(s.session_id);
                                } else if (e.key === "Escape") {
                                  setRenamingId(null);
                                }
                              }}
                              className="flex-1 min-w-0 px-1.5 py-0.5 rounded border border-brand-indigo bg-white text-xs text-slate-900 focus:outline-none"
                            />
                            <button
                              type="button"
                              disabled={isBusy}
                              onClick={() => commitRename(s.session_id)}
                              className="p-1 text-emerald-600 hover:bg-emerald-50 rounded cursor-pointer"
                              title="Save title"
                            >
                              <Check className="w-3 h-3" />
                            </button>
                            <button
                              type="button"
                              onClick={() => setRenamingId(null)}
                              className="p-1 text-slate-400 hover:bg-slate-100 rounded cursor-pointer"
                              title="Cancel"
                            >
                              <X className="w-3 h-3" />
                            </button>
                          </div>
                        ) : (
                          <>
                            <button
                              type="button"
                              onClick={() => {
                                onSelectSession(s.session_id);
                                onCloseMobile();
                              }}
                              className="flex-1 text-left truncate cursor-pointer"
                              title={s.title}
                            >
                              {s.title}
                            </button>
                            <div className="flex items-center gap-0.5 opacity-0 group-hover:opacity-100 focus-within:opacity-100 transition shrink-0">
                              <button
                                type="button"
                                disabled={isBusy}
                                onClick={(e) => {
                                  e.stopPropagation();
                                  startRename(s);
                                }}
                                className="p-1 rounded hover:bg-slate-200/70 text-slate-500 hover:text-brand-indigo cursor-pointer"
                                title="Rename chat"
                              >
                                <Pencil className="w-3 h-3" />
                              </button>
                              <button
                                type="button"
                                disabled={isBusy}
                                onClick={(e) => {
                                  e.stopPropagation();
                                  handleDelete(s.session_id);
                                }}
                                className="p-1 rounded hover:bg-rose-50 text-slate-500 hover:text-rose-600 cursor-pointer"
                                title="Delete chat"
                              >
                                <Trash2 className="w-3 h-3" />
                              </button>
                            </div>
                          </>
                        )}
                      </div>
                    );
                  })}
                </div>
              );
            })
          )}
        </div>
      </aside>
    </>
  );
}
