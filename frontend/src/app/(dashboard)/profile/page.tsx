"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  Briefcase,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  ExternalLink,
  FileText,
  GraduationCap,
  Lightbulb,
  Linkedin,
  Loader2,
  Mail,
  MapPin,
  Pencil,
  Phone,
  Plus,
  Sparkles,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { apiClient } from "@/lib/api";
import { safeExternalUrl } from "@/lib/utils";
import {
  COUNTRY_CODES,
  DEFAULT_COUNTRY_ISO,
  getDialCodeForIso,
  isValidTenDigitPhone,
  parsePhoneWithCountryCode,
  sanitizePhoneDigits,
} from "@/constants/country-codes";
import { INDIAN_LOCATIONS, JOB_FUNCTION_GROUPS } from "@/constants/job-options";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";

type ProfileTab =
  | "personal"
  | "preferences"
  | "education"
  | "experience"
  | "skills"
  | "eeo";

interface EducationItem {
  edu_id: string;
  institution: string;
  degree: string;
  field_of_study: string;
  start_date: string | null;
  end_date: string | null;
  gpa: number | null;
}

interface ExperienceItem {
  exp_id: string;
  company: string;
  title: string;
  location: string;
  start_date: string | null;
  end_date: string | null;
  is_current: boolean;
  bullets: string[];
}

interface ResumeHealthCriterion {
  key: string;
  label: string;
  weight: number;
  score: number;
  status: "complete" | "incomplete" | "missing";
  summary: string;
  recommendation: string;
  improvement_tip: string;
}

interface ResumeHealthRecommendation {
  key: string;
  label: string;
  severity: "missing" | "incomplete" | "tip";
  weight: number;
  score: number;
  message: string;
}

interface ResumeHealthData {
  overall_score: number;
  is_complete: boolean;
  status_message: string;
  has_active_resume: boolean;
  criteria: ResumeHealthCriterion[];
  recommendations: ResumeHealthRecommendation[];
}

interface ProfileData {
  profile_id: string;
  email: string;
  full_name: string;
  phone: string;
  linkedin_url: string;
  headline: string;
  bio: string;
  target_role: string;
  yoe: number;
  location: string;
  remote_pref: "REMOTE" | "HYBRID" | "ONSITE";
  skills: string[];
  equal_employment: Record<string, string>;
  privacy_policy_accepted?: boolean;
  employer_discoverable?: boolean;
  completeness: number;
  resume_health?: ResumeHealthData;
  education: EducationItem[];
  experience: ExperienceItem[];
}

const TABS: { id: ProfileTab; label: string }[] = [
  { id: "personal", label: "Personal" },
  { id: "preferences", label: "Job Preferences" },
  { id: "education", label: "Education" },
  { id: "experience", label: "Work Experience" },
  { id: "skills", label: "Skills" },
  { id: "eeo", label: "Equal Employment" },
];

const SUGGESTED_SKILLS = [
  "Python",
  "TypeScript",
  "React",
  "Next.js",
  "FastAPI",
  "Node.js",
  "SQL",
  "PostgreSQL",
  "AWS",
  "Docker",
  "Kubernetes",
  "PyTorch",
  "Machine Learning",
  "Figma",
  "Product Strategy",
  "Excel",
];

export default function ProfilePage() {
  const [profile, setProfile] = useState<ProfileData | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [activeTab, setActiveTab] = useState<ProfileTab>("personal");
  const [banner, setBanner] = useState<{
    text: string;
    isError?: boolean;
    showExploreLink?: boolean;
  } | null>(null);

  // Personal edit modal
  const [editingPersonal, setEditingPersonal] = useState(false);
  const [fullName, setFullName] = useState("");
  const [countryIso, setCountryIso] = useState(DEFAULT_COUNTRY_ISO);
  const [phone, setPhone] = useState("");
  const [phoneError, setPhoneError] = useState("");
  const [linkedinUrl, setLinkedinUrl] = useState("");
  const [headline, setHeadline] = useState("");
  const [bio, setBio] = useState("");

  // Job Preferences state
  const [selectedRoles, setSelectedRoles] = useState<string[]>([]);
  const [selectedLocations, setSelectedLocations] = useState<string[]>([]);
  const [locationInput, setLocationInput] = useState("");
  const [showLocationDropdown, setShowLocationDropdown] = useState(false);
  const [yoe, setYoe] = useState("0");
  const [remotePref, setRemotePref] = useState<"REMOTE" | "HYBRID" | "ONSITE">("REMOTE");
  const [showRoleModal, setShowRoleModal] = useState(false);
  const [roleSearch, setRoleSearch] = useState("");
  const [openGroup, setOpenGroup] = useState("Software / Internet / AI");

  // Education modal state
  const [showEduModal, setShowEduModal] = useState(false);
  const [editingEduId, setEditingEduId] = useState<string | null>(null);
  const [eduForm, setEduForm] = useState({
    institution: "",
    degree: "",
    field_of_study: "",
    start_date: "",
    end_date: "",
    gpa: "",
  });

  // Experience modal state
  const [showExpModal, setShowExpModal] = useState(false);
  const [editingExpId, setEditingExpId] = useState<string | null>(null);
  const [expForm, setExpForm] = useState({
    company: "",
    title: "",
    location: "",
    start_date: "",
    end_date: "",
    is_current: false,
    bulletsText: "",
  });

  // Skills state
  const [skillInput, setSkillInput] = useState("");
  const [skillsList, setSkillsList] = useState<string[]>([]);

  // Equal Employment & Privacy state
  const [eeo, setEeo] = useState<Record<string, string>>({
    work_authorization: "Authorized to work in India",
    gender: "Prefer not to say",
    veteran_status: "Prefer not to say",
    disability_status: "Prefer not to say",
  });
  const [employerDiscoverable, setEmployerDiscoverable] = useState(false);

  // Active resume state
  const [activeResume, setActiveResume] = useState<{
    resume_id: string;
    title: string;
    created_at?: string;
  } | null>(null);
  const [uploadingResume, setUploadingResume] = useState(false);
  const [deletingResume, setDeletingResume] = useState(false);
  const [autofilling, setAutofilling] = useState(false);
  const [showAutofillConfirm, setShowAutofillConfirm] = useState(false);
  const [replaceOnAutofill, setReplaceOnAutofill] = useState(false);
  const autofillInputRef = useRef<HTMLInputElement | null>(null);

  const hydrateState = (data: ProfileData) => {
    setProfile(data);
    setFullName(data.full_name || "");
    const parsedPhone = parsePhoneWithCountryCode(data.phone);
    setCountryIso(parsedPhone.countryIso);
    setPhone(parsedPhone.localNumber);
    setLinkedinUrl(data.linkedin_url || "");
    setHeadline(data.headline || "");
    setBio(data.bio || "");
    setSelectedRoles(
      (data.target_role || "")
        .split(",")
        .map((r) => r.trim())
        .filter(Boolean)
    );
    setSelectedLocations(
      (data.location || "")
        .split(",")
        .map((l) => l.trim())
        .filter(Boolean)
    );
    setYoe(String(data.yoe ?? 0));
    setRemotePref(data.remote_pref || "REMOTE");
    setSkillsList(data.skills || []);
    setEeo({
      work_authorization:
        data.equal_employment?.work_authorization || "Authorized to work in India",
      gender: data.equal_employment?.gender || "Prefer not to say",
      veteran_status: data.equal_employment?.veteran_status || "Prefer not to say",
      disability_status:
        data.equal_employment?.disability_status || "Prefer not to say",
    });
    setEmployerDiscoverable(Boolean(data.employer_discoverable));
  };

  const loadProfile = async () => {
    setLoading(true);
    try {
      const [profRes, resList] = await Promise.all([
        apiClient.get("/profiles/me"),
        apiClient.get("/resumes").catch(() => ({ data: { data: [] } })),
      ]);
      hydrateState(profRes.data.data);
      const resumes = Array.isArray(resList.data?.data) ? resList.data.data : [];
      const primary = resumes.find((r: any) => r.is_primary) || resumes[0] || null;
      setActiveResume(primary);
    } catch {
      setBanner({
        text: "Could not load profile. Make sure the backend server is running.",
        isError: true,
      });
    } finally {
      setLoading(false);
    }
  };

  const handleResumeUpload = async (file: File) => {
    setUploadingResume(true);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const uploadRes = await apiClient.post("/resumes/upload", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      const uploaded = uploadRes.data?.data;
      if (uploaded) {
        setActiveResume({
          resume_id: uploaded.resume_id,
          title: uploaded.title || file.name,
          created_at: uploaded.created_at || new Date().toISOString(),
        });
      }
      const profRes = await apiClient.get("/profiles/me");
      hydrateState(profRes.data.data);
      showSuccess("Resume updated and parsed! Explore & Resume Health updated automatically.");
    } catch {
      setBanner({
        text: "Could not upload resume. Please upload a PDF or DOCX file.",
        isError: true,
      });
    } finally {
      setUploadingResume(false);
    }
  };

  const handleDeleteResume = async (resumeId: string) => {
    setDeletingResume(true);
    try {
      await apiClient.delete(`/resumes/${resumeId}`);
      const [profRes, resList] = await Promise.all([
        apiClient.get("/profiles/me"),
        apiClient.get("/resumes").catch(() => ({ data: { data: [] } })),
      ]);
      hydrateState(profRes.data.data);
      const resumes = Array.isArray(resList.data?.data) ? resList.data.data : [];
      const primary = resumes.find((r: any) => r.is_primary) || resumes[0] || null;
      setActiveResume(primary);
      showSuccess("Resume removed and health score reset.");
    } catch {
      setBanner({ text: "Failed to remove resume.", isError: true });
    } finally {
      setDeletingResume(false);
    }
  };

  const hasExistingProfileData = Boolean(
    profile &&
      (profile.full_name?.trim() ||
        profile.phone?.trim() ||
        profile.linkedin_url?.trim() ||
        profile.headline?.trim() ||
        profile.education.length > 0 ||
        profile.experience.length > 0 ||
        profile.skills.length > 0)
  );

  const handleAutofillButtonClick = () => {
    if (hasExistingProfileData) {
      setShowAutofillConfirm(true);
    } else {
      setReplaceOnAutofill(false);
      autofillInputRef.current?.click();
    }
  };

  const handleAutofillFromResume = async (file: File, replaceExisting: boolean) => {
    setAutofilling(true);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await apiClient.post(
        `/profiles/autofill-resume?replace=${replaceExisting}`,
        formData,
        {
          headers: { "Content-Type": "multipart/form-data" },
        }
      );
      hydrateState(res.data.data);
      if (res.data?.data?.active_resume) {
        setActiveResume(res.data.data.active_resume);
      }
      showSuccess(
        replaceExisting
          ? "Profile replaced and autofilled from your new resume!"
          : "Profile autofilled from your resume! Review your details below."
      );
    } catch (err: any) {
      const msg =
        err?.response?.data?.detail ||
        "Could not autofill from resume. Please upload a valid text-based PDF or DOCX resume.";
      setBanner({
        text: msg,
        isError: true,
      });
    } finally {
      setAutofilling(false);
      setReplaceOnAutofill(false);
      if (autofillInputRef.current) {
        autofillInputRef.current.value = "";
      }
    }
  };

  useEffect(() => {
    loadProfile();
  }, []);

  const showSuccess = (text: string, showExploreLink = false) => {
    setBanner({ text, showExploreLink });
    setTimeout(() => setBanner(null), 5000);
  };

  const openEditPersonal = () => {
    const parsedPhone = parsePhoneWithCountryCode(profile?.phone);
    setCountryIso(parsedPhone.countryIso);
    setPhone(parsedPhone.localNumber);
    setPhoneError("");
    setEditingPersonal(true);
  };

  const handleSavePersonal = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanedPhone = phone.trim();
    if (cleanedPhone && !isValidTenDigitPhone(cleanedPhone)) {
      setPhoneError("Enter a valid 10-digit mobile number (digits only).");
      return;
    }
    const formattedPhone = cleanedPhone
      ? `${getDialCodeForIso(countryIso)} ${cleanedPhone}`
      : "";
    setPhoneError("");
    setSaving(true);
    try {
      const res = await apiClient.put("/profiles/me", {
        full_name: fullName,
        phone: formattedPhone,
        linkedin_url: linkedinUrl,
        headline,
        bio,
      });
      hydrateState(res.data.data);
      setEditingPersonal(false);
      showSuccess("Personal details updated.");
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      const msg =
        Array.isArray(detail) && detail[0]?.msg
          ? String(detail[0].msg)
          : typeof detail === "string"
            ? detail
            : "Failed to save personal details.";
      if (msg.toLowerCase().includes("mobile") || msg.toLowerCase().includes("phone")) {
        setPhoneError(msg);
      } else {
        setBanner({ text: msg, isError: true });
      }
    } finally {
      setSaving(false);
    }
  };

  const toggleRole = (role: string) => {
    setSelectedRoles((prev) =>
      prev.includes(role) ? prev.filter((r) => r !== role) : [...prev, role]
    );
  };

  const addLocation = (loc: string) => {
    const trimmed = loc.trim();
    if (!trimmed) return;
    setSelectedLocations((prev) =>
      prev.some((i) => i.toLowerCase() === trimmed.toLowerCase())
        ? prev
        : [...prev, trimmed]
    );
    setLocationInput("");
    setShowLocationDropdown(false);
  };

  const removeLocation = (loc: string) => {
    setSelectedLocations((prev) => prev.filter((i) => i !== loc));
  };

  const filteredLocationOptions = INDIAN_LOCATIONS.filter((loc) => {
    const already = selectedLocations.some(
      (s) => s.toLowerCase() === loc.toLowerCase()
    );
    if (already) return false;
    if (!locationInput.trim()) return true;
    return loc.toLowerCase().includes(locationInput.trim().toLowerCase());
  });

  const handleSavePreferences = async () => {
    setSaving(true);
    try {
      const finalLocations = [...selectedLocations];
      const pending = locationInput.trim();
      if (
        pending &&
        !finalLocations.some((l) => l.toLowerCase() === pending.toLowerCase())
      ) {
        finalLocations.push(pending);
      }

      const res = await apiClient.put("/profiles/me", {
        target_role: selectedRoles.join(", "),
        location: finalLocations.join(", "),
        yoe: parseFloat(yoe) || 0,
        remote_pref: remotePref,
      });
      hydrateState(res.data.data);
      setLocationInput("");
      showSuccess(
        "Job preferences saved! Explore Jobs will now fetch & rank jobs for these roles.",
        true
      );
    } catch {
      setBanner({ text: "Failed to save job preferences.", isError: true });
    } finally {
      setSaving(false);
    }
  };

  const openAddEducation = () => {
    setEditingEduId(null);
    setEduForm({
      institution: "",
      degree: "",
      field_of_study: "",
      start_date: "",
      end_date: "",
      gpa: "",
    });
    setShowEduModal(true);
  };

  const openEditEducation = (item: EducationItem) => {
    setEditingEduId(item.edu_id);
    setEduForm({
      institution: item.institution,
      degree: item.degree,
      field_of_study: item.field_of_study,
      start_date: item.start_date || "",
      end_date: item.end_date || "",
      gpa: item.gpa != null ? String(item.gpa) : "",
    });
    setShowEduModal(true);
  };

  const handleSaveEducation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!eduForm.institution.trim()) return;
    setSaving(true);
    try {
      const payload = {
        institution: eduForm.institution.trim(),
        degree: eduForm.degree.trim() || null,
        field_of_study: eduForm.field_of_study.trim() || null,
        start_date: eduForm.start_date.trim() || null,
        end_date: eduForm.end_date.trim() || null,
        gpa: eduForm.gpa ? parseFloat(eduForm.gpa) : null,
      };
      const res = editingEduId
        ? await apiClient.put(`/profiles/education/${editingEduId}`, payload)
        : await apiClient.post("/profiles/education", payload);
      hydrateState(res.data.data);
      setShowEduModal(false);
      showSuccess("Education saved.");
    } catch {
      setBanner({ text: "Failed to save education.", isError: true });
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteEducation = async (eduId: string) => {
    setSaving(true);
    try {
      const res = await apiClient.delete(`/profiles/education/${eduId}`);
      hydrateState(res.data.data);
      if (res.data?.data?.active_resume) {
        setActiveResume(res.data.data.active_resume);
      }
      showSuccess("Education removed.");
    } finally {
      setSaving(false);
    }
  };

  const openAddExperience = () => {
    setEditingExpId(null);
    setExpForm({
      company: "",
      title: "",
      location: "",
      start_date: "",
      end_date: "",
      is_current: false,
      bulletsText: "",
    });
    setShowExpModal(true);
  };

  const openEditExperience = (item: ExperienceItem) => {
    setEditingExpId(item.exp_id);
    setExpForm({
      company: item.company,
      title: item.title,
      location: item.location,
      start_date: item.start_date || "",
      end_date: item.end_date || "",
      is_current: item.is_current,
      bulletsText: (item.bullets || []).join("\n"),
    });
    setShowExpModal(true);
  };

  const handleSaveExperience = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!expForm.company.trim() || !expForm.title.trim()) return;
    setSaving(true);
    try {
      const payload = {
        company: expForm.company.trim(),
        title: expForm.title.trim(),
        location: expForm.location.trim() || null,
        start_date: expForm.start_date.trim() || null,
        end_date: expForm.is_current ? null : expForm.end_date.trim() || null,
        is_current: expForm.is_current,
        bullets: expForm.bulletsText
          .split("\n")
          .map((b) => b.trim())
          .filter(Boolean),
      };
      const res = editingExpId
        ? await apiClient.put(`/profiles/experience/${editingExpId}`, payload)
        : await apiClient.post("/profiles/experience", payload);
      hydrateState(res.data.data);
      setShowExpModal(false);
      showSuccess("Work experience saved.");
    } catch {
      setBanner({ text: "Failed to save work experience.", isError: true });
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteExperience = async (expId: string) => {
    setSaving(true);
    try {
      const res = await apiClient.delete(`/profiles/experience/${expId}`);
      hydrateState(res.data.data);
      if (res.data?.data?.active_resume) {
        setActiveResume(res.data.data.active_resume);
      }
      showSuccess("Work experience removed.");
    } finally {
      setSaving(false);
    }
  };

  const handleAddSkill = (skillName: string) => {
    const parts = skillName
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    if (parts.length === 0) return;
    setSkillsList((prev) => {
      const next = [...prev];
      for (const p of parts) {
        if (!next.some((existing) => existing.toLowerCase() === p.toLowerCase())) {
          next.push(p);
        }
      }
      return next;
    });
    setSkillInput("");
  };

  const handleSaveExperienceYoe = async () => {
    setSaving(true);
    try {
      const parsedYoe = Math.max(0, Math.min(40, parseFloat(yoe) || 0));
      const res = await apiClient.put("/profiles/me", { yoe: parsedYoe });
      hydrateState(res.data.data);
      showSuccess("Years of experience updated for job matching.", true);
    } catch {
      setBanner({ text: "Failed to save years of experience.", isError: true });
    } finally {
      setSaving(false);
    }
  };

  const handleSaveSkills = async () => {
    setSaving(true);
    try {
      const res = await apiClient.put("/profiles/me", { skills: skillsList });
      hydrateState(res.data.data);
      if (res.data?.data?.active_resume) {
        setActiveResume(res.data.data.active_resume);
      }
      showSuccess("Skills updated.");
    } catch {
      setBanner({ text: "Failed to save skills.", isError: true });
    } finally {
      setSaving(false);
    }
  };

  const handleRemoveAllSkills = async () => {
    if (skillsList.length === 0 && (profile?.skills?.length ?? 0) === 0) return;
    setSaving(true);
    try {
      const res = await apiClient.put("/profiles/me", { skills: [] });
      setSkillInput("");
      hydrateState(res.data.data);
      if (res.data?.data?.active_resume) {
        setActiveResume(res.data.data.active_resume);
      }
      showSuccess("All skills removed.");
    } catch {
      setBanner({ text: "Failed to remove all skills.", isError: true });
    } finally {
      setSaving(false);
    }
  };

  const handleSaveEeo = async () => {
    setSaving(true);
    try {
      const res = await apiClient.put("/profiles/me", {
        equal_employment: eeo,
        employer_discoverable: employerDiscoverable,
      });
      hydrateState(res.data.data);
      if (res.data?.data?.active_resume) {
        setActiveResume(res.data.data.active_resume);
      }
      showSuccess("Privacy & equal employment preferences saved.");
    } catch {
      setBanner({ text: "Failed to save preferences.", isError: true });
    } finally {
      setSaving(false);
    }
  };

  const handleCompleteProfileClick = () => {
    if (!profile) return;
    if (!profile.full_name || !profile.phone || !profile.linkedin_url) {
      setActiveTab("personal");
      openEditPersonal();
    } else if (profile.education.length === 0) {
      setActiveTab("education");
      openAddEducation();
    } else if (profile.experience.length === 0) {
      setActiveTab("experience");
      openAddExperience();
    } else if (profile.skills.length === 0) {
      setActiveTab("skills");
    } else {
      setActiveTab("preferences");
    }
  };

  if (loading) {
    return (
      <div className="min-h-[60vh] flex items-center justify-center text-brand-muted gap-2 text-sm">
        <Loader2 className="w-5 h-5 animate-spin text-brand-indigo" />
        Loading your profile...
      </div>
    );
  }

  const displayName =
    profile?.full_name?.trim() ||
    profile?.email?.split("@")[0]?.toUpperCase() ||
    "CANDIDATE PROFILE";

  return (
    <div className="space-y-6">
      {/* Top Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-brand-slate uppercase">
            Profile
          </h1>
          <p className="text-xs text-brand-muted mt-0.5">
            Manage your personal details, experience, and job preferences to power Explore Jobs matching.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 self-start sm:self-auto">
          <input
            ref={autofillInputRef}
            type="file"
            accept=".pdf,.docx"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) handleAutofillFromResume(file, replaceOnAutofill);
            }}
          />
          <button
            type="button"
            onClick={handleAutofillButtonClick}
            disabled={autofilling}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-brand-indigo text-white text-xs font-semibold shadow-sm hover:bg-indigo-700 disabled:opacity-60 transition cursor-pointer"
          >
            {autofilling ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Upload className="w-3.5 h-3.5" />
            )}
            {autofilling ? "Autofilling..." : "Autofill with Resume"}
          </button>

          <Link
            href="/explore"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-indigo-50 text-brand-indigo text-xs font-semibold border border-indigo-200 hover:bg-indigo-100 transition"
          >
            <Sparkles className="w-3.5 h-3.5" />
            Go to Explore Jobs
            <ChevronRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      </div>

      {/* Feedback Banner */}
      {banner && (
        <div
          className={`px-4 py-3 rounded-xl border text-xs font-medium flex flex-wrap items-center justify-between gap-2 ${
            banner.isError
              ? "bg-rose-50 border-rose-200 text-rose-700"
              : "bg-emerald-50 border-emerald-200 text-emerald-800"
          }`}
        >
          <span className="flex items-center gap-2">
            {banner.isError ? (
              <AlertCircle className="w-4 h-4 shrink-0" />
            ) : (
              <CheckCircle2 className="w-4 h-4 shrink-0" />
            )}
            {banner.text}
          </span>
          {banner.showExploreLink && (
            <Link
              href="/explore"
              className="font-bold underline hover:no-underline flex items-center gap-1"
            >
              View Updated Jobs in Explore
              <ChevronRight className="w-3.5 h-3.5" />
            </Link>
          )}
        </div>
      )}

      {/* Horizontal Tab Bar */}
      <div className="border-b border-slate-200 flex items-center gap-6 overflow-x-auto">
        {TABS.map((tab) => {
          const active = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`pb-3 text-sm font-semibold whitespace-nowrap border-b-2 transition cursor-pointer ${
                active
                  ? "border-brand-slate text-brand-slate"
                  : "border-transparent text-slate-400 hover:text-brand-slate"
              }`}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      {/* Two-Column Layout matching reference screenshot */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-start">
        {/* Main Left Column (2/3) */}
        <div className="lg:col-span-2 space-y-6">
          {activeTab === "personal" && (
            <>
              {/* Personal Header Card */}
              <Card className="p-6">
                <div className="flex items-start justify-between gap-4">
                  <div className="space-y-3">
                    <div>
                      <h2 className="text-2xl font-extrabold tracking-tight text-brand-slate uppercase">
                        {displayName}
                      </h2>
                      {profile?.headline && (
                        <p className="text-sm text-brand-muted mt-0.5">
                          {profile.headline}
                        </p>
                      )}
                    </div>

                    <div className="flex flex-wrap gap-2">
                      <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-slate-100 text-xs font-medium text-brand-slate">
                        <MapPin className="w-3.5 h-3.5 text-slate-500" />
                        {profile?.location || "Location not set"}
                      </span>
                      <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-slate-100 text-xs font-medium text-brand-slate">
                        <Mail className="w-3.5 h-3.5 text-slate-500" />
                        {profile?.email}
                      </span>
                      {profile?.phone && (
                        <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-slate-100 text-xs font-medium text-brand-slate">
                          <Phone className="w-3.5 h-3.5 text-slate-500" />
                          {profile.phone}
                        </span>
                      )}
                    </div>

                    {profile?.linkedin_url && safeExternalUrl(profile.linkedin_url) && (
                      <div>
                        <a
                          href={safeExternalUrl(profile.linkedin_url)}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-slate-100 hover:bg-slate-200/70 text-xs font-medium text-brand-slate transition"
                        >
                          <Linkedin className="w-3.5 h-3.5 text-slate-700" />
                          <span className="truncate max-w-[260px]">
                            {profile.linkedin_url}
                          </span>
                          <ExternalLink className="w-3 h-3 text-slate-400" />
                        </a>
                      </div>
                    )}
                  </div>

                  <button
                    type="button"
                    onClick={openEditPersonal}
                    className="p-2 rounded-xl text-slate-500 hover:text-brand-indigo hover:bg-indigo-50 transition cursor-pointer"
                    aria-label="Edit personal details"
                  >
                    <Pencil className="w-4 h-4" />
                  </button>
                </div>

                {/* Quick Job Preferences summary strip */}
                <div className="mt-5 pt-4 border-t border-slate-100 flex flex-wrap items-center justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span className="font-semibold text-brand-muted">
                      Target Roles:
                    </span>
                    {selectedRoles.length > 0 ? (
                      selectedRoles.map((r) => (
                        <span
                          key={r}
                          className="px-2.5 py-0.5 rounded-full bg-indigo-50 text-brand-indigo font-semibold border border-indigo-100"
                        >
                          {r}
                        </span>
                      ))
                    ) : (
                      <span className="text-slate-400">Not set</span>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={() => setActiveTab("preferences")}
                    className="text-xs font-semibold text-brand-indigo hover:underline cursor-pointer"
                  >
                    Edit Job Preferences →
                  </button>
                </div>
              </Card>

              {/* Education Timeline Card */}
              <Card className="p-6 space-y-5">
                <div className="flex items-center justify-between">
                  <h3 className="text-lg font-bold text-brand-slate">
                    Education
                  </h3>
                  <button
                    type="button"
                    onClick={openAddEducation}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl text-xs font-semibold text-brand-indigo hover:bg-indigo-50 transition cursor-pointer"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    Add
                  </button>
                </div>

                {profile?.education.length ? (
                  <div className="space-y-5">
                    {profile.education.map((edu) => (
                      <div key={edu.edu_id} className="relative pl-6 border-l-2 border-emerald-400/70 flex items-start justify-between gap-3">
                        <span className="w-3 h-3 rounded-full border-2 border-brand-slate bg-white absolute -left-[7px] top-1" />
                        <div>
                          <p className="text-xs text-slate-400 font-medium">
                            {edu.start_date || "Start"} ↔ {edu.end_date || "Present"}
                          </p>
                          <p className="text-sm font-bold text-brand-slate mt-0.5">
                            {edu.institution}
                          </p>
                          {(edu.degree || edu.field_of_study) && (
                            <p className="text-xs text-slate-600 mt-0.5">
                              {[edu.degree, edu.field_of_study].filter(Boolean).join(" in ")}
                            </p>
                          )}
                          {edu.gpa != null && (
                            <p className="text-xs text-slate-600 mt-0.5">
                              CGPA: {edu.gpa}
                            </p>
                          )}
                        </div>
                        <div className="flex items-center gap-1 shrink-0">
                          <button
                            type="button"
                            onClick={() => openEditEducation(edu)}
                            className="p-1.5 rounded-lg text-slate-500 hover:text-brand-indigo hover:bg-indigo-50 transition cursor-pointer"
                            aria-label="Edit education"
                          >
                            <Pencil className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDeleteEducation(edu.edu_id)}
                            className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition cursor-pointer"
                            aria-label="Delete education"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="text-xs text-brand-muted flex items-center justify-between bg-slate-50 p-4 rounded-xl border border-slate-200/70">
                    <span>No education added yet.</span>
                    <button
                      type="button"
                      onClick={openAddEducation}
                      className="text-brand-indigo font-semibold hover:underline cursor-pointer"
                    >
                      + Add Education
                    </button>
                  </div>
                )}
              </Card>

              {/* Work Experience Timeline Card */}
              <Card className="p-6 space-y-5">
                <div className="flex items-center justify-between">
                  <h3 className="text-lg font-bold text-brand-slate">
                    Work Experience
                  </h3>
                  <button
                    type="button"
                    onClick={openAddExperience}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl text-xs font-semibold text-brand-indigo hover:bg-indigo-50 transition cursor-pointer"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    Add
                  </button>
                </div>

                <div className="px-4 py-3 rounded-xl border border-indigo-200/80 bg-indigo-50/70 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="flex items-center gap-2 text-brand-slate font-medium">
                    <Lightbulb className="w-4 h-4 text-brand-indigo shrink-0" />
                    <span>
                      Mention your total <strong>Years of Experience</strong> from working{" "}
                      <span className="text-brand-muted">
                        (currently {profile?.yoe ?? 0} yrs)
                      </span>{" "}
                      for better job matching accuracy.
                    </span>
                  </span>
                  <button
                    type="button"
                    onClick={() => setActiveTab("experience")}
                    className="font-bold text-brand-indigo hover:underline inline-flex items-center gap-1 cursor-pointer"
                  >
                    Update Years of Experience
                    <ChevronRight className="w-3.5 h-3.5" />
                  </button>
                </div>

                {profile?.experience.length ? (
                  <div className="space-y-5">
                    {profile.experience.map((exp) => (
                      <div key={exp.exp_id} className="relative pl-6 border-l-2 border-emerald-400/70 flex items-start justify-between gap-3">
                        <span className="w-3 h-3 rounded-full border-2 border-brand-slate bg-white absolute -left-[7px] top-1" />
                        <div>
                          <p className="text-xs text-slate-400 font-medium">
                            {exp.start_date || "Start"} ↔{" "}
                            {exp.is_current ? "Present" : exp.end_date || "End"}
                          </p>
                          <p className="text-sm font-bold text-brand-slate mt-0.5">
                            {exp.title} · {exp.company}
                          </p>
                          {exp.location && (
                            <p className="text-xs text-brand-muted">{exp.location}</p>
                          )}
                          {exp.bullets?.length > 0 && (
                            <ul className="list-disc pl-4 mt-1.5 space-y-1 text-xs text-slate-600">
                              {exp.bullets.map((b, idx) => (
                                <li key={idx}>{b}</li>
                              ))}
                            </ul>
                          )}
                        </div>
                        <div className="flex items-center gap-1 shrink-0">
                          <button
                            type="button"
                            onClick={() => openEditExperience(exp)}
                            className="p-1.5 rounded-lg text-slate-500 hover:text-brand-indigo hover:bg-indigo-50 transition cursor-pointer"
                            aria-label="Edit work experience"
                          >
                            <Pencil className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDeleteExperience(exp.exp_id)}
                            className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition cursor-pointer"
                            aria-label="Delete work experience"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="text-xs text-brand-muted flex items-center justify-between bg-slate-50 p-4 rounded-xl border border-slate-200/70">
                    <span>No work experience added yet.</span>
                    <button
                      type="button"
                      onClick={openAddExperience}
                      className="text-brand-indigo font-semibold hover:underline cursor-pointer"
                    >
                      + Add Work Experience
                    </button>
                  </div>
                )}
              </Card>

              {/* Resume Upload & Health Score Card */}
              <Card className="p-6 space-y-5">
                {(() => {
                  const health = profile?.resume_health;
                  const pct = Math.max(0, Math.min(100, health?.overall_score ?? 0));
                  const isComplete = pct >= 100;
                  const size = 46;
                  const strokeWidth = 4.5;
                  const r = (size - strokeWidth) / 2;
                  const c = 2 * Math.PI * r;
                  const offset = c - (pct / 100) * c;
                  const ringColor = isComplete
                    ? "text-emerald-500"
                    : pct >= 65
                      ? "text-brand-indigo"
                      : "text-amber-500";
                  const barColor = isComplete
                    ? "bg-emerald-500"
                    : pct >= 65
                      ? "bg-brand-indigo"
                      : "bg-amber-500";
                  const missingOrIncomplete = (health?.recommendations || []).filter(
                    (rec) => rec.severity !== "tip"
                  );
                  const polishTips = (health?.recommendations || []).filter(
                    (rec) => rec.severity === "tip"
                  );

                  return (
                    <>
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div className="flex-1 min-w-[200px]">
                          <div className="flex flex-wrap items-center gap-3">
                            <h3 className="text-lg font-bold text-brand-slate">
                              Resume
                            </h3>
                            <div
                              className={`inline-flex items-center gap-2 px-3 py-1 rounded-full border text-xs font-bold tabular-nums ${
                                isComplete
                                  ? "bg-emerald-50 border-emerald-200 text-emerald-700"
                                  : pct >= 65
                                    ? "bg-indigo-50 border-indigo-200 text-brand-indigo"
                                    : "bg-amber-50 border-amber-200 text-amber-700"
                              }`}
                            >
                              <span
                                className="relative inline-flex items-center justify-center shrink-0"
                                style={{ width: size, height: size }}
                              >
                                <svg
                                  width={size}
                                  height={size}
                                  viewBox={`0 0 ${size} ${size}`}
                                  className="-rotate-90"
                                >
                                  <circle
                                    cx={size / 2}
                                    cy={size / 2}
                                    r={r}
                                    fill="none"
                                    stroke="currentColor"
                                    strokeWidth={strokeWidth}
                                    className="text-slate-200/80"
                                  />
                                  <circle
                                    cx={size / 2}
                                    cy={size / 2}
                                    r={r}
                                    fill="none"
                                    stroke="currentColor"
                                    strokeWidth={strokeWidth}
                                    strokeDasharray={c}
                                    strokeDashoffset={offset}
                                    strokeLinecap="round"
                                    className={`${ringColor} transition-all duration-500 ease-out`}
                                  />
                                </svg>
                                <span className="absolute inset-0 flex items-center justify-center text-[11px] font-extrabold leading-none">
                                  {pct}%
                                </span>
                              </span>
                              <span>Resume Health Score</span>
                            </div>
                          </div>
                          <p className="text-xs text-brand-muted mt-1.5">
                            Your resume is the first impression you make on potential employers. Craft it carefully to secure your desired job or internship.
                          </p>
                        </div>
                      </div>

                      {health && (
                        <div className="space-y-4">
                          {/* Overall Progress Bar + Status Message */}
                          <div className="space-y-2">
                            <div className="w-full h-2 rounded-full bg-slate-100 overflow-hidden">
                              <div
                                className={`h-full rounded-full ${barColor} transition-all duration-500 ease-out`}
                                style={{ width: `${pct}%` }}
                              />
                            </div>
                            <div
                              className={`px-3.5 py-2.5 rounded-xl border text-xs font-medium flex items-center gap-2 ${
                                isComplete
                                  ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                                  : "bg-slate-50 border-slate-200 text-slate-700"
                              }`}
                            >
                              {isComplete ? (
                                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                              ) : (
                                <AlertCircle className="w-4 h-4 text-amber-600 shrink-0" />
                              )}
                              <span>{health.status_message}</span>
                            </div>
                          </div>

                          {/* 6 Weighted Criteria Breakdown */}
                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                            {health.criteria.map((cItem) => {
                              const ok = cItem.status === "complete";
                              const partial = cItem.status === "incomplete";
                              return (
                                <div
                                  key={cItem.key}
                                  className={`p-3 rounded-xl border text-xs space-y-1 ${
                                    ok
                                      ? "bg-emerald-50/40 border-emerald-200/80"
                                      : partial
                                        ? "bg-amber-50/40 border-amber-200/80"
                                        : "bg-slate-50 border-slate-200"
                                  }`}
                                >
                                  <div className="flex items-center justify-between gap-2">
                                    <span className="font-bold text-brand-slate flex items-center gap-1.5">
                                      {ok ? (
                                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                                      ) : (
                                        <AlertCircle
                                          className={`w-3.5 h-3.5 shrink-0 ${
                                            partial ? "text-amber-500" : "text-rose-500"
                                          }`}
                                        />
                                      )}
                                      {cItem.label}
                                    </span>
                                    <span
                                      className={`font-bold tabular-nums shrink-0 ${
                                        ok
                                          ? "text-emerald-700"
                                          : partial
                                            ? "text-amber-700"
                                            : "text-slate-500"
                                      }`}
                                    >
                                      {cItem.score}% / {cItem.weight}%
                                    </span>
                                  </div>
                                  <p className="text-[11px] text-slate-600 leading-snug">
                                    {cItem.summary}
                                  </p>
                                </div>
                              );
                            })}
                          </div>

                          {/* Dynamic Read-Only Recommendations */}
                          {missingOrIncomplete.length > 0 && (
                            <div className="space-y-2 pt-1">
                              <p className="text-xs font-bold text-brand-slate">
                                What to Add to Your Resume
                              </p>
                              <div className="space-y-2">
                                {missingOrIncomplete.map((rec) => (
                                  <div
                                    key={rec.key}
                                    className="p-3 rounded-xl border border-indigo-100 bg-indigo-50/40 text-xs space-y-0.5"
                                  >
                                    <p className="font-bold text-brand-slate">
                                      {rec.label}{" "}
                                      <span className="text-amber-700 font-semibold">
                                        ({rec.score}% / {rec.weight}%)
                                      </span>
                                    </p>
                                    <p className="text-slate-600 leading-snug">
                                      {rec.message}
                                    </p>
                                  </div>
                                ))}
                              </div>
                            </div>
                          )}

                          {/* Continuing Individual Quality Tips (even at 100%) */}
                          {polishTips.length > 0 && (
                            <div className="space-y-2 pt-1">
                              <p className="text-xs font-bold text-brand-slate flex items-center gap-1.5">
                                <Lightbulb className="w-3.5 h-3.5 text-amber-500" />
                                {isComplete
                                  ? "Quality & Completeness Notes"
                                  : "Optional Polish Tips"}
                              </p>
                              <div className="space-y-1.5">
                                {polishTips.map((tip) => (
                                  <div
                                    key={tip.key}
                                    className="p-2.5 rounded-xl border border-slate-200/80 bg-slate-50/70 text-xs text-slate-600"
                                  >
                                    <span className="font-semibold text-brand-slate">
                                      {tip.label}:
                                    </span>{" "}
                                    {tip.message}
                                  </div>
                                ))}
                              </div>
                            </div>
                          )}
                        </div>
                      )}

                      {activeResume && (
                        <div className="flex items-center justify-between gap-3 py-2 px-3.5 rounded-xl bg-slate-50 border border-slate-200/70">
                          <div className="flex items-center gap-2.5 min-w-0">
                            <FileText className="w-4 h-4 text-brand-indigo shrink-0" />
                            <div className="min-w-0">
                              <p className="text-sm font-bold text-brand-slate truncate">
                                {activeResume.title}
                              </p>
                              {activeResume.created_at && (
                                <p className="text-xs text-brand-muted mt-0.5">
                                  Uploaded on{" "}
                                  {new Date(activeResume.created_at).toLocaleDateString("en-US", {
                                    month: "short",
                                    day: "numeric",
                                    year: "numeric",
                                  })}
                                </p>
                              )}
                            </div>
                          </div>
                          <button
                            type="button"
                            disabled={deletingResume}
                            onClick={() => void handleDeleteResume(activeResume.resume_id)}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold text-rose-600 hover:bg-rose-50 disabled:opacity-50 transition cursor-pointer shrink-0"
                          >
                            {deletingResume ? (
                              <Loader2 className="w-3.5 h-3.5 animate-spin" />
                            ) : (
                              <Trash2 className="w-3.5 h-3.5" />
                            )}
                            Remove
                          </button>
                        </div>
                      )}

                      <label className="block border-2 border-dashed border-slate-300 rounded-2xl p-6 text-center cursor-pointer hover:border-brand-indigo bg-slate-50/40 transition">
                        <input
                          type="file"
                          accept=".pdf,.docx,.doc"
                          className="hidden"
                          disabled={uploadingResume}
                          onChange={(e) => {
                            const f = e.target.files?.[0];
                            if (f) void handleResumeUpload(f);
                            e.target.value = "";
                          }}
                        />
                        <span className="inline-flex items-center gap-2 px-5 py-2 rounded-full border border-brand-indigo text-brand-indigo text-xs font-bold bg-white hover:bg-indigo-50 transition">
                          {uploadingResume && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                          {uploadingResume
                            ? "Uploading..."
                            : activeResume
                              ? "Update resume"
                              : "Upload resume"}
                        </span>
                        <p className="text-xs text-brand-muted mt-2.5">
                          Supported formats: pdf, docx, up to 10MB
                        </p>
                      </label>
                    </>
                  );
                })()}
              </Card>
            </>
          )}

          {activeTab === "preferences" && (
            <Card className="p-6 space-y-6">
              <div>
                <h2 className="text-lg font-bold text-brand-slate flex items-center gap-2">
                  <Briefcase className="w-5 h-5 text-brand-indigo" />
                  Job Preferences
                </h2>
                <p className="text-xs text-brand-muted mt-1">
                  Changes here immediately update your profile and control which jobs are fetched &amp; ranked in{" "}
                  <Link href="/explore" className="text-brand-indigo font-semibold hover:underline">
                    Explore Jobs
                  </Link>
                  .
                </p>
              </div>

              {/* Target Roles */}
              <div className="space-y-2.5">
                <label className="text-xs font-bold text-brand-slate block">
                  Job Function / Target Roles
                </label>
                {selectedRoles.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {selectedRoles.map((role) => (
                      <span
                        key={role}
                        className="inline-flex items-center gap-1.5 px-3 py-1 rounded-xl bg-indigo-50 border border-indigo-200 text-brand-indigo text-xs font-semibold"
                      >
                        {role}
                        <button
                          type="button"
                          onClick={() => toggleRole(role)}
                          className="cursor-pointer"
                        >
                          <X className="w-3 h-3" />
                        </button>
                      </span>
                    ))}
                  </div>
                )}
                <button
                  type="button"
                  onClick={() => setShowRoleModal(true)}
                  className="w-full py-2.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-sm font-semibold text-brand-slate flex items-center justify-center gap-1.5 transition cursor-pointer"
                >
                  <Plus className="w-4 h-4" />
                  Add / Change Role
                </button>
              </div>

              {/* Preferred Locations */}
              <div className="space-y-2">
                <label className="text-xs font-bold text-brand-slate block">
                  Preferred Locations (India)
                </label>
                {selectedLocations.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {selectedLocations.map((loc) => (
                      <span
                        key={loc}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-indigo-50 border border-indigo-200 text-brand-indigo text-xs font-semibold"
                      >
                        <MapPin className="w-3 h-3" />
                        {loc}
                        <button
                          type="button"
                          onClick={() => removeLocation(loc)}
                          className="cursor-pointer"
                        >
                          <X className="w-3 h-3" />
                        </button>
                      </span>
                    ))}
                  </div>
                )}

                <div className="relative">
                  <MapPin className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                  <input
                    type="text"
                    value={locationInput}
                    onFocus={() => setShowLocationDropdown(true)}
                    onBlur={() => setTimeout(() => setShowLocationDropdown(false), 160)}
                    onChange={(e) => {
                      setLocationInput(e.target.value);
                      setShowLocationDropdown(true);
                    }}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && locationInput.trim()) {
                        e.preventDefault();
                        if (filteredLocationOptions.length > 0) {
                          addLocation(filteredLocationOptions[0]);
                        } else {
                          addLocation(locationInput);
                        }
                      }
                    }}
                    placeholder="Search Indian city or type location (e.g. Bengaluru, Pune)"
                    className="w-full pl-9 pr-16 py-2.5 rounded-xl bg-slate-50/70 focus:bg-white border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-brand-indigo/30 focus:border-brand-indigo"
                  />
                  {locationInput.trim() && (
                    <button
                      type="button"
                      onMouseDown={(e) => {
                        e.preventDefault();
                        addLocation(locationInput);
                      }}
                      className="absolute right-2 top-1.5 px-2.5 py-1 rounded-lg bg-brand-indigo text-white text-xs font-semibold hover:bg-indigo-700 cursor-pointer"
                    >
                      Add
                    </button>
                  )}

                  {showLocationDropdown && (
                    <div className="absolute z-30 mt-1.5 w-full max-h-48 overflow-y-auto rounded-xl bg-white border border-slate-200 shadow-lg py-1">
                      {filteredLocationOptions.length > 0 ? (
                        filteredLocationOptions.slice(0, 10).map((loc) => (
                          <button
                            key={loc}
                            type="button"
                            onMouseDown={(e) => {
                              e.preventDefault();
                              addLocation(loc);
                            }}
                            className="w-full px-3.5 py-2 text-left text-xs font-medium text-brand-slate hover:bg-indigo-50 hover:text-brand-indigo flex items-center justify-between cursor-pointer"
                          >
                            <span className="flex items-center gap-2">
                              <MapPin className="w-3.5 h-3.5 text-slate-400" />
                              {loc}
                            </span>
                            <span className="text-[11px] text-brand-indigo font-semibold">
                              + Add
                            </span>
                          </button>
                        ))
                      ) : (
                        <button
                          type="button"
                          onMouseDown={(e) => {
                            e.preventDefault();
                            addLocation(locationInput);
                          }}
                          className="w-full px-3.5 py-2 text-left text-xs font-medium text-brand-indigo hover:bg-indigo-50 flex items-center gap-2 cursor-pointer"
                        >
                          <Plus className="w-3.5 h-3.5" />
                          Add &ldquo;{locationInput.trim()}&rdquo;
                        </button>
                      )}
                    </div>
                  )}
                </div>
              </div>

              {/* Experience & Remote Preference */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-brand-slate block">
                    Years of Experience
                  </label>
                  <input
                    type="number"
                    min="0"
                    max="40"
                    step="0.5"
                    value={yoe}
                    onChange={(e) => setYoe(e.target.value)}
                    className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50/70 focus:bg-white border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-brand-indigo/30 focus:border-brand-indigo"
                  />
                </div>

                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-brand-slate block">
                    Work Mode Preference
                  </label>
                  <select
                    value={remotePref}
                    onChange={(e) =>
                      setRemotePref(e.target.value as "REMOTE" | "HYBRID" | "ONSITE")
                    }
                    className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50/70 focus:bg-white border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-brand-indigo/30 focus:border-brand-indigo"
                  >
                    <option value="REMOTE">Remote</option>
                    <option value="HYBRID">Hybrid</option>
                    <option value="ONSITE">On-site</option>
                  </select>
                </div>
              </div>

              <div className="flex justify-end pt-2">
                <Button
                  type="button"
                  loading={saving}
                  onClick={handleSavePreferences}
                >
                  Save &amp; Update Explore Jobs
                </Button>
              </div>
            </Card>
          )}

          {activeTab === "education" && (
            <Card className="p-6 space-y-5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <GraduationCap className="w-5 h-5 text-brand-indigo" />
                  <h2 className="text-lg font-bold text-brand-slate">Education</h2>
                </div>
                <Button size="sm" onClick={openAddEducation}>
                  <Plus className="w-4 h-4 mr-1" />
                  Add Education
                </Button>
              </div>

              {profile?.education.length ? (
                <div className="space-y-4">
                  {profile.education.map((edu) => (
                    <div
                      key={edu.edu_id}
                      className="p-4 rounded-2xl border border-slate-200 bg-slate-50/50 flex items-start justify-between gap-4"
                    >
                      <div>
                        <p className="text-xs text-slate-400 font-medium">
                          {edu.start_date || "Start"} ↔ {edu.end_date || "Present"}
                        </p>
                        <p className="text-sm font-bold text-brand-slate mt-0.5">
                          {edu.institution}
                        </p>
                        {(edu.degree || edu.field_of_study) && (
                          <p className="text-xs text-slate-600 mt-0.5">
                            {[edu.degree, edu.field_of_study].filter(Boolean).join(" in ")}
                          </p>
                        )}
                        {edu.gpa != null && (
                          <p className="text-xs text-slate-600 mt-0.5">
                            CGPA: {edu.gpa}
                          </p>
                        )}
                      </div>
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => openEditEducation(edu)}
                          className="p-2 rounded-lg text-slate-500 hover:text-brand-indigo hover:bg-indigo-50 cursor-pointer"
                        >
                          <Pencil className="w-4 h-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteEducation(edu.edu_id)}
                          className="p-2 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 cursor-pointer"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-sm text-brand-muted">
                  No education entries yet. Click &ldquo;Add Education&rdquo; to add your degree.
                </p>
              )}
            </Card>
          )}

          {activeTab === "experience" && (
            <Card className="p-6 space-y-5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Briefcase className="w-5 h-5 text-brand-indigo" />
                  <h2 className="text-lg font-bold text-brand-slate">
                    Work Experience
                  </h2>
                </div>
                <Button size="sm" onClick={openAddExperience}>
                  <Plus className="w-4 h-4 mr-1" />
                  Add Experience
                </Button>
              </div>

              <div className="px-4 py-3.5 rounded-2xl border border-indigo-200/80 bg-indigo-50/70 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div className="flex items-start gap-2.5 min-w-0">
                  <Lightbulb className="w-4 h-4 text-brand-indigo shrink-0 mt-0.5" />
                  <div className="space-y-0.5">
                    <p className="text-xs font-bold text-brand-slate">
                      Mention your total Years of Experience for better job matching accuracy
                    </p>
                    <p className="text-xs text-slate-600">
                      Enter your total working experience (including full-time roles and internships) so Role Fit scores reflect your experience accurately. Currently saved: {profile?.yoe ?? 0} yrs.
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <input
                    type="number"
                    min="0"
                    max="40"
                    step="0.5"
                    aria-label="Years of working experience"
                    value={yoe}
                    onChange={(e) => setYoe(e.target.value)}
                    className="w-20 px-3 py-1.5 rounded-xl bg-white border border-indigo-200 text-sm text-brand-slate focus:outline-none focus:ring-2 focus:ring-brand-indigo/30 focus:border-brand-indigo"
                  />
                  <span className="text-xs font-medium text-brand-muted">yrs</span>
                  <Button
                    type="button"
                    size="sm"
                    loading={saving}
                    onClick={handleSaveExperienceYoe}
                  >
                    Save Years
                  </Button>
                </div>
              </div>

              {profile?.experience.length ? (
                <div className="space-y-4">
                  {profile.experience.map((exp) => (
                    <div
                      key={exp.exp_id}
                      className="p-4 rounded-2xl border border-slate-200 bg-slate-50/50 flex items-start justify-between gap-4"
                    >
                      <div>
                        <p className="text-xs text-slate-400 font-medium">
                          {exp.start_date || "Start"} ↔{" "}
                          {exp.is_current ? "Present" : exp.end_date || "End"}
                        </p>
                        <p className="text-sm font-bold text-brand-slate mt-0.5">
                          {exp.title} · {exp.company}
                        </p>
                        {exp.location && (
                          <p className="text-xs text-brand-muted">{exp.location}</p>
                        )}
                        {exp.bullets?.length > 0 && (
                          <ul className="list-disc pl-4 mt-2 space-y-1 text-xs text-slate-600">
                            {exp.bullets.map((b, idx) => (
                              <li key={idx}>{b}</li>
                            ))}
                          </ul>
                        )}
                      </div>
                      <div className="flex items-center gap-1 shrink-0">
                        <button
                          type="button"
                          onClick={() => openEditExperience(exp)}
                          className="p-2 rounded-lg text-slate-500 hover:text-brand-indigo hover:bg-indigo-50 cursor-pointer"
                        >
                          <Pencil className="w-4 h-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteExperience(exp.exp_id)}
                          className="p-2 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 cursor-pointer"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-sm text-brand-muted">
                  No work experience entries yet. Click &ldquo;Add Experience&rdquo; to add your roles.
                </p>
              )}
            </Card>
          )}

          {activeTab === "skills" && (
            <Card className="p-6 space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-bold text-brand-slate">Skills</h2>
                  <p className="text-xs text-brand-muted mt-0.5">
                    Add your technical and domain skills to improve job matching.
                  </p>
                </div>
                {skillsList.length > 0 && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    loading={saving}
                    onClick={handleRemoveAllSkills}
                    className="text-rose-600 border-rose-200 hover:bg-rose-50 hover:border-rose-300"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    Remove All Skills
                  </Button>
                )}
              </div>

              <div className="flex gap-2">
                <input
                  type="text"
                  value={skillInput}
                  onChange={(e) => setSkillInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      handleAddSkill(skillInput);
                    }
                  }}
                  placeholder="Type skills separated by commas (e.g. Python, React, SQL)"
                  className="flex-1 px-4 py-2.5 rounded-xl border border-slate-200 bg-slate-50/70 focus:bg-white text-sm focus:outline-none focus:ring-2 focus:ring-brand-indigo/30 focus:border-brand-indigo"
                />
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => handleAddSkill(skillInput)}
                >
                  Add
                </Button>
              </div>

              {skillsList.length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {skillsList.map((skill) => (
                    <span
                      key={skill}
                      className="inline-flex items-center gap-1.5 px-3 py-1 rounded-xl bg-indigo-50 border border-indigo-200 text-brand-indigo text-xs font-semibold"
                    >
                      {skill}
                      <button
                        type="button"
                        onClick={() =>
                          setSkillsList((prev) => prev.filter((s) => s !== skill))
                        }
                        className="cursor-pointer"
                      >
                        <X className="w-3 h-3" />
                      </button>
                    </span>
                  ))}
                </div>
              )}

              <div className="space-y-2 pt-2 border-t border-slate-100">
                <p className="text-xs font-semibold text-brand-muted">
                  Quick add popular skills:
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {SUGGESTED_SKILLS.filter(
                    (s) => !skillsList.some((x) => x.toLowerCase() === s.toLowerCase())
                  ).map((s) => (
                    <button
                      key={s}
                      type="button"
                      onClick={() => handleAddSkill(s)}
                      className="px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-indigo-50 text-xs text-slate-600 hover:text-brand-indigo font-medium cursor-pointer"
                    >
                      + {s}
                    </button>
                  ))}
                </div>
              </div>

              <div className="flex justify-end pt-2">
                <Button type="button" loading={saving} onClick={handleSaveSkills}>
                  Save Skills
                </Button>
              </div>
            </Card>
          )}

          {activeTab === "eeo" && (
            <Card className="p-6 space-y-5">
              <div>
                <h2 className="text-lg font-bold text-brand-slate">
                  Equal Employment
                </h2>
                <p className="text-xs text-brand-muted mt-0.5">
                  Optional self-identification &amp; work authorization preferences.
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-brand-slate block">
                    Work Authorization
                  </label>
                  <select
                    value={eeo.work_authorization}
                    onChange={(e) =>
                      setEeo({ ...eeo, work_authorization: e.target.value })
                    }
                    className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-sm"
                  >
                    <option value="Authorized to work in India">
                      Authorized to work in India
                    </option>
                    <option value="Requires sponsorship">
                      Requires sponsorship
                    </option>
                    <option value="Prefer not to say">Prefer not to say</option>
                  </select>
                </div>

                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-brand-slate block">
                    Gender
                  </label>
                  <select
                    value={eeo.gender}
                    onChange={(e) => setEeo({ ...eeo, gender: e.target.value })}
                    className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-sm"
                  >
                    <option value="Prefer not to say">Prefer not to say</option>
                    <option value="Female">Female</option>
                    <option value="Male">Male</option>
                    <option value="Non-binary">Non-binary</option>
                  </select>
                </div>

                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-brand-slate block">
                    Veteran Status
                  </label>
                  <select
                    value={eeo.veteran_status}
                    onChange={(e) =>
                      setEeo({ ...eeo, veteran_status: e.target.value })
                    }
                    className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-sm"
                  >
                    <option value="Prefer not to say">Prefer not to say</option>
                    <option value="I am not a veteran">I am not a veteran</option>
                    <option value="I am a veteran">I am a veteran</option>
                  </select>
                </div>

                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-brand-slate block">
                    Disability Status
                  </label>
                  <select
                    value={eeo.disability_status}
                    onChange={(e) =>
                      setEeo({ ...eeo, disability_status: e.target.value })
                    }
                    className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-sm"
                  >
                    <option value="Prefer not to say">Prefer not to say</option>
                    <option value="No, I do not have a disability">
                      No, I do not have a disability
                    </option>
                    <option value="Yes, I have a disability">
                      Yes, I have a disability
                    </option>
                  </select>
                </div>
              </div>

              <div className="rounded-2xl bg-slate-50 border border-slate-200 p-4">
                <label className="flex items-start gap-3 cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={employerDiscoverable}
                    onChange={(e) => setEmployerDiscoverable(e.target.checked)}
                    className="mt-0.5 h-4 w-4 rounded border-slate-300 text-brand-indigo focus:ring-brand-indigo cursor-pointer shrink-0"
                  />
                  <div>
                    <p className="text-xs font-bold text-brand-slate">
                      Employer Discoverability (Verified Employers Only)
                    </p>
                    <p className="text-[11px] text-brand-muted mt-0.5 leading-relaxed">
                      Allow verified employers to discover your searchable profile. Your contact information remains protected until authorized, and you can opt out at any time.
                    </p>
                  </div>
                </label>
              </div>

              <div className="flex justify-end pt-2">
                <Button type="button" loading={saving} onClick={handleSaveEeo}>
                  Save Preferences
                </Button>
              </div>
            </Card>
          )}
        </div>

        {/* Right Rail (1/3) */}
        <div className="space-y-4">
          <Card className="p-5 space-y-4 bg-white border border-slate-200/90">
            <div className="flex items-start gap-3">
              <div
                className={`w-8 h-8 rounded-full flex items-center justify-center shrink-0 ${
                  (profile?.completeness ?? 0) >= 100
                    ? "bg-emerald-50 text-emerald-600"
                    : "bg-indigo-50 text-brand-indigo"
                }`}
              >
                {(profile?.completeness ?? 0) >= 100 ? (
                  <CheckCircle2 className="w-4 h-4" />
                ) : (
                  <AlertCircle className="w-4 h-4" />
                )}
              </div>
              <div className="space-y-1">
                <p className="text-xs font-bold text-brand-slate">
                  Profile Strength: {profile?.completeness ?? 0}%
                </p>
                <p className="text-xs text-slate-600 leading-relaxed">
                  {(profile?.completeness ?? 0) >= 100
                    ? "Your profile is complete! Explore Jobs is tailored to your roles and background."
                    : "Complete your profile to boost job matching accuracy and personalize your Explore Jobs feed."}
                </p>
              </div>
            </div>

            <button
              type="button"
              onClick={handleCompleteProfileClick}
              className="w-full py-2.5 rounded-xl bg-brand-indigo text-white text-xs font-bold hover:bg-indigo-700 transition cursor-pointer shadow-xs"
            >
              {(profile?.completeness ?? 0) >= 100
                ? "Update Job Preferences"
                : "Complete Profile"}
            </button>
          </Card>
        </div>
      </div>

      {/* Personal Edit Modal */}
      {editingPersonal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4">
          <form
            onSubmit={handleSavePersonal}
            className="bg-white rounded-3xl shadow-2xl max-w-lg w-full p-6 space-y-4 border border-slate-200"
          >
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="text-base font-bold text-brand-slate">
                Edit Personal Information
              </h3>
              <button
                type="button"
                onClick={() => setEditingPersonal(false)}
                className="text-slate-400 hover:text-slate-600 cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="space-y-3">
              <div>
                <label className="text-xs font-bold text-brand-slate block mb-1">
                  Full Name
                </label>
                <input
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="e.g. Sanjana Kanaki"
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm"
                />
              </div>
              <div>
                <label className="text-xs font-bold text-brand-slate block mb-1">
                  Headline
                </label>
                <input
                  type="text"
                  value={headline}
                  onChange={(e) => setHeadline(e.target.value)}
                  placeholder="e.g. Full-Stack Software Engineer"
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm"
                />
              </div>
              <div>
                <label className="text-xs font-bold text-brand-slate block mb-1">
                  Phone Number
                </label>
                <div className="grid grid-cols-1 sm:grid-cols-12 gap-2">
                  <select
                    aria-label="Country code"
                    value={countryIso}
                    onChange={(e) => {
                      setCountryIso(e.target.value);
                      if (phoneError) setPhoneError("");
                    }}
                    className="sm:col-span-5 w-full px-3 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-brand-indigo/30 focus:border-brand-indigo"
                  >
                    {COUNTRY_CODES.map((c) => (
                      <option key={c.iso} value={c.iso}>
                        {c.name} ({c.dialCode})
                      </option>
                    ))}
                  </select>
                  <input
                    type="tel"
                    inputMode="numeric"
                    maxLength={10}
                    value={phone}
                    onChange={(e) => {
                      setPhone(sanitizePhoneDigits(e.target.value));
                      if (phoneError) setPhoneError("");
                    }}
                    placeholder="e.g. 9876543210"
                    className={`sm:col-span-7 w-full px-3.5 py-2.5 rounded-xl border text-sm ${
                      phoneError ? "border-rose-400 focus:outline-rose-500" : "border-slate-200"
                    }`}
                  />
                </div>
                {phoneError ? (
                  <p className="text-[11px] font-medium text-rose-600 mt-1">
                    {phoneError}
                  </p>
                ) : (
                  <p className="text-[11px] text-brand-muted mt-1">
                    Select country code and enter 10-digit mobile number (numbers only)
                  </p>
                )}
              </div>
              <div>
                <label className="text-xs font-bold text-brand-slate block mb-1">
                  LinkedIn URL
                </label>
                <input
                  type="url"
                  value={linkedinUrl}
                  onChange={(e) => setLinkedinUrl(e.target.value)}
                  placeholder="https://www.linkedin.com/in/..."
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm"
                />
              </div>
              <div>
                <label className="text-xs font-bold text-brand-slate block mb-1">
                  Bio / Summary
                </label>
                <textarea
                  rows={3}
                  value={bio}
                  onChange={(e) => setBio(e.target.value)}
                  placeholder="Brief summary of your background and career goals"
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm"
                />
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <Button
                type="button"
                variant="secondary"
                onClick={() => setEditingPersonal(false)}
              >
                Cancel
              </Button>
              <Button type="submit" loading={saving}>
                Save
              </Button>
            </div>
          </form>
        </div>
      )}

      {/* Role Picker Modal for Job Preferences */}
      {showRoleModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl shadow-2xl max-w-2xl w-full max-h-[82vh] flex flex-col border border-slate-200">
            <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
              <h3 className="text-lg font-bold text-brand-slate">Job Function</h3>
              <button
                type="button"
                onClick={() => setShowRoleModal(false)}
                className="text-slate-400 hover:text-slate-600 cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-5 overflow-y-auto space-y-4">
              <div className="flex gap-2">
                <input
                  type="text"
                  value={roleSearch}
                  onChange={(e) => setRoleSearch(e.target.value)}
                  placeholder="Search roles or type a custom role..."
                  className="flex-1 px-4 py-2.5 rounded-xl border border-slate-200 bg-slate-50 text-sm focus:outline-none focus:ring-2 focus:ring-brand-indigo/30 focus:border-brand-indigo"
                />
                {roleSearch.trim() &&
                  !selectedRoles.some(
                    (r) => r.toLowerCase() === roleSearch.trim().toLowerCase()
                  ) && (
                    <button
                      type="button"
                      onClick={() => {
                        toggleRole(roleSearch.trim());
                        setRoleSearch("");
                      }}
                      className="px-3.5 py-2.5 rounded-xl bg-indigo-50 border border-indigo-200 text-brand-indigo text-xs font-semibold hover:bg-indigo-100 whitespace-nowrap cursor-pointer"
                    >
                      + Add &ldquo;{roleSearch.trim()}&rdquo;
                    </button>
                  )}
              </div>

              {JOB_FUNCTION_GROUPS.map((group) => {
                const isOpen =
                  openGroup === group.category || roleSearch.trim().length > 0;
                return (
                  <div
                    key={group.category}
                    className="rounded-2xl border border-slate-200 overflow-hidden"
                  >
                    <button
                      type="button"
                      onClick={() => setOpenGroup(isOpen ? "" : group.category)}
                      className="w-full px-4 py-3 bg-white flex items-center justify-between text-sm font-bold text-brand-slate hover:bg-slate-50 cursor-pointer"
                    >
                      <span>{group.category}</span>
                      {isOpen ? (
                        <ChevronUp className="w-4 h-4 text-slate-400" />
                      ) : (
                        <ChevronDown className="w-4 h-4 text-slate-400" />
                      )}
                    </button>

                    {isOpen && (
                      <div className="px-4 pb-4 space-y-3 border-t border-slate-100 pt-3">
                        {group.subgroups.map((sg) => {
                          const filtered = sg.roles.filter((r) =>
                            r.toLowerCase().includes(roleSearch.toLowerCase())
                          );
                          if (filtered.length === 0) return null;
                          return (
                            <div key={sg.title} className="space-y-2">
                              <p className="text-xs font-semibold text-brand-slate">
                                {sg.title}
                              </p>
                              <div className="flex flex-wrap gap-2">
                                {filtered.map((role) => {
                                  const active = selectedRoles.includes(role);
                                  return (
                                    <button
                                      key={role}
                                      type="button"
                                      onClick={() => toggleRole(role)}
                                      className={`px-3 py-1.5 rounded-xl text-xs font-medium border transition cursor-pointer ${
                                        active
                                          ? "bg-indigo-50 border-brand-indigo text-brand-indigo font-semibold"
                                          : "bg-slate-50 border-slate-200 text-slate-600 hover:bg-slate-100"
                                      }`}
                                    >
                                      {role}
                                    </button>
                                  );
                                })}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            <div className="px-6 py-4 border-t border-slate-100 flex items-center justify-between">
              <span className="text-xs text-brand-muted">
                <strong>{selectedRoles.length}</strong> role(s) selected
              </span>
              <button
                type="button"
                onClick={() => setShowRoleModal(false)}
                className="px-5 py-2 rounded-xl bg-brand-indigo text-white text-sm font-semibold hover:bg-indigo-700 cursor-pointer"
              >
                Done
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Education Modal */}
      {showEduModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4">
          <form
            onSubmit={handleSaveEducation}
            className="bg-white rounded-3xl shadow-2xl max-w-lg w-full p-6 space-y-4 border border-slate-200"
          >
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="text-base font-bold text-brand-slate">
                {editingEduId ? "Edit Education" : "Add Education"}
              </h3>
              <button
                type="button"
                onClick={() => setShowEduModal(false)}
                className="text-slate-400 hover:text-slate-600 cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="space-y-3">
              <div>
                <label className="text-xs font-bold text-brand-slate block mb-1">
                  Institution *
                </label>
                <input
                  type="text"
                  required
                  value={eduForm.institution}
                  onChange={(e) =>
                    setEduForm({ ...eduForm, institution: e.target.value })
                  }
                  placeholder="e.g. Walchand Institute of Technology, Solapur"
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm"
                />
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-bold text-brand-slate block mb-1">
                    Degree
                  </label>
                  <input
                    type="text"
                    value={eduForm.degree}
                    onChange={(e) =>
                      setEduForm({ ...eduForm, degree: e.target.value })
                    }
                    placeholder="e.g. B.Tech"
                    className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm"
                  />
                </div>
                <div>
                  <label className="text-xs font-bold text-brand-slate block mb-1">
                    Field of Study
                  </label>
                  <input
                    type="text"
                    value={eduForm.field_of_study}
                    onChange={(e) =>
                      setEduForm({ ...eduForm, field_of_study: e.target.value })
                    }
                    placeholder="e.g. Computer Science"
                    className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm"
                  />
                </div>
              </div>
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="text-xs font-bold text-brand-slate block mb-1">
                    Start (YYYY-MM)
                  </label>
                  <input
                    type="text"
                    value={eduForm.start_date}
                    onChange={(e) =>
                      setEduForm({ ...eduForm, start_date: e.target.value })
                    }
                    placeholder="2021-08"
                    className="w-full px-3 py-2.5 rounded-xl border border-slate-200 text-sm"
                  />
                </div>
                <div>
                  <label className="text-xs font-bold text-brand-slate block mb-1">
                    End (YYYY-MM)
                  </label>
                  <input
                    type="text"
                    value={eduForm.end_date}
                    onChange={(e) =>
                      setEduForm({ ...eduForm, end_date: e.target.value })
                    }
                    placeholder="2025-05"
                    className="w-full px-3 py-2.5 rounded-xl border border-slate-200 text-sm"
                  />
                </div>
                <div>
                  <label className="text-xs font-bold text-brand-slate block mb-1">
                    CGPA
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    max="10"
                    value={eduForm.gpa}
                    onChange={(e) =>
                      setEduForm({ ...eduForm, gpa: e.target.value })
                    }
                    placeholder="9.5"
                    className="w-full px-3 py-2.5 rounded-xl border border-slate-200 text-sm"
                  />
                </div>
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <Button
                type="button"
                variant="secondary"
                onClick={() => setShowEduModal(false)}
              >
                Cancel
              </Button>
              <Button type="submit" loading={saving}>
                Save
              </Button>
            </div>
          </form>
        </div>
      )}

      {/* Experience Modal */}
      {showExpModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4">
          <form
            onSubmit={handleSaveExperience}
            className="bg-white rounded-3xl shadow-2xl max-w-lg w-full p-6 space-y-4 border border-slate-200"
          >
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="text-base font-bold text-brand-slate">
                {editingExpId ? "Edit Work Experience" : "Add Work Experience"}
              </h3>
              <button
                type="button"
                onClick={() => setShowExpModal(false)}
                className="text-slate-400 hover:text-slate-600 cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="space-y-3">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-bold text-brand-slate block mb-1">
                    Job Title *
                  </label>
                  <input
                    type="text"
                    required
                    value={expForm.title}
                    onChange={(e) =>
                      setExpForm({ ...expForm, title: e.target.value })
                    }
                    placeholder="e.g. Software Engineer Intern"
                    className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm"
                  />
                </div>
                <div>
                  <label className="text-xs font-bold text-brand-slate block mb-1">
                    Company *
                  </label>
                  <input
                    type="text"
                    required
                    value={expForm.company}
                    onChange={(e) =>
                      setExpForm({ ...expForm, company: e.target.value })
                    }
                    placeholder="e.g. Razorpay"
                    className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm"
                  />
                </div>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="text-xs font-bold text-brand-slate block mb-1">
                    Location
                  </label>
                  <input
                    type="text"
                    value={expForm.location}
                    onChange={(e) =>
                      setExpForm({ ...expForm, location: e.target.value })
                    }
                    placeholder="Bengaluru, India"
                    className="w-full px-3 py-2.5 rounded-xl border border-slate-200 text-sm"
                  />
                </div>
                <div>
                  <label className="text-xs font-bold text-brand-slate block mb-1">
                    Start (YYYY-MM)
                  </label>
                  <input
                    type="text"
                    value={expForm.start_date}
                    onChange={(e) =>
                      setExpForm({ ...expForm, start_date: e.target.value })
                    }
                    placeholder="2025-01"
                    className="w-full px-3 py-2.5 rounded-xl border border-slate-200 text-sm"
                  />
                </div>
                <div>
                  <label className="text-xs font-bold text-brand-slate block mb-1">
                    End (YYYY-MM)
                  </label>
                  <input
                    type="text"
                    disabled={expForm.is_current}
                    value={expForm.end_date}
                    onChange={(e) =>
                      setExpForm({ ...expForm, end_date: e.target.value })
                    }
                    placeholder="2025-04"
                    className="w-full px-3 py-2.5 rounded-xl border border-slate-200 text-sm disabled:opacity-50"
                  />
                </div>
              </div>
              <label className="inline-flex items-center gap-2 text-xs font-semibold text-brand-slate cursor-pointer">
                <input
                  type="checkbox"
                  checked={expForm.is_current}
                  onChange={(e) =>
                    setExpForm({ ...expForm, is_current: e.target.checked })
                  }
                />
                I currently work here
              </label>
              <div>
                <label className="text-xs font-bold text-brand-slate block mb-1">
                  Key Highlights (one per line)
                </label>
                <textarea
                  rows={3}
                  value={expForm.bulletsText}
                  onChange={(e) =>
                    setExpForm({ ...expForm, bulletsText: e.target.value })
                  }
                  placeholder="Built REST APIs in FastAPI&#10;Improved query latency by 40%"
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm"
                />
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <Button
                type="button"
                variant="secondary"
                onClick={() => setShowExpModal(false)}
              >
                Cancel
              </Button>
              <Button type="submit" loading={saving}>
                Save
              </Button>
            </div>
          </form>
        </div>
      )}

      {/* Autofill Replace Confirmation Modal */}
      {showAutofillConfirm && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-md p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-extrabold text-brand-slate">
                Replace Existing Profile?
              </h3>
              <button
                type="button"
                onClick={() => setShowAutofillConfirm(false)}
                className="text-brand-muted hover:text-brand-slate"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <p className="text-sm text-brand-muted leading-relaxed">
              Your profile already has saved details. Do you want to replace your
              complete profile from the start according to the new resume?
            </p>
            <div className="flex justify-end gap-2 pt-2">
              <Button
                type="button"
                variant="secondary"
                onClick={() => setShowAutofillConfirm(false)}
              >
                Cancel
              </Button>
              <Button
                type="button"
                onClick={() => {
                  setReplaceOnAutofill(true);
                  setShowAutofillConfirm(false);
                  autofillInputRef.current?.click();
                }}
              >
                Yes, Replace &amp; Autofill
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
