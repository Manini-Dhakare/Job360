/** SSE streaming client for Career Copilot with automatic token refresh & fallback. */
import { apiClient } from "@/lib/api-client";

export interface StreamChatPayload {
  session_id?: string;
  topic: string;
  message: string;
  edit_index?: number;
  regenerate?: boolean;
  attachments: Array<{
    filename: string;
    file_type: string;
    extracted_text: string;
  }>;
}

export interface StreamMetaEvent {
  session_id: string;
  title: string;
  topic: string;
}

export interface StreamDoneEvent {
  session_id: string;
  title: string;
  topic: string;
  reply: string;
  provider: string;
  messages: Array<{
    role: "user" | "assistant";
    content: string;
    attachments?: Array<{ filename: string; file_type: string; char_count: number }>;
    provider?: string;
    created_at?: string;
  }>;
  updated_at?: string;
}

async function fetchStreamWithAuth(
  payload: StreamChatPayload,
  signal?: AbortSignal
): Promise<Response> {
  const getToken = () =>
    typeof window !== "undefined"
      ? localStorage.getItem("job360_access_token")
      : null;

  const doFetch = (token: string | null) =>
    fetch("/api/v1/coaching/chat/stream", {
      method: "POST",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(payload),
      signal,
    });

  let resp = await doFetch(getToken());
  if (resp.status === 401 && typeof window !== "undefined") {
    const refreshResp = await fetch("/api/v1/auth/refresh", {
      method: "POST",
      credentials: "include",
    });
    if (refreshResp.ok) {
      const refreshJson = await refreshResp.json().catch(() => null);
      const nextToken = refreshJson?.data?.access_token;
      if (nextToken) {
        localStorage.setItem("job360_access_token", nextToken);
      }
      resp = await doFetch(nextToken || getToken());
    }
  }
  return resp;
}

export async function streamCoachingChat(
  payload: StreamChatPayload,
  handlers: {
    onMeta?: (meta: StreamMetaEvent) => void;
    onDelta: (chunk: string) => void;
    onDone: (done: StreamDoneEvent) => void;
    signal?: AbortSignal;
  }
): Promise<void> {
  const resp = await fetchStreamWithAuth(payload, handlers.signal);

  if (!resp.ok) {
    // Fall back to standard JSON endpoint if stream endpoint fails for non-auth issues
    if (resp.status >= 500 || resp.status === 404) {
      const fallbackRes = await apiClient.post("/coaching/chat", payload);
      if (fallbackRes.data?.data) {
        handlers.onDone(fallbackRes.data.data);
        return;
      }
    }
    const errJson = await resp.json().catch(() => null);
    const errMsg =
      errJson?.error?.message ||
      errJson?.detail ||
      "Unable to reach the coaching service right now.";
    throw new Error(errMsg);
  }

  const contentType = resp.headers.get("content-type") || "";
  if (!resp.body || !contentType.includes("text/event-stream")) {
    const fallbackRes = await apiClient.post("/coaching/chat", payload);
    if (fallbackRes.data?.data) {
      handlers.onDone(fallbackRes.data.data);
      return;
    }
    throw new Error("Unexpected response format from coaching service.");
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let receivedDone = false;

  const processLine = (rawLine: string) => {
    const line = rawLine.trim();
    if (!line || !line.startsWith("data:")) return;
    const jsonText = line.slice(5).trim();
    if (!jsonText) return;
    try {
      const evt = JSON.parse(jsonText);
      if (evt.type === "meta") {
        handlers.onMeta?.(evt);
      } else if (evt.type === "delta" && typeof evt.content === "string") {
        handlers.onDelta(evt.content);
      } else if (evt.type === "done") {
        receivedDone = true;
        handlers.onDone(evt);
      }
    } catch {
      // Ignore partial or malformed SSE lines
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split(/\r?\n/);
    buffer = lines.pop() || "";
    for (const line of lines) {
      processLine(line);
    }
  }
  if (buffer.trim()) {
    processLine(buffer);
  }
  if (!receivedDone) {
    throw new Error("Stream ended unexpectedly.");
  }
}
