/* eslint-disable @typescript-eslint/no-explicit-any -- API payloads are untyped JSON */
import { compact } from "../../lib/format";
import { Async, useApi, useLatest } from "../../lib/Query";
import { Card, DataTable, Empty, Interpretation, Notice, PageTitle } from "../../lib/ui";

export default function Gaps() {
  const d = useApi<any>("/api/analysis/gaps");
  const run = useLatest("B");
  return (
    <div className="space-y-5">
      <PageTitle title="Gaps & Opportunities" sub="Demand = views on qualifying viral items for a country and category. Supply = how many items competitors and Career Gyan publish there (last 28 days)." />
      <Interpretation run={run.data} />
      <Async q={d}>{(r) => {
        if (!r.matrix.length) return <Empty title="No classified data yet" hint="Upload viral and competitor files, then press Run analysis." />;
        const byKey = new Map<string, any>(r.matrix.map((m: any) => [`${m.country}|${m.category}`, m]));
        const max = Math.max(...r.matrix.map((m: any) => Math.abs(m.gap_score)), 1);
        return (<div className="space-y-5">
          {r.warnings.map((w: string) => <Notice key={w} tone="warn">{w}</Notice>)}
          <Card title="Demand minus supply by country and category (percentage points of share)" pad={false}>
            <div className="overflow-x-auto p-4">
              <table className="w-full border-separate border-spacing-1 text-xs">
                <thead><tr><th />{r.categories.map((c: string) => <th key={c} scope="col" className="px-1 pb-1 text-left font-medium text-ink-soft">{c}</th>)}</tr></thead>
                <tbody>{r.countries.map((co: string) => (
                  <tr key={co}><th scope="row" className="whitespace-nowrap pr-2 text-left font-medium text-ink">{co}</th>
                    {r.categories.map((ca: string) => {
                      const m = byKey.get(`${co}|${ca}`);
                      const v = m?.gap_score ?? 0;
                      return <td key={ca} title={m ? `Demand ${compact(m.demand_views)} views (${m.demand_items} items) · competitors ${m.competitor_items} · own ${m.own_items}` : "No data"}
                        className="tnum h-9 min-w-[64px] rounded-sm text-center" style={{ background: !m ? "var(--paper)" : v >= 0 ? `rgba(35,52,90,${0.1 + 0.75 * (v / max)})` : `rgba(201,163,106,${0.1 + 0.6 * (-v / max)})`, color: m && Math.abs(v) / max > 0.55 && v >= 0 ? "#fff" : "var(--ink)" }}>{m ? v.toFixed(1) : ""}</td>;
                    })}</tr>))}</tbody>
              </table>
              <p className="mt-3 text-xs text-ink-soft">Navy = demand exceeds supply (opportunity). Brass = oversupplied. Hover a cell for the underlying counts.</p>
            </div>
          </Card>
          <Card title="Top opportunities" pad={false}><DataTable data={r.top_gaps} columns={[
            { header: "Country", accessorKey: "country" }, { header: "Category", accessorKey: "category" },
            { header: "Demand (views)", cell: ({ row }: any) => <span className="tnum">{compact(row.original.demand_views)}</span> },
            { header: "Competitor items", cell: ({ row }: any) => <span className="tnum">{row.original.competitor_items}</span> },
            { header: "Career Gyan items", cell: ({ row }: any) => <span className="tnum">{row.original.own_items}</span> },
            { header: "Gap score", cell: ({ row }: any) => <b className="tnum">{row.original.gap_score.toFixed(1)}</b> }]} /></Card>
        </div>);
      }}</Async>
    </div>
  );
}
