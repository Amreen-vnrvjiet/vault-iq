"use client";

import type { ReactNode } from "react";

export interface ChartDatum {
  label: string;
  value: number;
  color?: string;
}

export interface ChartSeries {
  name: string;
  data: readonly ChartDatum[];
  color?: string;
}

export interface ChartProps {
  title: string;
  data?: readonly ChartDatum[];
  series?: readonly ChartSeries[];
  description?: string;
  seriesName?: string;
}

export const CHART_COLORS = ["#3B82F6", "#22C55E", "#F59E0B", "#EF4444", "#A855F7", "#14B8A6"] as const;
export const chartColor = (index: number) => CHART_COLORS[index % CHART_COLORS.length] ?? CHART_COLORS[0];
export const formatValue = (value: number) =>
  new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(value);

export function ChartFrame({
  title, description, children, legend, className = "",
}: {
  title: string;
  description?: string;
  children: ReactNode;
  legend?: ReactNode;
  className?: string;
}) {
  return (
    <section className={`min-w-0 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5 shadow-[var(--shadow-sm)] ${className}`}>
      <h2 className="text-base font-semibold tracking-tight text-[var(--text-primary)]">{title}</h2>
      {description && <p className="mt-1 text-xs text-[var(--text-muted)]">{description}</p>}
      <div className="mt-4">{children}</div>
      {legend && <div className="mt-4 flex flex-wrap gap-x-4 gap-y-2 text-xs text-[var(--text-secondary)]">{legend}</div>}
    </section>
  );
}

export function LegendItem({ label, color }: { label: string; color: string }) {
  return (
    <span className="inline-flex items-center gap-2">
      <span className="chart-legend-dot h-2.5 w-2.5 rounded-full" style={{ backgroundColor: color, color }} aria-hidden="true" />
      {label}
    </span>
  );
}

export function ChartEmpty() {
  return (
    <div className="flex min-h-40 items-center justify-center rounded-xl border border-dashed border-[var(--border)] text-sm text-[var(--text-muted)]">
      No data available
    </div>
  );
}

export function CartesianChart({
  title, description, seriesName = "Value", data = [], series, kind,
}: ChartProps & { kind: "line" | "bar" | "area" }) {
  const datasets = (series ?? [{ name: seriesName, data }]).map((item, index) => ({
    ...item,
    color: item.color ?? chartColor(index),
    data: item.data.filter((point) => Number.isFinite(point.value)),
  }));
  const labels = Array.from(new Set(datasets.flatMap((item) => item.data.map((point) => point.label))));
  const visible = datasets.filter((item) => item.data.length > 0);
  const values = visible.flatMap((item) => item.data.map((point) => point.value));
  const left = 64, right = 620, top = 16, bottom = 226;
  const low = Math.min(0, ...values);
  const high = Math.max(0, ...values);
  const range = high - low || 1;
  const y = (value: number) => bottom - ((value - low) / range) * (bottom - top);
  const step = (right - left) / Math.max(labels.length, 1);
  const x = (index: number) => kind === "bar"
    ? left + step * (index + 0.5)
    : labels.length === 1 ? (left + right) / 2 : left + index * (right - left) / (labels.length - 1);
  const labelStride = Math.max(1, Math.ceil(labels.length / 6));
  const categoryColor = (index: number) => visible[0]?.data.find((point) => point.label === labels[index])?.color ?? chartColor(index);
  const legend = kind === "bar" && visible.length === 1
    ? labels.map((label, index) => <LegendItem key={label} label={label} color={categoryColor(index)} />)
    : visible.map((item, index) => <LegendItem key={index} label={item.name} color={item.color} />);

  const plots = visible.map((item) => {
    const points = labels.map((label, index) => {
      const point = item.data.find((entry) => entry.label === label);
      return point ? { ...point, index, px: x(index), py: y(point.value) } : null;
    });
    const runs: Array<Array<NonNullable<(typeof points)[number]>>> = [];
    let run: Array<NonNullable<(typeof points)[number]>> = [];
    for (const point of points) {
      if (point) {
        run.push(point);
      } else if (run.length) {
        runs.push(run);
        run = [];
      }
    }
    if (run.length) runs.push(run);
    return { ...item, points, runs };
  });

  return (
    <ChartFrame title={title} description={description} legend={values.length ? legend : undefined}>
      {!values.length ? <ChartEmpty /> : (
        <svg viewBox="0 0 640 270" className="block h-auto w-full" role="img" aria-label={title}>
          <title>{title}</title>
          {Array.from({ length: 5 }, (_, index) => {
            const value = low + range * index / 4;
            return (
              <g key={index}>
                <line x1={left} x2={right} y1={y(value)} y2={y(value)} stroke="var(--border)" strokeDasharray="4 4" />
                <text x={left - 9} y={y(value) + 4} textAnchor="end" fill="var(--text-muted)" fontSize="11">
                  {formatValue(value)}
                </text>
              </g>
            );
          })}
          {kind === "area" && plots.flatMap((plot, index) => plot.runs.map((run, runIndex) => {
            const first = run[0];
            const last = run[run.length - 1];
            if (!first || !last || run.length < 2) return null;
            const path = run.map((point, i) => (i ? "L " : "M ") + point.px + " " + point.py).join(" ");
            return <path key={index + "-" + runIndex}
              d={path + " L " + last.px + " " + y(0) + " L " + first.px + " " + y(0) + " Z"}
              fill={plot.color} fillOpacity="0.16" />;
          }))}
          {kind !== "bar" && plots.flatMap((plot, index) => plot.runs.map((run, runIndex) => (
            <path key={index + "-" + runIndex}
              d={run.map((point, i) => (i ? "L " : "M ") + point.px + " " + point.py).join(" ")}
              fill="none" stroke={plot.color} strokeWidth="2.5" strokeLinejoin="round" />
          )))}
          {plots.map((plot, seriesIndex) => (
            <g key={seriesIndex}>
              {plot.points.map((point) => {
                if (!point) return null;
                const tooltip = point.label + " · " + plot.name + ": " + formatValue(point.value);
                if (kind === "bar") {
                  const width = step * 0.72 / visible.length;
                  const color = visible.length === 1 ? categoryColor(point.index) : plot.color;
                  return (
                    <rect key={point.index} x={x(point.index) - step * 0.36 + seriesIndex * width}
                      y={Math.min(point.py, y(0))} width={width * 0.9}
                      height={Math.abs(point.py - y(0))} rx="3" fill={color} tabIndex={0}>
                      <title>{tooltip}</title>
                    </rect>
                  );
                }
                return (
                  <circle key={point.index} cx={point.px} cy={point.py} r="4" fill={plot.color}
                    stroke="var(--surface)" strokeWidth="1.5" tabIndex={0}>
                    <title>{tooltip}</title>
                  </circle>
                );
              })}
            </g>
          ))}
          {labels.map((label, index) => index % labelStride === 0 && (
            <text key={label} x={x(index)} y={249} textAnchor="middle" fill="var(--text-muted)" fontSize="11">
              {label.length > 12 ? label.slice(0, 11) + "…" : label}
            </text>
          ))}
        </svg>
      )}
    </ChartFrame>
  );
}
