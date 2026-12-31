"use client";

import { CartesianChart, type ChartProps } from "./ChartParts";

export function BarChart(props: ChartProps) {
  return <CartesianChart {...props} kind="bar" />;
}
