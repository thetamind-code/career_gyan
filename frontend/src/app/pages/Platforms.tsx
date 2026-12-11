/* eslint-disable @typescript-eslint/no-explicit-any -- API payloads are untyped JSON */
import { pctile, PLATFORMS, PLATFORM_LABEL } from "../../lib/format";
import { Async, useApi, useLatest } from "../../lib/Query";
import { Badge, Card, DataTable, Empty, Interpretation, Notice, PageTitle, PlatformBadge } from "../../lib/ui";

function Matrix({ rows, title }: { rows: any[]; title: string }) {
  const names = Array.from(new Set(rows.map((r) => r.name))).sort();
  const get = (p: string, n: string) => rows.find((r) => r.platform === p && r.name === n);
  if (!names.length) return <Card title={title}><Empty title="Nothing classified yet" /></Card>;
  return (
    <Card title={title} pad={false}>
      <div className="overflow-x-auto"><table className="w-full text-sm">
        <thead><tr className="border-b border-line bg-paper/60 text-left font-mono text-[11px] uppercase tracking-wider text-ink-soft"><th className="px-3 py-2">Name</th>{PLATFORMS.map((p) => <th key={p} className="px-3 py-2">{PLATFORM_LABEL[p]}</th>)}</tr></thead>
        <tbody>{names.map((n) => (<tr key={n} className="border-b border-line last:border-0"><th scope="row" className="px-3 py-2 text-left font-medium">{n}</th>
          {PLATFORMS.map((p) => { const c = get(p, n); return <td key={p} className="px-3 py-2">{c ? (<span className="tnum inline-flex items-center gap-2"><span className="rounded-sm px-1.5 py-0.5 font-semibold" style={{ background: `rgba(35,52,90,${0.06 + 0.4 * (c.score_pct / 100)})`, color: c.score_pct > 70 ? "#fff" : "var(--ink)" }}>{pctile(c.score_pct)}</span><span className="text-xs text-ink-soft">n={c.items}{c.low_n ? " (low)" : ""}</span></span>) : <span className="text-ink-soft">–</span>}</td>; })}</tr>))}</tbody>
      </table></div>
    </Card>
  );
}

export default function Platforms() {
  const d = useApi<any>("/api/analysis/platforms");
  const run = useLatest("D");
  return (
    <div className="space-y-5">
      <PageTitle title="Platform Comparison" sub="Each cell is the average within-platform percentile (0 to 100) of views, like rate and comment rate. Raw views are never compared across platforms." />
      <Interpretation run={run.data} />
      <Async q={d}>{(r) => {
        if (!r.items) return <Empty title="No qualifying items" hint="Upload data from at least two platforms and run analysis." />;
        return (<div className="space-y-5">
          <Notice>{r.caveat} Cells with fewer than 3 items are marked low-n.</Notice>
          <div className="grid gap-5 lg:grid-cols-2"><Matrix rows={r.by_country} title="By destination country" /><Matrix rows={r.by_category} title="By category" /></div>
          <div className="grid gap-5 lg:grid-cols-2"><Matrix rows={r.hooks} title="Hooks by platform" /><Matrix rows={r.formats} title="Storytelling formats by platform" /></div>
          <Card title="Repurposing opportunities" pad={false}><DataTable data={r.repurposing} empty="No clear repurposing candidates yet." columns={[
            { header: "Topic", cell: ({ row }: any) => <span><b>{row.original.topic}</b> <Badge>{row.original.kind}</Badge></span> },
            { header: "Strong on", cell: ({ row }: any) => <PlatformBadge p={row.original.strong_on} /> }, { header: "Thin on", cell: ({ row }: any) => <PlatformBadge p={row.original.thin_on} /> },
            { header: "Strength", cell: ({ row }: any) => <span className="tnum">{pctile(row.original.strong_score_pct)}</span> },
            { header: "Share of items (strong → thin)", cell: ({ row }: any) => <span className="tnum">{(row.original.share_strong * 100).toFixed(0)}% → {(row.original.share_thin * 100).toFixed(0)}%</span> }]} /></Card>
          <Card title="Brands strong on one platform, weak on another" pad={false}><DataTable data={r.brand_gaps} empty="No brand gaps found (needs 3+ items per brand and platform)." columns={[
            { header: "Brand", accessorKey: "brand" }, { header: "Strong on", cell: ({ row }: any) => <PlatformBadge p={row.original.strong_on} /> },
            { header: "Weak on", cell: ({ row }: any) => <PlatformBadge p={row.original.weak_on} /> },
            { header: "Scores", cell: ({ row }: any) => <span className="tnum">{pctile(row.original.strong_score_pct)} vs {pctile(row.original.weak_score_pct)}</span> }]} /></Card>
        </div>);
      }}</Async>
    </div>
  );
}
