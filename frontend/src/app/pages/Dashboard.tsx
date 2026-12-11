/* eslint-disable @typescript-eslint/no-explicit-any -- API payloads are untyped JSON */
import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { ChevronDown, Download, Eye, FileDown, FileSpreadsheet, Globe2, Heart, Loader2, Play } from "lucide-react";
import { api } from "../../lib/api";
import { compact, dateShort, num } from "../../lib/format";
import { Btn, Card, ErrorBox, Loading, PageTitle, Tabs } from "../../lib/ui";
import DataGrid, { type GridCol, type GridFilter } from "../DataGrid";
import { loadRules, qs, useExportCsv, useExportXlsx } from "./processingShared";

const SLICES = ["#257de0", "#f47230", "#00b894", "#8b6cf0", "#e5b83b", "#a0a7b5"];
const BAR = "#8b6cf0";
const sliceColor = (name: string, i: number) => (name === "Unclassified" ? "#cfd4dc" : name === "Others" ? "#a0a7b5" : SLICES[i % 5]);
const shortUrl = (u: string) => { const s = (u || "").replace(/^https?:\/\/(www\.)?/, ""); return s.length > 34 ? s.slice(0, 32) + "…" : s; };

function Tile({ icon: Icon, label, value, tone }: { icon: any; label: string; value: React.ReactNode; tone: string }) {
  return (
    <div className="flex items-center gap-3 rounded-lg border border-line bg-paper/60 p-3">
      <span className="grid h-10 w-10 shrink-0 place-items-center rounded-md" style={{ background: `${tone}22`, color: tone }}><Icon className="h-5 w-5" aria-hidden /></span>
      <div className="min-w-0"><p className="text-xs text-ink-soft">{label}</p><p className="tnum truncate text-xl font-semibold">{value}</p></div>
    </div>
  );
}

const pct = (x: number) => `${Math.round(x * 100)}%`;
/** Top `keep` named values, then "Unclassified" (reels with no detected value) and "Others" (the remaining named values) as separate rows. */
function fold(items: any[], keep: number) {
  const named = items.filter((i) => i.name !== "Unclassified");
  const unset = items.find((i) => i.name === "Unclassified");
  const head = named.slice(0, keep);
  const total = items.reduce((s, i) => s + i.reels, 0);
  const rest = named.slice(keep).reduce((s, i) => s + i.reels, 0);
  return [...head, ...(unset ? [unset] : []), ...(rest > 0 ? [{ name: "Others", reels: rest, share: total ? rest / total : 0 }] : [])];
}

function DashboardTab({ d }: { d: any }) {
  const countries = useMemo(() => fold(d.by_country, 5), [d]);
  const topics = useMemo(() => fold(d.by_topic, 5), [d]);
  const k = d.kpis;
  if (!k.reels) return <p className="py-6 text-center text-sm text-ink-soft">Nothing to chart yet. No reels match these rules.</p>;
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Tile icon={Play} label="Viral Reels" value={num(k.reels)} tone="#257de0" />
        <Tile icon={Eye} label="Avg Views" value={compact(k.avg_views)} tone="#00b894" />
        <Tile icon={Heart} label="Avg Likes" value={compact(k.avg_likes)} tone="#e5457a" />
        <Tile icon={Globe2} label="Top Country" value={k.top_country ?? "–"} tone="#8b6cf0" />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-lg border border-line p-4">
          <h3 className="mb-3 text-sm font-semibold">Reels by Country</h3>
          <ul className="space-y-2.5">
            {countries.map((c) => (
              <li key={c.name} className="grid grid-cols-[96px_1fr_44px] items-center gap-2 text-xs">
                <span className="truncate" title={c.name}>{c.name}</span>
                <span className="h-4 rounded-sm bg-paper"><span className="block h-full rounded-sm" style={{ width: `${Math.max(2, c.share * 100)}%`, background: BAR }} /></span>
                <span className="tnum text-right font-medium">{pct(c.share)}</span></li>))}
          </ul>
        </div>
        <div className="rounded-lg border border-line p-4">
          <h3 className="mb-3 text-sm font-semibold">Reels by Topic</h3>
          <div className="flex flex-wrap items-center gap-4">
            <div className="viz-root h-40 w-40 shrink-0" role="img" aria-label={`Donut chart of reels by topic: ${topics.map((t) => `${t.name} ${pct(t.share)}`).join(", ")}`}>
              <ResponsiveContainer width="100%" height="100%"><PieChart>
                <Pie data={topics} dataKey="reels" nameKey="name" innerRadius={42} outerRadius={72} paddingAngle={2} stroke="var(--surface)" strokeWidth={2}>
                  {topics.map((t, i) => <Cell key={i} fill={sliceColor(t.name, i)} />)}</Pie>
                <Tooltip formatter={(v: any, n: any) => [`${v} reels`, n]} contentStyle={{ borderRadius: 6, border: "1px solid var(--line)", fontSize: 12 }} /></PieChart></ResponsiveContainer>
            </div>
            <ul className="min-w-[140px] flex-1 space-y-1.5 text-xs">
              {topics.map((t, i) => (<li key={t.name} className="flex items-center gap-2"><span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: sliceColor(t.name, i) }} aria-hidden />
                <span className="flex-1 truncate">{t.name}</span><span className="tnum font-medium">{pct(t.share)}</span></li>))}
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}

const cap = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);
const likesOf = (r: any) => (r.likes == null ? null : r.likes);

/** Rank by likes across all reels (1 = most liked; equal likes share a rank; hidden likes are unranked). Stays fixed while filtering. */
function withLikeRank(rows: any[]): any[] {
  const liked = rows.map((r) => r.likes).filter((v) => v != null).sort((a, b) => b - a);
  const first = new Map<number, number>();
  liked.forEach((v, i) => { if (!first.has(v)) first.set(v, i + 1); });
  return rows.map((r) => ({ ...r, like_rank: r.likes == null ? null : first.get(r.likes) }));
}

const REEL_COLS: GridCol[] = [
  { key: "like_rank", label: "Rank", right: true, value: (r) => r.like_rank, render: (r) => (r.like_rank == null ? "–" : <span className="font-medium">#{r.like_rank}</span>) },
  { key: "url", label: "Reel", value: (r) => r.url, render: (r) => <a href={r.url} target="_blank" rel="noreferrer noopener" className="text-blue-700 hover:underline">{shortUrl(r.url)}</a> },
  { key: "creator", label: "Account", value: (r) => (r.creator ?? "unknown").toLowerCase(), render: (r) => `@${r.creator ?? "unknown"}` },
  { key: "published_date", label: "Published", value: (r) => r.published_date, render: (r) => dateShort(r.published_date) },
  { key: "views", label: "Views", right: true, value: (r) => r.views, render: (r) => compact(r.views) },
  { key: "likes", label: "Likes", right: true, value: likesOf, render: (r) => (r.likes == null ? "–" : compact(r.likes)) },
  { key: "country", label: "Country", value: (r) => r.country ?? "Unclassified" },
  { key: "topic", label: "Topic", value: (r) => r.topic ?? "Unclassified" },
  { key: "audience", label: "Audience", value: (r) => r.audience ?? "–" },
];
const REEL_FILTERS: GridFilter[] = [
  { type: "select", label: "Account", get: (r) => r.creator, show: (v) => `@${v}` },
  { type: "select", label: "Country", get: (r) => r.country ?? "Unclassified" },
  { type: "select", label: "Topic", get: (r) => r.topic ?? "Unclassified" },
  { type: "select", label: "Audience", get: (r) => r.audience },
  { type: "min", label: "Min views", get: (r) => r.views },
  { type: "date", label: "Published", get: (r) => r.published_date },
];
const COMP_COLS: GridCol[] = [
  { key: "account", label: "Account", value: (r) => String(r.account).toLowerCase(), render: (r) => `@${r.account}` },
  { key: "platform", label: "Platform" },
  { key: "reels", label: "Reels", right: true, render: (r) => num(r.reels) },
  { key: "total_views", label: "Total views", right: true, render: (r) => compact(r.total_views) },
  { key: "avg_views", label: "Avg views", right: true, render: (r) => compact(r.avg_views) },
  { key: "avg_likes", label: "Avg likes", right: true, render: (r) => compact(r.avg_likes) },
  { key: "top_topic", label: "Top topic" },
];
const COMP_FILTERS: GridFilter[] = [
  { type: "select", label: "Platform", get: (r) => r.platform },
  { type: "select", label: "Top topic", get: (r) => r.top_topic },
  { type: "min", label: "Min total views", get: (r) => r.total_views },
];
const COUNTRY_COLS: GridCol[] = [
  { key: "name", label: "Country", value: (r) => r.name },
  { key: "reels", label: "Reels", right: true, render: (r) => num(r.reels) },
  { key: "share", label: "Share", right: true, render: (r) => pct(r.share) },
  { key: "avg_views", label: "Avg views", right: true, render: (r) => compact(r.avg_views) },
  { key: "avg_likes", label: "Avg likes", right: true, render: (r) => compact(r.avg_likes) },
];
const COUNTRY_FILTERS: GridFilter[] = [{ type: "min", label: "Min reels", get: (r) => r.reels }, { type: "min", label: "Min avg views", get: (r) => r.avg_views }];
const IDEA_COLS: GridCol[] = [
  { key: "idea", label: "Idea", value: (r) => r.idea, render: (r) => cap(r.idea) },
  { key: "reels", label: "Reels", right: true, render: (r) => num(r.reels) },
  { key: "avg_views", label: "Avg views", right: true, render: (r) => compact(r.avg_views) },
  { key: "example_hook", label: "Example hook", render: (r) => <span className="text-xs text-ink-soft">{r.example_hook}</span> },
];
const IDEA_FILTERS: GridFilter[] = [{ type: "min", label: "Min reels", get: (r) => r.reels }, { type: "min", label: "Min avg views", get: (r) => r.avg_views }];

const SHEETS = [["dash", "Dashboard"], ["reels", "Viral Reels"], ["comp", "Competitor Analysis"], ["country", "Country Analysis"], ["ideas", "Content Ideas"]] as const;
type Sheet = (typeof SHEETS)[number][0];

function SheetsCard({ d }: { d: any }) {
  const [tab, setTab] = useState<Sheet>("dash");
  const ranked = useMemo(() => withLikeRank(d.reels ?? []), [d.reels]);
  return (
    <Card title="Career Gyan – Viral Reel Intelligence">
      <Tabs value={tab} onChange={setTab} tabs={SHEETS.map(([id, label]) => ({ id, label }))} />
      {tab === "dash" && <DashboardTab d={d} />}
      {tab === "reels" && <DataGrid id="reels_v2" noun="reels" empty="No reels match these rules." rows={ranked} cols={REEL_COLS} filters={REEL_FILTERS}
        search={(r) => `${r.url} ${r.creator} ${r.topic ?? ""} ${r.country ?? ""}`} searchPlaceholder="Search URL, account, topic or country…" defaultSort={{ key: "like_rank", dir: "asc" }} />}
      {tab === "comp" && <DataGrid id="competitors" noun="accounts" empty="No accounts in this set." rows={d.competitors} cols={COMP_COLS} filters={COMP_FILTERS}
        search={(r) => `${r.account} ${r.top_topic ?? ""}`} searchPlaceholder="Search account or topic…" defaultSort={{ key: "total_views", dir: "desc" }} />}
      {tab === "country" && <DataGrid id="countries" noun="countries" empty="No countries in this set." rows={d.by_country} cols={COUNTRY_COLS} filters={COUNTRY_FILTERS}
        search={(r) => r.name} searchPlaceholder="Search country…" defaultSort={{ key: "reels", dir: "desc" }} />}
      {tab === "ideas" && <DataGrid id="ideas" noun="ideas" empty="No hook data for these reels yet. Run “Re-run enrichment” on Upload & Ingest." rows={d.ideas} cols={IDEA_COLS} filters={IDEA_FILTERS}
        search={(r) => `${r.idea} ${r.example_hook ?? ""}`} searchPlaceholder="Search idea or hook…" defaultSort={{ key: "avg_views", dir: "desc" }} />}
    </Card>
  );
}

/** One button, two downloads: the processed reels as CSV (for an LLM) or the Excel workbook. */
function ExportMenu({ disabled, csvDisabled, csv, xlsx }: { disabled: boolean; csvDisabled: boolean; csv: { run: () => void; busy: boolean }; xlsx: { run: () => void; busy: boolean } }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const busy = csv.busy || xlsx.busy;
  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", away); document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", away); document.removeEventListener("keydown", esc); };
  }, [open]);
  const item = "flex w-full items-center gap-2.5 px-3.5 py-2.5 text-left text-sm text-ink hover:bg-[#EFECFD] disabled:cursor-not-allowed disabled:opacity-50";
  return (
    <div className="relative" ref={box}>
      <Btn onClick={() => setOpen((v) => !v)} disabled={disabled || busy}>
        {busy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <Download className="h-4 w-4" aria-hidden />}{busy ? "Preparing…" : "Export"}<ChevronDown className={`h-4 w-4 transition-transform ${open ? "rotate-180" : ""}`} aria-hidden />
      </Btn>
      {open && (
        <div role="menu" className="absolute right-0 z-40 mt-1.5 w-56 overflow-hidden rounded-md border border-line bg-surface shadow-lg">
          <button role="menuitem" className={item} disabled={csvDisabled} onClick={() => { setOpen(false); csv.run(); }} title="Processed reels as plain CSV, ready to paste or upload into an LLM"><FileDown className="h-4 w-4 text-primary" aria-hidden />Download CSV</button>
          <button role="menuitem" className={`${item} border-t border-line`} onClick={() => { setOpen(false); xlsx.run(); }}><FileSpreadsheet className="h-4 w-4 text-primary" aria-hidden />Export to Excel</button>
        </div>)}
    </div>
  );
}

export default function Dashboard() {
  const rules = loadRules();
  const exp = useExportXlsx(rules);
  const csv = useExportCsv(rules);
  const q = useQuery({ queryKey: ["dashboard", rules], queryFn: () => api<any>(`/api/processing/run?${qs(rules)}`), staleTime: 0 });
  const d = q.data;
  return (
    <div>
      <PageTitle title="Dashboard">
        <ExportMenu disabled={!d} csvDisabled={!d || d.kpis.reels === 0} csv={csv} xlsx={exp} />
      </PageTitle>
      {q.isError && <ErrorBox error={q.error} />}
      {q.isLoading && <Loading label="Building dashboard…" />}
      {d && (
        <>
          <p className="mb-4 text-xs text-ink-soft">Last {d.params.days} days up to {dateShort(d.as_of)} · views &gt; {num(d.params.min_views)} · {d.params.platform === "all" ? "all platforms" : d.params.platform} · {num(d.kpis.reels)} reels</p>
          <SheetsCard d={d} />
        </>)}
    </div>
  );
}
