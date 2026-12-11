/* eslint-disable @typescript-eslint/no-explicit-any -- API payloads are untyped JSON */
import { useState } from "react";
import { pct } from "../../lib/format";
import { HBars, PlatformPicker } from "../../lib/charts";
import { Async, useApi, useLatest } from "../../lib/Query";
import { Card, DataTable, Empty, Interpretation, PageTitle } from "../../lib/ui";

function Block({ title, rows }: { title: string; rows: any[] }) {
  const data = rows.map((r) => ({ ...r, like_rate_pct: (r.avg_like_rate ?? 0) * 100 }));
  if (!rows.length) return <Card title={title}><Empty title="Not classified yet" hint="Run analysis after uploading data." /></Card>;
  return (
    <Card title={title}>
      <HBars data={[...data].sort((a, b) => b.like_rate_pct - a.like_rate_pct).slice(0, 10)} xKey="name" bars={[{ key: "like_rate_pct", name: "Avg like rate (%)" }]} fmt={(v) => `${v.toFixed(1)}%`} />
      <div className="-mx-5 mt-3 border-t border-line"><DataTable data={rows} columns={[
        { header: "Name", accessorKey: "name" }, { header: "Items", cell: ({ row }: any) => <span className="tnum">{row.original.items}</span> },
        { header: "Avg like rate", cell: ({ row }: any) => <span className="tnum">{pct(row.original.avg_like_rate)}</span> },
        { header: "Avg comment rate", cell: ({ row }: any) => <span className="tnum">{pct(row.original.avg_comment_rate)}</span> }]} /></div>
    </Card>
  );
}

export default function Hooks() {
  const [view, setView] = useState("combined");
  const d = useApi<any>("/api/analysis/hooks");
  const run = useLatest("A");
  return (
    <div className="space-y-5">
      <PageTitle title="Hooks & Storytelling" sub="Common hooks and storytelling formats, and how they perform. Rates are likes or comments divided by views."><PlatformPicker value={view} onChange={setView} /></PageTitle>
      <Interpretation run={run.data} />
      <Async q={d}>{(r) => {
        const pick = (x: any) => (view === "combined" ? x.combined : x.per_platform[view] ?? []);
        return <div className="grid gap-5 lg:grid-cols-2"><Block title="Hook types" rows={pick(r.hooks)} /><Block title="Storytelling formats" rows={pick(r.formats)} /></div>;
      }}</Async>
    </div>
  );
}
