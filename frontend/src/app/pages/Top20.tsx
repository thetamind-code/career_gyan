/* eslint-disable @typescript-eslint/no-explicit-any -- API payloads are untyped JSON */
import { useState } from "react";
import { Download, ExternalLink } from "lucide-react";
import { compact, num, pct, pctile, PLATFORMS, PLATFORM_LABEL } from "../../lib/format";
import { useFilters } from "../../lib/filters";
import { Async, useApi } from "../../lib/Query";
import { Badge, Btn, Card, DataTable, Empty, Notice, PageTitle, PlatformBadge, Tabs, ViewsNote } from "../../lib/ui";
import Kpis from "../Kpis";

const Likes = ({ r }: { r: any }) => r.likes == null ? <Badge tone="warn">likes hidden</Badge> : <span className="tnum">{num(r.likes)}{r.likes_basis === "reactions" && <span className="text-[10px] text-ink-soft"> (reactions)</span>}</span>;

function cols(extra: any[] = [], showPlatform = false): any[] {
  return [
    { header: "#", cell: ({ row }: any) => <span className="font-mono text-ink-soft">{row.index + 1}</span> },
    { header: "Creator", cell: ({ row }: any) => <div><div className="font-medium">@{row.original.creator}</div>{showPlatform && <PlatformBadge p={row.original.platform} />}</div> },
    { header: "Hook", cell: ({ row }: any) => <div className="max-w-[300px]"><p className="line-clamp-2 text-sm">{row.original.hook_text || row.original.caption || row.original.title}</p>
      <div className="mt-1 flex flex-wrap gap-1">{row.original.hook_type && <Badge>{row.original.hook_type}</Badge>}{row.original.suspect && <Badge tone="warn">suspect</Badge>}</div></div> },
    { header: "Views", meta: { sortable: true }, id: "views", cell: ({ row }: any) => <span className="tnum">{compact(row.original.views)}</span> },
    { header: "Likes", meta: { sortable: true }, id: "likes", cell: ({ row }: any) => <Likes r={row.original} /> },
    { header: "Comments", meta: { sortable: true }, id: "comments", cell: ({ row }: any) => <span className="tnum">{num(row.original.comments)}</span> },
    { header: "Like rate", meta: { sortable: true }, id: "like_rate", cell: ({ row }: any) => <span className="tnum">{pct(row.original.like_rate)}</span> },
    { header: "Cmt rate", meta: { sortable: true }, id: "comment_rate", cell: ({ row }: any) => <span className="tnum">{pct(row.original.comment_rate)}</span> },
    { header: "Topic", cell: ({ row }: any) => <div className="text-xs">{row.original.category ?? "–"}<br /><span className="text-ink-soft">{row.original.country ?? ""}{row.original.audience ? ` · ${row.original.audience}` : ""}</span></div> },
    ...extra,
    { header: "", cell: ({ row }: any) => <a href={row.original.url ?? row.original.content_url} target="_blank" rel="noopener noreferrer" aria-label="Open original post" className="text-ink-soft hover:text-primary"><ExternalLink className="h-4 w-4" /></a> },
  ];
}

function AllItems() {
  const [sort, setSort] = useState("likes");
  const [order, setOrder] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState(0);
  const { q } = useFilters();
  const size = 25;
  const d = useApi<any>("/api/contents", `sort=${sort}&order=${order}&limit=${size}&offset=${page * size}`);
  return (
    <Async q={d}>{(r) => (
      <Card pad={false} title={`${num(r.total)} items`} actions={<a href={`/api/contents?${q}&export=csv&limit=1000`} onClick={async (e) => {
        e.preventDefault();
        const res = await fetch(`/api/contents?${q}&export=csv`, { headers: { Authorization: `Bearer ${localStorage.getItem("instaveda_token")}` } });
        const url = URL.createObjectURL(await res.blob()); Object.assign(document.createElement("a"), { href: url, download: "instaveda_contents.csv" }).click(); URL.revokeObjectURL(url);
      }} className="inline-flex items-center gap-1.5 text-xs font-medium text-primary hover:underline"><Download className="h-3.5 w-3.5" />Export CSV (tier + filters in header)</a>}>
        <DataTable data={r.items} sort={sort} order={order} onSort={(id) => { setOrder(sort === id && order === "desc" ? "asc" : "desc"); setSort(id); setPage(0); }}
          columns={cols([{ header: "Platform", cell: ({ row }: any) => <PlatformBadge p={row.original.platform} /> }, { header: "Published", id: "published_date", meta: { sortable: true }, cell: ({ row }: any) => <span className="whitespace-nowrap text-xs">{row.original.published_date.slice(0, 10)}</span> }], false)} />
        <div className="flex items-center justify-between border-t border-line px-4 py-2 text-xs text-ink-soft">
          <span>Page {page + 1} of {Math.max(1, Math.ceil(r.total / size))}</span>
          <span className="flex gap-2"><Btn small variant="ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Btn><Btn small variant="ghost" disabled={(page + 1) * size >= r.total} onClick={() => setPage(page + 1)}>Next</Btn></span>
        </div>
      </Card>)}</Async>
  );
}

export default function Top20() {
  const [tab, setTab] = useState<string>("instagram");
  const { f, set } = useFilters();
  const top = useApi<any>("/api/contents/top", "n=20");
  const viral = f.dataset_type === "viral_discovery";
  return (
    <div className="space-y-5">
      <PageTitle title={viral ? "Top 20" : "Latest from tracked accounts"} sub={viral ? "Ranked by likes within each platform, views as tiebreaker. Hidden likes sort last and are labelled." : "Newest first. No minimum views: weak items are shown on purpose."} />
      <Kpis />
      <Tabs value={tab} onChange={setTab} tabs={[...PLATFORMS.map((p) => ({ id: p as string, label: PLATFORM_LABEL[p] })), { id: "combined", label: "Combined (percentile)" }, { id: "all", label: "All items" }]} />
      {tab === "all" ? <AllItems /> : (
        <Async q={top}>{(d) => {
          if (tab === "combined") return (
            <div className="space-y-3"><Notice>{d.combined_note}</Notice><ViewsNote />
              <Card pad={false}>{d.combined.length ? <DataTable data={d.combined} columns={cols([{ header: "Likes pctile", cell: ({ row }: any) => <b className="tnum">{pctile(row.original.likes_pct)}</b> }, { header: "Platform", cell: ({ row }: any) => <PlatformBadge p={row.original.platform} /> }], false).filter((c: any) => c.id !== "likes" || true)} /> : <Empty title="Nothing qualifies" hint="Relax the filters or upload more data." />}</Card></div>);
          const pp = d.per_platform[tab];
          if (!pp) return <Empty title="Platform not selected" hint="Turn this platform on in the filter bar." />;
          return (
            <div className="space-y-3">
              {pp.notice && <Notice tone="warn"><span>{pp.notice}</span> {pp.relaxed_available && <button className="font-medium underline" onClick={() => set({ tier: "relaxed" })}>Show relaxed tier ({pp.relaxed_count})</button>}</Notice>}
              <Card pad={false} title={`${PLATFORM_LABEL[tab]}: ${pp.qualifying} qualifying · tier ${d.tier}`}>
                {pp.items.length ? <DataTable data={pp.items} columns={cols()} /> : <Empty title="No qualifying items" hint="Nothing on this platform passes the current filters." />}
              </Card>
            </div>);
        }}</Async>)}
    </div>
  );
}
