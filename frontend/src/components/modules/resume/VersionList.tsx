"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Download, FileText } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { EmptyState, Skeleton } from "@/components/ui/Feedback";
import {
  downloadTailoredVersion,
  isPaymentRequiredError,
} from "@/lib/resume-api";
import type { TailoredVersion } from "@/types/resume";

interface VersionListProps {
  versions: TailoredVersion[];
  loading: boolean;
  error?: string | null;
}

export function VersionList({ versions, loading, error }: VersionListProps) {
  const [downloadingKey, setDownloadingKey] = useState<string | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [downloadIs402, setDownloadIs402] = useState(false);

  const handleDownload = async (
    versionId: string,
    format: "docx" | "pdf"
  ) => {
    const key = `${versionId}-${format}`;
    setDownloadingKey(key);
    setDownloadError(null);
    setDownloadIs402(false);

    try {
      const blob = await downloadTailoredVersion(versionId, format);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `job360_tailored_${versionId.slice(0, 8)}.${format}`;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      if (isPaymentRequiredError(err)) {
        setDownloadIs402(true);
      } else {
        setDownloadError(`Failed to download ${format.toUpperCase()} file.`);
      }
    } finally {
      setDownloadingKey(null);
    }
  };

  if (loading) {
    return <Skeleton className="h-32 rounded-2xl" />;
  }

  if (error) {
    return (
      <div className="p-4 rounded-2xl bg-rose-50 border border-rose-200 text-rose-700 text-xs font-medium">
        {error}
      </div>
    );
  }

  return (
    <Card className="p-5 space-y-4">
      <div className="flex items-center justify-between border-b border-slate-100 pb-3">
        <h3 className="text-sm font-bold text-brand-slate">
          Saved Tailored Versions ({versions.length})
        </h3>
      </div>

      {downloadIs402 && (
        <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-xs font-medium flex items-center justify-between gap-2">
          <span>Credits required to download this version.</span>
          <Link
            href="/billing"
            className="font-bold text-brand-indigo underline underline-offset-2"
          >
            Go to Billing
          </Link>
        </div>
      )}

      {downloadError && (
        <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs font-medium">
          {downloadError}
        </div>
      )}

      {versions.length === 0 ? (
        <EmptyState
          icon={<FileText className="w-5 h-5" />}
          title="No saved versions for this job yet"
          description="Review suggestions above and click Save Tailored Version to export DOCX or PDF."
          className="py-8"
        />
      ) : (
        <div className="space-y-2.5">
          {versions.map((ver) => (
            <div
              key={ver.id}
              className="flex flex-wrap items-center justify-between gap-3 p-3.5 rounded-xl border border-slate-200/80 bg-slate-50/50"
            >
              <div className="min-w-0">
                <p className="text-xs font-bold text-brand-slate truncate">
                  {ver.job_title || "Tailored Resume"}
                </p>
                <p className="text-[11px] text-brand-muted mt-0.5 tabular-nums">
                  Saved {new Date(ver.created_at).toLocaleString()} &bull;{" "}
                  {ver.confirmed_skills.length} confirmed skills
                </p>
              </div>
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  loading={downloadingKey === `${ver.id}-docx`}
                  onClick={() => handleDownload(ver.id, "docx")}
                >
                  <Download
                    className={`w-3.5 h-3.5 ${
                      downloadingKey === `${ver.id}-docx` ? "hidden" : ""
                    }`}
                  />
                  Download DOCX
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  loading={downloadingKey === `${ver.id}-pdf`}
                  onClick={() => handleDownload(ver.id, "pdf")}
                >
                  <Download
                    className={`w-3.5 h-3.5 ${
                      downloadingKey === `${ver.id}-pdf` ? "hidden" : ""
                    }`}
                  />
                  Download PDF
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}
