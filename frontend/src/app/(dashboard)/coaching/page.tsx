"use client";

import React, { Suspense, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  Check,
  Copy,
  FileAudio,
  FileText,
  Image as ImageIcon,
  Loader2,
  PanelLeft,
  Pencil,
  Plus,
  RefreshCw,
  Send,
  ShieldCheck,
  Sparkles,
  UploadCloud,
  X,
} from "lucide-react";
import { apiClient } from "@/lib/api-client";
import { PageHeader, Skeleton } from "@/components/ui/Feedback";
import { Card } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { FormattedCoachMessage } from "@/components/modules/coaching/FormattedCoachMessage";
import {
  ChatHistorySidebar,
  CoachingSessionSummary,
} from "@/components/modules/coaching/ChatHistorySidebar";
import {
  extractTextFromImage,
  isSupportedImageFile,
} from "@/components/modules/coaching/imageOcr";
import { streamCoachingChat } from "@/components/modules/coaching/streamCoachingChat";

interface AttachmentMeta {
  filename: string;
  file_type: string;
  char_count: number;
}

interface PendingAttachment {
  id: string;
  filename: string;
  file_type: string;
  extracted_text: string;
  char_count: number;
  uploading: boolean;
  previewUrl?: string;
}

interface ChatMsg {
  role: "user" | "assistant";
  content: string;
  attachments?: AttachmentMeta[];
  provider?: string;
  created_at?: string;
}

interface SessionDetail extends CoachingSessionSummary {
  messages: ChatMsg[];
}

const ACCEPTED_FILE_TYPES =
  ".pdf,.docx,.txt,.md,.mp3,.wav,.m4a,.webm,.ogg,.flac,.png,.jpg,.jpeg,.webp";
const MAX_ATTACHMENTS_PER_MSG = 3;

function CoachingPageContent() {
  const searchParams = useSearchParams();
  const initialPrompt = searchParams.get("prompt");
  const prefillAppliedRef = useRef(false);

  const [sessions, setSessions] = useState<SessionDetail[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMsg[]>([]);

  const [input, setInput] = useState(initialPrompt || "");
  const [pendingAttachments, setPendingAttachments] = useState<
    PendingAttachment[]
  >([]);
  const [attachError, setAttachError] = useState<string | null>(null);
  const [dragActive, setDragActive] = useState(false);

  const [sending, setSending] = useState(false);
  const [awaitingFirstChunk, setAwaitingFirstChunk] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [sidebarOpen, setSidebarOpen] = useState(true);

  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [editingIndex, setEditingIndex] = useState<number | null>(null);
  const [editingText, setEditingText] = useState("");

  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const composerRef = useRef<HTMLTextAreaElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const dragDepthRef = useRef(0);
  const copyTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const previewUrlsRef = useRef<string[]>([]);
  const streamAbortRef = useRef<AbortController | null>(null);

  const revokeAllPreviews = () => {
    for (const url of previewUrlsRef.current) {
      URL.revokeObjectURL(url);
    }
    previewUrlsRef.current = [];
  };

  useEffect(() => {
    let active = true;
    const loadSessions = async () => {
      try {
        const res = await apiClient.get("/coaching/sessions");
        const saved: SessionDetail[] = res.data?.data?.sessions || [];
        if (!active) return;
        setSessions(saved);
        if (initialPrompt && !prefillAppliedRef.current) {
          prefillAppliedRef.current = true;
          setActiveSessionId(null);
          setMessages([]);
          setInput(initialPrompt);
          setTimeout(() => composerRef.current?.focus(), 60);
        } else if (saved.length > 0) {
          setActiveSessionId(saved[0].session_id);
          setMessages(Array.isArray(saved[0].messages) ? saved[0].messages : []);
        }
      } catch {
        // Start on clean New Chat if history fetch fails
      } finally {
        if (active) setLoadingHistory(false);
      }
    };
    loadSessions();
    return () => {
      active = false;
      streamAbortRef.current?.abort();
      revokeAllPreviews();
      if (copyTimerRef.current) clearTimeout(copyTimerRef.current);
    };
  }, []);

  // Auto-resize composer textarea cleanly as user types or pastes multi-line text
  useEffect(() => {
    const el = composerRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [input]);

  useEffect(() => {
    if (editingIndex === null) {
      messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages, sending, activeSessionId, editingIndex]);

  const upsertSessionInSidebar = (updated: SessionDetail) => {
    setSessions((prev) => {
      const others = prev.filter((s) => s.session_id !== updated.session_id);
      return [updated, ...others];
    });
  };

  const handleNewChat = () => {
    if (sending) return;
    setActiveSessionId(null);
    setMessages([]);
    revokeAllPreviews();
    setPendingAttachments([]);
    setAttachError(null);
    setEditingIndex(null);
    setEditingText("");
    composerRef.current?.focus();
  };

  const handleSelectSession = async (sessionId: string) => {
    if (sending) return;
    setEditingIndex(null);
    setEditingText("");
    setAttachError(null);
    setActiveSessionId(sessionId);

    const cached = sessions.find((s) => s.session_id === sessionId);
    if (cached) {
      setMessages(Array.isArray(cached.messages) ? cached.messages : []);
    }
    try {
      const res = await apiClient.get(`/coaching/sessions/${sessionId}`);
      const detail: SessionDetail | undefined = res.data?.data;
      if (detail) {
        setMessages(Array.isArray(detail.messages) ? detail.messages : []);
        setSessions((prev) =>
          prev.map((s) => (s.session_id === sessionId ? detail : s))
        );
      }
    } catch {
      // Keep cached messages if single-session refresh fails
    }
  };

  const handleFilesAdded = async (fileList: FileList | File[]) => {
    const incoming = Array.from(fileList || []);
    if (incoming.length === 0) return;
    setAttachError(null);

    const slotsLeft = MAX_ATTACHMENTS_PER_MSG - pendingAttachments.length;
    if (slotsLeft <= 0) {
      setAttachError(`You can attach up to ${MAX_ATTACHMENTS_PER_MSG} files per message.`);
      return;
    }

    const toProcess = incoming.slice(0, slotsLeft);
    if (incoming.length > slotsLeft) {
      setAttachError(
        `Only the first ${slotsLeft} file(s) were added (max ${MAX_ATTACHMENTS_PER_MSG} per message).`
      );
    }

    for (const file of toProcess) {
      const tempId = `${file.name}-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      const isImage = isSupportedImageFile(file);
      const isAudio = /\.(mp3|wav|m4a|webm|ogg|flac)$/i.test(file.name);
      const displayName =
        file.name && file.name !== "image.png"
          ? file.name
          : isImage
          ? `screenshot-${new Date().toTimeString().slice(0, 8).replace(/:/g, "")}.png`
          : file.name || "attachment";

      let previewUrl: string | undefined;
      if (isImage) {
        previewUrl = URL.createObjectURL(file);
        previewUrlsRef.current.push(previewUrl);
      }

      setPendingAttachments((prev) => [
        ...prev,
        {
          id: tempId,
          filename: displayName,
          file_type: isImage ? "image" : isAudio ? "audio" : "document",
          extracted_text: "",
          char_count: 0,
          uploading: true,
          previewUrl,
        },
      ]);

      try {
        if (isImage) {
          const ocrText = await extractTextFromImage(file);
          setPendingAttachments((prev) =>
            prev.map((item) =>
              item.id === tempId
                ? {
                    ...item,
                    file_type: "image",
                    extracted_text: ocrText,
                    char_count: ocrText.length,
                    uploading: false,
                  }
                : item
            )
          );
        } else {
          const formData = new FormData();
          formData.append("file", file);
          const res = await apiClient.post("/coaching/attachments", formData, {
            headers: { "Content-Type": "multipart/form-data" },
          });
          const parsed = res.data?.data;
          setPendingAttachments((prev) =>
            prev.map((item) =>
              item.id === tempId
                ? {
                    ...item,
                    filename: parsed?.filename || displayName,
                    file_type: parsed?.file_type || item.file_type,
                    extracted_text: parsed?.extracted_text || "",
                    char_count: parsed?.char_count || 0,
                    uploading: false,
                  }
                : item
            )
          );
        }
      } catch (err: unknown) {
        if (previewUrl) {
          URL.revokeObjectURL(previewUrl);
          previewUrlsRef.current = previewUrlsRef.current.filter((u) => u !== previewUrl);
        }
        setPendingAttachments((prev) => prev.filter((item) => item.id !== tempId));
        const detail =
          (err as { response?: { data?: { error?: { message?: string }; detail?: string } } })
            ?.response?.data?.error?.message ||
          (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
          (err instanceof Error ? err.message : null) ||
          `Could not process ${displayName}.`;
        setAttachError(detail);
      }
    }
  };

  const removeAttachment = (id: string) => {
    setPendingAttachments((prev) => {
      const target = prev.find((a) => a.id === id);
      if (target?.previewUrl) {
        URL.revokeObjectURL(target.previewUrl);
        previewUrlsRef.current = previewUrlsRef.current.filter(
          (u) => u !== target.previewUrl
        );
      }
      return prev.filter((a) => a.id !== id);
    });
  };

  const isUploadingAny = pendingAttachments.some((a) => a.uploading);
  const readyAttachments = pendingAttachments.filter(
    (a) => !a.uploading && a.extracted_text
  );

  const submitPrompt = async (
    rawText: string,
    editIdx?: number,
    isRegenerate = false
  ) => {
    const question = rawText.trim();
    const useAttachments = editIdx === undefined ? readyAttachments : [];

    if ((!question && useAttachments.length === 0) || sending || isUploadingAny) {
      return;
    }

    const targetSessionId = activeSessionId;
    const prevMessages = messages;

    const displayQuestion =
      question ||
      `Please analyze the attached file(s) (${useAttachments
        .map((a) => a.filename)
        .join(", ")}) and help me.`;

    const optimisticAttachments: AttachmentMeta[] =
      editIdx !== undefined
        ? prevMessages[editIdx]?.attachments || []
        : useAttachments.map((a) => ({
            filename: a.filename,
            file_type: a.file_type,
            char_count: a.char_count,
          }));

    const optimisticBase =
      editIdx !== undefined ? prevMessages.slice(0, editIdx) : prevMessages;

    const userMsg: ChatMsg = {
      role: "user",
      content: displayQuestion,
      attachments: optimisticAttachments.length > 0 ? optimisticAttachments : undefined,
    };

    setMessages([...optimisticBase, userMsg]);

    if (editIdx === undefined) {
      setInput("");
      revokeAllPreviews();
      setPendingAttachments([]);
      setAttachError(null);
    } else {
      setEditingIndex(null);
      setEditingText("");
    }
    setSending(true);
    setAwaitingFirstChunk(true);

    streamAbortRef.current?.abort();
    const abortController = new AbortController();
    streamAbortRef.current = abortController;

    let streamedText = "";
    let resolvedSessionId = targetSessionId || "";

    try {
      await streamCoachingChat(
        {
          session_id: targetSessionId || undefined,
          topic: "Career Copilot",
          message: question,
          edit_index: editIdx,
          regenerate: isRegenerate,
          attachments: useAttachments.map((a) => ({
            filename: a.filename,
            file_type: a.file_type,
            extracted_text: a.extracted_text,
          })),
        },
        {
          signal: abortController.signal,
          onMeta: (meta) => {
            if (meta.session_id) {
              resolvedSessionId = meta.session_id;
              setActiveSessionId(meta.session_id);
            }
          },
          onDelta: (chunk) => {
            setAwaitingFirstChunk(false);
            streamedText += chunk;
            setMessages([
              ...optimisticBase,
              userMsg,
              { role: "assistant", content: streamedText },
            ]);
          },
          onDone: (data) => {
            setAwaitingFirstChunk(false);
            const nextMessages: ChatMsg[] =
              Array.isArray(data.messages) && data.messages.length > 0
                ? data.messages
                : [
                    ...optimisticBase,
                    userMsg,
                    {
                      role: "assistant",
                      content: data.reply || streamedText,
                      provider: data.provider,
                    },
                  ];

            const nextSessionId = data.session_id || resolvedSessionId || targetSessionId || "";
            setActiveSessionId(nextSessionId || null);
            setMessages(nextMessages);

            if (nextSessionId) {
              upsertSessionInSidebar({
                session_id: nextSessionId,
                title: data.title || displayQuestion.slice(0, 56),
                topic: data.topic || "Career Copilot",
                message_count: nextMessages.length,
                messages: nextMessages,
                updated_at: data.updated_at || new Date().toISOString(),
              });
            }
          },
        }
      );
    } catch (err: unknown) {
      if ((err as { name?: string })?.name === "AbortError") {
        return;
      }
      setMessages([
        ...optimisticBase,
        userMsg,
        {
          role: "assistant",
          content:
            streamedText ||
            (err instanceof Error && err.message
              ? err.message
              : "Unable to reach the coaching service right now. Please try again."),
        },
      ]);
    } finally {
      setAwaitingFirstChunk(false);
      setSending(false);
    }
  };

  const handleSubmitForm = async (e: React.FormEvent) => {
    e.preventDefault();
    await submitPrompt(input);
  };

  const handleComposerKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submitPrompt(input);
    }
  };

  const handleComposerPaste = (e: React.ClipboardEvent<HTMLTextAreaElement>) => {
    const clipboardFiles: File[] = [];
    const items = e.clipboardData?.items;
    if (items) {
      for (let i = 0; i < items.length; i += 1) {
        const item = items[i];
        if (item.kind === "file" && item.type.startsWith("image/")) {
          const f = item.getAsFile();
          if (f) clipboardFiles.push(f);
        }
      }
    }
    if (clipboardFiles.length === 0 && e.clipboardData?.files?.length) {
      for (let i = 0; i < e.clipboardData.files.length; i += 1) {
        const f = e.clipboardData.files[i];
        if (isSupportedImageFile(f)) clipboardFiles.push(f);
      }
    }

    if (clipboardFiles.length > 0) {
      e.preventDefault();
      handleFilesAdded(clipboardFiles);
    }
  };

  const handleCopy = async (content: string, key: string) => {
    try {
      await navigator.clipboard?.writeText(content);
      setCopiedKey(key);
      if (copyTimerRef.current) clearTimeout(copyTimerRef.current);
      copyTimerRef.current = setTimeout(() => setCopiedKey(null), 1800);
    } catch {
      // Clipboard may be unavailable in restricted contexts
    }
  };

  const handleRenameSession = async (sessionId: string, newTitle: string) => {
    const res = await apiClient.patch(`/coaching/sessions/${sessionId}`, {
      title: newTitle,
    });
    const updated: SessionDetail | undefined = res.data?.data;
    if (updated) {
      setSessions((prev) =>
        prev.map((s) => (s.session_id === sessionId ? updated : s))
      );
    }
  };

  const handleDeleteSession = async (sessionId: string) => {
    await apiClient.delete(`/coaching/sessions/${sessionId}`);
    const remaining = sessions.filter((s) => s.session_id !== sessionId);
    setSessions(remaining);
    if (activeSessionId === sessionId) {
      if (remaining.length > 0) {
        setActiveSessionId(remaining[0].session_id);
        setMessages(remaining[0].messages || []);
      } else {
        setActiveSessionId(null);
        setMessages([]);
      }
    }
  };

  const activeSession = sessions.find((s) => s.session_id === activeSessionId);

  const lastAssistantIndex = (() => {
    for (let i = messages.length - 1; i >= 0; i -= 1) {
      if (messages[i].role === "assistant") return i;
    }
    return -1;
  })();

  const handleRegenerateLast = () => {
    if (sending || lastAssistantIndex <= 0) return;
    for (let i = lastAssistantIndex - 1; i >= 0; i -= 1) {
      if (messages[i].role === "user") {
        submitPrompt(messages[i].content, i, true);
        return;
      }
    }
  };

  const handleDragEnter = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    dragDepthRef.current += 1;
    if (e.dataTransfer?.types?.includes("Files")) {
      setDragActive(true);
    }
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
  };

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    dragDepthRef.current = Math.max(0, dragDepthRef.current - 1);
    if (dragDepthRef.current === 0) {
      setDragActive(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    dragDepthRef.current = 0;
    setDragActive(false);
    if (e.dataTransfer?.files?.length) {
      handleFilesAdded(e.dataTransfer.files);
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="AI Career Copilot"
        description="Your all-in-one career assistant for resumes, interview prep plan, roadmaps etc..."
      />

      <Card className="relative flex h-[calc(100vh-12.5rem)] min-h-[540px] max-h-[760px] overflow-hidden">
        <ChatHistorySidebar
          sessions={sessions}
          activeSessionId={activeSessionId}
          loading={loadingHistory}
          isOpen={sidebarOpen}
          onCloseMobile={() => setSidebarOpen(false)}
          onNewChat={handleNewChat}
          onSelectSession={handleSelectSession}
          onRenameSession={handleRenameSession}
          onDeleteSession={handleDeleteSession}
        />

        <div
          className="flex-1 flex flex-col min-w-0 bg-white relative"
          onDragEnter={handleDragEnter}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
        >
          {dragActive && (
            <div className="absolute inset-0 z-20 bg-indigo-50/90 border-2 border-dashed border-brand-indigo flex flex-col items-center justify-center gap-2 pointer-events-none">
              <UploadCloud className="w-8 h-8 text-brand-indigo" />
              <p className="text-sm font-bold text-brand-indigo">
                Drop Resume, JD (PDF / DOCX / TXT), Screenshot, or Audio
              </p>
              <p className="text-xs text-slate-600">
                Max 3 files • Up to 10 MB each
              </p>
            </div>
          )}

          <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5 min-w-0">
              <button
                type="button"
                onClick={() => setSidebarOpen((v) => !v)}
                className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50 cursor-pointer shrink-0"
                title={sidebarOpen ? "Hide chat history" : "Show chat history"}
              >
                <PanelLeft className="w-4 h-4" />
              </button>
              <Sparkles className="w-4 h-4 text-brand-indigo shrink-0" />
              <span className="text-xs font-semibold text-brand-slate truncate">
                {activeSession ? activeSession.title : "New Career Chat"}
              </span>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              <span className="hidden sm:inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700 bg-emerald-50 border border-emerald-200 px-2.5 py-0.5 rounded-full">
                <ShieldCheck className="w-3 h-3" />
                Career &amp; Job Focus
              </span>
            </div>
          </div>

          <div className="flex-1 p-4 sm:p-5 overflow-y-auto space-y-4 bg-slate-50/40">
            {loadingHistory ? (
              <div className="text-xs text-brand-muted flex items-center gap-2 px-1">
                <Loader2 className="w-4 h-4 animate-spin text-brand-indigo" />
                Loading your conversations...
              </div>
            ) : messages.length === 0 ? (
              <div className="h-full flex items-center justify-center">
                <div className="text-center space-y-2.5 max-w-md px-4">
                  <div className="w-11 h-11 rounded-2xl bg-indigo-50 border border-indigo-100 text-brand-indigo flex items-center justify-center mx-auto">
                    <Sparkles className="w-5 h-5" />
                  </div>
                  <h2 className="text-base font-bold text-slate-900">
                    How can I help your job search today?
                  </h2>
                  <p className="text-xs text-brand-muted leading-relaxed">
                    Upload, drag &amp; drop, or paste (<strong>Ctrl+V</strong>) a
                    screenshot, Resume, or Job Description, or ask anything career-related.
                  </p>
                </div>
              </div>
            ) : (
              messages.map((m, idx) => {
                const msgKey = `${activeSessionId || "new"}-${idx}`;
                const isCopied = copiedKey === msgKey;
                const isEditing = editingIndex === idx;
                const isStreamingBubble =
                  sending && !awaitingFirstChunk && idx === messages.length - 1;

                if (m.role === "user") {
                  return (
                    <div key={msgKey} className="flex flex-col items-end gap-1 group">
                      {isEditing ? (
                        <div className="w-full max-w-[85%] rounded-2xl bg-white border-2 border-brand-indigo p-3 shadow-xs space-y-2">
                          <textarea
                            value={editingText}
                            onChange={(e) => setEditingText(e.target.value)}
                            rows={3}
                            className="w-full text-sm text-slate-800 focus:outline-none resize-y"
                            autoFocus
                          />
                          <div className="flex items-center justify-end gap-2">
                            <button
                              type="button"
                              onClick={() => {
                                setEditingIndex(null);
                                setEditingText("");
                              }}
                              className="px-3 py-1 rounded-lg text-xs font-medium text-slate-600 hover:bg-slate-100 flex items-center gap-1 cursor-pointer"
                            >
                              <X className="w-3.5 h-3.5" />
                              Cancel
                            </button>
                            <button
                              type="button"
                              disabled={!editingText.trim() || sending}
                              onClick={() => submitPrompt(editingText, idx)}
                              className="px-3 py-1 rounded-lg text-xs font-semibold bg-brand-indigo text-white hover:bg-indigo-700 flex items-center gap-1 cursor-pointer disabled:opacity-50"
                            >
                              <Send className="w-3 h-3" />
                              Save &amp; Resend
                            </button>
                          </div>
                        </div>
                      ) : (
                        <>
                          {m.attachments && m.attachments.length > 0 && (
                            <div className="flex flex-wrap justify-end gap-1.5 max-w-[84%]">
                              {m.attachments.map((att, aIdx) => (
                                <span
                                  key={`${att.filename}-${aIdx}`}
                                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium bg-indigo-50 text-brand-indigo border border-indigo-200"
                                >
                                  {att.file_type === "image" ? (
                                    <ImageIcon className="w-3 h-3" />
                                  ) : att.file_type === "audio" ? (
                                    <FileAudio className="w-3 h-3" />
                                  ) : (
                                    <FileText className="w-3 h-3" />
                                  )}
                                  <span className="truncate max-w-[180px]">
                                    {att.filename}
                                  </span>
                                </span>
                              ))}
                            </div>
                          )}
                          <div className="max-w-[84%] rounded-2xl px-4 py-3 text-sm leading-relaxed bg-brand-indigo text-white whitespace-pre-wrap shadow-2xs">
                            {m.content}
                          </div>
                          <div className="flex items-center gap-2 px-1 opacity-0 group-hover:opacity-100 focus-within:opacity-100 transition">
                            <button
                              type="button"
                              onClick={() => handleCopy(m.content, msgKey)}
                              className="text-[11px] font-medium text-slate-400 hover:text-brand-indigo flex items-center gap-1 cursor-pointer"
                            >
                              {isCopied ? (
                                <>
                                  <Check className="w-3 h-3 text-emerald-600" />
                                  <span className="text-emerald-600">Copied</span>
                                </>
                              ) : (
                                <>
                                  <Copy className="w-3 h-3" />
                                  <span>Copy</span>
                                </>
                              )}
                            </button>
                            <button
                              type="button"
                              disabled={sending}
                              onClick={() => {
                                setEditingIndex(idx);
                                setEditingText(m.content);
                              }}
                              className="text-[11px] font-medium text-slate-400 hover:text-brand-indigo flex items-center gap-1 cursor-pointer disabled:opacity-50"
                            >
                              <Pencil className="w-3 h-3" />
                              <span>Edit</span>
                            </button>
                          </div>
                        </>
                      )}
                    </div>
                  );
                }

                return (
                  <div key={msgKey} className="flex justify-start">
                    <div className="max-w-[88%] rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-2xs bg-white border border-slate-200/80 text-brand-slate">
                      <div className="flex items-center justify-between gap-4 mb-1.5">
                        <div className="flex items-center gap-1.5 text-xs font-bold text-brand-indigo">
                          <Sparkles className="w-3.5 h-3.5" /> Job360 Coach
                        </div>
                        {!isStreamingBubble && (
                          <div className="flex items-center gap-2.5">
                            {idx === lastAssistantIndex && activeSessionId && (
                              <button
                                type="button"
                                disabled={sending}
                                onClick={handleRegenerateLast}
                                className="text-[11px] font-medium text-slate-400 hover:text-brand-indigo flex items-center gap-1 transition cursor-pointer disabled:opacity-50"
                                title="Regenerate response"
                              >
                                <RefreshCw className="w-3 h-3" />
                                <span>Regenerate</span>
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => handleCopy(m.content, msgKey)}
                              className="text-[11px] font-medium text-slate-400 hover:text-brand-indigo flex items-center gap-1 transition cursor-pointer"
                              title="Copy reply"
                            >
                              {isCopied ? (
                                <>
                                  <Check className="w-3 h-3 text-emerald-600" />
                                  <span className="text-emerald-600">Copied</span>
                                </>
                              ) : (
                                <>
                                  <Copy className="w-3 h-3" />
                                  <span>Copy</span>
                                </>
                              )}
                            </button>
                          </div>
                        )}
                      </div>
                      <FormattedCoachMessage content={m.content} />
                      {isStreamingBubble && (
                        <span className="inline-block w-1.5 h-3.5 ml-1 align-middle bg-brand-indigo animate-pulse rounded-xs" />
                      )}
                    </div>
                  </div>
                );
              })
            )}
            {sending && awaitingFirstChunk && (
              <div className="text-xs text-brand-muted flex items-center gap-2 px-1">
                <Loader2 className="w-4 h-4 animate-spin text-brand-indigo" />
                Thinking...
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          <form
            onSubmit={handleSubmitForm}
            className="p-3.5 border-t border-slate-100 bg-white space-y-2"
          >
            {attachError && (
              <div className="px-3 py-1.5 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700 flex items-center justify-between gap-2">
                <span>{attachError}</span>
                <button
                  type="button"
                  onClick={() => setAttachError(null)}
                  className="text-rose-500 hover:text-rose-700 cursor-pointer"
                  aria-label="Dismiss upload error"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
            )}

            {pendingAttachments.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {pendingAttachments.map((att) => (
                  <div
                    key={att.id}
                    className="inline-flex items-center gap-2 px-2.5 py-1 rounded-xl text-xs font-medium bg-indigo-50 text-brand-indigo border border-indigo-200"
                  >
                    {att.previewUrl ? (
                      <img
                        src={att.previewUrl}
                        alt={att.filename}
                        className="w-6 h-6 rounded object-cover border border-indigo-200 shrink-0"
                      />
                    ) : att.uploading ? (
                      <Loader2 className="w-3.5 h-3.5 animate-spin shrink-0" />
                    ) : att.file_type === "audio" ? (
                      <FileAudio className="w-3.5 h-3.5 shrink-0" />
                    ) : (
                      <FileText className="w-3.5 h-3.5 shrink-0" />
                    )}
                    <span className="truncate max-w-[160px]">
                      {att.filename}
                    </span>
                    {att.uploading && (
                      <span className="text-[10px] opacity-75 flex items-center gap-1">
                        {att.previewUrl && <Loader2 className="w-3 h-3 animate-spin" />}
                        {att.file_type === "image"
                          ? "Reading text..."
                          : att.file_type === "audio"
                          ? "Transcribing..."
                          : "Reading..."}
                      </span>
                    )}
                    <button
                      type="button"
                      onClick={() => removeAttachment(att.id)}
                      className="hover:text-rose-600 cursor-pointer"
                      aria-label={`Remove ${att.filename}`}
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}

            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept={ACCEPTED_FILE_TYPES}
              className="hidden"
              onChange={(e) => {
                if (e.target.files?.length) {
                  handleFilesAdded(e.target.files);
                  e.target.value = "";
                }
              }}
            />

            <div className="flex items-end gap-2">
              <button
                type="button"
                disabled={sending || pendingAttachments.length >= MAX_ATTACHMENTS_PER_MSG}
                onClick={() => fileInputRef.current?.click()}
                className="w-10 h-10 rounded-xl border border-slate-200 bg-slate-50 hover:bg-indigo-50 hover:border-brand-indigo text-slate-600 hover:text-brand-indigo flex items-center justify-center shrink-0 transition cursor-pointer disabled:opacity-50"
                title="Upload PDF, DOCX, TXT, Image, or Audio"
                aria-label="Upload attachment"
              >
                <Plus className="w-4 h-4" />
              </button>
              <textarea
                ref={composerRef}
                rows={1}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleComposerKeyDown}
                onPaste={handleComposerPaste}
                placeholder="Ask about resumes, interview prep, CTC, or paste a screenshot (Ctrl+V)..."
                className="flex-1 px-3.5 py-2.5 rounded-xl border border-slate-200 bg-slate-50/50 focus:bg-white text-sm focus:outline-none focus:ring-2 focus:ring-brand-indigo/30 focus:border-brand-indigo transition resize-none leading-relaxed max-h-40 overflow-y-auto"
              />
              <Button
                type="submit"
                loading={sending}
                disabled={
                  sending ||
                  isUploadingAny ||
                  (!input.trim() && readyAttachments.length === 0)
                }
                className="shrink-0"
              >
                <Send className={`w-4 h-4 ${sending ? "hidden" : ""}`} />
                Send
              </Button>
            </div>
            <p className="text-[11px] text-slate-400 px-1">
              Supports PDF, DOCX, TXT, Audio, and Images (Ctrl+V paste, drag &amp; drop, or +) • Shift+Enter for new line
            </p>
          </form>
        </div>
      </Card>
    </div>
  );
}

export default function CoachingPage() {
  return (
    <Suspense fallback={<Skeleton className="h-96 w-full rounded-2xl" />}>
      <CoachingPageContent />
    </Suspense>
  );
}
