import { compact, pct, PLATFORMS, PLATFORM_LABEL } from "../lib/format";
import { Stat } from "../lib/ui";
import { Async, useApi } from "../lib/Query";

export default function Kpis() {
  const q = useApi<any>("/api/contents/kpis");
  return (
    <Async q={q}>{(d) => {
      const o = d.overall;
      const per = (fn: (x: any) => string) => <span>{PLATFORMS.filter((p) => p === "instagram").map((p) => `${PLATFORM_LABEL[p]} ${fn(d.per_platform[p])}`).join(" · ")}</span>;
      return (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-5" aria-label="Key figures">
          <Stat label="Qualified items" value={o.items.toLocaleString("en-IN")} sub={per((x) => String(x.items))} />
          <Stat label="Total views" value={compact(o.total_views)} sub={per((x) => compact(x.total_views))} />
          <Stat label="Avg like rate" value={pct(o.avg_like_rate)} sub={per((x) => pct(x.avg_like_rate, 1))} />
          <Stat label="Avg comment rate" value={pct(o.avg_comment_rate)} sub={per((x) => pct(x.avg_comment_rate, 1))} />
          <Stat label="Top country" value={o.top_country ?? "–"} sub={per((x) => x.top_country ?? "–")} />
        </div>
      );
    }}</Async>
  );
}
