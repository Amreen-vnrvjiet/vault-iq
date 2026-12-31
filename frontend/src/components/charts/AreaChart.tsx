"use client";

import { CartesianChart, type ChartProps } from "./ChartParts";

export function AreaChart(props: ChartProps) {
  return <CartesianChart {...props} kind="area" />;
}
