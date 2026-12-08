import React, { Suspense } from "react";
import { TwoPanelEditor } from "@/components/modules/customizer/TwoPanelEditor";
import { Skeleton } from "@/components/ui/Feedback";

export default function CustomizerPage() {
  return (
    <Suspense
      fallback={
        <div className="space-y-5">
          <Skeleton className="h-14 w-full rounded-2xl" />
          <Skeleton className="h-96 w-full rounded-2xl" />
        </div>
      }
    >
      <TwoPanelEditor />
    </Suspense>
  );
}
