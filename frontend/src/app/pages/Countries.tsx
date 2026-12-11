/* eslint-disable @typescript-eslint/no-explicit-any -- API payloads are untyped JSON */
import { useState } from "react";
import { compact, pct } from "../../lib/format";
import { HBars, PlatformPicker } from "../../lib/charts";
import { Async, useApi } from "../../lib/Query";
import { Card, DataTable, Empty, PageTitle, ViewsNote } from "../../lib/ui";
import Kpis from "../Kpis";

function Table({ rows }: { rows: any[] }) {
  return <DataTable data={rows} empty="No classified items in this view yet. Upload data and run analysis." columns={[
    { header: "Name", accessorKey: "name" }, { header: "Items", cell: ({ row }: any) => <span className="tnum">{row.original.items}</span> },
    { header: "Total views", cell: ({ row }: any) => <span className="tnum">{compact(row.original.total_views)}</span> },
    { header: "Total likes", cell: ({ row }: any) => <span className="tnum">{compact(row.original.total_likes)}</span> },
    { header: "Avg like rate", cell: ({ row }: any) => <span className="tnum">{pct(row.original.avg_like_rate)}</span> },
    { header: "Avg comment rate", cell: ({ row }: any) => <span className="tnum">{pct(row.original.avg_comment_rate)}</span> }]} />;
}

export default function Countries() {
  const [view, setView] = useState("combined");
  const d = useApi<any>("/api/analysis/countries");
  const t = useApi<any>("/api/trends/countries", "", {});
  return (
    <div className="space-y-5">
      <PageTitle title="Countries & Categories" sub="Which topics get the most likes, and which destination countries get the most attention."><PlatformPicker value={view} onChange={setView} /></PageTitle>
      <Kpis />
      <Async q={d}>{(r) => {
        const pick = (x: any) => (view === "combined" ? x.combined : x.per_platform[view] ?? []);
        const cats = pick(r.categories), cs = pick(r.countries);
        if (!cats.length && !cs.length) return <Empty title="Nothing classified yet" hint="Upload a viral-discovery file and press Run analysis so topics and countries are tagged." />;
        return (<div className="space-y-5">
          {view === "combined" && <ViewsNote />}
          <div className="grid gap-5 lg:grid-cols-2">
            <Card title="Categories by total likes"><HBars data={cats.slice(0, 10)} xKey="name" bars={[{ key: "total_likes", name: "Total likes" }]} fmt={compact} /></Card>
            <Card title="Destination countries by total views"><HBars data={[...cs].sort((a: any, b: any) => b.total_views - a.total_views).slice(0, 10)} xKey="name" bars={[{ key: "total_views", name: "Total views", color: "var(--viz-series-2)" }]} fmt={compact} /></Card>
          </div>
          <div className="grid gap-5 lg:grid-cols-2">
            <Card title="Categories" pad={false}><Table rows={cats} /></Card>
            <Card title="Countries" pad={false}><Table rows={cs} /></Card>
          </div>
        </div>);
      }}</Async>
      <Card title="Week-over-week momentum: countries (last 4 weeks, tracked views)" pad={false}>
        <Async q={t}>{(r) => <DataTable data={r.rows.slice(0, 10)} empty="Not enough weekly history yet." columns={[
          { header: "Country", accessorKey: "name" },
          ...[0, 1, 2, 3].map((i) => ({ header: r.weeks[i], cell: ({ row }: any) => <span className="tnum">{compact(row.original.weeks_views[i])}</span> })),
          { header: "Momentum", cell: ({ row }: any) => row.original.momentum == null ? <span className="text-ink-soft">n/a</span> : <span className={`tnum ${row.original.momentum >= 0 ? "text-[color:var(--good)]" : "text-[color:var(--bad)]"}`}>{row.original.momentum >= 0 ? "▲" : "▼"} {Math.abs(row.original.momentum * 100).toFixed(0)}%</span> }]} />}</Async>
      </Card>
      <p className="text-xs text-ink-soft">Country and category use the values supplied in your file, falling back to automatic classification.</p>
    </div>
  );
}
