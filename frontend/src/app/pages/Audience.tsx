/* eslint-disable @typescript-eslint/no-explicit-any -- API payloads are untyped JSON */
import { compact, pct, PLATFORMS, PLATFORM_LABEL } from "../../lib/format";
import { HBars } from "../../lib/charts";
import { Async, useApi, useLatest } from "../../lib/Query";
import { Card, DataTable, Empty, Interpretation, Notice, PageTitle } from "../../lib/ui";

const Summary = ({ s }: { s: any }) => (
  <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
    <div><dt className="text-xs text-ink-soft">Items</dt><dd className="tnum text-lg font-semibold">{s?.items ?? 0}</dd></div>
    <div><dt className="text-xs text-ink-soft">Median views</dt><dd className="tnum text-lg font-semibold">{compact(s?.median_views)}</dd></div>
    <div><dt className="text-xs text-ink-soft">Avg likes</dt><dd className="tnum text-lg font-semibold">{compact(s?.avg_likes)}</dd></div>
    <div><dt className="text-xs text-ink-soft">Like / comment rate</dt><dd className="tnum text-lg font-semibold">{pct(s?.avg_like_rate)} / {pct(s?.avg_comment_rate)}</dd></div>
  </dl>
);

export default function Audience() {
  const d = useApi<any>("/api/analysis/audience");
  const run = useLatest("C");
  return (
    <div className="space-y-5">
      <PageTitle title="Parents vs Students" sub="Each item is tagged with one or two audience themes, mapped to students or parents. Edit the theme list in Settings." />
      <Interpretation run={run.data} />
      <Async q={d}>{(r) => {
        const s = r.summary;
        if (!s.student.combined.items && !s.parent.combined.items) return <Empty title="No audience tags yet" hint="Upload data and press Run analysis to classify items by audience." />;
        const chart = PLATFORMS.map((p) => ({ platform: PLATFORM_LABEL[p], Students: (s.student[p]?.avg_like_rate ?? 0) * 100, Parents: (s.parent[p]?.avg_like_rate ?? 0) * 100 }));
        return (<div className="space-y-5">
          <Notice>{r.note} Rates are compared within each platform.</Notice>
          <div className="grid gap-5 md:grid-cols-2">
            <Card title="Students"><Summary s={s.student.combined} /></Card>
            <Card title="Parents"><Summary s={s.parent.combined} /></Card>
          </div>
          <Card title="Average like rate by platform (%)"><HBars data={chart} xKey="platform" bars={[{ key: "Students", name: "Students" }, { key: "Parents", name: "Parents", color: "var(--viz-series-2)" }]} fmt={(v) => `${v.toFixed(1)}%`} /></Card>
          <div className="grid gap-5 md:grid-cols-2">
            {(["student", "parent"] as const).map((a) => (
              <Card key={a} title={`Top ${a} themes`} pad={false}><DataTable data={r.themes[a]} empty="No themes tagged." columns={[
                { header: "Theme", accessorKey: "name" }, { header: "Items", cell: ({ row }: any) => <span className="tnum">{row.original.items}</span> },
                { header: "Avg like rate", cell: ({ row }: any) => <span className="tnum">{pct(row.original.avg_like_rate)}</span> }]} /></Card>))}
          </div>
          <div className="grid gap-5 md:grid-cols-2">
            {(["student", "parent"] as const).map((a) => (
              <Card key={a} title={`Topics attracting ${a === "student" ? "students" : "parents"}`} pad={false}><DataTable data={r.topics[a]} empty="No topics yet." columns={[
                { header: "Category", accessorKey: "name" }, { header: "Items", cell: ({ row }: any) => <span className="tnum">{row.original.items}</span> },
                { header: "Total likes", cell: ({ row }: any) => <span className="tnum">{compact(row.original.total_likes)}</span> }]} /></Card>))}
          </div>
        </div>);
      }}</Async>
    </div>
  );
}
