// Chart helpers (Recharts). Thin marks, rounded data-ends, recessive grid, tooltips on hover.
/* eslint-disable @typescript-eslint/no-explicit-any -- chart payloads are untyped JSON from the API */
import { Bar, BarChart, CartesianGrid, Cell, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { PLATFORM_COLOR, PLATFORM_LABEL } from "./format";

export const SERIES = ["var(--viz-series)", "var(--viz-series-2)", "var(--viz-series-3)"];

export function HBars({ data, xKey, bars, height, fmt = (v: number) => String(v), colors }: {
  data: any[]; xKey: string; bars: { key: string; name: string; color?: string }[]; height?: number; fmt?: (v: number) => string; colors?: string[];
}) {
  const h = height ?? Math.max(180, data.length * (bars.length > 1 ? 40 : 28) + 40);
  return (
    <div className="viz-root" style={{ height: h }} role="img" aria-label={`Bar chart of ${bars.map((b) => b.name).join(", ")} by ${xKey}`}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} layout="vertical" margin={{ left: 8, right: 24, top: 4, bottom: 4 }} barCategoryGap={6}>
          <CartesianGrid horizontal={false} />
          <XAxis type="number" tickFormatter={fmt} axisLine={false} tickLine={false} />
          <YAxis type="category" dataKey={xKey} width={130} axisLine={false} tickLine={false} tick={{ fontSize: 12 }} />
          <Tooltip formatter={(v: any) => fmt(Number(v))} cursor={{ fill: "var(--paper)" }} contentStyle={{ borderRadius: 6, border: "1px solid var(--line)", fontSize: 12 }} />
          {bars.length > 1 && <Legend />}
          {bars.map((b, i) => (
            <Bar key={b.key} dataKey={b.key} name={b.name} fill={b.color ?? SERIES[i]} radius={[0, 4, 4, 0]} maxBarSize={18}>
              {colors && bars.length === 1 && data.map((_, j) => <Cell key={j} fill={colors[j % colors.length]} />)}
            </Bar>
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function PlatformPicker({ value, onChange, withCombined = true }: { value: string; onChange: (v: string) => void; withCombined?: boolean }) {
  const opts = [...(withCombined ? ["combined"] : []), "instagram", "facebook", "youtube"];
  return (
    <div className="inline-flex rounded-md border border-line p-0.5" role="group" aria-label="Platform view">
      {opts.map((o) => (
        <button key={o} aria-pressed={value === o} onClick={() => onChange(o)}
          className={`min-h-8 rounded px-3 text-xs font-medium ${value === o ? "bg-primary text-white" : "text-ink-soft hover:text-ink"}`}>
          {o === "combined" ? "Combined" : PLATFORM_LABEL[o]}
        </button>
      ))}
    </div>
  );
}

export { PLATFORM_COLOR };
