"use client";

import { CartesianChart, type ChartProps } from "./ChartParts";

export function LineChart(props: ChartProps) {
  return <CartesianChart {...props} kind="line" />;
}
