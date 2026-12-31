"use client";

import { useState } from "react";
import {
  CHART_COLORS, ChartEmpty, ChartFrame, LegendItem, formatValue, type ChartProps,
} from "./ChartParts";

export function DonutChart({ title, description, data = [], variant = "default" }: ChartProps & {
  variant?: "default" | "neon";
}) {
  const [activeIndex, setActiveIndex] = useState<number | null>(null);
  const slices = data.filter((item) => Number.isFinite(item.value) && item.value > 0);
  const total = slices.reduce((sum, item) => sum + item.value, 0);
  const radius = 80;
  const circumference = 2 * Math.PI * radius;
  let offset = 0;
  const active = activeIndex === null ? undefined : slices[activeIndex];
  const neon = variant === "neon";

  return (
    <ChartFrame title={title} description={description} className={neon ? "neon-donut-chart" : ""}
      legend={total > 0 ? slices.map((slice, index) => (
        <LegendItem key={index} label={`${slice.label} · ${formatValue(slice.value)}`}
          color={slice.color ?? CHART_COLORS[index % CHART_COLORS.length] ?? CHART_COLORS[0]} />
      )) : undefined}>
      {total === 0 ? <ChartEmpty /> : (
        <div className="relative">
        <svg viewBox="0 0 240 240" className="mx-auto block h-auto w-full max-w-64" role="img" aria-label={title}>
          <title>{title}</title>
          <circle cx="120" cy="120" r={radius} fill="none" stroke="var(--border)" strokeWidth="26" />
          {slices.map((slice, index) => {
            const length = (slice.value / total) * circumference;
            const start = offset;
            offset += length;
            return (
              <circle key={index} cx="120" cy="120" r={radius} fill="none"
                stroke={slice.color ?? CHART_COLORS[index % CHART_COLORS.length]} strokeWidth="26"
                className={neon ? "neon-donut-segment" : undefined}
                style={neon ? { color: slice.color ?? CHART_COLORS[index % CHART_COLORS.length] } : undefined}
                onMouseEnter={neon ? () => setActiveIndex(index) : undefined}
                onMouseLeave={neon ? () => setActiveIndex(null) : undefined}
                onFocus={neon ? () => setActiveIndex(index) : undefined}
                onBlur={neon ? () => setActiveIndex(null) : undefined}
                aria-label={`${slice.label}: ${formatValue(slice.value)}`}
                strokeDasharray={`${length} ${circumference - length}`}
                strokeDashoffset={-start} transform="rotate(-90 120 120)" tabIndex={0}>
                {!neon && <title>{`${slice.label}: ${formatValue(slice.value)}`}</title>}
              </circle>
            );
          })}
          <text x="120" y="119" textAnchor="middle" fill="var(--text-primary)" fontSize="24" fontWeight="600">
            {formatValue(total)}
          </text>
          <text x="120" y="139" textAnchor="middle" fill="var(--text-muted)" fontSize="12">Total</text>
        </svg>
        {neon && active && activeIndex !== null && (
          <div role="tooltip" className="neon-donut-tooltip"
            style={{ borderColor: active.color ?? CHART_COLORS[activeIndex % CHART_COLORS.length],
              color: active.color ?? CHART_COLORS[activeIndex % CHART_COLORS.length] }}>
            {active.label} · {formatValue(active.value)}
          </div>
        )}
        </div>
      )}
    </ChartFrame>
  );
}
