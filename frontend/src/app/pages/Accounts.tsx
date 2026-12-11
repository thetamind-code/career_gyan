/* eslint-disable @typescript-eslint/no-explicit-any -- API payloads are untyped JSON */
import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Upload } from "lucide-react";
import { api } from "../../lib/api";
import { compact, dateTime, PLATFORMS, PLATFORM_LABEL } from "../../lib/format";
import { Async, useApi } from "../../lib/Query";
import { Badge, Btn, Card, DataTable, Notice, PageTitle, PlatformBadge, Tabs, ViewsNote, inputCls, useToast } from "../../lib/ui";

const blank = { platform: "instagram", creator: "", brand: "", account_type: "other", home_country: "", is_tracked: true, is_own: false };

function Watchlist() {
  const qc = useQueryClient(); const toast = useToast(); const fileRef = useRef<HTMLInputElement>(null);
  const [form, setForm] = useState<any>(blank);
  const accs = useQuery({ queryKey: ["accounts"], queryFn: () => api<any[]>("/api/accounts") });
  const brands = useQuery({ queryKey: ["brands"], queryFn: () => api<any[]>("/api/brand-entities") });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["accounts"] }); qc.invalidateQueries({ queryKey: ["brands"] }); };
  const add = useMutation({ mutationFn: () => api("/api/accounts", { body: form }), onSuccess: () => { setForm(blank); refresh(); toast("Account added."); }, onError: (e: Error) => toast(e.message, true) });
  const upd = useMutation({ mutationFn: (a: any) => api(`/api/accounts/${a.id}`, { method: "PUT", body: a }), onSuccess: refresh, onError: (e: Error) => toast(e.message, true) });
  const del = useMutation({ mutationFn: (id: number) => api(`/api/accounts/${id}`, { method: "DELETE" }), onSuccess: (r: any) => { refresh(); toast(r.archived ? "Has content, so it is no longer tracked but history is kept." : "Removed."); } });
  const imp = useMutation({ mutationFn: (f: File) => { const fd = new FormData(); fd.append("file", f); return api<any>("/api/accounts/import", { form: fd }); },
    onSuccess: (r) => { refresh(); toast(`Imported: ${r.added} added, ${r.updated} updated.`); }, onError: (e: Error) => toast(e.message, true) });
  const brandNames = (brands.data ?? []).map((b) => b.name);
  return (
    <div className="space-y-5">
      <Card title="Add an account">
        <form className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
          <select aria-label="Platform" className={inputCls} value={form.platform} onChange={(e) => setForm({ ...form, platform: e.target.value })}>{PLATFORMS.map((p) => <option key={p} value={p}>{PLATFORM_LABEL[p]}</option>)}</select>
          <input aria-label="Handle" required className={inputCls} placeholder="handle or channel" value={form.creator} onChange={(e) => setForm({ ...form, creator: e.target.value })} />
          <input aria-label="Brand" list="brands" className={inputCls} placeholder="brand (links platforms)" value={form.brand} onChange={(e) => setForm({ ...form, brand: e.target.value })} />
          <datalist id="brands">{brandNames.map((b) => <option key={b} value={b} />)}</datalist>
          <select aria-label="Type" className={inputCls} value={form.account_type} onChange={(e) => setForm({ ...form, account_type: e.target.value })}>
            {["consultancy", "university", "student_creator", "loan_provider", "exam_prep", "other"].map((t) => <option key={t}>{t}</option>)}</select>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.is_own} onChange={(e) => setForm({ ...form, is_own: e.target.checked })} />Career Gyan (own)</label>
          <div className="flex gap-2"><Btn type="submit" disabled={add.isPending}><Plus className="h-4 w-4" />Add</Btn>
            <input ref={fileRef} type="file" accept=".csv" className="sr-only" onChange={(e) => e.target.files?.[0] && imp.mutate(e.target.files[0])} />
            <Btn variant="ghost" onClick={() => fileRef.current?.click()}><Upload className="h-4 w-4" />Import CSV</Btn></div>
        </form>
        <p className="mt-2 text-xs text-ink-soft">CSV columns: platform, creator, account_type, home_country, brand, is_tracked, is_own. Verify each handle is active before relying on it. Facebook and YouTube handles for the same brands are a to-do.</p>
      </Card>
      <Card title={`Watchlist (${accs.data?.length ?? 0})`} pad={false}>
        <DataTable data={accs.data ?? []} empty="No accounts yet." columns={[
          { header: "Platform", cell: ({ row }: any) => <PlatformBadge p={row.original.platform} /> }, { header: "Handle", cell: ({ row }: any) => `@${row.original.creator}` },
          { header: "Brand", cell: ({ row }: any) => row.original.brand ?? <span className="text-ink-soft">–</span> }, { header: "Type", accessorKey: "account_type" },
          { header: "Followers", cell: ({ row }: any) => <span className="tnum">{compact(row.original.followers)}</span> }, { header: "Items", cell: ({ row }: any) => <span className="tnum">{row.original.items}</span> },
          { header: "Tracked", cell: ({ row }: any) => <input type="checkbox" aria-label="Tracked" checked={row.original.is_tracked} onChange={(e) => upd.mutate({ ...row.original, is_tracked: e.target.checked })} /> },
          { header: "Own", cell: ({ row }: any) => <input type="checkbox" aria-label="Own account" checked={row.original.is_own} onChange={(e) => upd.mutate({ ...row.original, is_own: e.target.checked })} /> },
          { header: "", cell: ({ row }: any) => <button className="text-xs text-red-800 hover:underline" onClick={() => del.mutate(row.original.id)}>Remove</button> }]} />
      </Card>
      <Card title="Brand entities (one brand across platforms)" pad={false}>
        <DataTable data={brands.data ?? []} empty="No brands yet. Add a brand name when creating an account." columns={[
          { header: "Brand", accessorKey: "name" }, { header: "Accounts", cell: ({ row }: any) => <span className="flex flex-wrap gap-1">{row.original.accounts.map((a: any) => <Badge key={a.id}>{a.platform.slice(0, 2)}: @{a.creator}</Badge>)}</span> }]} />
      </Card>
    </div>
  );
}

function Leaderboard() {
  const d = useApi<any>("/api/accounts/leaderboard", "days=56&dataset_type=competitor_monitoring", { shared: false });
  return (
    <Async q={d}>{(r) => (
      <div className="space-y-5">
        <Notice>Consistency score (0 to 100) = 50% share of items above the platform threshold + 35% low view variance + 15% volume. Accounts need at least {r.min_items_to_rank} items in the window to be ranked. Ranked within each platform; the brand roll-up combines platforms.</Notice>
        <ViewsNote />
        {PLATFORMS.map((p) => (
          <Card key={p} title={`${PLATFORM_LABEL[p]}: top 10 most consistent`} pad={false}>
            <DataTable data={r.leaderboard[p] ?? []} empty="No account has enough items yet." columns={[
              { header: "#", cell: ({ row }: any) => row.index + 1 }, { header: "Account", cell: ({ row }: any) => <span>@{row.original.creator} {row.original.is_own && <Badge tone="brass">own</Badge>}</span> },
              { header: "Brand", accessorKey: "brand" }, { header: "Items", cell: ({ row }: any) => <span className="tnum">{row.original.items}</span> },
              { header: "Median views", cell: ({ row }: any) => <span className="tnum">{compact(row.original.median_views)}</span> },
              { header: "Above threshold", cell: ({ row }: any) => <span className="tnum">{Math.round(row.original.share_above_threshold * 100)}%</span> },
              { header: "Score", cell: ({ row }: any) => <b className="tnum">{row.original.consistency_score?.toFixed(0)}</b> }]} /></Card>))}
        <Card title="Brand roll-up across platforms" pad={false}><DataTable data={r.brand_rollup} empty="No brands ranked yet." columns={[
          { header: "Brand", accessorKey: "brand" }, { header: "Platforms", cell: ({ row }: any) => row.original.platforms.join(", ") },
          { header: "Items", cell: ({ row }: any) => <span className="tnum">{row.original.items}</span> }, { header: "Score", cell: ({ row }: any) => <b className="tnum">{row.original.consistency_score?.toFixed(0)}</b> }]} /></Card>
      </div>)}</Async>
  );
}

function Growth() {
  const d = useApi<any>("/api/accounts/leaderboard", "days=56&dataset_type=competitor_monitoring", { shared: false });
  return (
    <Async q={d}>{(r) => (
      <div className="space-y-5">
        {r.history_note && <Notice tone="warn">{r.history_note}</Notice>}
        <Card title="Growing reach: recent vs previous half of the window (median views)" pad={false}><DataTable data={r.growing} empty="Not enough items in both halves of the window yet." columns={[
          { header: "Platform", cell: ({ row }: any) => <PlatformBadge p={row.original.platform} /> }, { header: "Account", cell: ({ row }: any) => `@${row.original.creator}` },
          { header: "Recent items", cell: ({ row }: any) => <span className="tnum">{row.original.recent_items}</span> }, { header: "Previous items", cell: ({ row }: any) => <span className="tnum">{row.original.previous_items}</span> },
          { header: "Median views change", cell: ({ row }: any) => <b className={`tnum ${row.original.reach_growth >= 0 ? "text-[color:var(--good)]" : "text-[color:var(--bad)]"}`}>{row.original.reach_growth >= 0 ? "▲" : "▼"} {Math.abs(row.original.reach_growth * 100).toFixed(0)}%</b> }]} /></Card>
        {r.history_ok && <Card title="Follower growth (snapshots)" pad={false}><DataTable data={r.follower_growth} columns={[
          { header: "Platform", cell: ({ row }: any) => <PlatformBadge p={row.original.platform} /> }, { header: "Account", cell: ({ row }: any) => `@${row.original.creator}` },
          { header: "Followers", cell: ({ row }: any) => <span className="tnum">{compact(row.original.followers)}</span> }, { header: "Growth", cell: ({ row }: any) => <span className="tnum">{(row.original.growth * 100).toFixed(1)}%</span> }]} /></Card>}
        <Card title="Topics competitors publish repeatedly (2+ posts)">
          <div className="grid gap-4 md:grid-cols-3">{PLATFORMS.map((p) => (
            <div key={p}><PlatformBadge p={p} /><ul className="mt-2 space-y-1 text-sm">
              {(r.repeated_topics[p]?.category ?? []).slice(0, 6).map((t: any) => <li key={t.name} className="flex justify-between"><span>{t.name}</span><span className="tnum text-ink-soft">{t.items} posts · {t.accounts} acct</span></li>)}
              {!(r.repeated_topics[p]?.category ?? []).length && <li className="text-ink-soft">None yet</li>}</ul></div>))}</div>
        </Card>
      </div>)}</Async>
  );
}

function Momentum() {
  const c = useApi<any>("/api/trends/countries", "days=28&dataset_type=competitor_monitoring", { shared: false });
  const t = useApi<any>("/api/trends/topics", "days=28&dataset_type=competitor_monitoring", { shared: false });
  const tbl = (r: any, label: string) => <Card title={label} pad={false}><DataTable data={r.rows.slice(0, 10)} empty="Not enough weekly data yet." columns={[
    { header: "Name", accessorKey: "name" }, ...[0, 1, 2, 3].map((i) => ({ header: r.weeks[i], cell: ({ row }: any) => <span className="tnum">{row.original.weeks_items[i]}</span> })),
    { header: "Momentum (views)", cell: ({ row }: any) => row.original.momentum == null ? "n/a" : <b className={`tnum ${row.original.momentum >= 0 ? "text-[color:var(--good)]" : "text-[color:var(--bad)]"}`}>{row.original.momentum >= 0 ? "▲" : "▼"} {Math.abs(row.original.momentum * 100).toFixed(0)}%</b> }]} /></Card>;
  return <div className="space-y-5"><p className="text-sm text-ink-soft">Items per week published by tracked accounts, last 4 weeks. Momentum compares this week's views with last week's.</p>
    <Async q={c}>{(r) => tbl(r, "Countries")}</Async><Async q={t}>{(r) => tbl(r, "Topics")}</Async></div>;
}

function Fresh() {
  const d = useQuery({ queryKey: ["new"], queryFn: () => api<any>("/api/monitoring/new?days=7") });
  return <Async q={d as any}>{(r: any) => <Card title={`New since ${r.since.slice(0, 10)}`} pad={false}><DataTable data={r.items} empty="Nothing new in the last 7 days." columns={[
    { header: "Platform", cell: ({ row }: any) => <PlatformBadge p={row.original.platform} /> }, { header: "Account", cell: ({ row }: any) => `@${row.original.creator}` },
    { header: "Caption", cell: ({ row }: any) => <span className="line-clamp-2 max-w-[360px]">{row.original.caption}</span> }, { header: "Views", cell: ({ row }: any) => <span className="tnum">{compact(row.original.views)}</span> },
    { header: "First seen", cell: ({ row }: any) => <span className="text-xs">{dateTime(row.original.first_seen_date)}</span> }]} /></Card>}</Async>;
}

export default function Accounts() {
  const [tab, setTab] = useState("watchlist");
  return (
    <div className="space-y-2">
      <PageTitle title="Account Tracker" sub="The 30 to 50 account watchlist across platforms: leaderboard, growth, momentum and new posts. Uses the competitor-monitoring dataset." />
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "watchlist", label: "Watchlist & brands" }, { id: "leaderboard", label: "Consistency leaderboard" }, { id: "growth", label: "Growth" }, { id: "momentum", label: "Momentum" }, { id: "new", label: "New posts" }]} />
      {tab === "watchlist" && <Watchlist />}{tab === "leaderboard" && <Leaderboard />}{tab === "growth" && <Growth />}{tab === "momentum" && <Momentum />}{tab === "new" && <Fresh />}
    </div>
  );
}
