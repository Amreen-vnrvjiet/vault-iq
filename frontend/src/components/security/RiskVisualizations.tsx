"use client";

import { AlertTriangle, Info, ShieldAlert } from "lucide-react";
import { Badge } from "@/components/ui/primitives";
import { formatRiskScore } from "@/lib/formatters";
import type { RiskExplanationItem, RiskLevel } from "@/types";

/**
 * Lightweight SVG radial arc gauge for the 0–100 Risk Index.
 * Explicitly labeled as an uncalibrated Risk Index (never a probability %).
 */
export function RiskScoreGauge({
  score,
  level,
  simulated,
}: {
  score: number;
  level: RiskLevel;
  simulated?: boolean;
}) {
  const clamped = Math.max(0, Math.min(100, score));
  const formatted = formatRiskScore(clamped);
  const radius = 52;
  const circumference = Math.PI * radius;
  const dashOffset = circumference * (1 - clamped / 100);

  const strokeColor =
    level === "high"
      ? "var(--danger)"
      : level === "medium"
        ? "var(--warning)"
        : "var(--success)";

  return (
    <div className="flex flex-col items-center">
      <svg viewBox="0 0 140 86" className="h-28 w-44" role="img" aria-label={`Risk index ${formatted} out of 100`}>
        <path
          d="M 18 70 A 52 52 0 0 1 122 70"
          fill="none"
          stroke="var(--border)"
          strokeWidth="12"
          strokeLinecap="round"
        />
        <path
          d="M 18 70 A 52 52 0 0 1 122 70"
          fill="none"
          stroke={strokeColor}
          strokeWidth="12"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={dashOffset}
          style={{ transition: "stroke-dashoffset 0.4s ease" }}
        />
        <text
          x="70"
          y="58"
          textAnchor="middle"
          className="tabular-nums fill-[var(--text-primary)] text-xl font-semibold"
        >
          {formatted}
        </text>
        <text
          x="70"
          y="75"
          textAnchor="middle"
          className="fill-[var(--text-muted)] text-[10px]"
        >
          Risk Index (0–100)
        </text>
      </svg>
      <p className="mt-1 text-center text-[11px] text-[var(--text-muted)]">
        Uncalibrated index — not a probability
        {simulated ? " · simulated data" : ""}
      </p>
    </div>
  );
}

export function AnomalyScorePair({
  dailyScore,
  sessionScore,
}: {
  dailyScore: number | null;
  sessionScore: number | null;
}) {
  const rows = [
    { label: "Daily Model Anomaly Indicator", value: dailyScore },
    { label: "Session Model Anomaly Indicator", value: sessionScore },
  ];

  return (
    <div className="space-y-3">
      {rows.map((row) => {
        const pct = row.value !== null ? Math.max(0, Math.min(100, row.value * 100)) : 0;
        const barColor =
          pct >= 70 ? "var(--danger)" : pct >= 40 ? "var(--warning)" : "var(--success)";
        return (
          <div key={row.label}>
            <div className="mb-1 flex items-center justify-between text-xs">
              <span className="text-[var(--text-secondary)]">{row.label}</span>
              <span className="tabular-nums font-mono font-medium text-[var(--text-primary)]">
                {row.value !== null ? row.value.toFixed(2) : "N/A"}
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--bg-subtle)]">
              <div
                className="h-full rounded-full transition-all"
                style={{ width: `${pct}%`, backgroundColor: barColor }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function ExplanationBarList({
  items,
  methodNote,
  isModelBacked = false,
}: {
  items: RiskExplanationItem[];
  methodNote?: string;
  isModelBacked?: boolean;
}) {
  const maxAbs = Math.max(...items.map((i) => Math.abs(i.contribution)), 0.01);

  return (
    <div className="space-y-3">
      {items.length === 0 ? (
        <p className="text-xs text-[var(--text-muted)]">
          {isModelBacked
            ? "Model explanation unavailable for this assessment"
            : "No feature explanation available."}
        </p>
      ) : (
        items.map((item) => {
          const widthPct = Math.max(6, (Math.abs(item.contribution) / maxAbs) * 100);
          const increases = item.direction === "increases_anomaly";
          return (
            <div key={`${item.feature}-${item.direction}`} className="space-y-1">
              <div className="flex items-center justify-between gap-2 text-xs">
                <span className="font-mono text-[var(--text-primary)]">{item.feature}</span>
                <span
                  className="tabular-nums font-mono text-[11px]"
                  style={{ color: increases ? "var(--danger)" : "var(--success)" }}
                >
                  {increases ? "+" : "−"}
                  {Math.abs(item.contribution).toFixed(2)}{" "}
                  <span className="text-[var(--text-muted)] font-sans">
                    ({increases ? "increases" : "reduces"} anomaly)
                  </span>
                </span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--bg-subtle)]">
                <div
                  className="h-full rounded-full"
                  style={{
                    width: `${widthPct}%`,
                    backgroundColor: increases ? "var(--danger)" : "var(--success)",
                  }}
                />
              </div>
            </div>
          );
        })
      )}
      {methodNote && (
        <p className="flex items-center gap-1.5 pt-1 text-[11px] text-[var(--text-muted)]">
          <Info className="h-3 w-3 shrink-0" aria-hidden="true" />
          <span>{methodNote}</span>
        </p>
      )}
    </div>
  );
}

export function ReasonCodeList({ codes }: { codes: string[] }) {
  if (codes.length === 0) return <span className="text-xs text-[var(--text-muted)]">—</span>;
  return (
    <div className="flex flex-wrap gap-1.5">
      {codes.map((code) => (
        <Badge key={code} tone="neutral" className="font-mono text-[10px]">
          {code}
        </Badge>
      ))}
    </div>
  );
}

export function AdvisoryOnlyNotice() {
  return (
    <div className="flex items-start gap-2.5 rounded-lg border border-[var(--info-border)] bg-[var(--info-soft)] px-3.5 py-2.5 text-xs text-[var(--info)]">
      <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <p>
        <strong>Advisory ML output only:</strong> Risk recommendations cannot grant access or override explicit policy denials. Final enforcement is performed solely by the Main Backend.
      </p>
    </div>
  );
}

export function ServiceHealthPill({
  label,
  status,
  detail,
}: {
  label: string;
  status: "ok" | "degraded" | "unavailable";
  detail?: string;
}) {
  const dotColor =
    status === "ok"
      ? "bg-[var(--success)]"
      : status === "degraded"
        ? "bg-[var(--warning)]"
        : "bg-[var(--danger)]";

  return (
    <div className="flex items-center justify-between gap-3 rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] px-3 py-2 text-xs">
      <div className="flex items-center gap-2">
        <span className={`h-2 w-2 rounded-full ${dotColor}`} aria-hidden="true" />
        <span className="font-medium text-[var(--text-primary)]">{label}</span>
      </div>
      <div className="flex items-center gap-1.5 text-[11px] text-[var(--text-muted)]">
        {detail && <span className="font-mono">{detail}</span>}
        <span className="capitalize">{status}</span>
        {status !== "ok" && <AlertTriangle className="h-3 w-3 text-[var(--warning)]" aria-hidden="true" />}
      </div>
    </div>
  );
}
