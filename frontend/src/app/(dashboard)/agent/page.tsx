"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  Check,
  CheckCircle2,
  Clock,
  Copy,
  ExternalLink,
  Linkedin,
  Mail,
  RefreshCw,
  Search,
  Send,
  Sparkles,
  Trash2,
  UserPlus,
  Users,
} from "lucide-react";
import { apiClient } from "@/lib/api-client";
import { safeExternalUrl } from "@/lib/utils";
import { PageHeader, Skeleton } from "@/components/ui/Feedback";
import { Badge, Card } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";

type VariationKey = "professional" | "friendly" | "concise";
type ContactCategory = "Employee" | "Alumni" | "Recruiter" | "Hiring Manager";
type OutreachStatus =
  | "Draft"
  | "Sent"
  | "Replied"
  | "Follow-up"
  | "Referred"
  | "Rejected";

interface TrackerJobOption {
  job_id: string;
  title: string;
  company_name: string;
  location: string;
  status: string;
  description?: string;
  matched_skills?: string[];
}

interface ReferrerContactItem {
  contact_id: string;
  name: string;
  designation: string;
  company: string;
  category: ContactCategory;
  linkedin_url: string;
  notes: string;
  outreach_count: number;
}

interface OutreachLogItem {
  log_id: string;
  contact_id?: string | null;
  job_id?: string | null;
  company: string;
  role: string;
  contact_name: string;
  recipient_designation: string;
  recipient_category: ContactCategory;
  recipient_linkedin: string;
  message_type: string;
  variation: string;
  follow_up_days: number;
  message_body: string;
  status: OutreachStatus;
  days_elapsed: number;
  created_at?: string;
}

interface AnalyticsData {
  total_sent: number;
  total_drafts: number;
  total_replies: number;
  total_referrals: number;
  pending_followups: number;
  response_rate: number;
  referral_rate: number;
}

interface CandidateFacts {
  full_name: string;
  target_role: string;
  yoe?: number | null;
  is_fresher?: boolean;
  skills: string[];
  experience: string[];
  education: string[];
  projects?: string[];
  resume_bullets?: string[];
  has_resume: boolean;
}

const ALL_STATUSES: OutreachStatus[] = [
  "Draft",
  "Sent",
  "Replied",
  "Follow-up",
  "Referred",
  "Rejected",
];

const CATEGORIES: ContactCategory[] = [
  "Employee",
  "Alumni",
  "Recruiter",
  "Hiring Manager",
];

export default function ReferralOutreachStudioPage() {
  const [loading, setLoading] = useState(true);
  const [banner, setBanner] = useState<{ text: string; isError?: boolean } | null>(
    null
  );
  const [contactSearch, setContactSearch] = useState("");
  const [followupCadence, setFollowupCadence] = useState<"all" | "3d" | "5d" | "7d">("all");
  const [activeSection, setActiveSection] = useState<
    "composer" | "contacts" | "followups"
  >("composer");

  const [candidate, setCandidate] = useState<CandidateFacts | null>(null);
  const [trackerJobs, setTrackerJobs] = useState<TrackerJobOption[]>([]);
  const [contacts, setContacts] = useState<ReferrerContactItem[]>([]);
  const [outreachLogs, setOutreachLogs] = useState<OutreachLogItem[]>([]);
  const [analytics, setAnalytics] = useState<AnalyticsData>({
    total_sent: 0,
    total_drafts: 0,
    total_replies: 0,
    total_referrals: 0,
    pending_followups: 0,
    response_rate: 0,
    referral_rate: 0,
  });

  // Composer state
  const [selectedJobId, setSelectedJobId] = useState<string>("custom");
  const [selectedContactId, setSelectedContactId] = useState<string>("");
  const [company, setCompany] = useState("");
  const [role, setRole] = useState("");
  const [jobDescription, setJobDescription] = useState("");
  const [recipientName, setRecipientName] = useState("");
  const [recipientDesignation, setRecipientDesignation] = useState("");
  const [recipientCategory, setRecipientCategory] =
    useState<ContactCategory>("Employee");
  const [recipientLinkedin, setRecipientLinkedin] = useState("");
  const [messageType, setMessageType] = useState<"referral" | "email" | "followup">(
    "referral"
  );

  // Customized Resume Pickers
  const [selectedSkills, setSelectedSkills] = useState<string[]>([]);
  const [customSkillInput, setCustomSkillInput] = useState("");
  const [selectedProjects, setSelectedProjects] = useState<string[]>([]);
  const [customProjectInput, setCustomProjectInput] = useState("");
  const [selectedExperience, setSelectedExperience] = useState<string[]>([]);
  const [experienceLevel, setExperienceLevel] = useState<string>(
    "Fresher / Recent Graduate"
  );

  // 3 AI Variations
  const [activeVariation, setActiveVariation] =
    useState<VariationKey>("professional");
  const [variations, setVariations] = useState<Record<VariationKey, string>>({
    professional: "",
    friendly: "",
    concise: "",
  });
  const [providerUsed, setProviderUsed] = useState<string | null>(null);
  const [regenerateCount, setRegenerateCount] = useState(0);
  const [generating, setGenerating] = useState(false);
  const [savingContact, setSavingContact] = useState(false);
  const [savingLog, setSavingLog] = useState(false);
  const [copied, setCopied] = useState(false);
  const [showEmailMenu, setShowEmailMenu] = useState(false);
  const [followupLoadingId, setFollowupLoadingId] = useState<string | null>(null);

  // Tracker Search & Filter
  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("ALL");
  const [categoryFilter, setCategoryFilter] = useState<string>("ALL");
  const [expandedLogId, setExpandedLogId] = useState<string | null>(null);

  const showToast = (text: string, isError = false) => {
    setBanner({ text, isError });
    setTimeout(() => setBanner(null), 4500);
  };

  const refreshOverview = async (preserveInputs = false) => {
    try {
      const res = await apiClient.get("/agent/overview");
      const data = res.data?.data || {};
      setCandidate(data.candidate || null);
      const tJobs: TrackerJobOption[] = data.tracker_jobs || [];
      setTrackerJobs(tJobs);
      setContacts(data.contacts || []);
      setOutreachLogs(data.outreach_logs || []);
      if (data.analytics) setAnalytics(data.analytics);

      if (!preserveInputs) {
        if (data.candidate) {
          setSelectedSkills((data.candidate.skills || []).slice(0, 5));
          setSelectedProjects((data.candidate.projects || []).slice(0, 1));
          setSelectedExperience((data.candidate.experience || []).slice(0, 1));
          if (data.candidate.is_fresher) {
            setExperienceLevel("Fresher / Recent Graduate");
          } else if (data.candidate.yoe >= 5) {
            setExperienceLevel("5+ Years Experience");
          } else if (data.candidate.yoe >= 3) {
            setExperienceLevel("3+ Years Experience");
          } else if (data.candidate.yoe >= 2) {
            setExperienceLevel("2 Years Experience");
          } else if (data.candidate.yoe >= 1) {
            setExperienceLevel("1 Year Experience");
          } else {
            setExperienceLevel("Fresher / Recent Graduate");
          }
        }
        if (tJobs.length > 0 && !company) {
          setSelectedJobId(tJobs[0].job_id);
          setCompany(tJobs[0].company_name);
          setRole(tJobs[0].title);
          setJobDescription(tJobs[0].description || "");
        } else if (!role && data.candidate?.target_role) {
          setRole(data.candidate.target_role);
        }
      }
    } catch {
      showToast(
        "Unable to load Referral & Outreach Studio. Ensure backend is running.",
        true
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refreshOverview(false);
  }, []);

  const handleSelectJob = (jobId: string) => {
    setSelectedJobId(jobId);
    const match = trackerJobs.find((j) => j.job_id === jobId);
    if (match) {
      setCompany(match.company_name);
      setRole(match.title);
      setJobDescription(match.description || "");
    } else {
      setJobDescription("");
    }
  };

  const handleGenerateVariations = async (isRegenerate = false) => {
    if (!company.trim() || !role.trim()) {
      showToast("Please enter both Company and Target Role.", true);
      return;
    }
    const nextRegen = isRegenerate ? regenerateCount + 1 : 0;
    setRegenerateCount(nextRegen);
    setGenerating(true);
    try {
      const res = await apiClient.post("/agent/outreach/generate", {
        job_id: selectedJobId !== "custom" ? selectedJobId : null,
        company: company.trim(),
        role: role.trim(),
        job_description: jobDescription.trim() || null,
        contact_id: selectedContactId || null,
        contact_name: recipientName.trim() || null,
        recipient_designation: recipientDesignation.trim() || null,
        recipient_category: recipientCategory,
        recipient_linkedin: recipientLinkedin.trim() || null,
        message_type: messageType,
        regenerate_count: nextRegen,
        selected_skills: selectedSkills,
        selected_projects: selectedProjects,
        selected_experience: selectedExperience,
        is_fresher: experienceLevel.toLowerCase().includes("fresher"),
        experience_level: experienceLevel,
      });
      const v = res.data?.data?.variations || {};
      setVariations({
        professional: v.professional || "",
        friendly: v.friendly || "",
        concise: v.concise || "",
      });
      if (messageType === "email") {
        setActiveVariation("professional");
      }
      setProviderUsed(res.data?.data?.provider || null);
    } catch {
      showToast("Failed to generate AI variations.", true);
    } finally {
      setGenerating(false);
    }
  };

  const handleSaveContact = async () => {
    if (!recipientName.trim() || !company.trim()) {
      showToast("Enter Recipient Name and Company to save a contact.", true);
      return;
    }
    setSavingContact(true);
    try {
      const res = await apiClient.post("/agent/contacts", {
        name: recipientName.trim(),
        designation: recipientDesignation.trim() || null,
        company: company.trim(),
        category: recipientCategory,
        linkedin_url: recipientLinkedin.trim() || null,
      });
      const created: ReferrerContactItem = res.data.data;
      setContacts((prev) => [created, ...prev]);
      setSelectedContactId(created.contact_id);
      showToast(`Saved ${created.name} (${created.category}) to Contacts.`);
    } catch {
      showToast("Could not save contact.", true);
    } finally {
      setSavingContact(false);
    }
  };

  const handleUseContact = (c: ReferrerContactItem) => {
    setSelectedContactId(c.contact_id);
    setRecipientName(c.name);
    setRecipientDesignation(c.designation);
    setCompany(c.company);
    setRecipientCategory(c.category);
    setRecipientLinkedin(c.linkedin_url);
    setActiveSection("composer");
  };

  const handleDeleteContact = async (contactId: string) => {
    try {
      await apiClient.delete(`/agent/contacts/${contactId}`);
      setContacts((prev) => prev.filter((c) => c.contact_id !== contactId));
      if (selectedContactId === contactId) setSelectedContactId("");
    } catch {
      showToast("Could not delete contact.", true);
    }
  };

  const handleLogOutreach = async (status: OutreachStatus) => {
    const activeBody = variations[activeVariation]?.trim();
    if (!company.trim() || !role.trim() || !activeBody) {
      showToast("Generate or write a message before saving.", true);
      return;
    }
    setSavingLog(true);
    try {
      const typeLabel =
        messageType === "referral"
          ? "Referral DM"
          : messageType === "email"
          ? "Cold Email"
          : "Follow-Up";
      const variationLabel =
        activeVariation.charAt(0).toUpperCase() + activeVariation.slice(1);
      await apiClient.post("/agent/outreach", {
        contact_id: selectedContactId || null,
        job_id: selectedJobId !== "custom" ? selectedJobId : null,
        company: company.trim(),
        role: role.trim(),
        contact_name: recipientName.trim() || null,
        recipient_designation: recipientDesignation.trim() || null,
        recipient_category: recipientCategory,
        recipient_linkedin: recipientLinkedin.trim() || null,
        message_type: typeLabel,
        tone: activeVariation,
        variation: variationLabel,
        follow_up_days: 5,
        message_body: activeBody,
        status,
      });
      await refreshOverview(true);
      showToast(
        status === "Draft"
          ? "Saved message as Draft."
          : "Outreach logged as Sent!"
      );
    } catch {
      showToast("Failed to save outreach record.", true);
    } finally {
      setSavingLog(false);
    }
  };

  const handleUpdateStatus = async (logId: string, nextStatus: OutreachStatus) => {
    try {
      await apiClient.patch(`/agent/outreach/${logId}`, { status: nextStatus });
      await refreshOverview(true);
    } catch {
      showToast("Could not update status.", true);
    }
  };

  const handleDeleteLog = async (logId: string) => {
    try {
      await apiClient.delete(`/agent/outreach/${logId}`);
      await refreshOverview(true);
    } catch {
      showToast("Could not delete outreach entry.", true);
    }
  };

  const handleDraftFollowup = async (log: OutreachLogItem, cadenceDays: number) => {
    setFollowupLoadingId(`${log.log_id}-${cadenceDays}`);
    try {
      const res = await apiClient.post("/agent/outreach/followup", {
        log_id: log.log_id,
        cadence_days: cadenceDays,
      });
      const v = res.data?.data?.variations || {};
      setSelectedJobId(log.job_id || "custom");
      setJobDescription("");
      setCompany(log.company);
      setRole(log.role);
      setRecipientName(log.contact_name);
      setRecipientDesignation(log.recipient_designation);
      setRecipientCategory(log.recipient_category || "Employee");
      setRecipientLinkedin(log.recipient_linkedin);
      setMessageType("followup");
      setRegenerateCount(0);
      setVariations({
        professional: v.professional || "",
        friendly: v.friendly || "",
        concise: v.concise || "",
      });
      setActiveVariation("professional");
      setProviderUsed(res.data?.data?.provider || null);
      setActiveSection("composer");
      if (typeof window !== "undefined") {
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
      showToast(
        `Drafted ${cadenceDays}-day follow-up for ${log.contact_name || log.company}. Review & copy before sending.`
      );
    } catch {
      showToast("Failed to generate follow-up draft.", true);
    } finally {
      setFollowupLoadingId(null);
    }
  };

  const handleCopy = async () => {
    const text = variations[activeVariation];
    if (!text) return;
    await navigator.clipboard?.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  };

  const pendingFollowups = useMemo(
    () =>
      outreachLogs.filter(
        (l) => l.status === "Sent" || l.status === "Follow-up"
      ),
    [outreachLogs]
  );

  const filteredLogs = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return outreachLogs.filter((l) => {
      if (statusFilter !== "ALL" && l.status !== statusFilter) return false;
      if (categoryFilter !== "ALL" && l.recipient_category !== categoryFilter)
        return false;
      if (
        q &&
        !`${l.company} ${l.role} ${l.contact_name} ${l.message_body}`
          .toLowerCase()
          .includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [outreachLogs, searchQuery, statusFilter, categoryFilter]);

  const activeMessage = variations[activeVariation] || "";
  const selectedJobObj = trackerJobs.find((j) => j.job_id === selectedJobId);
  const cleanCompany = (company || "").trim();
  const cleanRole = (role || "Software Engineer").trim();
  const peersUrl = cleanCompany
    ? `https://www.linkedin.com/search/results/people/?keywords=${encodeURIComponent(
        `"${cleanCompany}" (${cleanRole} OR Engineer)`
      )}&origin=GLOBAL_SEARCH_HEADER`
    : `https://www.linkedin.com/search/results/people/?keywords=${encodeURIComponent(
        cleanRole
      )}`;
  const recruitersUrl = cleanCompany
    ? `https://www.linkedin.com/search/results/people/?keywords=${encodeURIComponent(
        `"${cleanCompany}" (Recruiter OR "Talent Acquisition" OR HR OR "People Operations")`
      )}&origin=GLOBAL_SEARCH_HEADER`
    : `https://www.linkedin.com/search/results/people/?keywords=${encodeURIComponent(
        "Recruiter Talent Acquisition HR"
      )}`;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Referral & Outreach Studio"
        badge={
          <div className="flex items-center gap-1.5">
            <Badge variant="amber">Pro Feature</Badge>
            <Badge variant="indigo">{analytics.total_referrals} Referred</Badge>
          </div>
        }
        description="AI-powered referral networking grounded in your real resume skills, experience, and target job descriptions."
      />

      {banner && (
        <div
          className={`px-4 py-3 rounded-xl border text-xs font-semibold flex items-center gap-2 ${
            banner.isError
              ? "bg-rose-50 border-rose-200 text-rose-700"
              : "bg-indigo-50 border-indigo-200 text-brand-indigo"
          }`}
        >
          {banner.isError ? (
            <AlertCircle className="w-4 h-4 shrink-0" />
          ) : (
            <CheckCircle2 className="w-4 h-4 shrink-0" />
          )}
          {banner.text}
        </div>
      )}

      {/* Real Analytics KPI Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <Card className="p-4 space-y-1 border-t-2 border-t-slate-400 bg-gradient-to-b from-slate-50/60 to-white">
          <p className="text-xs font-semibold text-brand-muted">Messages Sent</p>
          <p className="text-2xl font-extrabold text-brand-slate tabular-nums">
            {analytics.total_sent}
          </p>
          <p className="text-xs text-brand-muted">
            {analytics.total_drafts} saved draft(s)
          </p>
        </Card>

        <Card className="p-4 space-y-1 border-t-2 border-t-brand-indigo bg-gradient-to-b from-indigo-50/50 to-white">
          <p className="text-xs font-semibold text-brand-muted">
            Replies &amp; Response Rate
          </p>
          <p className="text-2xl font-extrabold text-brand-indigo tabular-nums">
            {analytics.total_replies}
            <span className="text-sm font-bold ml-1.5">
              ({analytics.response_rate}%)
            </span>
          </p>
          <p className="text-xs text-brand-muted">From tracked outreach</p>
        </Card>

        <Card className="p-4 space-y-1 border-t-2 border-t-emerald-500 bg-gradient-to-b from-emerald-50/50 to-white">
          <p className="text-xs font-semibold text-brand-muted">
            Referrals Landed
          </p>
          <p className="text-2xl font-extrabold text-emerald-600 tabular-nums">
            {analytics.total_referrals}
            <span className="text-sm font-bold ml-1.5">
              ({analytics.referral_rate}%)
            </span>
          </p>
          <p className="text-xs text-brand-muted">Verified referral rate</p>
        </Card>

        <Card className="p-4 space-y-1 border-t-2 border-t-amber-500 bg-gradient-to-b from-amber-50/50 to-white">
          <p className="text-xs font-semibold text-brand-muted">
            Pending Follow-Ups
          </p>
          <p className="text-2xl font-extrabold text-amber-600 tabular-nums">
            {analytics.pending_followups}
          </p>
          <p className="text-xs text-brand-muted">3d / 5d / 7d reminders</p>
        </Card>
      </div>

      {/* Workspace Tabs */}
      <div className="flex items-center gap-2 border-b border-slate-200 pb-3 overflow-x-auto whitespace-nowrap">
        <button
          type="button"
          onClick={() => setActiveSection("composer")}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition cursor-pointer ${
            activeSection === "composer"
              ? "bg-brand-indigo text-white shadow-sm"
              : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-50"
          }`}
        >
          AI Pitch Composer
        </button>
        <button
          type="button"
          onClick={() => setActiveSection("contacts")}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition cursor-pointer inline-flex items-center gap-1.5 ${
            activeSection === "contacts"
              ? "bg-brand-indigo text-white shadow-sm"
              : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-50"
          }`}
        >
          <Users className="w-3.5 h-3.5" />
          Saved Contacts ({contacts.length})
        </button>
        <button
          type="button"
          onClick={() => setActiveSection("followups")}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition cursor-pointer inline-flex items-center gap-1.5 ${
            activeSection === "followups"
              ? "bg-brand-indigo text-white shadow-sm"
              : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-50"
          }`}
        >
          <Clock className="w-3.5 h-3.5" />
          Smart Follow-Ups ({pendingFollowups.length})
        </button>
      </div>

      {loading ? (
        <Skeleton className="h-80 w-full rounded-2xl" />
      ) : (
        <>
          {activeSection === "composer" && (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
              {/* Left: Target Job, Candidate Grounding & Recipient */}
              <Card className="lg:col-span-5 p-5 sm:p-6 space-y-4">
                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-brand-slate block">
                    1. Target Job (from Application Tracker)
                  </label>
                  <select
                    value={selectedJobId}
                    onChange={(e) => handleSelectJob(e.target.value)}
                    className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-slate-50/70 text-xs font-medium"
                  >
                    {trackerJobs.map((j) => (
                      <option key={j.job_id} value={j.job_id}>
                        {j.company_name} — {j.title} ({j.status})
                      </option>
                    ))}
                    <option value="custom">Custom Company / Role...</option>
                  </select>
                </div>

                {/* Verified Candidate Context Pill */}
                {candidate && (
                  <div className="p-3 rounded-xl bg-slate-50 border border-slate-200/80 text-xs space-y-1">
                    <p className="font-bold text-brand-indigo">
                      Grounded Candidate Profile
                    </p>
                    <p className="text-slate-600">
                      Skills:{" "}
                      {selectedJobObj?.matched_skills?.length
                        ? selectedJobObj.matched_skills.join(", ")
                        : candidate.skills.slice(0, 5).join(", ") ||
                          "Upload resume in Resume Studio"}
                    </p>
                    {candidate.experience.length > 0 ? (
                      <p className="text-slate-500 truncate">
                        Exp: {candidate.experience[0]}
                      </p>
                    ) : candidate.is_fresher ? (
                      <p className="text-slate-500">
                        Level: Fresher / Recent Graduate
                      </p>
                    ) : null}
                  </div>
                )}

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <label className="text-xs font-semibold text-brand-muted block">
                      Company *
                    </label>
                    <input
                      type="text"
                      value={company}
                      onChange={(e) => setCompany(e.target.value)}
                      placeholder="e.g. Razorpay"
                      className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-slate-50/50 focus:bg-white text-xs"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-xs font-semibold text-brand-muted block">
                      Target Role *
                    </label>
                    <input
                      type="text"
                      value={role}
                      onChange={(e) => setRole(e.target.value)}
                      placeholder="e.g. Software Engineer"
                      className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-slate-50/50 focus:bg-white text-xs"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <label className="text-xs font-semibold text-brand-muted block">
                      Recipient Name
                    </label>
                    <input
                      type="text"
                      value={recipientName}
                      onChange={(e) => setRecipientName(e.target.value)}
                      placeholder="e.g. Ananya Sharma"
                      className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-slate-50/50 focus:bg-white text-xs"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-xs font-semibold text-brand-muted block">
                      Designation
                    </label>
                    <input
                      type="text"
                      value={recipientDesignation}
                      onChange={(e) => setRecipientDesignation(e.target.value)}
                      placeholder="e.g. Senior SDE"
                      className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-slate-50/50 focus:bg-white text-xs"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <label className="text-xs font-semibold text-brand-muted block">
                      Category
                    </label>
                    <select
                      value={recipientCategory}
                      onChange={(e) =>
                        setRecipientCategory(e.target.value as ContactCategory)
                      }
                      className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-slate-50/50 text-xs"
                    >
                      {CATEGORIES.map((cat) => (
                        <option key={cat} value={cat}>
                          {cat}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="space-y-1">
                    <label className="text-xs font-semibold text-brand-muted block">
                      LinkedIn URL (optional)
                    </label>
                    <input
                      type="url"
                      value={recipientLinkedin}
                      onChange={(e) => setRecipientLinkedin(e.target.value)}
                      placeholder="https://linkedin.com/in/..."
                      className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-slate-50/50 focus:bg-white text-xs"
                    />
                  </div>
                </div>

                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-brand-slate block">
                    2. Message Type
                  </label>
                  <div className="grid grid-cols-3 gap-1.5">
                    {[
                      { id: "referral", label: "LinkedIn DM" },
                      { id: "email", label: "Manager Email" },
                      { id: "followup", label: "Follow-Up" },
                    ].map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => {
                          const nextType = item.id as "referral" | "email" | "followup";
                          setMessageType(nextType);
                          if (nextType === "email") {
                            setActiveVariation("professional");
                          }
                        }}
                        className={`px-2 py-1.5 rounded-xl text-[11px] font-semibold border transition cursor-pointer truncate ${
                          messageType === item.id
                            ? "bg-brand-indigo text-white border-brand-indigo"
                            : "bg-slate-50 text-brand-slate border-slate-200 hover:bg-slate-100"
                        }`}
                      >
                        {item.label}
                      </button>
                    ))}
                  </div>
                </div>

                {/* 3. Customize Skills / Projects / Experience from Resume */}
                {candidate && (
                  <div className="space-y-3 pt-2 border-t border-slate-100">
                    {/* Skills + Add Custom Skill */}
                    <div className="space-y-1.5">
                      <div className="flex items-center justify-between">
                        <label className="text-xs font-bold text-brand-slate">
                          3. Select / Add Skills
                        </label>
                        <span className="text-[11px] font-semibold text-brand-indigo">
                          {selectedSkills.length} selected
                        </span>
                      </div>
                      <div className="flex gap-1.5">
                        <input
                          type="text"
                          value={customSkillInput}
                          onChange={(e) => setCustomSkillInput(e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === "Enter" && customSkillInput.trim()) {
                              e.preventDefault();
                              const parts = customSkillInput
                                .split(",")
                                .map((s) => s.trim())
                                .filter(Boolean);
                              setCandidate((prev) =>
                                prev
                                  ? {
                                      ...prev,
                                      skills: Array.from(
                                        new Set([...prev.skills, ...parts])
                                      ),
                                    }
                                  : prev
                              );
                              setSelectedSkills((prev) =>
                                Array.from(new Set([...prev, ...parts]))
                              );
                              setCustomSkillInput("");
                            }
                          }}
                          placeholder="Add skill (e.g. FastAPI, LangChain)"
                          className="flex-1 px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50/70 focus:bg-white text-[11px]"
                        />
                        <button
                          type="button"
                          onClick={() => {
                            const parts = customSkillInput
                              .split(",")
                              .map((s) => s.trim())
                              .filter(Boolean);
                            if (parts.length === 0) return;
                            setCandidate((prev) =>
                              prev
                                ? {
                                    ...prev,
                                    skills: Array.from(
                                      new Set([...prev.skills, ...parts])
                                    ),
                                  }
                                : prev
                            );
                            setSelectedSkills((prev) =>
                              Array.from(new Set([...prev, ...parts]))
                            );
                            setCustomSkillInput("");
                          }}
                          className="px-2.5 py-1.5 rounded-lg bg-indigo-50 border border-indigo-200 text-brand-indigo text-[11px] font-semibold hover:bg-indigo-100 cursor-pointer"
                        >
                          + Add
                        </button>
                      </div>
                      {candidate.skills.length > 0 && (
                        <div className="flex flex-wrap gap-1.5 max-h-28 overflow-y-auto pt-0.5">
                          {candidate.skills.map((skill) => {
                            const active = selectedSkills.includes(skill);
                            return (
                              <button
                                key={skill}
                                type="button"
                                onClick={() =>
                                  setSelectedSkills((prev) =>
                                    prev.includes(skill)
                                      ? prev.filter((s) => s !== skill)
                                      : [...prev, skill]
                                  )
                                }
                                className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold border transition cursor-pointer ${
                                  active
                                    ? "bg-indigo-50 border-brand-indigo text-brand-indigo"
                                    : "bg-slate-50 border-slate-200 text-slate-500 hover:bg-slate-100"
                                }`}
                              >
                                {active ? "✓ " : "+ "}
                                {skill}
                              </button>
                            );
                          })}
                        </div>
                      )}
                    </div>

                    {/* Projects + Add Custom Project */}
                    <div className="space-y-1.5">
                      <label className="text-xs font-bold text-brand-slate block">
                        Include Resume Projects
                      </label>
                      <div className="flex gap-1.5">
                        <input
                          type="text"
                          value={customProjectInput}
                          onChange={(e) => setCustomProjectInput(e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === "Enter" && customProjectInput.trim()) {
                              e.preventDefault();
                              const val = customProjectInput.trim();
                              setCandidate((prev) =>
                                prev
                                  ? {
                                      ...prev,
                                      projects: Array.from(
                                        new Set([...(prev.projects || []), val])
                                      ),
                                    }
                                  : prev
                              );
                              setSelectedProjects((prev) =>
                                Array.from(new Set([...prev, val]))
                              );
                              setCustomProjectInput("");
                            }
                          }}
                          placeholder="Add project title if not listed"
                          className="flex-1 px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50/70 focus:bg-white text-[11px]"
                        />
                        <button
                          type="button"
                          onClick={() => {
                            const val = customProjectInput.trim();
                            if (!val) return;
                            setCandidate((prev) =>
                              prev
                                ? {
                                    ...prev,
                                    projects: Array.from(
                                      new Set([...(prev.projects || []), val])
                                    ),
                                  }
                                : prev
                            );
                            setSelectedProjects((prev) =>
                              Array.from(new Set([...prev, val]))
                            );
                            setCustomProjectInput("");
                          }}
                          className="px-2.5 py-1.5 rounded-lg bg-indigo-50 border border-indigo-200 text-brand-indigo text-[11px] font-semibold hover:bg-indigo-100 cursor-pointer"
                        >
                          + Add
                        </button>
                      </div>
                      {candidate.projects && candidate.projects.length > 0 && (
                        <div className="space-y-1.5 max-h-28 overflow-y-auto pt-0.5">
                          {candidate.projects.map((proj) => {
                            const checked = selectedProjects.includes(proj);
                            return (
                              <label
                                key={proj}
                                className="flex items-start gap-2 p-2 rounded-xl bg-slate-50 border border-slate-200/80 text-[11px] text-slate-700 cursor-pointer"
                              >
                                <input
                                  type="checkbox"
                                  checked={checked}
                                  onChange={() =>
                                    setSelectedProjects((prev) =>
                                      prev.includes(proj)
                                        ? prev.filter((p) => p !== proj)
                                        : [...prev, proj]
                                    )
                                  }
                                  className="mt-0.5 accent-brand-indigo"
                                />
                                <span className="line-clamp-2">{proj}</span>
                              </label>
                            );
                          })}
                        </div>
                      )}
                    </div>

                    {/* Experience / Level Dropdown */}
                    <div className="space-y-1.5">
                      <label className="text-xs font-bold text-brand-slate block">
                        Experience / Level
                      </label>
                      <select
                        value={experienceLevel}
                        onChange={(e) => setExperienceLevel(e.target.value)}
                        className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-slate-50/70 text-xs font-medium"
                      >
                        <option value="Fresher / Recent Graduate">
                          Fresher / Recent Graduate
                        </option>
                        <option value="Internship Experience">
                          Internship Experience
                        </option>
                        <option value="1 Year Experience">1 Year Experience</option>
                        <option value="2 Years Experience">2 Years Experience</option>
                        <option value="3+ Years Experience">3+ Years Experience</option>
                        <option value="5+ Years Experience">5+ Years Experience</option>
                      </select>
                      {candidate.experience.length > 0 && (
                        <div className="space-y-1.5 pt-1">
                          {candidate.experience.map((exp) => {
                            const checked = selectedExperience.includes(exp);
                            return (
                              <label
                                key={exp}
                                className="flex items-start gap-2 p-2 rounded-xl bg-slate-50 border border-slate-200/80 text-[11px] text-slate-700 cursor-pointer"
                              >
                                <input
                                  type="checkbox"
                                  checked={checked}
                                  onChange={() =>
                                    setSelectedExperience((prev) =>
                                      prev.includes(exp)
                                        ? prev.filter((e) => e !== exp)
                                        : [...prev, exp]
                                    )
                                  }
                                  className="mt-0.5 accent-brand-indigo"
                                />
                                <span className="line-clamp-2">{exp}</span>
                              </label>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  </div>
                )}

                <div className="flex flex-nowrap items-center gap-2 pt-1">
                  <Button
                    type="button"
                    loading={generating}
                    onClick={() => handleGenerateVariations(false)}
                    className="flex-1 whitespace-nowrap"
                  >
                    <Sparkles className="w-4 h-4 shrink-0" />
                    {messageType === "email"
                      ? "Generate Email"
                      : "Generate 3 Pitches"}
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    loading={savingContact}
                    onClick={handleSaveContact}
                    className="whitespace-nowrap shrink-0"
                  >
                    <UserPlus className="w-4 h-4" />
                    Save Contact
                  </Button>
                </div>
              </Card>

              {/* Right: 3 Editable Variations */}
              <Card className="lg:col-span-7 lg:sticky lg:top-20 self-start p-5 sm:p-6 flex flex-col space-y-4">
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    {messageType === "email" ? (
                      <Badge variant="indigo">Professional Email Only</Badge>
                    ) : (
                      <div className="flex flex-wrap items-center gap-1.5">
                        {(
                          [
                            { id: "professional", label: "Professional" },
                            { id: "friendly", label: "Friendly" },
                            { id: "concise", label: "Concise (<300)" },
                          ] as { id: VariationKey; label: string }[]
                        ).map((v) => (
                          <button
                            key={v.id}
                            type="button"
                            onClick={() => setActiveVariation(v.id)}
                            className={`px-3 py-1.5 rounded-xl text-xs font-bold transition cursor-pointer ${
                              activeVariation === v.id
                                ? "bg-brand-indigo text-white shadow-xs"
                                : "bg-slate-100 text-slate-600 hover:bg-slate-200/70"
                            }`}
                          >
                            {v.label}
                          </button>
                        ))}
                      </div>
                    )}

                    <div className="flex items-center gap-2 text-xs">
                      {providerUsed && (
                        <span className="px-2 py-0.5 rounded-md bg-indigo-50 text-brand-indigo font-semibold">
                          {providerUsed === "groq-llm" ? "Groq AI" : "Grounded"}
                        </span>
                      )}
                      <span
                        className={`font-mono tabular-nums ${
                          activeVariation === "concise" &&
                          activeMessage.length > 300
                            ? "text-rose-600 font-bold"
                            : activeVariation === "concise" &&
                                activeMessage.length > 0
                              ? "text-emerald-600 font-semibold"
                              : "text-brand-muted"
                        }`}
                      >
                        {activeVariation === "concise"
                          ? `${activeMessage.length} / 300 chars`
                          : `${activeMessage.length} chars`}
                      </span>
                      <button
                        type="button"
                        onClick={handleCopy}
                        disabled={!activeMessage}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 text-xs font-semibold text-brand-slate transition disabled:opacity-40 cursor-pointer"
                        title="Copy message"
                      >
                        {copied ? (
                          <Check className="w-3.5 h-3.5 text-emerald-600" />
                        ) : (
                          <Copy className="w-3.5 h-3.5 text-slate-500" />
                        )}
                        {copied ? "Copied" : "Copy"}
                      </button>
                    </div>
                  </div>

                  <textarea
                    rows={10}
                    value={activeMessage}
                    onChange={(e) =>
                      setVariations((prev) => ({
                        ...prev,
                        [activeVariation]: e.target.value,
                      }))
                    }
                    placeholder="Click 'Generate 3 AI Variations' to craft Professional, Friendly, and Concise messages grounded in your resume and job description..."
                    className="w-full p-4 rounded-xl border border-slate-200 bg-slate-50/50 focus:bg-white text-xs leading-relaxed resize-y focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
                  />
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      loading={generating}
                      onClick={() => handleGenerateVariations(true)}
                      disabled={!company.trim() || !role.trim()}
                    >
                      <RefreshCw className="w-3.5 h-3.5" />
                      Regenerate
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      loading={savingLog}
                      onClick={() => handleLogOutreach("Sent")}
                      disabled={!activeMessage}
                    >
                      <Send className="w-3.5 h-3.5" />
                      Save to Outreach
                    </Button>
                    {messageType === "email" &&
                      activeMessage &&
                      (() => {
                        const lines = activeMessage.split("\n");
                        const subjLine = lines.find((ln) =>
                          ln.toLowerCase().startsWith("subject:")
                        );
                        const subject = subjLine
                          ? subjLine.replace(/^subject:\s*/i, "").trim()
                          : `Application for ${role} at ${company}`;
                        const body = subjLine
                          ? lines
                              .filter((ln) => ln !== subjLine)
                              .join("\n")
                              .trim()
                          : activeMessage;
                        const gmailUrl = `https://mail.google.com/mail/?view=cm&fs=1&su=${encodeURIComponent(
                          subject
                        )}&body=${encodeURIComponent(body)}`;
                        const mailtoUrl = `mailto:?subject=${encodeURIComponent(
                          subject
                        )}&body=${encodeURIComponent(body)}`;
                        return (
                          <div className="relative">
                            <button
                              type="button"
                              onClick={() => setShowEmailMenu((prev) => !prev)}
                              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-indigo-50 text-brand-indigo border border-indigo-200 text-xs font-semibold hover:bg-indigo-100 transition cursor-pointer"
                            >
                              <Mail className="w-3.5 h-3.5" />
                              Open in Email
                            </button>
                            {showEmailMenu && (
                              <div className="absolute bottom-full mb-1.5 left-0 z-30 w-48 rounded-xl bg-white border border-slate-200 shadow-lg py-1 text-xs">
                                <p className="px-3 py-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                                  Open with
                                </p>
                                <a
                                  href={gmailUrl}
                                  target="_blank"
                                  rel="noreferrer"
                                  onClick={() => setShowEmailMenu(false)}
                                  className="flex items-center justify-between px-3 py-2 font-medium text-brand-slate hover:bg-indigo-50 hover:text-brand-indigo"
                                >
                                  <span>Gmail (Web)</span>
                                  <ExternalLink className="w-3 h-3 text-slate-400" />
                                </a>
                                <a
                                  href={mailtoUrl}
                                  onClick={() => setShowEmailMenu(false)}
                                  className="flex items-center justify-between px-3 py-2 font-medium text-brand-slate hover:bg-indigo-50 hover:text-brand-indigo"
                                >
                                  <span>Default Mail App</span>
                                  <Mail className="w-3 h-3 text-slate-400" />
                                </a>
                              </div>
                            )}
                          </div>
                        );
                      })()}
                  </div>

                  <div className="flex items-center gap-3 text-xs">
                    <a
                      href={peersUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 font-semibold text-brand-indigo hover:underline"
                    >
                      Find Peers
                      <ExternalLink className="w-3 h-3" />
                    </a>
                    <a
                      href={recruitersUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 font-semibold text-brand-indigo hover:underline"
                    >
                      Find Recruiters
                      <ExternalLink className="w-3 h-3" />
                    </a>
                  </div>
                </div>
              </Card>
            </div>
          )}

          {activeSection === "contacts" && (
            <Card className="p-5 sm:p-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-sm font-bold text-brand-slate">
                    Saved Referrer Contacts
                  </h2>
                  <p className="text-xs text-brand-muted mt-0.5">
                    Manage Employees, Alumni, Recruiters, and Hiring Managers. Click &ldquo;Use in Composer&rdquo; to draft a personalized message.
                  </p>
                </div>
                <div className="relative w-full sm:w-56">
                  <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="text"
                    value={contactSearch}
                    onChange={(e) => setContactSearch(e.target.value)}
                    placeholder="Search name, company..."
                    className="w-full pl-8 pr-3 py-1.5 rounded-xl border border-slate-200 bg-slate-50/60 focus:bg-white text-xs focus:outline-none focus:ring-2 focus:ring-brand-indigo/30"
                  />
                </div>
              </div>

              {contacts.length === 0 ? (
                <div className="p-6 rounded-xl bg-slate-50 border border-slate-200/80 text-xs text-brand-muted text-center space-y-3">
                  <p>
                    No contacts saved yet. Fill in Recipient details in the AI Pitch Composer and click &ldquo;Save Contact&rdquo;.
                  </p>
                  <Button
                    type="button"
                    size="sm"
                    onClick={() => setActiveSection("composer")}
                  >
                    + Add Contact in Composer
                  </Button>
                </div>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3.5">
                  {contacts
                    .filter((c) => {
                      const q = contactSearch.trim().toLowerCase();
                      if (!q) return true;
                      return (
                        c.name?.toLowerCase().includes(q) ||
                        c.company?.toLowerCase().includes(q) ||
                        c.designation?.toLowerCase().includes(q)
                      );
                    })
                    .map((c) => (
                    <div
                      key={c.contact_id}
                      className="p-4 rounded-xl bg-slate-50/70 border border-slate-200/90 space-y-3"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="text-sm font-bold text-brand-slate truncate">
                            {c.name}
                          </p>
                          <p className="text-xs text-brand-muted truncate">
                            {[c.designation, c.company].filter(Boolean).join(" · ")}
                          </p>
                        </div>
                        <Badge variant="indigo">{c.category}</Badge>
                      </div>

                      <div className="flex items-center justify-between text-xs pt-1 border-t border-slate-200/60">
                        <span className="text-brand-muted">
                          {c.outreach_count} message(s)
                        </span>
                        <div className="flex items-center gap-2">
                          {safeExternalUrl(c.linkedin_url) && (
                            <a
                              href={safeExternalUrl(c.linkedin_url)}
                              target="_blank"
                              rel="noreferrer"
                              className="p-1 rounded text-slate-500 hover:text-brand-indigo"
                              aria-label="Open LinkedIn"
                            >
                              <Linkedin className="w-3.5 h-3.5" />
                            </a>
                          )}
                          <button
                            type="button"
                            onClick={() => handleUseContact(c)}
                            className="font-semibold text-brand-indigo hover:underline cursor-pointer"
                          >
                            Use in Composer
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDeleteContact(c.contact_id)}
                            className="p-1 rounded text-slate-400 hover:text-rose-600 cursor-pointer"
                            aria-label="Delete contact"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          )}

          {activeSection === "followups" && (
            <Card className="p-5 sm:p-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-sm font-bold text-brand-slate">
                    Smart Follow-Up Queue
                  </h2>
                  <p className="text-xs text-brand-muted mt-0.5">
                    Generate contextual 3-day, 5-day, or 7-day follow-up drafts. Messages are never sent automatically.
                  </p>
                </div>
                <div className="flex items-center gap-1.5">
                  {[
                    { id: "all", label: "All" },
                    { id: "3d", label: "3d" },
                    { id: "5d", label: "5d" },
                    { id: "7d", label: "7d" },
                  ].map((pill) => (
                    <button
                      key={pill.id}
                      type="button"
                      onClick={() =>
                        setFollowupCadence(pill.id as "all" | "3d" | "5d" | "7d")
                      }
                      className={`px-2.5 py-1 rounded-full text-xs font-semibold border transition cursor-pointer ${
                        followupCadence === pill.id
                          ? "bg-brand-indigo text-white border-brand-indigo"
                          : "bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100"
                      }`}
                    >
                      {pill.label}
                    </button>
                  ))}
                </div>
              </div>

              {pendingFollowups.length === 0 ? (
                <div className="p-6 rounded-xl bg-slate-50 border border-slate-200/80 text-xs text-brand-muted text-center space-y-3">
                  <p>
                    No pending follow-ups. Outreach entries marked as &ldquo;Sent&rdquo; or &ldquo;Follow-up&rdquo; appear here.
                  </p>
                  <Button
                    type="button"
                    size="sm"
                    onClick={() => setActiveSection("composer")}
                  >
                    Draft First Outreach
                  </Button>
                </div>
              ) : (
                <div className="space-y-2.5">
                  {pendingFollowups.map((log) => (
                    <div
                      key={log.log_id}
                      className="flex flex-wrap items-center justify-between gap-3 p-4 rounded-xl bg-slate-50/70 border border-slate-200/80 text-xs"
                    >
                      <div className="space-y-0.5">
                        <p className="font-bold text-brand-slate">
                          {log.contact_name || "Recipient"} · {log.company}
                        </p>
                        <p className="text-brand-muted">
                          {log.role} · Status: {log.status} · {log.days_elapsed}d ago
                        </p>
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        {[3, 5, 7].map((days) => (
                          <Button
                            key={days}
                            type="button"
                            size="sm"
                            variant={days === 5 ? "primary" : "outline"}
                            loading={followupLoadingId === `${log.log_id}-${days}`}
                            onClick={() => handleDraftFollowup(log, days)}
                          >
                            {days}-Day Draft
                          </Button>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          )}

          {/* Outreach Tracker & Communication History */}
          <Card className="p-5 sm:p-6 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-bold text-brand-slate">
                  Outreach Tracker &amp; Communication History
                </h2>
                <p className="text-xs text-brand-muted">
                  Search, filter, inspect messages, and update referral statuses.
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <div className="relative">
                  <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="text"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Search company, role, contact..."
                    className="pl-8 pr-3 py-1.5 rounded-xl border border-slate-200 bg-slate-50 text-xs"
                  />
                </div>
                <select
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  className="px-3 py-1.5 rounded-xl border border-slate-200 bg-slate-50 text-xs font-semibold"
                >
                  <option value="ALL">All Statuses</option>
                  {ALL_STATUSES.map((st) => (
                    <option key={st} value={st}>
                      {st}
                    </option>
                  ))}
                </select>
                <select
                  value={categoryFilter}
                  onChange={(e) => setCategoryFilter(e.target.value)}
                  className="px-3 py-1.5 rounded-xl border border-slate-200 bg-slate-50 text-xs font-semibold"
                >
                  <option value="ALL">All Categories</option>
                  {CATEGORIES.map((cat) => (
                    <option key={cat} value={cat}>
                      {cat}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {filteredLogs.length === 0 ? (
              <div className="p-6 rounded-xl bg-slate-50 border border-slate-200/80 text-xs text-brand-muted text-center">
                {outreachLogs.length === 0
                  ? "No outreach messages logged yet. Generate a pitch above and click 'Save Draft' or 'Log as Sent'."
                  : "No outreach records match your search/filter."}
              </div>
            ) : (
              <div className="space-y-2.5">
                {filteredLogs.map((item) => {
                  const isOpen = expandedLogId === item.log_id;
                  return (
                    <div
                      key={item.log_id}
                      className="p-4 rounded-xl bg-slate-50/70 border border-slate-200/80 text-xs space-y-2"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="min-w-0">
                          <span className="font-bold text-brand-slate">
                            {item.company}
                          </span>
                          <span className="text-brand-muted">
                            {" "}
                            · {item.role}
                            {item.contact_name ? ` · ${item.contact_name}` : ""}
                            {item.recipient_category
                              ? ` (${item.recipient_category})`
                              : ""}
                            {" · "}
                            {item.variation} · {item.days_elapsed}d ago
                          </span>
                        </div>

                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() =>
                              setExpandedLogId(isOpen ? null : item.log_id)
                            }
                            className="font-semibold text-brand-indigo hover:underline cursor-pointer"
                          >
                            {isOpen ? "Hide Message" : "View Message"}
                          </button>
                          <select
                            value={item.status}
                            onChange={(e) =>
                              handleUpdateStatus(
                                item.log_id,
                                e.target.value as OutreachStatus
                              )
                            }
                            className="px-2.5 py-1 rounded-lg bg-white border border-slate-200 text-xs font-semibold"
                          >
                            {ALL_STATUSES.map((st) => (
                              <option key={st} value={st}>
                                {st}
                              </option>
                            ))}
                          </select>
                          <button
                            type="button"
                            onClick={() => handleDeleteLog(item.log_id)}
                            className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 cursor-pointer"
                            aria-label="Delete log"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>

                      {isOpen && (
                        <div className="p-3 rounded-lg bg-white border border-slate-200 text-slate-700 whitespace-pre-line leading-relaxed">
                          {item.message_body}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
