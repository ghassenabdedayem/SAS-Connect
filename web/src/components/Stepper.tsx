import { useTranslation } from "react-i18next";

import type { Schemas } from "@sas-connect/api-client";

import { formatDateTime } from "../lib/dates";

type StepView = Schemas["StepView"];

const tone: Record<StepView["state"], string> = {
  DONE: "border-green-600 bg-green-600 text-white",
  CURRENT: "border-blue-700 bg-blue-700 text-white ring-4 ring-blue-200",
  UPCOMING: "border-slate-300 bg-white text-slate-500",
  NOT_APPLICABLE: "border-dashed border-slate-300 bg-slate-100 text-slate-400",
};

export function Stepper({ steps }: { steps: StepView[] }) {
  const { t } = useTranslation();
  return (
    <ol className="space-y-2">
      {steps.map((step) => (
        <li key={step.step} className="flex items-center gap-3">
          <span
            className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full border-2 text-sm font-bold ${tone[step.state]}`}
            aria-label={t(`stepState.${step.state}`)}
          >
            {step.position}
          </span>
          <div className="min-w-0 flex-1">
            <div className={`font-medium ${step.state === "NOT_APPLICABLE" ? "text-slate-400 line-through" : ""}`}>
              {t(`status.${step.step}`)}
            </div>
            <div className="text-xs text-slate-500">
              {t(`stepState.${step.state}`)}
              {step.reached_at ? ` · ${formatDateTime(step.reached_at)}` : ""}
            </div>
          </div>
        </li>
      ))}
    </ol>
  );
}
