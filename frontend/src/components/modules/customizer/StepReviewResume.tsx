"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  ArrowUp,
  Check,
  CheckCircle2,
  Copy,
  Download,
  ExternalLink,
  FileText,
  Loader2,
  Mic,
  MicOff,
  Palette,
  Pencil,
  Plus,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  Zap,
} from "lucide-react";
import { apiClient } from "@/lib/api-client";
import { safeExternalUrl } from "@/lib/utils";
import { MatchScoreGauge } from "./MatchScoreGauge";
import {
  CustomizedResult,
  JobOption,
  LayoutRow,
  LayoutSpan,
  ReviewTab,
  StyleSettings,
} from "./types";

interface StepReviewResumeProps {
  result: CustomizedResult;
  activeJob?: JobOption;
  initialKeepOnePage?: boolean;
  initialHighlightAdditions?: boolean;
  onUpdateResult: (next: CustomizedResult) => void;
  onBack: () => void;
}

type PreviewMode = "diff" | "split" | "clean" | "original";

interface ChatTurn {
  id: string;
  prompt: string;
  updatedSection: string;
  reply: string;
  changed?: boolean;
  prevSnapshot: CustomizedResult;
  feedback?: "up" | "down" | null;
}

function inferUpdatedSection(note: string, prompt: string): string {
  const combined = `${note} ${prompt}`.toLowerCase();
  if (/summary|summery|profile|objective/.test(combined)) return "Summary";
  if (/project/.test(combined)) return "Projects";
  if (/skill/.test(combined)) return "Skills";
  if (/bullet|experience|verb|quantif/.test(combined)) return "Experience & Bullets";
  if (/headline|title/.test(combined)) return "Header Title";
  if (/education/.test(combined)) return "Education";
  return "Resume";
}

const QUICK_PROMPTS = [
  "Add suggested missing job skills",
  "Change the professional summary into 2 concise lines",
  "Use stronger action verbs for my latest experience",
  "Prioritize only job-relevant skills",
];

const KNOWN_HEADINGS = new Set([
  "summary",
  "professional summary",
  "profile",
  "objective",
  "about",
  "skills",
  "core skills",
  "technical skills",
  "competencies",
  "key skills",
  "tools",
  "tools & technologies",
  "additional relevant skills",
  "experience",
  "work experience",
  "employment",
  "work history",
  "internships",
  "internship experience",
  "projects",
  "key projects",
  "academic projects",
  "personal projects",
  "education",
  "academic background",
  "qualifications",
  "certifications",
  "certificates",
  "achievements",
  "awards",
  "publications",
  "languages",
]);

function highlightAddedSkillsInLine(
  line: string,
  addedSkills: string[],
  highlight: boolean
) {
  if (!highlight || addedSkills.length === 0) {
    return <span>{line}</span>;
  }

  const escaped = addedSkills
    .filter((s) => s.trim().length > 0)
    .sort((a, b) => b.length - a.length)
    .map((s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));

  if (escaped.length === 0) {
    return <span>{line}</span>;
  }

  const regex = new RegExp(`(${escaped.join("|")})`, "gi");
  const parts = line.split(regex);
  const lowerSet = new Set(addedSkills.map((s) => s.toLowerCase()));

  return (
    <>
      {parts.map((part, idx) =>
        lowerSet.has(part.toLowerCase()) ? (
          <span
            key={idx}
            className="bg-emerald-100/85 text-emerald-950 font-semibold px-1 rounded"
          >
            {part}
          </span>
        ) : (
          <React.Fragment key={idx}>{part}</React.Fragment>
        )
      )}
    </>
  );
}

function groupParagraphRows(rows: LayoutRow[]): LayoutRow[] {
  const merged: LayoutRow[] = [];
  const bulletRe = /^[•\-*▪●–◦‣\uf020-\uf0ff]/;
  for (const row of rows) {
    const prev = merged[merged.length - 1];
    const rowText = row.spans.map((s) => s.text).join("").trim();
    const startsBullet = bulletRe.test(rowText);
    const startsBoldLabel =
      Boolean(row.spans[0]?.bold) && row.spans[0]?.text.includes(":");

    const prevText = prev ? prev.spans.map((s) => s.text).join("").trim() : "";
    const prevStartsBullet = bulletRe.test(prevText);
    const prevSize = prev?.spans[0]?.size ?? 9.5;
    const curSize = row.spans[0]?.size ?? 9.5;
    const prevAllBold = Boolean(prev?.spans.length) && prev!.spans.every((s) => s.bold);
    const curAllBold = Boolean(row.spans.length) && row.spans.every((s) => s.bold);
    const prevIsContact =
      /@|https?:\/\/|linkedin\.com|github\.com/i.test(prevText);
    const curIsContact =
      /@|https?:\/\/|linkedin\.com|github\.com/i.test(rowText) ||
      (rowText.includes("|") && rowText.length < 90);
    const prevIsShortStandalone =
      prevText.length < 52 && !prevStartsBullet && !prevText.includes(":");

    const indentOk = prevStartsBullet
      ? row.indent >= (prev?.indent ?? 0) - 2 && row.indent <= (prev?.indent ?? 0) + 28
      : Math.abs((prev?.indent ?? 0) - row.indent) <= 4;

    const canMergeWithPrev =
      prev &&
      !prev.is_heading &&
      !row.is_heading &&
      prev.align === "left" &&
      row.align === "left" &&
      Math.abs(prevSize - curSize) <= 0.6 &&
      !(prevAllBold && !curAllBold && !prevText.includes(":")) &&
      !(!prevAllBold && curAllBold) &&
      !prevIsContact &&
      !curIsContact &&
      !prevIsShortStandalone &&
      indentOk &&
      row.gap_top <= 4.8 &&
      !startsBullet &&
      !startsBoldLabel;

    if (canMergeWithPrev) {
      merged[merged.length - 1] = {
        ...prev,
        spans: [
          ...prev.spans,
          { text: " ", bold: false, italic: false, size: prev.spans[0]?.size },
          ...row.spans,
        ],
      };
    } else {
      merged.push(row);
    }
  }
  return merged;
}

function renderLayoutSpans(spans: LayoutSpan[], showHighlight: boolean) {
  return spans.map((sp, idx) => {
    const isHighlighted = Boolean(sp.is_added || sp.is_modified);
    const displayText = sp.text.replace(/[\uf020-\uf0ff]/g, "▪");
    return (
      <span
        key={idx}
        className={
          showHighlight && isHighlighted
            ? "bg-emerald-100/85 text-emerald-950 px-0.5 rounded"
            : undefined
        }
        style={{
          fontSize: sp.size ? `${sp.size * 1.2}px` : undefined,
          color: showHighlight && isHighlighted ? undefined : sp.color || undefined,
          fontWeight: sp.bold ? 700 : 400,
          fontStyle: sp.italic ? "italic" : "normal",
        }}
      >
        {displayText}
      </span>
    );
  });
}

export function StepReviewResume({
  result,
  activeJob,
  initialKeepOnePage = false,
  initialHighlightAdditions = true,
  onUpdateResult,
  onBack,
}: StepReviewResumeProps) {
  const [activeTab, setActiveTab] = useState<ReviewTab>("ai_rewrite");
  const [promptInput, setPromptInput] = useState("");
  const [tweaking, setTweaking] = useState(false);
  const [chatTurns, setChatTurns] = useState<ChatTurn[]>([]);
  const [listening, setListening] = useState(false);
  const [voiceStatus, setVoiceStatus] = useState<string | null>(null);
  const [history, setHistory] = useState<CustomizedResult[]>([]);
  const recognitionRef = useRef<any>(null);

  const [previewMode, setPreviewMode] = useState<PreviewMode>("diff");
  const [editOnResume, setEditOnResume] = useState(false);
  const [editingFilename, setEditingFilename] = useState(false);
  const [filename, setFilename] = useState(
    `${result.candidate.full_name.replace(/\s+/g, "_")}_${(
      result.job_title || "Custom_Resume"
    ).replace(/\s+/g, "_")}`
  );
  const [zoom, setZoom] = useState(100);
  const [downloadingDocx, setDownloadingDocx] = useState(false);
  const [downloadingPdf, setDownloadingPdf] = useState(false);
  const [applying, setApplying] = useState(false);
  const [copied, setCopied] = useState(false);
  const [applyFeedback, setApplyFeedback] = useState<string | null>(null);
  const [newSkillInput, setNewSkillInput] = useState("");
  const [customTextEdited, setCustomTextEdited] = useState(false);
  const paperRef = useRef<HTMLDivElement | null>(null);
  const resultRef = useRef(result);
  resultRef.current = result;
  const onUpdateResultRef = useRef(onUpdateResult);
  onUpdateResultRef.current = onUpdateResult;
  const rescoreSeqRef = useRef(0);

  const buildContentSig = (r: CustomizedResult) =>
    JSON.stringify([
      r.cust_id,
      r.tailored_skills,
      r.customized_bullets,
      r.tailored_raw_text || "",
      r.tailored_summary || "",
    ]);
  const lastScoredSigRef = useRef<string>(buildContentSig(result));

  const [style, setStyle] = useState<StyleSettings>({
    fontFamily: result.font_family || "sans",
    accentColor: "original",
    density: "standard",
    fitToOnePage: initialKeepOnePage,
    highlightChanges: initialHighlightAdditions,
  });

  const commitChange = (next: CustomizedResult) => {
    setHistory((prev) => [...prev.slice(-14), result]);
    onUpdateResult(next);
  };

  const handleUndo = () => {
    if (history.length === 0) return;
    const prev = history[history.length - 1];
    setHistory((h) => h.slice(0, -1));
    onUpdateResult(prev);
  };

  const { liveScore, keywordCoveragePct, remainingJobMissing } = useMemo(() => {
    const jobAll = Array.from(
      new Set([...(activeJob?.matched_skills || []), ...(activeJob?.missing_skills || [])])
    );
    const currentSet = new Set(result.tailored_skills.map((s) => s.toLowerCase()));
    const remainingMissing = jobAll.filter((sk) => !currentSet.has(sk.toLowerCase()));
    const matchedCount = jobAll.length - remainingMissing.length;
    const pct = jobAll.length > 0 ? Math.round((matchedCount / jobAll.length) * 100) : 100;

    return {
      liveScore: result.after_score,
      keywordCoveragePct: pct,
      remainingJobMissing: remainingMissing,
    };
  }, [activeJob, result.after_score, result.tailored_skills]);

  const contentSig = buildContentSig(result);
  useEffect(() => {
    if (!result.cust_id || contentSig === lastScoredSigRef.current) return;
    const seq = ++rescoreSeqRef.current;
    const timer = window.setTimeout(async () => {
      try {
        const cur = resultRef.current;
        const res = await apiClient.post(`/resumes/customized/${cur.cust_id}/rescore`, {
          skills: cur.tailored_skills,
          bullets: cur.customized_bullets,
          raw_text: cur.tailored_raw_text || cur.original_raw_text || "",
          summary: cur.tailored_summary || "",
          job_title: cur.job_title,
        });
        if (seq !== rescoreSeqRef.current) return;
        const nextScores = res.data?.data;
        if (nextScores && typeof nextScores.after_score === "number") {
          lastScoredSigRef.current = buildContentSig(resultRef.current);
          onUpdateResultRef.current({
            ...resultRef.current,
            before_score:
              typeof nextScores.before_score === "number"
                ? nextScores.before_score
                : resultRef.current.before_score,
            after_score: nextScores.after_score,
          });
        }
      } catch {
        // Ignore transient rescore network errors during rapid typing
      }
    }, 180);
    return () => window.clearTimeout(timer);
  }, [contentSig, result.cust_id]);

  const scoreDelta = Number(Math.max(0, liveScore - result.before_score).toFixed(1));

  const addSkillToResume = (skillRaw: string) => {
    const requested = skillRaw
      .split(/[,;]+/)
      .map((s) => s.trim())
      .filter((s) => s.length > 0);
    if (requested.length === 0) return;

    let nextSkills = [...result.tailored_skills];
    let nextAdded = [...result.added_skills];
    let nextRaw = result.tailored_raw_text || result.original_raw_text || "";
    let nextLayout = result.layout_rows ? [...result.layout_rows] : undefined;

    for (const clean of requested) {
      if (!nextSkills.some((s) => s.toLowerCase() === clean.toLowerCase())) {
        nextSkills.push(clean);
      }
      if (!nextAdded.some((s) => s.toLowerCase() === clean.toLowerCase())) {
        nextAdded.push(clean);
      }

      const escaped = clean.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      const tokenExists = new RegExp(`(?<![a-z0-9])${escaped}(?![a-z0-9])`, "i").test(nextRaw);
      if (nextRaw && !tokenExists) {
        if (nextRaw.includes("Target Role Skills:") || nextRaw.includes("Job-Aligned Skills:")) {
          nextRaw = nextRaw.replace(
            /((?:Target Role Skills|Job-Aligned Skills):[^\n]*)/,
            `$1, ${clean}`
          );
        } else {
          const lines = nextRaw.split("\n");
          const headingIdx = lines.findIndex((l) =>
            /^(?:core\s+skills|technical\s+skills|skills(?:\s*&\s*tools)?|key\s+skills|competencies):?$/i.test(
              l.trim()
            )
          );
          if (headingIdx >= 0) {
            let insertAt = lines.length;
            for (let i = headingIdx + 1; i < lines.length; i++) {
              if (
                /^(?:experience|work experience|projects|key projects|education|certifications|summary|professional summary):?$/i.test(
                  lines[i].trim()
                )
              ) {
                insertAt = i;
                break;
              }
            }
            lines.splice(insertAt, 0, `Target Role Skills: ${clean}`);
            nextRaw = lines.join("\n");
          } else {
            nextRaw = `${nextRaw.trimEnd()}\nTarget Role Skills: ${clean}`;
          }
        }
      }

      if (nextLayout && nextLayout.length > 0) {
        const layoutTokenExists = nextLayout.some((r) =>
          new RegExp(`(?<![a-z0-9])${escaped}(?![a-z0-9])`, "i").test(
            r.spans.map((sp) => sp.text).join("")
          )
        );
        if (!layoutTokenExists) {
          const targetRowIdx = nextLayout.findIndex((r) =>
            r.spans.some((sp) => sp.is_added && sp.text.includes("Target Role Skills"))
          );
          if (targetRowIdx >= 0) {
            const row = { ...nextLayout[targetRowIdx], spans: [...nextLayout[targetRowIdx].spans] };
            const lastIdx = row.spans.length - 1;
            row.spans[lastIdx] = {
              ...row.spans[lastIdx],
              text: `${row.spans[lastIdx].text}, ${clean}`,
            };
            nextLayout[targetRowIdx] = row;
          } else {
            const skillsHeadingIdx = nextLayout.findIndex((r) =>
              [
                "skills",
                "core skills",
                "technical skills",
                "skills & tools",
                "technical skills & tools",
                "key skills",
              ].includes(
                r.spans.map((s) => s.text).join("").trim().replace(/:$/, "").toLowerCase()
              )
            );
            let insertIdx = nextLayout.length;
            if (skillsHeadingIdx >= 0) {
              for (let i = skillsHeadingIdx + 1; i < nextLayout.length; i++) {
                if (nextLayout[i].is_heading) {
                  insertIdx = i;
                  break;
                }
              }
            }
            nextLayout.splice(insertIdx, 0, {
              align: "left",
              is_heading: false,
              has_rule: false,
              indent: 0,
              gap_top: 2,
              spans: [
                { text: "Target Role Skills: ", bold: true, size: 9.5, color: "#000000", is_added: true },
                { text: clean, bold: false, size: 9.5, color: "#000000", is_added: true },
              ],
              right_spans: [],
            });
          }
        }
      }
    }

    commitChange({
      ...result,
      tailored_skills: nextSkills,
      added_skills: nextAdded,
      tailored_raw_text: nextRaw,
      layout_rows: nextLayout,
    });
  };

  const removeSkillFromResume = (skill: string) => {
    const nextSkills = result.tailored_skills.filter((s) => s !== skill);
    const nextAdded = result.added_skills.filter((s) => s !== skill);
    let nextRaw = result.tailored_raw_text || "";
    const escaped = skill.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    if (nextRaw) {
      nextRaw = nextRaw
        .replace(new RegExp(`\\s*\\|\\s*${escaped}`, "gi"), "")
        .replace(new RegExp(`${escaped}\\s*\\|\\s*`, "gi"), "")
        .replace(new RegExp(`,\\s*${escaped}`, "gi"), "")
        .replace(new RegExp(`${escaped},\\s*`, "gi"), "")
        .replace(new RegExp(`(?:Target Role Skills|Job-Aligned Skills):\\s*${escaped}\\s*$`, "gim"), "")
        .replace(/\n{3,}/g, "\n\n")
        .trim();
    }

    let nextLayout: LayoutRow[] | undefined = result.layout_rows;
    if (nextLayout) {
      nextLayout = nextLayout
        .map((r) => ({
          ...r,
          spans: r.spans.map((sp) => {
            if (!sp.is_added) return sp;
            const cleaned = sp.text
              .replace(new RegExp(`\\s*\\|\\s*${escaped}`, "gi"), "")
              .replace(new RegExp(`${escaped}\\s*\\|\\s*`, "gi"), "")
              .replace(new RegExp(`,\\s*${escaped}`, "gi"), "")
              .replace(new RegExp(`${escaped},\\s*`, "gi"), "")
              .replace(new RegExp(`^${escaped}$`, "gi"), "")
              .trim();
            return { ...sp, text: cleaned };
          }),
        }))
        .filter((r) => {
          const allAdded = r.spans.every((sp) => sp.is_added);
          if (!allAdded) return true;
          return r.spans.some((sp) => sp.text && !sp.text.endsWith(":"));
        });
    }

    commitChange({
      ...result,
      tailored_skills: nextSkills,
      added_skills: nextAdded,
      tailored_raw_text: nextRaw,
      layout_rows: nextLayout,
    });
  };

  const toggleVoiceInput = () => {
    if (typeof window === "undefined") return;
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }
    const SpeechRec =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) {
      setVoiceStatus("Voice dictation works in Chrome/Edge; type your prompt below.");
      return;
    }
    try {
      const rec = new SpeechRec();
      rec.lang = "en-US";
      rec.interimResults = true;
      rec.onresult = (event: any) => {
        const transcript = Array.from(event.results)
          .map((r: any) => r[0].transcript)
          .join(" ");
        setPromptInput(transcript);
      };
      rec.onerror = () => {
        setListening(false);
        setVoiceStatus("Could not access microphone.");
      };
      rec.onend = () => {
        setListening(false);
      };
      recognitionRef.current = rec;
      setVoiceStatus(null);
      setListening(true);
      rec.start();
    } catch {
      setListening(false);
      setVoiceStatus("Voice dictation unavailable in this browser.");
    }
  };

  const handleTweak = async (promptText: string) => {
    const clean = promptText.trim();
    if (!clean || tweaking) return;
    setTweaking(true);
    const snapshotBefore = result;
    try {
      const currentRaw = result.tailored_raw_text || result.original_raw_text || "";
      const res = await apiClient.post(
        `/resumes/customized/${result.cust_id}/tweak`,
        {
          prompt: clean,
          summary: result.tailored_summary,
          original_summary: result.original_summary || "",
          skills: result.tailored_skills,
          bullets: result.customized_bullets,
          added_skills: result.added_skills,
          job_title: result.job_title,
          headline: result.candidate?.headline || "",
          raw_text: currentRaw,
          original_raw_text: result.original_raw_text || "",
          layout_rows: customTextEdited ? [] : result.layout_rows || [],
          job_skills: [
            ...(activeJob?.matched_skills || []),
            ...(activeJob?.missing_skills || []),
          ],
        }
      );
      const data = res.data.data;
      const didChange = data.changed !== false;
      const nextRaw = data.tailored_raw_text || currentRaw;
      const nextLayout: LayoutRow[] | undefined =
        Array.isArray(data.layout_rows) && data.layout_rows.length > 0
          ? data.layout_rows
          : result.layout_rows;
      const nextHeadline = data.headline || result.candidate.headline;
      const noteText =
        data.assistant_note || "Updated your resume based on your instruction.";

      if (didChange) {
        const nextChanges = [
          ...result.changes_summary.filter((c) => c !== noteText).slice(-3),
          noteText,
        ];
        const tweakedResult: CustomizedResult = {
          ...result,
          tailored_summary: data.tailored_summary ?? result.tailored_summary,
          tailored_skills: data.tailored_skills ?? result.tailored_skills,
          added_skills: data.added_skills ?? result.added_skills,
          customized_bullets: data.customized_bullets ?? result.customized_bullets,
          tailored_raw_text: nextRaw,
          layout_rows: nextLayout,
          before_score:
            typeof data.before_score === "number" ? data.before_score : result.before_score,
          after_score:
            typeof data.after_score === "number" ? data.after_score : result.after_score,
          changes_summary: nextChanges,
          candidate: {
            ...result.candidate,
            headline: nextHeadline,
          },
        };
        if (typeof data.after_score === "number") {
          lastScoredSigRef.current = buildContentSig(tweakedResult);
        }
        commitChange(tweakedResult);
      }
      setChatTurns((prev) => [
        ...prev.slice(-4),
        {
          id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
          prompt: clean,
          updatedSection: didChange
            ? inferUpdatedSection(noteText, clean)
            : "No changes made",
          reply: noteText,
          changed: didChange,
          prevSnapshot: snapshotBefore,
          feedback: null,
        },
      ]);
      setPromptInput("");
    } catch {
      setChatTurns((prev) => [
        ...prev.slice(-4),
        {
          id: `${Date.now()}`,
          prompt: clean,
          updatedSection: "Notice",
          reply:
            "Could not apply AI tweak right now. You can edit directly in the Skills & Text tab.",
          changed: false,
          prevSnapshot: snapshotBefore,
          feedback: null,
        },
      ]);
    } finally {
      setTweaking(false);
    }
  };

  const handleUndoTurn = (turn: ChatTurn) => {
    onUpdateResult(turn.prevSnapshot);
    setChatTurns((prev) => prev.filter((t) => t.id !== turn.id));
  };

  const activeRawText =
    previewMode === "original"
      ? result.original_raw_text || result.tailored_raw_text || ""
      : result.tailored_raw_text || result.original_raw_text || "";

  const handleDownloadPdf = async () => {
    setDownloadingPdf(true);
    setApplyFeedback(null);
    try {
      const res = await apiClient.post(
        `/resumes/customized/${result.cust_id}/download-pdf`,
        {
          raw_text: result.tailored_raw_text || result.original_raw_text,
          layout_rows: customTextEdited ? [] : result.layout_rows || [],
          added_skills: result.added_skills,
          filename,
        },
        { responseType: "blob" }
      );
      const url = window.URL.createObjectURL(new Blob([res.data], { type: "application/pdf" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = `${filename.replace(/[^A-Za-z0-9_.-]+/g, "_")}.pdf`;
      a.click();
      window.URL.revokeObjectURL(url);
      setApplyFeedback(`Downloaded ${filename}.pdf successfully.`);
    } catch {
      setApplyFeedback("Could not export PDF right now. Please try again.");
    } finally {
      setDownloadingPdf(false);
    }
  };

  const handleDownloadDocx = async () => {
    setDownloadingDocx(true);
    setApplyFeedback(null);
    try {
      const res = await apiClient.post(
        `/resumes/customized/${result.cust_id}/download`,
        {
          candidate_name: result.candidate.full_name,
          candidate_email: result.candidate.email,
          headline: result.candidate.headline,
          location: result.candidate.location,
          summary: result.tailored_summary,
          skills: result.tailored_skills,
          bullets: result.customized_bullets,
          projects: result.projects,
          education: result.education,
          raw_text: result.tailored_raw_text || result.original_raw_text,
          layout_rows: customTextEdited ? [] : result.layout_rows || [],
          added_skills: result.added_skills,
          filename,
        },
        { responseType: "blob" }
      );
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const a = document.createElement("a");
      a.href = url;
      a.download = `${filename.replace(/[^A-Za-z0-9_.-]+/g, "_")}.docx`;
      a.click();
      window.URL.revokeObjectURL(url);
      setApplyFeedback(`Downloaded ${filename}.docx successfully.`);
    } catch {
      setApplyFeedback("Could not export DOCX right now. Please try again.");
    } finally {
      setDownloadingDocx(false);
    }
  };

  const handleCopyText = async () => {
    const textToCopy =
      result.tailored_raw_text ||
      result.original_raw_text ||
      [
        result.candidate.full_name,
        result.tailored_summary,
        result.tailored_skills.join(", "),
        ...result.customized_bullets,
      ]
        .filter(Boolean)
        .join("\n\n");

    try {
      await navigator.clipboard.writeText(textToCopy);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard blocked
    }
  };

  const handleApplyNow = async () => {
    setApplying(true);
    setApplyFeedback(null);
    let savedToTracker = true;
    try {
      if (activeJob?.job_id) {
        try {
          await apiClient.post("/applications", {
            job_id: activeJob.job_id,
            status: "APPLIED",
            notes: `Applied using resume with added skills (${filename})`,
          });
        } catch {
          savedToTracker = false;
        }
      }
      const safeUrl = safeExternalUrl(activeJob?.source_url);
      if (safeUrl) {
        window.open(safeUrl, "_blank", "noopener,noreferrer");
        setApplyFeedback(
          savedToTracker
            ? "Opened application portal & saved to Job Tracker."
            : "Opened application portal (could not save to Job Tracker)."
        );
      } else {
        setApplyFeedback(
          savedToTracker
            ? "Marked as Applied in your Job Tracker."
            : "Failed to save application in Job Tracker. Please try again."
        );
      }
    } finally {
      setApplying(false);
    }
  };

  const fontClass =
    style.fontFamily === "serif"
      ? "font-serif"
      : style.fontFamily === "mono"
      ? "font-mono"
      : "font-sans";

  const accentHeadingClass =
    style.accentColor === "emerald"
      ? "text-emerald-800 border-emerald-300"
      : style.accentColor === "indigo"
      ? "text-brand-indigo border-indigo-200"
      : "text-brand-slate border-slate-300";

  const showHighlight = previewMode === "diff" && style.highlightChanges;
  const useStructuredLayout =
    !customTextEdited &&
    !editOnResume &&
    Array.isArray(result.layout_rows) &&
    result.layout_rows.length > 0;

  const displayedLayoutRows = useMemo(() => {
    if (!result.layout_rows) return [];
    const filtered =
      previewMode === "original"
        ? result.layout_rows.filter((r) => !r.spans.every((sp) => sp.is_added))
        : result.layout_rows;
    return groupParagraphRows(filtered);
  }, [result.layout_rows, previewMode]);

  const rawLines = useMemo(() => activeRawText.split("\n"), [activeRawText]);

  return (
    <div className="space-y-5">
      {/* Main Two-Panel Review Workspace */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        {/* Left Column: Summary & AI / Skills & Text / Style */}
        <div className="xl:col-span-5 space-y-4">
          <div className="flex items-center gap-1.5 bg-white p-1.5 rounded-2xl border border-slate-200/90 shadow-saas">
            <button
              type="button"
              onClick={() => setActiveTab("ai_rewrite")}
              className={`flex-1 inline-flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl text-xs sm:text-sm font-semibold transition cursor-pointer ${
                activeTab === "ai_rewrite"
                  ? "bg-brand-indigo text-white shadow-xs"
                  : "text-slate-600 hover:bg-slate-50"
              }`}
            >
              <Sparkles className="w-3.5 h-3.5" />
              Summary &amp; AI
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("editor")}
              className={`flex-1 inline-flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl text-xs sm:text-sm font-semibold transition cursor-pointer ${
                activeTab === "editor"
                  ? "bg-brand-indigo text-white shadow-xs"
                  : "text-slate-600 hover:bg-slate-50"
              }`}
            >
              <Pencil className="w-3.5 h-3.5" />
              Skills &amp; Text
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("style")}
              className={`flex-1 inline-flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl text-xs sm:text-sm font-semibold transition cursor-pointer ${
                activeTab === "style"
                  ? "bg-brand-indigo text-white shadow-xs"
                  : "text-slate-600 hover:bg-slate-50"
              }`}
            >
              <Palette className="w-3.5 h-3.5" />
              Style
            </button>
          </div>

          {activeTab === "ai_rewrite" && (
            <div className="space-y-4">
              <div className="bg-gradient-to-br from-indigo-50/70 via-white to-emerald-50/50 rounded-2xl border border-slate-200/90 shadow-saas p-5 space-y-4">
                <div className="flex items-center justify-between gap-4">
                  <div className="space-y-1.5">
                    <span className="inline-flex items-center gap-1.5 text-xs font-bold text-emerald-800 bg-emerald-50 border border-emerald-200 px-2.5 py-0.5 rounded-full">
                      <Check className="w-3.5 h-3.5" />
                      Original Layout &amp; Alignment Preserved
                    </span>
                    <h3 className="text-base font-bold text-brand-slate leading-snug">
                      {scoreDelta > 0
                        ? `Match score boosted from ${result.before_score.toFixed(1)} to ${liveScore.toFixed(1)}`
                        : `Current match score: ${liveScore.toFixed(1)} (${keywordCoveragePct}% keyword coverage)`}
                    </h3>
                  </div>
                  <div className="shrink-0">
                    <MatchScoreGauge
                      score={liveScore}
                      size="sm"
                      delta={scoreDelta}
                    />
                  </div>
                </div>

                {remainingJobMissing.length > 0 && (
                  <div className="pt-2 border-t border-slate-200/70 space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-xs font-bold text-brand-slate">
                        Suggested Missing Job Skills ({remainingJobMissing.length})
                      </p>
                      <button
                        type="button"
                        onClick={() => addSkillToResume(remainingJobMissing.join(", "))}
                        className="text-[11px] font-bold text-brand-indigo hover:underline cursor-pointer"
                      >
                        + Apply All Missing
                      </button>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {remainingJobMissing.map((sk) => (
                        <button
                          key={sk}
                          type="button"
                          onClick={() => addSkillToResume(sk)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white hover:bg-indigo-50 border border-indigo-200 text-brand-indigo text-xs font-semibold transition cursor-pointer"
                        >
                          <Plus className="w-3 h-3" />
                          {sk}
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {result.added_skills.length > 0 && (
                  <div className="pt-2 border-t border-slate-200/70 space-y-2">
                    <p className="text-xs font-bold text-brand-slate">
                      Skills Added Into Resume ({result.added_skills.length})
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {result.added_skills.map((sk) => (
                        <span
                          key={sk}
                          className="px-2.5 py-1 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs font-semibold"
                        >
                          + {sk}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                <div className="pt-2 border-t border-slate-200/70 space-y-2">
                  <div className="flex items-center justify-between">
                    <p className="text-xs font-bold text-brand-slate">What Changed</p>
                    {history.length > 0 && (
                      <button
                        type="button"
                        onClick={handleUndo}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-brand-indigo hover:underline cursor-pointer"
                      >
                        <RotateCcw className="w-3 h-3" />
                        Undo Last Edit
                      </button>
                    )}
                  </div>
                  <ul className="space-y-1.5 text-xs text-slate-700 list-disc pl-4">
                    {result.changes_summary.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                </div>
              </div>

              {/* Conversational Multi-Turn AI Rewrite Thread */}
              {chatTurns.length > 0 && (
                <div className="space-y-3 max-h-[300px] overflow-y-auto pr-1">
                  {chatTurns.map((turn) => (
                    <div key={turn.id} className="space-y-2">
                      <div className="flex justify-end">
                        <div className="max-w-[85%] px-3.5 py-2 rounded-2xl rounded-br-sm bg-emerald-50 border border-emerald-200/80 text-xs font-medium text-emerald-950 shadow-2xs">
                          {turn.prompt}
                        </div>
                      </div>
                      <div className="rounded-2xl rounded-tl-sm bg-slate-50 border border-slate-200/90 p-3.5 space-y-2 shadow-2xs">
                        <div className="flex items-center justify-between gap-2">
                          <span className="inline-flex items-center gap-1.5 text-xs font-bold text-brand-slate">
                            {turn.changed === false ? (
                              <>
                                <Sparkles className="w-4 h-4 text-brand-indigo shrink-0" />
                                AI Assistant ({turn.updatedSection})
                              </>
                            ) : (
                              <>
                                <CheckCircle2 className="w-4 h-4 text-brand-emerald shrink-0" />
                                Done! Updated: {turn.updatedSection}
                              </>
                            )}
                          </span>
                          {turn.changed !== false && (
                            <button
                              type="button"
                              onClick={() => handleUndoTurn(turn)}
                              className="inline-flex items-center gap-1 text-[11px] font-semibold text-brand-indigo hover:underline cursor-pointer"
                            >
                              <RotateCcw className="w-3 h-3" />
                              Undo
                            </button>
                          )}
                        </div>
                        <p className="text-xs text-slate-700 leading-relaxed">
                          {turn.reply}
                        </p>
                        <div className="flex items-center gap-2 pt-0.5 text-slate-400">
                          <button
                            type="button"
                            onClick={() =>
                              setChatTurns((prev) =>
                                prev.map((t) =>
                                  t.id === turn.id
                                    ? { ...t, feedback: t.feedback === "up" ? null : "up" }
                                    : t
                                )
                              )
                            }
                            aria-label="Helpful tweak"
                            className={`p-1 rounded hover:bg-slate-200/60 transition cursor-pointer ${
                              turn.feedback === "up" ? "text-brand-emerald" : ""
                            }`}
                          >
                            <ThumbsUp className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              setChatTurns((prev) =>
                                prev.map((t) =>
                                  t.id === turn.id
                                    ? { ...t, feedback: t.feedback === "down" ? null : "down" }
                                    : t
                                )
                              )
                            }
                            aria-label="Needs improvement"
                            className={`p-1 rounded hover:bg-slate-200/60 transition cursor-pointer ${
                              turn.feedback === "down" ? "text-rose-500" : ""
                            }`}
                          >
                            <ThumbsDown className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            disabled={tweaking}
                            onClick={() => handleTweak(turn.prompt)}
                            aria-label="Re-run instruction"
                            title="Re-run instruction"
                            className="p-1 rounded hover:bg-slate-200/60 transition cursor-pointer disabled:opacity-50"
                          >
                            <RefreshCw className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              <div className="space-y-2">
                <div className="flex flex-wrap items-center justify-end gap-1.5">
                  {QUICK_PROMPTS.map((chip) => (
                    <button
                      key={chip}
                      type="button"
                      disabled={tweaking}
                      onClick={() => handleTweak(chip)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-indigo-50/90 hover:bg-indigo-100 border border-indigo-200/80 text-xs font-medium text-brand-indigo transition cursor-pointer disabled:opacity-50"
                    >
                      <span>{chip}</span>
                      <ArrowUp className="w-3 h-3" />
                    </button>
                  ))}
                </div>

                {/* Advanced 1-Click Section & Format Controls */}
                <div className="p-3 rounded-xl bg-slate-50/90 border border-slate-200/80 space-y-2">
                  <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                    Advanced Section &amp; Format Actions
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {[
                      ["Summary → Bullets", "Convert professional summary to bullet points"],
                      ["Restore Summary", "Restore original summary"],
                      ["Quantify Impact", "Quantify impact in my experience bullets"],
                      ["Remove Summary", "Remove the entire professional summary"],
                      ["Remove Projects", "Remove the projects"],
                    ].map(([label, cmd]) => (
                      <button
                        key={label}
                        type="button"
                        disabled={tweaking}
                        onClick={() => handleTweak(cmd)}
                        className={`px-2.5 py-1 rounded-lg border text-[11px] font-semibold transition cursor-pointer disabled:opacity-50 ${
                          label.startsWith("Remove")
                            ? "bg-white hover:bg-rose-50 border-rose-200 text-rose-700"
                            : "bg-white hover:bg-indigo-50 border-slate-200 text-brand-slate hover:text-brand-indigo"
                        }`}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  handleTweak(promptInput);
                }}
                className="bg-white rounded-2xl border-2 border-indigo-200 focus-within:border-brand-indigo p-3 shadow-saas transition"
              >
                <textarea
                  rows={2}
                  value={promptInput}
                  onChange={(e) => setPromptInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      handleTweak(promptInput);
                    }
                  }}
                  placeholder='Tell me how you’d like to tweak your resume (e.g. "Remove the entire professional summary", "Remove the projects", "Replace AIML Intern with SDE-1 in summary", "Change summary to 2 lines")...'
                  className="w-full resize-none text-xs sm:text-sm text-brand-slate placeholder:text-slate-400 focus:outline-none bg-transparent"
                />
                {voiceStatus && (
                  <p className="text-[11px] text-amber-700 pt-1">{voiceStatus}</p>
                )}
                <div className="flex items-center justify-between gap-2 pt-1.5">
                  <span className="text-[11px] text-slate-400">
                    AI Rewrite remembers your session edits &amp; keeps your layout intact
                  </span>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <button
                      type="button"
                      onClick={toggleVoiceInput}
                      title={listening ? "Stop voice input" : "Speak instruction"}
                      aria-label={listening ? "Stop voice input" : "Speak instruction"}
                      className={`w-8 h-8 rounded-full inline-flex items-center justify-center border transition cursor-pointer ${
                        listening
                          ? "bg-rose-500 border-rose-500 text-white animate-pulse"
                          : "bg-slate-50 hover:bg-slate-100 border-slate-200 text-slate-600"
                      }`}
                    >
                      {listening ? (
                        <MicOff className="w-4 h-4" />
                      ) : (
                        <Mic className="w-4 h-4" />
                      )}
                    </button>
                    <button
                      type="submit"
                      disabled={!promptInput.trim() || tweaking}
                      className="w-8 h-8 rounded-full bg-brand-indigo hover:bg-indigo-700 disabled:bg-indigo-100 disabled:text-slate-400 text-white inline-flex items-center justify-center transition cursor-pointer"
                      aria-label="Send rewrite instruction"
                    >
                      {tweaking ? (
                        <Loader2 className="w-4 h-4 animate-spin" />
                      ) : (
                        <ArrowUp className="w-4 h-4" />
                      )}
                    </button>
                  </div>
                </div>
              </form>
            </div>
          )}

          {activeTab === "editor" && (
            <div className="bg-white rounded-2xl border border-slate-200/90 shadow-saas p-5 space-y-5 max-h-[650px] overflow-y-auto">
              {history.length > 0 && (
                <div className="flex justify-end">
                  <button
                    type="button"
                    onClick={handleUndo}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-brand-indigo hover:underline cursor-pointer"
                  >
                    <RotateCcw className="w-3 h-3" />
                    Undo Last Edit
                  </button>
                </div>
              )}

              {/* Quick Section Controls inside Editor */}
              <div className="p-3 rounded-xl bg-slate-50 border border-slate-200/80 space-y-2">
                <p className="text-[11px] font-bold text-brand-slate uppercase tracking-wide">
                  Resume Sections (Quick Actions)
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {(
                    [
                      ["Summary", "summary", "Remove the entire professional summary"],
                      ["Projects", "project", "Remove the projects"],
                      ["Experience", "experience|work history", "Remove work experience"],
                      ["Education", "education", "Remove education"],
                      ["Certifications", "certification|certificate", "Remove certifications"],
                    ] as const
                  ).map(([secLabel, regexStr, rmCmd]) => {
                    const active = new RegExp(regexStr, "i").test(
                      result.tailored_raw_text || result.original_raw_text || ""
                    );
                    return active ? (
                      <button
                        key={secLabel}
                        type="button"
                        disabled={tweaking}
                        onClick={() => handleTweak(rmCmd)}
                        title={`Click to remove ${secLabel} section`}
                        className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-emerald-50 hover:bg-rose-50 border border-emerald-200 hover:border-rose-200 text-emerald-900 hover:text-rose-800 text-xs font-semibold transition cursor-pointer"
                      >
                        <Check className="w-3 h-3" />
                        <span>{secLabel}</span>
                      </button>
                    ) : (
                      <span
                        key={secLabel}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-slate-200 text-slate-400 text-xs"
                      >
                        {secLabel} (Removed)
                      </span>
                    );
                  })}
                  {result.original_summary && !result.tailored_summary && (
                    <button
                      type="button"
                      disabled={tweaking}
                      onClick={() => handleTweak("Restore original summary")}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-indigo-50 hover:bg-indigo-100 border border-indigo-200 text-brand-indigo text-xs font-semibold transition cursor-pointer"
                    >
                      <RotateCcw className="w-3 h-3" />
                      Restore Summary
                    </button>
                  )}
                </div>
              </div>

              <div className="space-y-2">
                <label className="text-xs font-bold text-brand-slate uppercase tracking-wide">
                  Added Missing &amp; Core Skills
                </label>
                <div className="flex flex-wrap gap-1.5">
                  {result.tailored_skills.map((skill) => {
                    const isAdded = result.added_skills.some(
                      (s) => s.toLowerCase() === skill.toLowerCase()
                    );
                    return (
                      <span
                        key={skill}
                        className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-medium border ${
                          isAdded
                            ? "bg-emerald-50 text-emerald-900 border-emerald-200 font-semibold"
                            : "bg-indigo-50 text-brand-indigo border-indigo-100"
                        }`}
                      >
                        {isAdded ? `+ ${skill}` : skill}
                        <button
                          type="button"
                          onClick={() => removeSkillFromResume(skill)}
                          className="opacity-60 hover:text-rose-600 cursor-pointer"
                          aria-label={`Remove ${skill}`}
                        >
                          ×
                        </button>
                      </span>
                    );
                  })}
                </div>
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    addSkillToResume(newSkillInput);
                    setNewSkillInput("");
                  }}
                  className="flex gap-2"
                >
                  <input
                    value={newSkillInput}
                    onChange={(e) => setNewSkillInput(e.target.value)}
                    placeholder="Add a required skill..."
                    className="flex-1 px-3 py-1.5 rounded-xl border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
                  />
                  <button
                    type="submit"
                    className="px-3 py-1.5 rounded-xl bg-brand-indigo text-white text-xs font-semibold hover:bg-indigo-700 cursor-pointer inline-flex items-center gap-1"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    Add
                  </button>
                </form>
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <label className="text-xs font-bold text-brand-slate uppercase tracking-wide">
                    Professional Summary
                  </label>
                  <button
                    type="button"
                    disabled={tweaking}
                    onClick={() => handleTweak("Change the professional summary into 2 concise lines")}
                    className="text-[11px] font-semibold text-brand-indigo hover:underline cursor-pointer disabled:opacity-50"
                  >
                    Auto-Condense to 2 Lines
                  </button>
                </div>
                <textarea
                  rows={4}
                  value={result.tailored_summary || ""}
                  onChange={(e) => {
                    const nextVal = e.target.value;
                    let nextRaw = result.tailored_raw_text || result.original_raw_text || "";
                    if (result.tailored_summary && nextRaw.includes(result.tailored_summary)) {
                      nextRaw = nextRaw.replace(result.tailored_summary, nextVal);
                    }
                    setCustomTextEdited(true);
                    commitChange({
                      ...result,
                      tailored_summary: nextVal,
                      tailored_raw_text: nextRaw,
                    });
                  }}
                  placeholder="Edit your professional summary directly or use AI Rewrite..."
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs leading-relaxed focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
                />
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-bold text-brand-slate uppercase tracking-wide">
                  Full Resume Text (Preserved)
                </label>
                <textarea
                  rows={14}
                  value={result.tailored_raw_text || ""}
                  onChange={(e) => {
                    setCustomTextEdited(true);
                    commitChange({
                      ...result,
                      tailored_raw_text: e.target.value,
                    });
                  }}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs font-mono leading-relaxed focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
                />
              </div>

              {result.customized_bullets.length > 0 && (
                <div className="space-y-2">
                  <label className="text-xs font-bold text-brand-slate uppercase tracking-wide">
                    Extracted Experience Bullets
                  </label>
                  <div className="space-y-2">
                    {result.customized_bullets.map((bullet, idx) => (
                      <div key={idx} className="flex items-start gap-2">
                        <textarea
                          rows={2}
                          value={bullet}
                          onChange={(e) => {
                            const next = [...result.customized_bullets];
                            next[idx] = e.target.value;
                            commitChange({ ...result, customized_bullets: next });
                          }}
                          className="flex-1 px-3 py-2 rounded-xl border border-slate-200 text-xs leading-relaxed focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
                        />
                        <button
                          type="button"
                          onClick={() =>
                            commitChange({
                              ...result,
                              customized_bullets: result.customized_bullets.filter(
                                (_, i) => i !== idx
                              ),
                            })
                          }
                          className="p-2 text-slate-400 hover:text-rose-600 cursor-pointer"
                          aria-label="Delete bullet"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {activeTab === "style" && (
            <div className="bg-white rounded-2xl border border-slate-200/90 shadow-saas p-5 space-y-5">
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <p className="text-xs font-bold text-brand-slate uppercase tracking-wide">
                    Executive Style Presets
                  </p>
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-indigo-50 text-brand-indigo text-[10px] font-bold">
                    <Sparkles className="w-3 h-3" />
                    ACTIVE
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  {(
                    [
                      ["original", "Original PDF"],
                      ["indigo", "Classic Navy"],
                      ["slate", "Executive Slate"],
                      ["emerald", "Clean Emerald"],
                    ] as const
                  ).map(([val, label]) => (
                    <button
                      key={val}
                      type="button"
                      onClick={() => setStyle((s) => ({ ...s, accentColor: val }))}
                      className={`py-2 px-2.5 rounded-xl border text-xs font-semibold cursor-pointer ${
                        style.accentColor === val
                          ? "bg-indigo-50 border-brand-indigo text-brand-indigo"
                          : "bg-white border-slate-200 text-slate-600"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="space-y-2">
                <p className="text-xs font-bold text-brand-slate uppercase tracking-wide">
                  Typography
                </p>
                <div className="grid grid-cols-3 gap-2">
                  {(
                    [
                      ["sans", "Modern Sans"],
                      ["serif", "Classic Serif"],
                      ["mono", "Tech Mono"],
                    ] as const
                  ).map(([val, label]) => (
                    <button
                      key={val}
                      type="button"
                      onClick={() => setStyle((s) => ({ ...s, fontFamily: val }))}
                      className={`py-2 px-2.5 rounded-xl border text-xs font-semibold cursor-pointer ${
                        style.fontFamily === val
                          ? "bg-indigo-50 border-brand-indigo text-brand-indigo"
                          : "bg-white border-slate-200 text-slate-600"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="pt-2 border-t border-slate-100 space-y-3">
                <label className="flex items-center justify-between text-xs sm:text-sm font-medium text-brand-slate cursor-pointer">
                  <span>Highlight added skills in green</span>
                  <input
                    type="checkbox"
                    checked={style.highlightChanges}
                    onChange={(e) =>
                      setStyle((s) => ({
                        ...s,
                        highlightChanges: e.target.checked,
                      }))
                    }
                    className="accent-brand-indigo w-4 h-4"
                  />
                </label>
                <label className="flex items-center justify-between text-xs sm:text-sm font-medium text-brand-slate cursor-pointer">
                  <span>Fit to one page</span>
                  <input
                    type="checkbox"
                    checked={style.fitToOnePage}
                    onChange={(e) =>
                      setStyle((s) => ({ ...s, fitToOnePage: e.target.checked }))
                    }
                    className="accent-brand-indigo w-4 h-4"
                  />
                </label>
              </div>
            </div>
          )}
        </div>

        {/* Right Column: Live 1-to-1 Resume Paper Preview */}
        <div className="xl:col-span-7 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3 bg-white px-4 py-2.5 rounded-2xl border border-slate-200/90 shadow-saas">
            <div className="flex items-center gap-2 min-w-0">
              {editingFilename ? (
                <input
                  autoFocus
                  value={filename}
                  onChange={(e) => setFilename(e.target.value)}
                  onBlur={() => setEditingFilename(false)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") setEditingFilename(false);
                  }}
                  className="px-2.5 py-1 rounded-lg border border-brand-indigo text-xs sm:text-sm font-semibold text-brand-slate focus:outline-none"
                />
              ) : (
                <button
                  type="button"
                  onClick={() => setEditingFilename(true)}
                  className="inline-flex items-center gap-1.5 text-xs sm:text-sm font-semibold text-brand-slate hover:text-brand-indigo truncate max-w-[220px] cursor-pointer"
                  title="Rename tailored resume"
                >
                  <span className="truncate">{filename}</span>
                  <Pencil className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                </button>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2.5 text-xs font-semibold text-slate-700">
              <div className="inline-flex items-center rounded-lg bg-slate-100 p-0.5">
                {(
                  [
                    ["diff", "Highlights"],
                    ["split", "Split Diff"],
                    ["clean", "Clean"],
                    ["original", "Original"],
                  ] as const
                ).map(([m, label]) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setPreviewMode(m)}
                    className={`px-2 py-1 rounded-md text-[11px] transition cursor-pointer inline-flex items-center gap-1 ${
                      previewMode === m
                        ? "bg-white text-brand-indigo shadow-2xs font-bold"
                        : "text-slate-600 hover:text-brand-slate"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>

              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <span>Edit</span>
                <button
                  type="button"
                  role="switch"
                  aria-checked={editOnResume}
                  onClick={() => {
                    setPreviewMode("clean");
                    setEditOnResume((v) => !v);
                  }}
                  className={`w-8 h-4.5 rounded-full transition p-0.5 cursor-pointer ${
                    editOnResume ? "bg-brand-indigo" : "bg-slate-200"
                  }`}
                >
                  <span
                    className={`block w-3.5 h-3.5 rounded-full bg-white shadow-sm transition ${
                      editOnResume ? "translate-x-3.5" : "translate-x-0"
                    }`}
                  />
                </button>
              </label>

              <button
                type="button"
                onClick={() =>
                  setStyle((s) => ({ ...s, fitToOnePage: !s.fitToOnePage }))
                }
                className={`inline-flex items-center gap-1 px-2 py-1 rounded-lg border transition cursor-pointer ${
                  style.fitToOnePage
                    ? "bg-indigo-50 border-indigo-200 text-brand-indigo"
                    : "border-transparent hover:bg-slate-100 text-slate-700"
                }`}
              >
                <FileText className="w-3.5 h-3.5" />
                Fit 1 Page
              </button>
            </div>
          </div>

          {/* Unified Candidate ATS Readiness Scorecard */}
          <div className="rounded-2xl bg-gradient-to-r from-slate-950 via-indigo-950 to-emerald-950 border border-indigo-400/35 p-3.5 text-white shadow-md space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="inline-flex items-center gap-1.5 font-bold text-emerald-200">
                <ShieldCheck className="w-4 h-4 text-brand-emerald" />
                Candidate ATS Readiness Scorecard
              </span>
              <span className="px-2.5 py-0.5 rounded-full bg-emerald-500/20 border border-emerald-400/40 text-emerald-200 text-[11px] font-bold">
                Live Parse &amp; Format Verified
              </span>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
              <div className="rounded-xl bg-white/10 border border-white/15 px-3 py-2">
                <p className="text-[10px] uppercase tracking-wider text-slate-300">
                  Keyword Match
                </p>
                <p className="text-sm font-extrabold text-emerald-300 tabular-nums">
                  {keywordCoveragePct}% ({result.added_skills.length} added)
                </p>
              </div>
              <div className="rounded-xl bg-white/10 border border-white/15 px-3 py-2">
                <p className="text-[10px] uppercase tracking-wider text-slate-300">
                  Format Integrity
                </p>
                <p className="text-sm font-extrabold text-white">100% Kept</p>
              </div>
              <div className="rounded-xl bg-white/10 border border-white/15 px-3 py-2">
                <p className="text-[10px] uppercase tracking-wider text-slate-300">
                  1-Page Fit
                </p>
                <p className="text-sm font-extrabold text-sky-200">
                  {style.fitToOnePage ? "Auto-Balanced" : "Multi-Page"}
                </p>
              </div>
              <div className="rounded-xl bg-white/10 border border-white/15 px-3 py-2">
                <p className="text-[10px] uppercase tracking-wider text-slate-300">
                  Recruiter Scan
                </p>
                <p className="text-sm font-extrabold text-amber-300">
                  Ready ({liveScore.toFixed(1)}/10)
                </p>
              </div>
            </div>
          </div>

          <div className="relative bg-slate-100/80 rounded-2xl border border-slate-200/80 p-4 sm:p-6 overflow-auto max-h-[680px]">
            {previewMode === "split" ? (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="bg-white rounded-lg border border-slate-200 p-4 space-y-2 shadow-xs">
                  <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500 border-b pb-1">
                    Before (Original Uploaded Resume)
                  </p>
                  <pre className="whitespace-pre-wrap text-[11px] leading-relaxed text-slate-700 font-sans">
                    {result.original_raw_text || "Original text unavailable"}
                  </pre>
                </div>
                <div className="bg-white rounded-lg border border-emerald-200 p-4 space-y-2 shadow-xs">
                  <p className="text-[11px] font-bold uppercase tracking-wider text-emerald-700 border-b border-emerald-100 pb-1">
                    After (+{result.added_skills.length} Added Skills)
                  </p>
                  <div className="text-[11px] leading-relaxed text-slate-800 whitespace-pre-wrap">
                    {highlightAddedSkillsInLine(
                      result.tailored_raw_text || result.original_raw_text || "",
                      result.added_skills,
                      true
                    )}
                  </div>
                </div>
              </div>
            ) : (
            <div
              ref={paperRef}
              className={`bg-white mx-auto shadow-saas-lg border border-slate-200/80 rounded-md p-6 sm:p-8 text-slate-900 transition-all ${fontClass}`}
              style={{
                maxWidth: "760px",
                zoom: zoom / 100,
              }}
            >
              {editOnResume ? (
                <textarea
                  rows={28}
                  value={result.tailored_raw_text || result.original_raw_text || ""}
                  onChange={(e) => {
                    setCustomTextEdited(true);
                    commitChange({
                      ...result,
                      tailored_raw_text: e.target.value,
                    });
                  }}
                  className="w-full p-3 rounded-lg border border-indigo-300 bg-indigo-50/20 text-xs leading-relaxed focus:outline-none font-mono"
                />
              ) : useStructuredLayout ? (
                <div className="leading-[1.35]">
                  {displayedLayoutRows.map((row, idx) => {
                    const topMargin = style.fitToOnePage
                      ? Math.min(4, row.gap_top * 0.6)
                      : Math.min(10, row.gap_top * 0.85);
                    const headingColor =
                      style.accentColor === "original"
                        ? row.spans?.[0]?.color || "#000000"
                        : style.accentColor === "emerald"
                        ? "#065f46"
                        : style.accentColor === "slate"
                        ? "#0f172a"
                        : "#1f3a5f";

                    if (row.is_heading) {
                      return (
                        <div
                          key={idx}
                          style={{
                            marginTop: `${Math.max(8, topMargin)}px`,
                            marginBottom: "4px",
                            paddingBottom: "2px",
                            borderBottom: `1.5px solid ${headingColor}`,
                            color: headingColor,
                          }}
                        >
                          {renderLayoutSpans(
                            row.spans.map((sp) => ({ ...sp, color: headingColor })),
                            showHighlight
                          )}
                        </div>
                      );
                    }

                    if (row.align === "center") {
                      return (
                        <div
                          key={idx}
                          className="text-center"
                          style={{ marginTop: `${topMargin * 0.6}px` }}
                        >
                          {renderLayoutSpans(row.spans, showHighlight)}
                        </div>
                      );
                    }

                    if (row.align === "split") {
                      return (
                        <div
                          key={idx}
                          className="flex items-baseline justify-between gap-4"
                          style={{
                            marginTop: `${topMargin * 0.6}px`,
                            paddingLeft: `${row.indent}px`,
                          }}
                        >
                          <div className="min-w-0">
                            {renderLayoutSpans(row.spans, showHighlight)}
                          </div>
                          <div className="shrink-0 text-right">
                            {renderLayoutSpans(row.right_spans || [], showHighlight)}
                          </div>
                        </div>
                      );
                    }

                    return (
                      <div
                        key={idx}
                        style={{
                          marginTop: `${topMargin * 0.45}px`,
                          paddingLeft: `${row.indent}px`,
                        }}
                      >
                        {renderLayoutSpans(row.spans, showHighlight)}
                      </div>
                    );
                  })}
                </div>
              ) : activeRawText.trim() ? (
                <div className="space-y-1 text-[12px] leading-normal">
                  {rawLines.map((rawLine, idx) => {
                    const line = rawLine.trim();
                    if (!line) return <div key={idx} className="h-1.5" />;
                    const norm = line.replace(/:$/, "").toLowerCase();
                    if (idx === 0 && line.split(/\s+/).length <= 6) {
                      return (
                        <h1
                          key={idx}
                          className="text-lg sm:text-xl font-bold tracking-wide uppercase text-brand-slate text-center pb-1"
                        >
                          {line}
                        </h1>
                      );
                    }
                    if (
                      idx > 0 &&
                      idx <= 3 &&
                      (line.includes("@") || line.includes("|") || line.includes("http"))
                    ) {
                      return (
                        <p
                          key={idx}
                          className="text-[11px] text-brand-muted text-center pb-1"
                        >
                          {line}
                        </p>
                      );
                    }
                    if (
                      KNOWN_HEADINGS.has(norm) ||
                      (line === line.toUpperCase() && line.length <= 45 && /[A-Z]/.test(line))
                    ) {
                      return (
                        <h2
                          key={idx}
                          className={`text-xs font-bold tracking-wider uppercase border-b pb-0.5 pt-2.5 ${accentHeadingClass}`}
                        >
                          {line}
                        </h2>
                      );
                    }
                    if (/^[•\-*▪●–◦‣]/.test(line)) {
                      const cleanBullet = line.replace(/^[•\-*▪●–◦‣\s]+/, "");
                      return (
                        <div key={idx} className="flex items-start gap-2 pl-2">
                          <span className="text-slate-500 mt-0.5">•</span>
                          <span className="flex-1">
                            {highlightAddedSkillsInLine(
                              cleanBullet,
                              result.added_skills,
                              showHighlight
                            )}
                          </span>
                        </div>
                      );
                    }
                    return (
                      <p key={idx}>
                        {highlightAddedSkillsInLine(
                          line,
                          result.added_skills,
                          showHighlight
                        )}
                      </p>
                    );
                  })}
                </div>
              ) : (
                <p className="text-xs text-brand-muted">
                  No resume text found. Please re-upload a text-based PDF or DOCX in
                  Resume Studio.
                </p>
              )}
            </div>
            )}

            <div className="sticky bottom-2 flex justify-center pointer-events-none mt-4">
              <div className="pointer-events-auto inline-flex items-center gap-3 px-4 py-1.5 rounded-full bg-white border border-slate-200 shadow-md text-xs font-semibold text-brand-slate">
                <span>1/1</span>
                <button
                  type="button"
                  onClick={() => setZoom((z) => Math.max(75, z - 10))}
                  className="px-1.5 hover:text-brand-indigo cursor-pointer"
                  aria-label="Zoom out"
                >
                  −
                </button>
                <span className="tabular-nums w-10 text-center">{zoom}%</span>
                <button
                  type="button"
                  onClick={() => setZoom((z) => Math.min(125, z + 10))}
                  className="px-1.5 hover:text-brand-indigo cursor-pointer"
                  aria-label="Zoom in"
                >
                  +
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>

      {applyFeedback && (
        <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-xs font-medium text-emerald-900 flex flex-wrap items-center justify-center gap-3">
          <span>{applyFeedback}</span>
          {activeJob?.company_name && (
            <Link
              href={`/interview?company=${encodeURIComponent(activeJob.company_name)}`}
              className="font-bold text-brand-indigo hover:underline"
            >
              Prep {activeJob.company_name} Interview →
            </Link>
          )}
        </div>
      )}

      {/* Bottom Action Footer */}
      <div className="flex flex-wrap items-center justify-center gap-3 pt-1">
        <button
          type="button"
          onClick={onBack}
          className="w-10 h-10 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-brand-slate inline-flex items-center justify-center transition cursor-pointer shadow-2xs"
          aria-label="Back to Align Your Resume"
        >
          <ArrowLeft className="w-4 h-4" />
        </button>

        <button
          type="button"
          onClick={handleCopyText}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-white hover:bg-slate-50 border border-slate-300 text-brand-slate font-semibold text-sm shadow-2xs transition cursor-pointer"
        >
          {copied ? (
            <Check className="w-4 h-4 text-brand-emerald" />
          ) : (
            <Copy className="w-4 h-4" />
          )}
          {copied ? "Copied!" : "Copy Text"}
        </button>

        <button
          type="button"
          onClick={handleDownloadPdf}
          disabled={downloadingPdf}
          className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-gradient-to-r from-slate-900 to-indigo-900 hover:opacity-95 text-white border border-indigo-500/40 font-semibold text-sm shadow-2xs transition cursor-pointer disabled:opacity-50"
        >
          {downloadingPdf ? (
            <Loader2 className="w-4 h-4 animate-spin" />
          ) : (
            <Download className="w-4 h-4" />
          )}
          <span>Download PDF</span>
        </button>

        <button
          type="button"
          onClick={handleDownloadDocx}
          disabled={downloadingDocx}
          className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-white hover:bg-slate-50 border border-slate-300 text-brand-slate font-semibold text-sm shadow-2xs transition cursor-pointer disabled:opacity-50"
        >
          {downloadingDocx ? (
            <Loader2 className="w-4 h-4 animate-spin" />
          ) : (
            <Download className="w-4 h-4" />
          )}
          Download DOCX
        </button>

        <button
          type="button"
          onClick={handleApplyNow}
          disabled={applying}
          className="inline-flex items-center gap-2 px-7 py-2.5 rounded-xl bg-brand-indigo hover:bg-indigo-700 text-white font-semibold text-sm shadow-sm shadow-indigo-500/25 transition cursor-pointer disabled:opacity-50"
        >
          <Zap className="w-4 h-4 fill-current" />
          Apply Now
          <ExternalLink className="w-3.5 h-3.5" />
        </button>
      </div>
    </div>
  );
}
