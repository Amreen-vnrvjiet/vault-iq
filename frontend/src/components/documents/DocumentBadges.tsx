"use client";

import { Lock, Shield, ShieldAlert, ShieldCheck, ShieldOff } from "lucide-react";
import { Badge, type BadgeTone } from "@/components/ui/primitives";
import type {
  AccessRequestStatus,
  AlertStatus,
  AuditOutcome,
  RiskLevel,
  SensitivityLevel,
} from "@/types";

export function SensitivityBadge({ level }: { level: SensitivityLevel }) {
  const config: Record<SensitivityLevel, { tone: BadgeTone; label: string }> = {
    public: { tone: "info", label: "Public" },
    internal: { tone: "neutral", label: "Internal" },
    confidential: { tone: "warning", label: "Confidential" },
    restricted: { tone: "danger", label: "Restricted" },
  };
  const item = config[level];
  return (
    <Badge tone={item.tone}>
      <Lock className="h-3 w-3" aria-hidden="true" />
      {item.label}
    </Badge>
  );
}

export function RiskLevelBadge({ level }: { level: RiskLevel }) {
  const config: Record<RiskLevel, { tone: BadgeTone; label: string; icon: React.ReactNode }> = {
    low: { tone: "success", label: "Low Risk", icon: <ShieldCheck className="h-3 w-3" /> },
    medium: { tone: "warning", label: "Medium Risk", icon: <Shield className="h-3 w-3" /> },
    high: { tone: "danger", label: "High Risk", icon: <ShieldAlert className="h-3 w-3" /> },
  };
  const item = config[level];
  return (
    <Badge tone={item.tone}>
      {item.icon}
      {item.label}
    </Badge>
  );
}

export function AlertStatusBadge({ status }: { status: AlertStatus }) {
  const tone: Record<AlertStatus, BadgeTone> = {
    open: "danger",
    investigating: "warning",
    resolved: "success",
  };
  return <Badge tone={tone[status]}>{status[0]?.toUpperCase()}{status.slice(1)}</Badge>;
}

export function RequestStatusBadge({ status }: { status: AccessRequestStatus }) {
  const tone: Record<AccessRequestStatus, BadgeTone> = {
    pending: "warning",
    approved: "success",
    rejected: "danger",
  };
  return <Badge tone={tone[status]}>{status[0]?.toUpperCase()}{status.slice(1)}</Badge>;
}

export function OutcomeBadge({ outcome }: { outcome: AuditOutcome | "allowed" | "denied" | "step_up" | "restricted" | "failed" }) {
  const map: Record<string, { tone: BadgeTone; label: string }> = {
    allowed: { tone: "success", label: "Allowed" },
    success: { tone: "success", label: "Success" },
    step_up: { tone: "warning", label: "Step-up" },
    restricted: { tone: "danger", label: "Restricted" },
    denied: { tone: "danger", label: "Denied" },
    failed: { tone: "danger", label: "Failed" },
  };
  const item = map[outcome] ?? { tone: "neutral" as BadgeTone, label: outcome };
  return (
    <Badge tone={item.tone}>
      {outcome === "denied" && <ShieldOff className="h-3 w-3" aria-hidden="true" />}
      {item.label}
    </Badge>
  );
}

export function EncryptionMetaChip({
  algorithm,
  keyVersion,
}: {
  algorithm: string;
  keyVersion: string;
}) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--bg-subtle)] px-2 py-1 font-mono text-[11px] text-[var(--text-secondary)]">
      <Lock className="h-3 w-3 text-[var(--accent)]" aria-hidden="true" />
      <span>{algorithm}</span>
      <span className="opacity-40">·</span>
      <span className="text-[var(--text-muted)]">{keyVersion}</span>
    </span>
  );
}

export function SimulatedBadge({ simulated }: { simulated?: boolean }) {
  if (!simulated) return null;
  return (
    <Badge tone="warning" className="text-[10px]">
      Simulated
    </Badge>
  );
}
