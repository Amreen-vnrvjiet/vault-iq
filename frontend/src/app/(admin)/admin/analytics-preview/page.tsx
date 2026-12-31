import { AreaChart } from "@/components/charts/AreaChart";
import { BarChart } from "@/components/charts/BarChart";
import { DonutChart } from "@/components/charts/DonutChart";
import { LineChart } from "@/components/charts/LineChart";
import type { ChartDatum } from "@/components/charts/ChartParts";

const monthlyProjects: ChartDatum[] = [
  { label: "Jan", value: 18 },
  { label: "Feb", value: 24 },
  { label: "Mar", value: 21 },
  { label: "Apr", value: 32 },
  { label: "May", value: 29 },
  { label: "Jun", value: 38 },
];

const formatMix: ChartDatum[] = [
  { label: "Text", value: 42 },
  { label: "Images", value: 28 },
  { label: "Sheets", value: 18 },
  { label: "Other", value: 12 },
];

const workspaceComparison: ChartDatum[] = [
  { label: "Design", value: 34 },
  { label: "Research", value: 23 },
  { label: "Planning", value: 29 },
  { label: "Operations", value: 19 },
];

const weeklySessions: ChartDatum[] = [
  { label: "Mon", value: 12 },
  { label: "Tue", value: 18 },
  { label: "Wed", value: 15 },
  { label: "Thu", value: 24 },
  { label: "Fri", value: 21 },
  { label: "Sat", value: 14 },
  { label: "Sun", value: 10 },
];

const plannedProjects: ChartDatum[] = [
  { label: "Jan", value: 22 },
  { label: "Feb", value: 23 },
  { label: "Mar", value: 26 },
  { label: "Apr", value: 28 },
  { label: "May", value: 34 },
  { label: "Jun", value: 36 },
];

const remoteSessions: ChartDatum[] = [
  { label: "Mon", value: 7 },
  { label: "Tue", value: 10 },
  { label: "Wed", value: 8 },
  { label: "Thu", value: 13 },
  { label: "Fri", value: 12 },
  { label: "Sat", value: 6 },
  { label: "Sun", value: 5 },
];

export default function AnalyticsPreviewPage() {
  return (
    <div className="space-y-6">
      <header className="overflow-hidden rounded-3xl border border-[var(--border-strong)] bg-[var(--surface)] p-6 shadow-[var(--shadow-md)] sm:p-8"
        style={{ backgroundImage: "radial-gradient(ellipse at 95% 0%, rgb(36 184 205 / 0.16), transparent 55%)" }}>
        <p className="inline-flex rounded-full border border-[var(--accent-border)] bg-[var(--accent-soft)] px-3 py-1 text-xs font-semibold text-[var(--accent)]">
          UI Preview · Illustrative Data
        </p>
        <h1 className="mt-4 text-2xl font-semibold tracking-tight text-[var(--text-primary)] sm:text-4xl">
          Chart Gallery
        </h1>
        <p className="mt-2 max-w-2xl text-sm text-[var(--text-secondary)] sm:text-base">
          Explore the reusable chart styles with illustrative datasets. This preview uses no live data.
        </p>
      </header>

      <div className="grid min-w-0 gap-6 xl:grid-cols-2">
        <LineChart title="Monthly Projects" description="Illustrative completed and planned counts."
          series={[{ name: "Completed", data: monthlyProjects }, { name: "Planned", data: plannedProjects }]} />
        <DonutChart title="Format Mix" description="Illustrative category proportions." data={formatMix} />
        <BarChart title="Workspace Comparison" description="Illustrative counts by workspace."
          seriesName="Items" data={workspaceComparison} />
        <AreaChart title="Weekly Sessions" description="Illustrative daily trends."
          series={[{ name: "Sessions", data: weeklySessions }, { name: "Remote", data: remoteSessions }]} />
      </div>
    </div>
  );
}
