"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Clock,
  Code2,
  Flag,
  Loader2,
  Mic,
  MicOff,
  Play,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Volume2,
  VolumeX,
} from "lucide-react";
import { apiClient } from "@/lib/api-client";
import { Card } from "@/components/ui/Card";
import { Skeleton } from "@/components/ui/Feedback";
import {
  CodeEvaluation,
  MockQuestion,
  MockSessionDetail,
} from "@/components/modules/mock-interview/types";

function formatTimer(seconds: number): string {
  const safe = Math.max(0, Math.floor(seconds));
  const mins = Math.floor(safe / 60);
  const secs = safe % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

function roundBadge(round: string) {
  if (round === "coding") return { label: "Coding Challenge", cls: "bg-violet-50 border-violet-200 text-violet-800" };
  if (round === "case_study") return { label: "Case Study", cls: "bg-amber-50 border-amber-200 text-amber-800" };
  return { label: "Verbal Q&A", cls: "bg-indigo-50 border-indigo-200 text-brand-indigo" };
}

export default function MockInterviewRoomPage() {
  const params = useParams<{ sessionId: string }>();
  const router = useRouter();
  const sessionId = params?.sessionId || "";

  const [session, setSession] = useState<MockSessionDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Room flow state: readiness gate -> active workspace
  const [phase, setPhase] = useState<"readiness" | "active">("readiness");
  const [currentIdx, setCurrentIdx] = useState(0);
  const [remainingSeconds, setRemainingSeconds] = useState(600);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [confirmFinishEarly, setConfirmFinishEarly] = useState(false);

  // Answer / Coding inputs
  const [answerText, setAnswerText] = useState("");
  const [codeLang, setCodeLang] = useState("python");
  const [codeText, setCodeText] = useState("");
  const [codeExplanation, setCodeExplanation] = useState("");
  const [codeEval, setCodeEval] = useState<CodeEvaluation | null>(null);
  const [runningCode, setRunningCode] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [nextLoading, setNextLoading] = useState(false);
  const [completing, setCompleting] = useState(false);
  const [lastFeedbackBanner, setLastFeedbackBanner] = useState<string | null>(null);

  // Voice AI / Audio-only microphone readiness & AI TTS playback state (zero video/voice cloning)
  const [voiceMuted, setVoiceMuted] = useState(false);
  const [isAiSpeaking, setIsAiSpeaking] = useState(false);
  const [micLevel, setMicLevel] = useState(0);
  const [micTesting, setMicTesting] = useState(false);
  const [micPassed, setMicPassed] = useState(false);
  const [recordingAnswer, setRecordingAnswer] = useState(false);
  const [transcribingAudio, setTranscribingAudio] = useState(false);

  const micStreamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const rafRef = useRef<number | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const speechRecRef = useRef<any>(null);
  const audioChunksRef = useRef<Blob[]>([]);

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const ttsBlobCacheRef = useRef<Map<string, string>>(new Map());
  const speakRequestIdRef = useRef(0);
  const isAiSpeakingRef = useRef(false);
  const micMutedByAiRef = useRef(false);
  const wasSpeechRecListeningRef = useRef(false);
  const speechSafetyTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const echoTailTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const lastAutoSpokenKeyRef = useRef<string | null>(null);

  const unlockBrowserAudio = useCallback(() => {
    if (typeof window === "undefined") return;
    try {
      const AudioCtx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
      if (AudioCtx) {
        const ctx = new AudioCtx();
        if (ctx.state === "suspended") {
          void ctx.resume();
        }
        const buf = ctx.createBuffer(1, 1, 22050);
        const src = ctx.createBufferSource();
        src.buffer = buf;
        src.connect(ctx.destination);
        src.start(0);
        window.setTimeout(() => {
          void ctx.close().catch(() => {});
        }, 250);
      }
      if ("speechSynthesis" in window) {
        window.speechSynthesis.getVoices();
      }
      window.sessionStorage.setItem("job360_mock_audio_unlocked", "1");
    } catch {
      // Best-effort browser audio unlock
    }
  }, []);

  const stopMicDiagnostics = useCallback(() => {
    if (rafRef.current) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
    if (micStreamRef.current) {
      micStreamRef.current.getTracks().forEach((t) => t.stop());
      micStreamRef.current = null;
    }
    setMicTesting(false);
    setMicLevel(0);
  }, []);

  const stopVoiceCapture = useCallback(() => {
    wasSpeechRecListeningRef.current = false;
    if (speechRecRef.current) {
      try {
        speechRecRef.current.stop();
      } catch {
        // Ignore already stopped
      }
      speechRecRef.current = null;
    }
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      try {
        mediaRecorderRef.current.stop();
      } catch {
        // Ignore
      }
    }
    setRecordingAnswer(false);
  }, []);

  const stopAiSpeech = useCallback(() => {
    speakRequestIdRef.current += 1;
    if (speechSafetyTimerRef.current) {
      clearTimeout(speechSafetyTimerRef.current);
      speechSafetyTimerRef.current = null;
    }
    if (echoTailTimerRef.current) {
      clearTimeout(echoTailTimerRef.current);
      echoTailTimerRef.current = null;
    }
    if (audioRef.current) {
      try {
        audioRef.current.onended = null;
        audioRef.current.onerror = null;
        audioRef.current.pause();
        audioRef.current.currentTime = 0;
      } catch {
        // Ignore cleanup error
      }
      audioRef.current = null;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      try {
        window.speechSynthesis.cancel();
      } catch {
        // Ignore
      }
    }
    isAiSpeakingRef.current = false;
    micMutedByAiRef.current = false;
    setIsAiSpeaking(false);
  }, []);

  useEffect(() => {
    return () => {
      stopAiSpeech();
      stopMicDiagnostics();
      stopVoiceCapture();
      ttsBlobCacheRef.current.forEach((url) => {
        try {
          URL.revokeObjectURL(url);
        } catch {
          // Ignore
        }
      });
      ttsBlobCacheRef.current.clear();
    };
  }, [stopAiSpeech, stopMicDiagnostics, stopVoiceCapture]);

  const resumeSttAfterAiEcho = useCallback((restartRecognitionFn?: () => void) => {
    if (echoTailTimerRef.current) {
      clearTimeout(echoTailTimerRef.current);
    }
    echoTailTimerRef.current = setTimeout(() => {
      micMutedByAiRef.current = false;
      if (micStreamRef.current) {
        micStreamRef.current.getAudioTracks().forEach((t) => {
          t.enabled = true;
        });
      }
      if (wasSpeechRecListeningRef.current && restartRecognitionFn) {
        wasSpeechRecListeningRef.current = false;
        restartRecognitionFn();
      }
    }, 450);
  }, []);

  const startSpeechRecognitionCapture = useCallback(
    (seedText?: string) => {
      if (typeof window === "undefined") return false;
      const SpeechRec =
        (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
      if (!SpeechRec) return false;
      try {
        const rec = new SpeechRec();
        rec.continuous = true;
        rec.interimResults = true;
        const langMap: Record<string, string> = {
          English: "en-US",
          Hindi: "hi-IN",
          Spanish: "es-ES",
          French: "fr-FR",
          German: "de-DE",
        };
        rec.lang = langMap[session?.language || "English"] || "en-US";
        const baseText = (seedText ?? answerText).trim();
        rec.onresult = (event: any) => {
          if (micMutedByAiRef.current || isAiSpeakingRef.current) return;
          let spoken = "";
          for (let i = 0; i < event.results.length; i++) {
            spoken += event.results[i][0].transcript + " ";
          }
          setAnswerText((baseText ? `${baseText} ` : "") + spoken.trim());
        };
        rec.onerror = () => setRecordingAnswer(false);
        rec.onend = () => setRecordingAnswer(false);
        speechRecRef.current = rec;
        rec.start();
        setRecordingAnswer(true);
        return true;
      } catch {
        return false;
      }
    },
    [answerText, session?.language]
  );

  const speakAIQuestion = useCallback(
    async (rawText: string, forceSpeak = false) => {
      if (typeof window === "undefined") return;
      if (voiceMuted && !forceSpeak) return;

      const cleanText = (rawText || "").replace(/^\[[^\]]+\]\s*/, "").trim();
      if (!cleanText) return;

      // Cancel prior audio/speech immediately and pause STT mic during playback
      stopAiSpeech();
      const reqId = speakRequestIdRef.current;

      if (speechRecRef.current) {
        wasSpeechRecListeningRef.current = true;
        try {
          speechRecRef.current.stop();
        } catch {
          // Ignore
        }
        speechRecRef.current = null;
        setRecordingAnswer(false);
      }
      micMutedByAiRef.current = true;
      if (micStreamRef.current) {
        micStreamRef.current.getAudioTracks().forEach((t) => {
          t.enabled = false;
        });
      }

      isAiSpeakingRef.current = true;
      setIsAiSpeaking(true);

      const finishPlayback = () => {
        if (reqId !== speakRequestIdRef.current) return;
        if (speechSafetyTimerRef.current) {
          clearTimeout(speechSafetyTimerRef.current);
          speechSafetyTimerRef.current = null;
        }
        isAiSpeakingRef.current = false;
        setIsAiSpeaking(false);
        audioRef.current = null;
        resumeSttAfterAiEcho(() => {
          if (phase === "active" && session?.interview_format === "voice_ai") {
            startSpeechRecognitionCapture();
          }
        });
      };

      const speakWithBrowserFallback = () => {
        if (reqId !== speakRequestIdRef.current) return;
        if (!("speechSynthesis" in window)) {
          finishPlayback();
          return;
        }
        try {
          window.speechSynthesis.cancel();
          const utter = new SpeechSynthesisUtterance(cleanText);
          const langMap: Record<string, string> = {
            English: "en-US",
            Hindi: "hi-IN",
            Spanish: "es-ES",
            French: "fr-FR",
            German: "de-DE",
          };
          const targetLang = langMap[session?.language || "English"] || "en-US";
          utter.lang = targetLang;
          utter.rate = 0.98;
          const voices = window.speechSynthesis.getVoices();
          if (voices.length > 0) {
            const langPrefix = targetLang.split("-")[0].toLowerCase();
            const matched =
              voices.find((v) => v.lang.toLowerCase() === targetLang.toLowerCase()) ||
              voices.find((v) => v.lang.toLowerCase().startsWith(langPrefix));
            if (matched) utter.voice = matched;
          }
          utter.onend = () => finishPlayback();
          utter.onerror = () => finishPlayback();

          const wordCount = Math.max(1, cleanText.split(/\s+/).length);
          const safetyMs = Math.max(4000, Math.min(35000, wordCount * 500 + 3000));
          speechSafetyTimerRef.current = setTimeout(() => {
            if (reqId === speakRequestIdRef.current && isAiSpeakingRef.current) {
              try {
                window.speechSynthesis.cancel();
              } catch {
                // Ignore
              }
              finishPlayback();
            }
          }, safetyMs);

          window.speechSynthesis.speak(utter);
        } catch {
          finishPlayback();
        }
      };

      try {
        const langKey = session?.language || "English";
        const cacheKey = `${langKey}::${cleanText}`;
        let audioUrl = ttsBlobCacheRef.current.get(cacheKey);
        if (!audioUrl) {
          const res = await apiClient.post(
            "/mock-interview/tts",
            { text: cleanText, language: langKey },
            { responseType: "blob" }
          );
          if (reqId !== speakRequestIdRef.current) return;
          const blob: Blob = res.data;
          if (!(blob instanceof Blob) || !blob.type.startsWith("audio/") || blob.size < 100) {
            speakWithBrowserFallback();
            return;
          }
          audioUrl = URL.createObjectURL(blob);
          ttsBlobCacheRef.current.set(cacheKey, audioUrl);
        }

        if (reqId !== speakRequestIdRef.current) return;
        const audio = new Audio(audioUrl);
        audioRef.current = audio;
        audio.onended = () => finishPlayback();
        audio.onerror = () => {
          if (reqId !== speakRequestIdRef.current) return;
          ttsBlobCacheRef.current.delete(cacheKey);
          speakWithBrowserFallback();
        };
        const wordCount = Math.max(1, cleanText.split(/\s+/).length);
        speechSafetyTimerRef.current = setTimeout(() => {
          if (reqId === speakRequestIdRef.current && isAiSpeakingRef.current) {
            finishPlayback();
          }
        }, Math.max(5000, Math.min(40000, wordCount * 600 + 4000)));
        await audio.play();
      } catch {
        if (reqId === speakRequestIdRef.current) {
          speakWithBrowserFallback();
        }
      }
    },
    [
      phase,
      resumeSttAfterAiEcho,
      session?.interview_format,
      session?.language,
      startSpeechRecognitionCapture,
      stopAiSpeech,
      voiceMuted,
    ]
  );

  useEffect(() => {
    if (!sessionId) return;
    const loadSession = async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await apiClient.get(
          `/mock-interview/sessions/${encodeURIComponent(sessionId)}`
        );
        const data: MockSessionDetail = res.data?.data;
        if (!data) {
          setError("Mock interview session not found.");
          return;
        }
        if (data.status === "completed") {
          router.replace(`/mock-interview/${sessionId}/report`);
          return;
        }
        setSession(data);

        // Resume at first unanswered question cleanly on refresh
        const firstUnanswered = (data.questions || []).findIndex(
          (q) => !data.answers?.[q.id]
        );
        const targetIdx = firstUnanswered >= 0 ? firstUnanswered : 0;
        setCurrentIdx(targetIdx);

        // If student already started answering questions, jump right back into active room
        if (data.answered_count > 0) {
          setPhase("active");
        }

        // Restore countdown or untimed elapsed clock (0 = unlimited untimed practice)
        const isUntimed = data.duration_minutes === 0;
        const totalSecs = isUntimed ? 0 : (data.duration_minutes || 10) * 60;
        const storedStarted =
          typeof window !== "undefined"
            ? localStorage.getItem(`job360_mock_active_${sessionId}`)
            : null;
        if (storedStarted) {
          const elapsed = Math.max(0, Math.floor((Date.now() - Number(storedStarted)) / 1000));
          setElapsedSeconds(elapsed);
          setRemainingSeconds(isUntimed ? 0 : Math.max(10, totalSecs - elapsed));
          setPhase("active");
        } else {
          setElapsedSeconds(0);
          setRemainingSeconds(totalSecs);
        }
      } catch (err: any) {
        setError(
          err?.response?.data?.detail || "Could not load this mock interview session."
        );
      } finally {
        setLoading(false);
      }
    };
    loadSession();
  }, [router, sessionId]);

  const currentQuestion: MockQuestion | undefined = useMemo(
    () => session?.questions?.[currentIdx],
    [session?.questions, currentIdx]
  );

  // Sync starter code / draft when moving between questions
  useEffect(() => {
    if (!currentQuestion || !session) return;
    const existingAns = session.answers?.[currentQuestion.id];
    setAnswerText(existingAns?.answer_text || "");
    if (currentQuestion.round === "coding") {
      const lang = existingAns?.code_language || codeLang;
      setCodeLang(lang);
      setCodeText(
        existingAns?.code_submission ||
          currentQuestion.starter_code?.[lang] ||
          "# Write your solution here\n"
      );
      setCodeExplanation(existingAns?.answer_text || "");
      setCodeEval(existingAns?.code_evaluation || null);
    } else {
      setCodeEval(null);
    }

    const isCodingOrCase =
      currentQuestion.round === "coding" || currentQuestion.round === "case_study";
    const autoKey = `${currentQuestion.id}::${currentQuestion.question_text}`;
    if (
      phase === "active" &&
      !voiceMuted &&
      !isCodingOrCase &&
      lastAutoSpokenKeyRef.current !== autoKey
    ) {
      lastAutoSpokenKeyRef.current = autoKey;
      void speakAIQuestion(currentQuestion.question_text);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentQuestion?.id, phase]);

  const handleCompleteSession = useCallback(
    async (endedEarly = false) => {
      if (completing || !sessionId) return;
      setCompleting(true);
      stopAiSpeech();
      stopVoiceCapture();
      stopMicDiagnostics();
      try {
        await apiClient.post(
          `/mock-interview/sessions/${encodeURIComponent(sessionId)}/complete`,
          { ended_early: endedEarly }
        );
        if (typeof window !== "undefined") {
          localStorage.removeItem(`job360_mock_active_${sessionId}`);
        }
        router.push(`/mock-interview/${sessionId}/report`);
      } catch (err: any) {
        setError(err?.response?.data?.detail || "Could not finalize scorecard.");
        setCompleting(false);
      }
    },
    [completing, router, sessionId, stopAiSpeech, stopMicDiagnostics, stopVoiceCapture]
  );

  // Live countdown (or untimed elapsed timer when duration_minutes === 0) during active room
  useEffect(() => {
    if (phase !== "active" || completing || !session) return;
    const isUntimed = session.duration_minutes === 0;
    const id = setInterval(() => {
      if (isUntimed) {
        setElapsedSeconds((prev) => prev + 1);
      } else {
        setRemainingSeconds((prev) => {
          if (prev <= 1) {
            clearInterval(id);
            handleCompleteSession(false);
            return 0;
          }
          return prev - 1;
        });
      }
    }, 1000);
    return () => clearInterval(id);
  }, [completing, handleCompleteSession, phase, session]);

  const handleBeginInterview = () => {
    unlockBrowserAudio();
    stopMicDiagnostics();
    if (typeof window !== "undefined") {
      localStorage.setItem(`job360_mock_active_${sessionId}`, String(Date.now()));
    }
    lastAutoSpokenKeyRef.current = null;
    setPhase("active");
    if (
      currentQuestion &&
      !voiceMuted &&
      currentQuestion.round !== "coding" &&
      currentQuestion.round !== "case_study"
    ) {
      lastAutoSpokenKeyRef.current = `${currentQuestion.id}::${currentQuestion.question_text}`;
      void speakAIQuestion(currentQuestion.question_text);
    }
  };

  const handleTestMicrophone = async () => {
    if (micTesting) {
      stopMicDiagnostics();
      return;
    }
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      micStreamRef.current = stream;
      const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
      const ctx = new AudioCtx();
      audioCtxRef.current = ctx;
      const src = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 256;
      src.connect(analyser);
      const dataArr = new Uint8Array(analyser.frequencyBinCount);
      setMicTesting(true);
      setMicPassed(true);

      const tick = () => {
        analyser.getByteFrequencyData(dataArr);
        const avg = dataArr.reduce((acc, v) => acc + v, 0) / dataArr.length;
        setMicLevel(Math.min(100, Math.round(avg * 1.8)));
        rafRef.current = requestAnimationFrame(tick);
      };
      rafRef.current = requestAnimationFrame(tick);
    } catch {
      setError(
        "Microphone access was blocked. Allow audio permission or use the Standard typing fallback."
      );
    }
  };

  const handleToggleVoiceCapture = async () => {
    if (recordingAnswer) {
      stopVoiceCapture();
      return;
    }
    setError(null);
    stopAiSpeech();
    if (startSpeechRecognitionCapture()) {
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mr = new MediaRecorder(stream);
      audioChunksRef.current = [];
      mr.ondataavailable = (ev) => {
        if (ev.data.size > 0) audioChunksRef.current.push(ev.data);
      };
      mr.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(audioChunksRef.current, { type: "audio/webm" });
        if (blob.size < 100) return;
        setTranscribingAudio(true);
        try {
          const fd = new FormData();
          fd.append("file", blob, "answer.webm");
          const sttRes = await apiClient.post("/mock-interview/stt", fd, {
            headers: { "Content-Type": "multipart/form-data" },
          });
          const transcript = sttRes.data?.data?.text;
          if (transcript) {
            setAnswerText((prev) => (prev.trim() ? `${prev.trim()} ${transcript}` : transcript));
          } else {
            setError("Could not transcribe speech — you can type or edit your answer directly.");
          }
        } catch {
          setError("Voice transcription failed — feel free to type your answer directly.");
        } finally {
          setTranscribingAudio(false);
        }
      };
      mediaRecorderRef.current = mr;
      mr.start();
      setRecordingAnswer(true);
    } catch {
      setError("Microphone permission denied. Type your response directly below.");
    }
  };

  const handleSubmitVerbalOrCaseAnswer = async () => {
    if (!session || !currentQuestion || submitting) return;
    setSubmitting(true);
    setError(null);
    setLastFeedbackBanner(null);
    stopVoiceCapture();

    try {
      const res = await apiClient.post(
        `/mock-interview/sessions/${encodeURIComponent(session.session_id)}/answer`,
        {
          question_id: currentQuestion.id,
          answer_text: answerText,
        }
      );
      const data = res.data?.data;
      const updatedQuestions: MockQuestion[] = data.questions || session.questions;
      const nextSession: MockSessionDetail = {
        ...session,
        questions: updatedQuestions,
        question_count: updatedQuestions.length,
        answered_count: data.answered_count ?? session.answered_count + 1,
        answers: {
          ...session.answers,
          [currentQuestion.id]: {
            question_id: currentQuestion.id,
            answer_text: answerText,
            score: data.answer?.score ?? 70,
            feedback: data.answer?.feedback ?? "",
            suggested_ideal_answer: data.answer?.suggested_ideal_answer ?? "",
          },
        },
      };
      setSession(nextSession);

      if (data.followup_question) {
        setLastFeedbackBanner(
          "Adaptive follow-up added based on your answer to explore your approach further."
        );
      }

      if (currentIdx + 1 < updatedQuestions.length) {
        setCurrentIdx(currentIdx + 1);
      } else {
        await handleCompleteSession(false);
      }
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Could not submit answer. Please retry.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleCodingAction = async (runOnly: boolean) => {
    if (!session || !currentQuestion || submitting || runningCode) return;
    if (runOnly) setRunningCode(true);
    else setSubmitting(true);
    setError(null);

    try {
      const res = await apiClient.post(
        `/mock-interview/sessions/${encodeURIComponent(session.session_id)}/coding-submit`,
        {
          question_id: currentQuestion.id,
          code: codeText,
          language: codeLang,
          explanation: codeExplanation,
          run_only: runOnly,
        }
      );
      const data = res.data?.data;
      if (data?.code_evaluation) {
        setCodeEval(data.code_evaluation);
      }
      if (!runOnly) {
        const updatedQuestions: MockQuestion[] = data.questions || session.questions;
        const nextSession: MockSessionDetail = {
          ...session,
          questions: updatedQuestions,
          question_count: updatedQuestions.length,
          answered_count: data.answered_count ?? session.answered_count + 1,
          answers: {
            ...session.answers,
            [currentQuestion.id]: {
              question_id: currentQuestion.id,
              answer_text: codeExplanation || `Submitted ${codeLang} code`,
              code_submission: codeText,
              code_language: codeLang,
              code_evaluation: data.code_evaluation,
              score: data.score ?? 75,
              feedback: data.feedback ?? "",
              suggested_ideal_answer: data.suggested_ideal_answer ?? "",
            },
          },
        };
        setSession(nextSession);
        if (currentIdx + 1 < updatedQuestions.length) {
          setCurrentIdx(currentIdx + 1);
        } else {
          await handleCompleteSession(false);
        }
      }
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Could not evaluate code submission.");
    } finally {
      setRunningCode(false);
      setSubmitting(false);
    }
  };

  const handleNextQuestion = async () => {
    if (!session || !currentQuestion || submitting || nextLoading) return;
    setNextLoading(true);
    setError(null);
    setLastFeedbackBanner(null);
    stopAiSpeech();
    stopVoiceCapture();
    try {
      const res = await apiClient.post(
        `/mock-interview/sessions/${encodeURIComponent(session.session_id)}/next-question`,
        {
          current_question_id: currentQuestion.id,
        }
      );
      const data = res.data?.data;
      const updatedQuestions: MockQuestion[] = data?.questions || session.questions;
      setSession({
        ...session,
        questions: updatedQuestions,
        question_count: data?.total_questions ?? updatedQuestions.length,
        answered_count: data?.answered_count ?? session.answered_count,
      });
      const nextIdx =
        typeof data?.next_index === "number"
          ? data.next_index
          : Math.min(currentIdx + 1, updatedQuestions.length - 1);
      setCurrentIdx(nextIdx);
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Could not load next question.");
    } finally {
      setNextLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-20 w-full rounded-2xl" />
        <Skeleton className="h-[460px] w-full rounded-3xl" />
      </div>
    );
  }

  if (!session) {
    return (
      <Card className="p-8 text-center space-y-4">
        <AlertCircle className="w-8 h-8 text-rose-500 mx-auto" />
        <h2 className="text-lg font-bold text-brand-slate">
          {error || "Session unavailable"}
        </h2>
        <button
          type="button"
          onClick={() => router.push("/mock-interview")}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-brand-indigo text-white text-xs font-bold cursor-pointer"
        >
          <ArrowLeft className="w-4 h-4" />
          Back to Mock Interview Studio
        </button>
      </Card>
    );
  }

  // PHASE 1: Pre-Interview Readiness Check (Lightweight, NO Video Recording)
  if (phase === "readiness") {
    const isVoice = session.interview_format === "voice_ai";
    return (
      <div className="max-w-3xl mx-auto py-4 space-y-6">
        <button
          type="button"
          onClick={() => router.push("/mock-interview")}
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-brand-muted hover:text-brand-slate cursor-pointer"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          Back to Mock Interview Studio
        </button>

        <Card className="p-6 sm:p-8 space-y-6">
          <div className="space-y-2 border-b border-slate-100 pb-4">
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-indigo-50 border border-indigo-200 text-brand-indigo text-xs font-bold">
              <Sparkles className="w-3.5 h-3.5" />
              Pre-Interview Readiness Check
            </span>
            <h1 className="text-2xl font-extrabold text-brand-slate">
              {session.title}
            </h1>
            <p className="text-xs sm:text-sm text-brand-muted">
              Your personalized interview questions are ready. Review the session
              overview below before starting your timer.
            </p>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200/80">
              <p className="text-[11px] font-bold uppercase text-brand-muted">
                Format
              </p>
              <p className="font-bold text-brand-slate mt-1">
                {isVoice ? "Voice AI" : "Standard Text"}
              </p>
            </div>
            <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200/80">
              <p className="text-[11px] font-bold uppercase text-brand-muted">
                Interview Type
              </p>
              <p className="font-bold text-brand-slate mt-1">
                {session.interview_type === "technical_coding"
                  ? "Technical (+ Coding)"
                  : session.interview_type === "case_study"
                  ? "Case Studies"
                  : "Normal AI"}
              </p>
            </div>
            <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200/80">
              <p className="text-[11px] font-bold uppercase text-brand-muted">
                Duration
              </p>
              <p className="font-bold text-brand-slate mt-1">
                {session.duration_minutes === 0
                  ? "No Time Limit"
                  : `${session.duration_minutes} Minutes`}
              </p>
            </div>
            <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200/80">
              <p className="text-[11px] font-bold uppercase text-brand-muted">
                Questions
              </p>
              <p className="font-bold text-brand-slate mt-1">
                Unlimited (Resume + JD)
              </p>
            </div>
          </div>

          {isVoice && (
            <div className="p-5 rounded-2xl bg-indigo-50/60 border border-indigo-200/80 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-bold text-brand-slate flex items-center gap-2">
                    <Mic className="w-4 h-4 text-brand-indigo" />
                    Microphone &amp; Audio Readiness (Audio Only)
                  </h2>
                  <p className="text-xs text-brand-muted">
                    Verify your microphone input and standard browser speaker output
                    before entering the room. No video is recorded.
                  </p>
                </div>
                {micPassed && (
                  <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-800 text-[11px] font-bold">
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    Mic Verified
                  </span>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={handleTestMicrophone}
                  className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-bold transition cursor-pointer ${
                    micTesting
                      ? "bg-rose-600 hover:bg-rose-700 text-white"
                      : "bg-white hover:bg-indigo-50 border border-indigo-200 text-brand-indigo"
                  }`}
                >
                  {micTesting ? (
                    <>
                      <MicOff className="w-3.5 h-3.5" />
                      Stop Mic Test
                    </>
                  ) : (
                    <>
                      <Mic className="w-3.5 h-3.5" />
                      Test Microphone
                    </>
                  )}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    unlockBrowserAudio();
                    void speakAIQuestion(
                      "Hello! Your Job360 speaker test is working clearly.",
                      true
                    );
                  }}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-xs font-bold text-brand-slate cursor-pointer"
                >
                  <Volume2 className="w-3.5 h-3.5 text-brand-indigo" />
                  Test Speaker Playback
                </button>
              </div>

              {micTesting && (
                <div className="space-y-1">
                  <div className="flex items-center justify-between text-[11px] font-semibold text-brand-indigo">
                    <span>Live Microphone Level</span>
                    <span>{micLevel}%</span>
                  </div>
                  <div className="w-full h-2.5 rounded-full bg-white border border-indigo-100 overflow-hidden">
                    <div
                      className="h-full bg-gradient-to-r from-brand-indigo to-brand-emerald transition-all duration-75"
                      style={{ width: `${micLevel}%` }}
                    />
                  </div>
                </div>
              )}
            </div>
          )}

          {error && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700">
              {error}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
            <span className="inline-flex items-center gap-1.5 text-xs text-brand-muted">
              <ShieldCheck className="w-4 h-4 text-brand-emerald" />
              Self-practice session · Saved automatically on each answer
            </span>
            <button
              type="button"
              onClick={handleBeginInterview}
              className="inline-flex items-center gap-2 px-7 py-3 rounded-2xl bg-brand-indigo hover:bg-indigo-700 text-white font-bold text-sm shadow-sm shadow-indigo-500/25 transition cursor-pointer"
            >
              <Play className="w-4 h-4" />
              Begin Interview
            </button>
          </div>
        </Card>
      </div>
    );
  }

  // PHASE 2: Active Interview Room
  const badge = roundBadge(currentQuestion?.round || "verbal");
  const isCodingRound = currentQuestion?.round === "coding";
  const isCaseRound = currentQuestion?.round === "case_study";
  const isVoiceMode = session.interview_format === "voice_ai";

  return (
    <div className="space-y-5 pb-8">
      {/* Sticky Top Bar */}
      <div className="bg-white rounded-2xl border border-slate-200/90 shadow-saas px-5 py-3.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5 min-w-0">
          <h1 className="text-sm sm:text-base font-extrabold text-brand-slate truncate max-w-md">
            {session.title}
          </h1>
          <span
            className={`px-2.5 py-0.5 rounded-full border text-[11px] font-bold ${badge.cls}`}
          >
            {badge.label}
          </span>
          {currentQuestion?.is_followup && (
            <span className="px-2.5 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-800 text-[11px] font-bold">
              Adaptive Follow-Up
            </span>
          )}
          {isAiSpeaking && (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-indigo-50 border border-indigo-200 text-brand-indigo text-[11px] font-bold animate-pulse">
              <Volume2 className="w-3 h-3" />
              AI Speaking...
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {currentQuestion && (
            <>
              <button
                type="button"
                onClick={() => {
                  unlockBrowserAudio();
                  void speakAIQuestion(currentQuestion.question_text, true);
                }}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-xl bg-indigo-50 hover:bg-indigo-100 border border-indigo-200 text-brand-indigo text-xs font-bold transition cursor-pointer"
                title="Replay question audio"
              >
                <Volume2 className="w-3.5 h-3.5" />
                Replay Question
              </button>
              <button
                type="button"
                onClick={() => {
                  const nextMute = !voiceMuted;
                  setVoiceMuted(nextMute);
                  if (nextMute) {
                    stopAiSpeech();
                  } else if (
                    currentQuestion.round !== "coding" &&
                    currentQuestion.round !== "case_study"
                  ) {
                    unlockBrowserAudio();
                    void speakAIQuestion(currentQuestion.question_text, true);
                  }
                }}
                className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-xl border text-xs font-semibold transition cursor-pointer ${
                  voiceMuted
                    ? "bg-amber-50 border-amber-200 text-amber-800"
                    : "bg-slate-100 hover:bg-slate-200/70 border-slate-200 text-slate-700"
                }`}
                title={voiceMuted ? "Unmute AI voice" : "Mute AI voice"}
              >
                {voiceMuted ? (
                  <>
                    <VolumeX className="w-3.5 h-3.5" />
                    Unmute AI Voice
                  </>
                ) : (
                  <>
                    <Volume2 className="w-3.5 h-3.5" />
                    Mute AI Voice
                  </>
                )}
              </button>
            </>
          )}
          <span className="px-3 py-1 rounded-xl bg-slate-100 text-xs font-bold text-brand-slate tabular-nums">
            Question {currentIdx + 1} · {session.answered_count} Answered · ∞ Unlimited
          </span>
          <span
            className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-xl border text-xs font-extrabold tabular-nums ${
              session.duration_minutes === 0
                ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                : remainingSeconds < 120
                ? "bg-rose-50 border-rose-200 text-rose-700"
                : "bg-indigo-50 border-indigo-200 text-brand-indigo"
            }`}
          >
            <Clock className="w-3.5 h-3.5" />
            {session.duration_minutes === 0
              ? `Elapsed ${formatTimer(elapsedSeconds)}`
              : formatTimer(remainingSeconds)}
          </span>
          {!confirmFinishEarly ? (
            <button
              type="button"
              onClick={() => setConfirmFinishEarly(true)}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-white hover:bg-rose-50 border border-slate-200 hover:border-rose-200 text-xs font-bold text-slate-700 hover:text-rose-700 transition cursor-pointer"
            >
              <Flag className="w-3.5 h-3.5" />
              Finish Interview
            </button>
          ) : (
            <div className="inline-flex items-center gap-1.5">
              <button
                type="button"
                disabled={completing}
                onClick={() => handleCompleteSession(true)}
                className="px-3 py-1.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold cursor-pointer"
              >
                {completing ? "Finalizing..." : "Confirm Finish"}
              </button>
              <button
                type="button"
                onClick={() => setConfirmFinishEarly(false)}
                className="px-2.5 py-1.5 rounded-xl bg-slate-100 text-slate-600 text-xs font-semibold cursor-pointer"
              >
                Cancel
              </button>
            </div>
          )}
        </div>
      </div>

      {lastFeedbackBanner && (
        <div className="p-3 rounded-2xl bg-emerald-50 border border-emerald-200 text-xs font-semibold text-emerald-900 flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-brand-emerald shrink-0" />
          <span>{lastFeedbackBanner}</span>
        </div>
      )}

      {error && (
        <div className="p-3 rounded-2xl bg-rose-50 border border-rose-200 text-xs font-medium text-rose-700">
          {error}
        </div>
      )}

      {completing ? (
        <Card className="p-12 text-center space-y-4">
          <Loader2 className="w-8 h-8 animate-spin text-brand-indigo mx-auto" />
          <h2 className="text-lg font-bold text-brand-slate">
            Generating Your Student Scorecard...
          </h2>
          <p className="text-xs sm:text-sm text-brand-muted">
            Evaluating all submitted answers across role alignment, technical depth,
            clarity, and problem solving.
          </p>
        </Card>
      ) : isCodingRound && currentQuestion ? (
        /* INTERACTIVE CODING ROUND */
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          <Card className="lg:col-span-5 p-6 space-y-4">
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-bold text-violet-800 bg-violet-50 border border-violet-200 px-2.5 py-1 rounded-full">
                <Code2 className="w-3.5 h-3.5" />
                {currentQuestion.topic}
              </span>
              <span className="text-[11px] font-bold uppercase text-brand-muted">
                {currentQuestion.difficulty}
              </span>
            </div>
            <p className="text-sm sm:text-base font-bold text-brand-slate leading-relaxed">
              {currentQuestion.question_text}
            </p>

            {(currentQuestion.sample_test_cases || []).length > 0 && (
              <div className="space-y-2 pt-2 border-t border-slate-100">
                <p className="text-xs font-bold text-brand-muted uppercase tracking-wider">
                  Sample Test Cases
                </p>
                <div className="space-y-1.5">
                  {currentQuestion.sample_test_cases?.map((tc, i) => (
                    <div
                      key={i}
                      className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/80 text-xs font-mono text-slate-700 space-y-0.5"
                    >
                      <div className="font-semibold text-brand-slate">{tc.label}</div>
                      <div>Expected: {JSON.stringify(tc.expected)}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="space-y-1.5 pt-2 border-t border-slate-100">
              <label className="text-xs font-bold text-brand-slate">
                Approach Explanation (Optional)
              </label>
              <textarea
                rows={3}
                value={codeExplanation}
                onChange={(e) => setCodeExplanation(e.target.value)}
                placeholder="Briefly explain time/space complexity and edge cases handled..."
                className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs text-brand-slate focus:outline-none focus:ring-2 focus:ring-brand-indigo/25"
              />
            </div>
          </Card>

          <Card className="lg:col-span-7 p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <label className="text-xs font-bold text-brand-slate">Language:</label>
                <select
                  value={codeLang}
                  onChange={(e) => {
                    const nextLang = e.target.value;
                    setCodeLang(nextLang);
                    if (currentQuestion.starter_code?.[nextLang]) {
                      setCodeText(currentQuestion.starter_code[nextLang]);
                    }
                  }}
                  className="px-3 py-1.5 rounded-xl border border-slate-200 bg-white text-xs font-bold text-brand-slate focus:outline-none"
                >
                  <option value="python">Python</option>
                  <option value="javascript">JavaScript</option>
                  <option value="typescript">TypeScript</option>
                  <option value="java">Java</option>
                  <option value="cpp">C++</option>
                </select>
              </div>
              <button
                type="button"
                onClick={() =>
                  setCodeText(
                    currentQuestion.starter_code?.[codeLang] ||
                      "// Write your solution here\n"
                  )
                }
                className="inline-flex items-center gap-1 text-xs font-semibold text-brand-muted hover:text-brand-slate cursor-pointer"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                Reset Starter
              </button>
            </div>

            <textarea
              rows={13}
              spellCheck={false}
              value={codeText}
              onChange={(e) => setCodeText(e.target.value)}
              className="w-full px-4 py-3 rounded-2xl border border-slate-800 bg-slate-950 text-slate-100 font-mono text-xs sm:text-sm leading-relaxed focus:outline-none focus:ring-2 focus:ring-brand-indigo"
            />

            {codeEval && (
              <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200 space-y-2 text-xs">
                <div className="flex items-center justify-between font-bold text-brand-slate">
                  <span>
                    Sample Test Results: {codeEval.passed}/{codeEval.total} passed
                  </span>
                  {codeEval.time_complexity && (
                    <span className="text-brand-indigo">
                      Time: {codeEval.time_complexity}
                    </span>
                  )}
                </div>
                {codeEval.test_results.map((r, i) => (
                  <div
                    key={i}
                    className={`px-3 py-1.5 rounded-lg border ${
                      r.passed
                        ? "bg-emerald-50 border-emerald-200 text-emerald-900"
                        : "bg-rose-50 border-rose-200 text-rose-800"
                    }`}
                  >
                    <span className="font-bold">{r.passed ? "✓" : "✗"} {r.label}:</span>{" "}
                    {r.detail}
                  </div>
                ))}
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <button
                type="button"
                disabled={runningCode || !codeText.trim()}
                onClick={() => handleCodingAction(true)}
                className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-brand-slate text-xs font-bold transition cursor-pointer disabled:opacity-50"
              >
                {runningCode ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Play className="w-3.5 h-3.5" />
                )}
                Run Sample Tests
              </button>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  disabled={submitting || nextLoading}
                  onClick={handleNextQuestion}
                  className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-brand-slate text-xs font-bold transition cursor-pointer disabled:opacity-50"
                >
                  {nextLoading ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <ArrowRight className="w-3.5 h-3.5" />
                  )}
                  Next Question
                </button>
                <button
                  type="button"
                  disabled={submitting || nextLoading || !codeText.trim()}
                  onClick={() => handleCodingAction(false)}
                  className="inline-flex items-center gap-2 px-6 py-2.5 rounded-xl bg-brand-indigo hover:bg-indigo-700 disabled:opacity-50 text-white text-xs sm:text-sm font-bold shadow-sm transition cursor-pointer"
                >
                  {submitting ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      Evaluating Code...
                    </>
                  ) : (
                    <>
                      Submit Code &amp; Next Question
                      <ArrowRight className="w-4 h-4" />
                    </>
                  )}
                </button>
              </div>
            </div>
          </Card>
        </div>
      ) : (
        /* VERBAL Q&A / VOICE AI / CASE STUDY WORKSPACE */
        <Card className="max-w-4xl mx-auto p-6 sm:p-8 space-y-6">
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-bold uppercase tracking-wider text-brand-indigo">
                {currentQuestion?.topic || "Interview Prompt"}
              </span>
              <div className="flex items-center gap-2">
                {isAiSpeaking && (
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-indigo-50 border border-indigo-200 text-brand-indigo text-[11px] font-bold animate-pulse">
                    AI Speaking...
                  </span>
                )}
                <button
                  type="button"
                  onClick={() => {
                    unlockBrowserAudio();
                    if (currentQuestion) {
                      void speakAIQuestion(currentQuestion.question_text, true);
                    }
                  }}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-indigo-50 hover:bg-indigo-100 border border-indigo-200 text-brand-indigo text-xs font-bold cursor-pointer"
                >
                  <Volume2 className="w-3.5 h-3.5" />
                  Replay Question
                </button>
                <button
                  type="button"
                  onClick={() => {
                    const nextMute = !voiceMuted;
                    setVoiceMuted(nextMute);
                    if (nextMute) {
                      stopAiSpeech();
                    } else if (
                      currentQuestion &&
                      currentQuestion.round !== "case_study"
                    ) {
                      unlockBrowserAudio();
                      void speakAIQuestion(currentQuestion.question_text, true);
                    }
                  }}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-100 border border-slate-200 text-slate-700 text-xs font-semibold cursor-pointer"
                >
                  {voiceMuted ? (
                    <>
                      <VolumeX className="w-3.5 h-3.5" />
                      Unmute AI Voice
                    </>
                  ) : (
                    <>
                      <Volume2 className="w-3.5 h-3.5" />
                      Mute AI Voice
                    </>
                  )}
                </button>
              </div>
            </div>

            <h2 className="text-lg sm:text-xl font-extrabold text-brand-slate leading-relaxed">
              {currentQuestion?.question_text}
            </h2>

            {isCaseRound && (
              <div className="p-3.5 rounded-xl bg-amber-50/70 border border-amber-200/80 text-xs text-amber-950">
                <strong>Case Study Framework Tip:</strong> Structure your response around{" "}
                <em>1) Clarifying metrics</em> &rarr; <em>2) Root hypotheses</em> &rarr;{" "}
                <em>3) Action plan &amp; trade-offs</em>.
              </div>
            )}
          </div>

          {/* Voice Capture Bar (Voice AI primary or optional Standard dictation) */}
          <div className="flex flex-wrap items-center justify-between gap-3 p-3.5 rounded-2xl bg-slate-50 border border-slate-200/80">
            <div className="flex items-center gap-2.5">
              <button
                type="button"
                onClick={handleToggleVoiceCapture}
                className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-bold transition cursor-pointer ${
                  recordingAnswer
                    ? "bg-rose-600 hover:bg-rose-700 text-white animate-pulse"
                    : "bg-brand-indigo hover:bg-indigo-700 text-white"
                }`}
              >
                {recordingAnswer ? (
                  <>
                    <MicOff className="w-3.5 h-3.5" />
                    Stop Speaking
                  </>
                ) : (
                  <>
                    <Mic className="w-3.5 h-3.5" />
                    {isVoiceMode ? "Speak Answer" : "Mic Dictation (Optional)"}
                  </>
                )}
              </button>
              {transcribingAudio && (
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-brand-indigo">
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  Transcribing audio...
                </span>
              )}
              {recordingAnswer && (
                <span className="text-xs font-semibold text-rose-700">
                  Listening... transcript updates cleanly below
                </span>
              )}
            </div>
            <span className="text-[11px] text-brand-muted tabular-nums">
              {answerText.trim() ? answerText.trim().split(/\s+/).length : 0} words
            </span>
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-bold text-brand-slate block">
              {isVoiceMode ? "Live Editable Transcript / Answer" : "Your Answer"}
            </label>
            <textarea
              rows={7}
              value={answerText}
              onChange={(e) => setAnswerText(e.target.value)}
              placeholder={
                isVoiceMode
                  ? 'Click "Speak Answer" above or type/edit your response directly here...'
                  : "Write your detailed response here using Situation, Task, Action, and Result..."
              }
              className="w-full px-4 py-3 rounded-2xl border border-slate-200 bg-white text-sm text-brand-slate leading-relaxed focus:outline-none focus:ring-2 focus:ring-brand-indigo/25 focus:border-brand-indigo"
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <button
              type="button"
              disabled={currentIdx === 0 || submitting || nextLoading}
              onClick={() => setCurrentIdx((i) => Math.max(0, i - 1))}
              className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-xs font-bold text-brand-slate disabled:opacity-40 cursor-pointer"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              Previous
            </button>

            <div className="flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                disabled={submitting || nextLoading}
                onClick={handleNextQuestion}
                className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-xs font-bold text-brand-slate disabled:opacity-50 transition cursor-pointer"
              >
                {nextLoading ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <ArrowRight className="w-3.5 h-3.5" />
                )}
                Next Question
              </button>

              <button
                type="button"
                disabled={submitting || nextLoading || !answerText.trim()}
                onClick={handleSubmitVerbalOrCaseAnswer}
                className="inline-flex items-center gap-2 px-6 py-2.5 rounded-xl bg-brand-indigo hover:bg-indigo-700 disabled:opacity-50 text-white text-xs sm:text-sm font-bold shadow-sm shadow-indigo-500/25 transition cursor-pointer"
              >
                {submitting ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    Evaluating Response...
                  </>
                ) : (
                  <>
                    Submit Answer &amp; Next
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>
            </div>
          </div>
        </Card>
      )}
    </div>
  );
}
