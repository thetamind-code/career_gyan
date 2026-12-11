/* eslint-disable @typescript-eslint/no-explicit-any -- API payloads are untyped JSON */
import { CartesianGrid, Legend, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts";
import { compact, pct, PLATFORMS, PLATFORM_COLOR, PLATFORM_LABEL } from "../../lib/format";
import { Async, useApi } from "../../lib/Query";
import { Card, DataTable, Empty, PageTitle, PlatformBadge, ViewsNote } from "../../lib/ui";

export default function Engagement() {
  const d = useApi<any>("/api/analysis/engagement");
  return (
    <div className="space-y-5">
      <PageTitle title="Engagement" sub="Like rate = likes ÷ views, comment rate = comments ÷ views. Items with hidden likes are excluded from like-rate statistics, never counted as zero." />
      <Async q={d}>{(r) => {
        const keys = ["all", ...PLATFORMS].filter((k) => r.distribution[k]);
        if (!keys.length) return <Empty title="No engagement data in view" hint="Relax the filters or upload data." />;
        const rows = keys.flatMap((k) => (["like_rate", "comment_rate"] as const).map((m) => ({ key: k, metric: m, ...r.distribution[k][m] })));
        return (<div className="space-y-5">
          <ViewsNote />
          <Card title="Distribution (percentiles)" pad={false}><DataTable data={rows} columns={[
            { header: "Scope", cell: ({ row }: any) => row.original.key === "all" ? "All platforms" : <PlatformBadge p={row.original.key} /> },
            { header: "Metric", cell: ({ row }: any) => row.original.metric === "like_rate" ? "Like rate" : "Comment rate" },
            { header: "n", cell: ({ row }: any) => <span className="tnum">{row.original.n}</span> },
            ...["p10", "p25", "p50", "p75", "p90", "p99"].map((p) => ({ header: p.toUpperCase(), cell: ({ row }: any) => <span className="tnum">{pct(row.original[p])}</span> }))]} /></Card>
          <Card title="Views vs like rate (sample of up to 400 per platform)">
            <div className="viz-root h-[340px]" role="img" aria-label="Scatter of views against like rate by platform">
              <ResponsiveContainer width="100%" height="100%">
                <ScatterChart margin={{ left: 8, right: 16, top: 8, bottom: 8 }}>
                  <CartesianGrid />
                  <XAxis type="number" dataKey="views" scale="log" domain={["auto", "auto"]} tickFormatter={compact} name="Views" />
                  <YAxis type="number" dataKey="like_rate" tickFormatter={(v) => `${(v * 100).toFixed(0)}%`} name="Like rate" />
                  <Tooltip formatter={(v: any, n: any) => (n === "Like rate" ? pct(Number(v)) : compact(Number(v)))} cursor={{ strokeDasharray: "3 3" }} contentStyle={{ borderRadius: 6, border: "1px solid var(--line)", fontSize: 12 }} />
                  <Legend />
                  {PLATFORMS.filter((p) => r.scatter[p]).map((p) => <Scatter key={p} name={PLATFORM_LABEL[p]} data={r.scatter[p]} fill={PLATFORM_COLOR[p]} fillOpacity={0.75} stroke="var(--surface)" strokeWidth={1.5} />)}
                </ScatterChart>
              </ResponsiveContainer>
            </div>
          </Card>
          <Card title="Outliers: unusually high like rate (IQR rule, per platform)" pad={false}><DataTable data={r.outliers} empty="No outliers detected." columns={[
            { header: "Platform", cell: ({ row }: any) => <PlatformBadge p={row.original.platform} /> }, { header: "Creator", cell: ({ row }: any) => `@${row.original.creator}` },
            { header: "Views", cell: ({ row }: any) => <span className="tnum">{compact(row.original.views)}</span> }, { header: "Likes", cell: ({ row }: any) => <span className="tnum">{compact(row.original.likes)}</span> },
            { header: "Like rate", cell: ({ row }: any) => <b className="tnum">{pct(row.original.like_rate)}</b> },
            { header: "", cell: ({ row }: any) => <a className="text-xs text-primary underline" href={row.original.content_url} target="_blank" rel="noopener noreferrer">Open</a> }]} /></Card>
        </div>);
      }}</Async>
    </div>
  );
}
