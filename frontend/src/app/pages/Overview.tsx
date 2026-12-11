/* eslint-disable @typescript-eslint/no-explicit-any -- API payloads are untyped JSON */
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { Btn, Card, Empty, Notice, PageTitle, ViewsNote } from "../../lib/ui";
import { Async, useApi, useLatest } from "../../lib/Query";
import { useFilters } from "../../lib/filters";
import Kpis from "../Kpis";

export default function Overview() {
  const { set } = useFilters();
  const facets = useQuery({ queryKey: ["facets"], queryFn: () => api<any>("/api/contents/facets") });
  const top = useApi<any>("/api/contents/top", "n=20");
  const a = useLatest("A");
  const empty = facets.data && facets.data.total_items === 0;
  return (
    <div className="space-y-5">
      <PageTitle title="Overview" sub="This week's study-abroad content landscape across Instagram." />
      {empty ? (
        <Empty title="No data yet" hint="Upload a CSV or XLSX export to get started. A sample file is included in backend/sample_data.">
          <Link to="/app/upload"><Btn>Upload your first file</Btn></Link>
        </Empty>
      ) : (<>
        <Kpis />
        <Async q={top}>{(d) => {
          const short = Object.entries<any>(d.per_platform).filter(([p, v]) => p === "instagram" && v.notice);
          return short.length ? (
            <div className="space-y-2">{short.map(([p, v]) => (
              <Notice key={p} tone="warn"><span>{v.notice}</span>{" "}
                <button className="font-medium underline" onClick={() => set({ tier: "relaxed" })}>Show the relaxed tier</button></Notice>))}</div>
          ) : null;
        }}</Async>
        <Card title="What the numbers say">
          {a.data?.result?.highlights?.length ? <ul className="list-disc space-y-1 pl-5 text-sm text-ink">{a.data.result.highlights.map((h: string, i: number) => <li key={i}>{h}</li>)}</ul>
            : <p className="text-sm text-ink-soft">Press <b>Run analysis</b> in the filter bar to compute highlights for the current filters.</p>}
        </Card>
        <ViewsNote />
      </>)}
    </div>
  );
}
