/* eslint-disable @typescript-eslint/no-explicit-any -- API payloads are untyped JSON */
import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, CheckCircle2, ChevronLeft, ChevronRight, ChevronsUpDown, GripVertical, Play, PlugZap, Search, Settings2, XCircle } from "lucide-react";
import { api } from "../../lib/api";
import { PLATFORM_COLOR, compact, dateShort, dateTime, num } from "../../lib/format";
import { Badge, Btn, Card, ErrorBox, Loading, Modal, Notice, inputCls, useToast } from "../../lib/ui";
import { ErrorLogPanel, ErrorLogSwitch } from "../ErrorLog";

const lines = (s: string) => s.split(/[\n,]/).map((x) => x.trim()).filter(Boolean);
const DATASETS = [["viral_discovery", "Viral discovery"], ["competitor_monitoring", "Competitor monitoring"]] as const;

function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <label className="block text-xs font-medium text-ink-soft">{label}
      <div className="mt-1 text-sm font-normal text-ink">{children}</div>
      {hint && <span className="mt-1 block text-[11px] font-normal leading-snug">{hint}</span>}
    </label>
  );
}

function useConnectors() {
  return useQuery({ queryKey: ["connectors"], queryFn: () => api<any[]>("/api/connectors") });
}

function Row({ k, children }: { k: string; children: React.ReactNode }) {
  return <div className="flex justify-between gap-3 text-xs"><dt className="text-ink-soft">{k}</dt><dd className="text-right font-medium">{children}</dd></div>;
}

function ConnectorCard({ c, onConfigure, onStarted }: { c: any; onConfigure: () => void; onStarted: (id: number) => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const test = useMutation({
    mutationFn: () => api<any>(`/api/connectors/${c.kind}/test`, { method: "POST" }),
    onSuccess: (r) => { qc.setQueryData(["connectors"], (old: any[] | undefined) => old?.map((x) => (x.kind === r.kind ? r : x))); },
    onError: (e: Error) => toast(e.message, true),
  });
  const run = useMutation({
    mutationFn: () => api<any>(`/api/connectors/${c.kind}/run`, { method: "POST", body: {} }),
    onSuccess: (r) => { onStarted(r.batch_id); toast("Collection started."); qc.invalidateQueries({ queryKey: ["batches"] }); qc.invalidateQueries({ queryKey: ["connectors"] }); },
    onError: (e: Error) => toast(e.message, true),
  });
  const cfg = c.config;
  const isApify = c.kind === "apify";
  const nTargets = isApify ? cfg.targets.length : cfg.fb_page_ids.length + cfg.ig_user_ids.length;
  const t = c.last_test;
  const status = !c.has_secret ? <Badge>Not configured</Badge> : !c.configured ? <Badge tone="warn">Add targets</Badge>
    : !c.enabled ? <Badge>Disabled</Badge> : t ? <Badge tone={t.ok ? "good" : "warn"}>{t.ok ? "Connected" : "Test failed"}</Badge> : <Badge tone="brass">Saved, not tested</Badge>;
  const why = !c.has_secret ? "Add an API token first" : !c.configured ? "Add at least one target first" : !c.enabled ? "Connector is disabled" : "";
  return (
    <Card title={<span className="inline-flex items-center gap-2"><PlugZap className="h-4 w-4 text-accent" />{c.label}</span>} actions={status}>
      <p className="mb-3 text-sm text-ink-soft">{isApify
        ? "Runs an Apify scraper actor for Instagram accounts, waits for it, then loads the results. Works for competitor accounts."
        : "Reads Reels and videos from Facebook Pages and Instagram professional accounts you own or manage, including view counts."}</p>
      <dl className="space-y-1.5 rounded-md border border-line bg-paper px-3 py-2.5">
        <Row k="API token">{c.has_secret ? <code>{c.secret_hint}</code> : <span className="text-ink-soft">not set</span>}</Row>
        {isApify ? <>
          <Row k="Actor"><span className="break-all">{cfg.actor_id}</span></Row>
          <Row k="Platform"><span className="capitalize">{cfg.platform}</span></Row>
          <Row k="Targets">{nTargets}</Row>
        </> : <>
          <Row k="API version">{cfg.api_version}</Row>
          <Row k="Facebook Pages">{cfg.fb_page_ids.length}</Row>
          <Row k="Instagram accounts">{cfg.ig_user_ids.length}</Row>
        </>}
        <Row k="Loads into">{cfg.dataset_type === "viral_discovery" ? "Viral discovery" : "Competitor monitoring"}</Row>
        <Row k="Last run">{c.last_run_at ? <>{dateTime(c.last_run_at)}{c.last_batch_id ? ` · batch #${c.last_batch_id}` : ""}</> : <span className="text-ink-soft">never</span>}</Row>
      </dl>
      {t && (
        <div className={`mt-3 flex items-start gap-2 text-xs ${t.ok ? "text-green-800" : "text-red-800"}`} role="status">
          {t.ok ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" /> : <XCircle className="mt-0.5 h-4 w-4 shrink-0" />}
          <div><div>{t.message} <span className="text-ink-soft">({dateTime(t.at)})</span></div>
            {!isApify && t.detail?.targets?.filter((x: any) => !x.ok).map((x: any) => <div key={x.target} className="mt-0.5">{x.platform} {x.target}: {x.error}</div>)}
          </div>
        </div>)}
      <div className="mt-4 flex flex-wrap gap-2">
        <Btn variant="ghost" onClick={onConfigure}><Settings2 className="h-4 w-4" />Configure</Btn>
        <Btn variant="ghost" disabled={!c.has_secret || test.isPending} onClick={() => test.mutate()}>{test.isPending ? "Testing…" : "Test connection"}</Btn>
        <Btn disabled={!!why || run.isPending} title={why} onClick={() => run.mutate()}><Play className="h-4 w-4" />{run.isPending ? "Starting…" : "Run now"}</Btn>
      </div>
    </Card>
  );
}

function useSave(kind: string, onDone: () => void, onStarted?: (id: number) => void) {
  const qc = useQueryClient();
  const toast = useToast();
  return useMutation({
    mutationFn: async ({ body, thenTest, thenRun }: { body: any; thenTest?: boolean; thenRun?: boolean }) => {
      let r = await api<any>(`/api/connectors/${kind}`, { method: "PUT", body });
      if (thenTest) r = await api<any>(`/api/connectors/${kind}/test`, { method: "POST" });
      let batchId: number | undefined;
      if (thenRun) { batchId = (await api<any>(`/api/connectors/${kind}/run`, { method: "POST", body: {} })).batch_id; r = (await api<any[]>("/api/connectors")).find((x) => x.kind === kind); }
      return { r, thenRun, batchId };
    },
    onSuccess: ({ r, thenRun, batchId }) => {
      if (batchId != null) onStarted?.(batchId);
      qc.setQueryData(["connectors"], (old: any[] | undefined) => old?.map((x) => (x.kind === r.kind ? r : x)));
      if (thenRun) qc.invalidateQueries({ queryKey: ["batches"] });
      toast(thenRun ? "Collection started." : "Connector saved."); onDone();
    },
    onError: (e: Error) => toast(e.message, true),
  });
}

function SecretField({ c, value, onChange, label }: { c: any; value: string; onChange: (v: string) => void; label: string }) {
  return (
    <Field label={label} hint={c.has_secret ? `A token is saved (${c.secret_hint}). Leave blank to keep it, or paste a new one to replace it. Tokens are stored encrypted and never shown again.` : "Stored encrypted. It is never shown again after saving."}>
      <input type="password" autoComplete="off" spellCheck={false} className={inputCls} value={value} placeholder={c.has_secret ? "•••••••• (saved)" : "Paste token"} onChange={(e) => onChange(e.target.value)} />
    </Field>
  );
}

function DatasetAndWindow({ f, set }: { f: any; set: (p: any) => void }) {
  return (
    <div className="grid gap-4 sm:grid-cols-3">
      <Field label="Load into"><select className={inputCls} value={f.dataset_type} onChange={(e) => set({ dataset_type: e.target.value })}>{DATASETS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
      <Field label="Look-back (days)"><input type="number" min={1} max={365} className={inputCls} value={f.since_days} onChange={(e) => set({ since_days: Number(e.target.value) })} /></Field>
      {f.results_limit !== undefined
        ? <Field label="Max results per target"><input type="number" min={1} max={1000} className={inputCls} value={f.results_limit} onChange={(e) => set({ results_limit: Number(e.target.value) })} /></Field>
        : <Field label="Max videos per target"><input type="number" min={1} max={500} className={inputCls} value={f.max_items_per_target} onChange={(e) => set({ max_items_per_target: Number(e.target.value) })} /></Field>}
    </div>
  );
}

const RANGES = [[1, "Last 24 hours"], [3, "Last 3 days"], [7, "Last 7 days"], [14, "Last 14 days"], [30, "Last 30 days"], [90, "Last 90 days"]] as const;

/** Chip input: Enter, comma or the + Add button adds; pasting several lines or commas adds them all. */
function Chips({ value, onChange, placeholder, prefix = "", clean }: { value: string[]; onChange: (v: string[]) => void; placeholder: string; prefix?: string; clean: (s: string) => string }) {
  const [draft, setDraft] = useState("");
  const add = (raw: string) => {
    const items = raw.split(/[\n,\s]+/).map(clean).filter(Boolean);
    if (items.length) onChange([...value, ...items.filter((x, i) => !value.includes(x) && items.indexOf(x) === i)]);
    setDraft("");
  };
  return (
    <div className="flex min-h-[44px] flex-wrap items-center gap-2 rounded-md border border-line bg-surface p-2 focus-within:ring-2 focus-within:ring-accent/40">
      {value.map((v) => (
        <span key={v} className="inline-flex items-center gap-1 rounded-md border border-line bg-paper px-2 py-1 text-sm">{prefix}{v}
          <button type="button" aria-label={`Remove ${v}`} className="text-ink-soft hover:text-ink" onClick={() => onChange(value.filter((x) => x !== v))}>×</button></span>))}
      <input className="min-w-[140px] flex-1 bg-transparent px-1 py-1 text-sm outline-none" value={draft} placeholder={value.length ? "" : placeholder}
        onChange={(e) => setDraft(e.target.value)} onBlur={() => add(draft)}
        onPaste={(e) => { const s = e.clipboardData.getData("text"); if (/[\n,\s]/.test(s.trim())) { e.preventDefault(); add(s); } }}
        onKeyDown={(e) => { if (e.key === "Enter" || e.key === ",") { e.preventDefault(); add(draft); } else if (e.key === "Backspace" && !draft && value.length) onChange(value.slice(0, -1)); }} />
      <button type="button" className="btn-outline-purple rounded-md border px-2 py-1 text-sm" onClick={() => add(draft)}>+ Add</button>
    </div>
  );
}

function ApifyForm({ c, onClose, onStarted }: { c: any; onClose: () => void; onStarted: (id: number) => void }) {
  const d = c.defaults;
  const [f, setF] = useState<any>({ ...c.config });
  const [secret, setSecret] = useState("");
  const [enabled] = useState(true);
  const [targets, setTargets] = useState<string[]>(c.config.targets);
  const [tags, setTags] = useState<string[]>(c.config.hashtags ?? []);
  const [inputText, setInputText] = useState(JSON.stringify(c.config.input, null, 2));
  const [mapText, setMapText] = useState(JSON.stringify(c.config.field_map, null, 2));
  const [err, setErr] = useState("");
  const set = (p: any) => setF((x: any) => ({ ...x, ...p }));
  const save = useSave("apify", onClose, onStarted);
  const usesTags = inputText.includes("{{hashtags}}");

  const changePlatform = (p: string) => {
    const wasDefaultActor = f.actor_id === d.actors[f.platform];
    const wasDefaultInput = (() => { try { return JSON.stringify(JSON.parse(inputText)) === JSON.stringify(d.inputs[f.platform]); } catch { return false; } })();
    set({ platform: p, ...(wasDefaultActor ? { actor_id: d.actors[p] } : {}) });
    if (wasDefaultInput) setInputText(JSON.stringify(d.inputs[p], null, 2));
  };
  const submit = (thenRun: boolean) => {
    let input: any, field_map: any;
    try { input = JSON.parse(inputText || "null"); if (input !== null && (typeof input !== "object" || Array.isArray(input))) throw new Error(); } catch { setErr("Actor input (Advanced) must be a JSON object."); return; }
    try { field_map = JSON.parse(mapText || "{}"); if (typeof field_map !== "object" || Array.isArray(field_map)) throw new Error(); } catch { setErr("Field overrides (Advanced) must be a JSON object."); return; }
    if (thenRun && !targets.length && !(usesTags && tags.length)) { setErr("Add at least one account to collect from."); return; }
    setErr("");
    save.mutate({ thenRun, body: { enabled, secret: secret || null, config: { ...f, targets, hashtags: tags, input, field_map } } });
  };
  const platformLabel = f.platform === "instagram" ? "Instagram" : "Facebook";
  return (
    <Modal title="Configure Apify" onClose={onClose} wide>
      <div className="space-y-5">
        <SecretField c={c} value={secret} onChange={setSecret} label="Apify API token" />
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Platform the actor scrapes"><select className={inputCls} value={f.platform} onChange={(e) => changePlatform(e.target.value)}><option value="instagram">Instagram</option><option value="facebook">Facebook</option></select></Field>
          <Field label="Actor ID" hint="Format username/actor-name. Default is Apify's own scraper for the platform."><input className={inputCls} value={f.actor_id} onChange={(e) => set({ actor_id: e.target.value })} /></Field>
        </div>

        <div>
          <div className="mb-1 text-xs font-medium text-ink-soft">Target {platformLabel} accounts</div>
          <Chips value={targets} onChange={setTargets} prefix={f.platform === "instagram" ? "@" : ""} placeholder={f.platform === "instagram" ? "studyabroadhub, germany_edu" : "page name or URL"}
            clean={(s) => (s.startsWith("http") ? s.trim() : s.trim().replace(/^@/, "").toLowerCase())} />
          <p className="mt-1 text-[11px] text-ink-soft">Type a username and press Enter, or paste a list. Suggested: 20–30 competitor accounts.</p>
        </div>
        <div>
          <div className="mb-1 text-xs font-medium text-ink-soft">Hashtags (optional)</div>
          <Chips value={tags} onChange={setTags} prefix="#" placeholder="studyabroad, studyinGermany" clean={(s) => s.trim().replace(/^#/, "")} />
          {tags.length > 0 && !usesTags && <p className="mt-1 text-[11px] text-amber-800">The current actor input does not use hashtags. Add <code>{"{{hashtags}}"}</code> to it under Advanced, or choose a hashtag-capable actor.</p>}
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Time range"><select className={inputCls} value={f.since_days} onChange={(e) => set({ since_days: Number(e.target.value) })}>
            {!RANGES.some(([v]) => v === f.since_days) && <option value={f.since_days}>Last {f.since_days} days</option>}
            {RANGES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
          <Field label="Max results per account"><input type="number" min={1} max={1000} className={inputCls} value={f.results_limit} onChange={(e) => set({ results_limit: Number(e.target.value) })} /></Field>
        </div>

        <details className="rounded-md border border-line px-3 py-2 text-sm">
          <summary className="cursor-pointer text-xs font-medium text-ink-soft">Advanced (most people can skip this)</summary>
          <div className="mt-3 space-y-4">
            <Field label="Load into"><select className={`${inputCls} max-w-[260px]`} value={f.dataset_type} onChange={(e) => set({ dataset_type: e.target.value })}>{DATASETS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
            <Field label="Actor input (JSON)" hint="Sent to the actor. Placeholders: {{targets}}, {{target_urls}}, {{hashtags}}, {{limit}}, {{since}}. Field names differ per actor."><textarea rows={5} spellCheck={false} className={`${inputCls} font-mono text-xs`} value={inputText} onChange={(e) => setInputText(e.target.value)} /></Field>
            <Field label="Field overrides (JSON)" hint="Maps the actor's output fields to ours, e.g. {&quot;playsCount&quot;: &quot;views&quot;}."><textarea rows={3} spellCheck={false} className={`${inputCls} font-mono text-xs`} value={mapText} onChange={(e) => setMapText(e.target.value)} /></Field>
            <Field label="Max wait for the run (seconds)"><input type="number" min={30} max={3600} className={`${inputCls} max-w-[160px]`} value={f.max_wait_sec} onChange={(e) => set({ max_wait_sec: Number(e.target.value) })} /></Field>
          </div>
        </details>

        {err && <Notice tone="warn">{err}</Notice>}
        {save.isError && <ErrorBox error={save.error} />}
        <div className="flex flex-wrap justify-end gap-2 border-t border-line pt-4">
          <Btn variant="ghost" onClick={onClose}>Cancel</Btn>
          <Btn variant="ghost" disabled={save.isPending} onClick={() => submit(false)}>Save</Btn>
          <Btn disabled={save.isPending || (!secret && !c.has_secret)} onClick={() => submit(true)}><Play className="h-4 w-4" />{save.isPending ? "Working…" : "Run collection"}</Btn>
        </div>
      </div>
    </Modal>
  );
}

function MetaForm({ c, onClose }: { c: any; onClose: () => void }) {
  const [f, setF] = useState<any>({ ...c.config });
  const [secret, setSecret] = useState("");
  const [enabled, setEnabled] = useState(c.enabled || !c.has_secret);
  const [pages, setPages] = useState(c.config.fb_page_ids.join("\n"));
  const [igs, setIgs] = useState(c.config.ig_user_ids.join("\n"));
  const set = (p: any) => setF((x: any) => ({ ...x, ...p }));
  const save = useSave("meta_api", onClose);
  const toggleEdge = (e: string) => set({ fb_edges: f.fb_edges.includes(e) ? f.fb_edges.filter((x: string) => x !== e) : [...f.fb_edges, e] });
  const submit = (thenTest: boolean) => save.mutate({ thenTest, body: { enabled, secret: secret || null, config: { ...f, fb_page_ids: lines(pages), ig_user_ids: lines(igs) } } });
  return (
    <Modal title="Configure Facebook Graph API" onClose={onClose} wide>
      <div className="space-y-4">
        <Notice>The official API only returns data for accounts you own or manage. For competitor accounts use the Apify connector. Use a long-lived Page access token with <b>pages_show_list</b>, <b>pages_read_engagement</b> and <b>read_insights</b> for Facebook, and <b>instagram_basic</b> and <b>instagram_manage_insights</b> for Instagram.</Notice>
        <SecretField c={c} value={secret} onChange={setSecret} label="Access token" />
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Facebook Page IDs" hint="One per line. Numeric Page IDs."><textarea rows={4} className={inputCls} value={pages} onChange={(e) => setPages(e.target.value)} placeholder="1234567890123" /></Field>
          <Field label="Instagram account IDs" hint="One per line. The Instagram business account ID (not the @username)."><textarea rows={4} className={inputCls} value={igs} onChange={(e) => setIgs(e.target.value)} placeholder="17841400000000000" /></Field>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Graph API version" hint="For example v25.0. Meta retires old versions after about two years."><input className={inputCls} value={f.api_version} onChange={(e) => set({ api_version: e.target.value })} /></Field>
          <div className="space-y-2 text-sm"><div className="text-xs font-medium text-ink-soft">Facebook video sources</div>
            {([["videos", "Page videos"], ["video_reels", "Page Reels"]] as const).map(([v, l]) => (
              <label key={v} className="flex items-center gap-2"><input type="checkbox" checked={f.fb_edges.includes(v)} onChange={() => toggleEdge(v)} />{l}</label>))}
          </div>
        </div>
        <DatasetAndWindow f={f} set={set} />
        <label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={f.fetch_views} onChange={(e) => set({ fetch_views: e.target.checked })} />
          <span>Fetch view counts<span className="block text-xs text-ink-soft">Makes one extra API call per video (Instagram insights <code>views</code>, Facebook <code>total_video_views</code>). Rows without a view count cannot be ranked.</span></span></label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />Enabled (allows Run now)</label>
        {save.isError && <ErrorBox error={save.error} />}
        <div className="flex flex-wrap justify-end gap-2 border-t border-line pt-4">
          <Btn variant="ghost" onClick={onClose}>Cancel</Btn>
          <Btn variant="ghost" disabled={save.isPending} onClick={() => submit(false)}>Save</Btn>
          <Btn disabled={save.isPending || (!secret && !c.has_secret)} onClick={() => submit(true)}>{save.isPending ? "Saving…" : "Save & test"}</Btn>
        </div>
      </div>
    </Modal>
  );
}

const shortUrl = (u: string) => { const s = u.replace(/^https?:\/\/(www\.)?/, ""); return s.length > 30 ? s.slice(0, 28) + "…" : s; };

type SortKey = "url" | "creator" | "published_date" | "data_collected_at" | "views" | "likes" | "comments";
const COLS: { key: SortKey; label: string; right?: boolean }[] = [
  { key: "url", label: "Reel URL" }, { key: "creator", label: "Account" }, { key: "published_date", label: "Published" }, { key: "data_collected_at", label: "Collected" },
  { key: "views", label: "Views", right: true }, { key: "likes", label: "Likes", right: true }, { key: "comments", label: "Comments", right: true }];
const DEFAULT_ORDER = COLS.map((c) => c.key);
const ORDER_KEY = "instaveda_collected_cols";
const loadOrder = (): SortKey[] => {
  try {
    const v = JSON.parse(localStorage.getItem(ORDER_KEY) ?? "null");
    if (Array.isArray(v) && v.length === DEFAULT_ORDER.length && DEFAULT_ORDER.every((k) => v.includes(k))) return v;
  } catch { /* storage blocked or bad JSON */ }
  return DEFAULT_ORDER;
};
const CELLS: Record<SortKey, { cls?: string; f: (r: any) => React.ReactNode; title?: (r: any) => string | undefined }> = {
  url: { f: (r) => <a href={r.url} target="_blank" rel="noreferrer noopener" className="inline-flex items-center gap-2 text-blue-700 hover:underline">
    <span className="h-2 w-2 shrink-0 rounded-full" style={{ background: PLATFORM_COLOR[r.platform] }} aria-label={r.platform} />{shortUrl(r.url)}</a> },
  creator: { cls: "font-medium", f: (r) => `@${r.creator}` },
  published_date: { cls: "whitespace-nowrap", f: (r) => dateShort(r.published_date) },
  data_collected_at: { cls: "whitespace-nowrap", f: (r) => (r.data_collected_at ? dateShort(r.data_collected_at) : "–"),
    title: (r) => (r.data_collected_at ? String(r.data_collected_at).replace("T", " ").slice(0, 16) : undefined) },
  views: { cls: "text-right tabular-nums", f: (r) => compact(r.views) },
  likes: { cls: "text-right tabular-nums", f: (r) => (r.likes_hidden ? <span className="text-ink-soft">Hidden</span> : compact(r.likes)) },
  comments: { cls: "text-right tabular-nums", f: (r) => compact(r.comments) },
};
const PAGE_SIZE = 10;
const selCls = inputCls + " !w-auto";

/** Searchable, filterable, sortable, paginated (10/page) view of the raw rows. All client-side. */
function RawTable({ rows }: { rows: any[] }) {
  const [q, setQ] = useState("");
  const [account, setAccount] = useState("");
  const [ctype, setCtype] = useState("");
  const [platform, setPlatform] = useState("");
  const [minViews, setMinViews] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [sort, setSort] = useState<{ key: SortKey; dir: "asc" | "desc" }>({ key: "published_date", dir: "desc" });
  const [page, setPage] = useState(1);
  const [order, setOrder] = useState<SortKey[]>(loadOrder);
  const [dragKey, setDragKey] = useState<SortKey | null>(null);
  const [overKey, setOverKey] = useState<SortKey | null>(null);
  const [moved, setMoved] = useState("");
  const move = (key: SortKey, to: number) => {
    const next = order.filter((k) => k !== key);
    next.splice(Math.max(0, Math.min(to, next.length)), 0, key);
    setOrder(next);
    try { localStorage.setItem(ORDER_KEY, JSON.stringify(next)); } catch { /* storage blocked */ }
    setMoved(`${COLS.find((c) => c.key === key)?.label} moved to position ${next.indexOf(key) + 1} of ${next.length}`);
  };
  const cols = order.map((k) => COLS.find((c) => c.key === k)!);
  const customOrder = order.join() !== DEFAULT_ORDER.join();

  const opts = useMemo(() => {
    const uniq = (f: (r: any) => string) => [...new Set(rows.map(f).filter(Boolean))].sort();
    return { accounts: uniq((r) => r.creator), types: uniq((r) => r.content_type), platforms: uniq((r) => r.platform) };
  }, [rows]);

  const view = useMemo(() => {
    const term = q.trim().toLowerCase();
    const min = Number(minViews) || 0;
    const out = rows.filter((r) =>
      (!term || `${r.url} ${r.creator}`.toLowerCase().includes(term)) &&
      (!account || r.creator === account) && (!ctype || r.content_type === ctype) && (!platform || r.platform === platform) &&
      (!min || (r.views ?? 0) >= min) &&
      (!from || (r.data_collected_at ?? "").slice(0, 10) >= from) && (!to || (r.data_collected_at ?? "").slice(0, 10) <= to));
    const d = sort.dir === "asc" ? 1 : -1;
    // Missing values (null) always sort last, whichever direction.
    return [...out].sort((a, b) => {
      const x = a[sort.key], y = b[sort.key];
      if (x == null && y == null) return 0;
      if (x == null) return 1;
      if (y == null) return -1;
      return (typeof x === "string" ? x.localeCompare(y) : x - y) * d;
    });
  }, [rows, q, account, ctype, platform, minViews, from, to, sort]);

  const pages = Math.max(1, Math.ceil(view.length / PAGE_SIZE));
  const cur = Math.min(page, pages);
  const slice = view.slice((cur - 1) * PAGE_SIZE, cur * PAGE_SIZE);
  const filtered = !!(q || account || ctype || platform || minViews || from || to);
  const reset = () => { setQ(""); setAccount(""); setCtype(""); setPlatform(""); setMinViews(""); setFrom(""); setTo(""); setPage(1); };
  const on = <T,>(set: (v: T) => void) => (v: T) => { set(v); setPage(1); };
  const toggle = (key: SortKey) => { setSort((s) => (s.key === key ? { key, dir: s.dir === "asc" ? "desc" : "asc" } : { key, dir: key === "creator" || key === "url" ? "asc" : "desc" })); setPage(1); };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end gap-2">
        <label className="relative min-w-[200px] flex-1">
          <span className="sr-only">Search reels</span>
          <Search size={14} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-ink-soft" aria-hidden />
          <input className={inputCls + " pl-8"} placeholder="Search URL or account…" value={q} onChange={(e) => on(setQ)(e.target.value)} />
        </label>
        <label className="text-[11px] text-ink-soft">Account
          <select className={selCls + " mt-0.5 block"} value={account} onChange={(e) => on(setAccount)(e.target.value)}>
            <option value="">All</option>{opts.accounts.map((a) => <option key={a} value={a}>@{a}</option>)}</select></label>
        {opts.platforms.length > 1 && <label className="text-[11px] text-ink-soft">Platform
          <select className={selCls + " mt-0.5 block"} value={platform} onChange={(e) => on(setPlatform)(e.target.value)}>
            <option value="">All</option>{opts.platforms.map((a) => <option key={a} value={a}>{a}</option>)}</select></label>}
        {opts.types.length > 1 && <label className="text-[11px] text-ink-soft">Type
          <select className={selCls + " mt-0.5 block"} value={ctype} onChange={(e) => on(setCtype)(e.target.value)}>
            <option value="">All</option>{opts.types.map((a) => <option key={a} value={a}>{a}</option>)}</select></label>}
        <label className="text-[11px] text-ink-soft">Min views
          <input type="number" min={0} inputMode="numeric" className={selCls + " mt-0.5 block w-28"} placeholder="0" value={minViews} onChange={(e) => on(setMinViews)(e.target.value)} /></label>
        <label className="text-[11px] text-ink-soft">Collected from
          <input type="date" className={selCls + " mt-0.5 block"} value={from} onChange={(e) => on(setFrom)(e.target.value)} /></label>
        <label className="text-[11px] text-ink-soft">Collected to
          <input type="date" className={selCls + " mt-0.5 block"} value={to} onChange={(e) => on(setTo)(e.target.value)} /></label>
        {filtered && <Btn variant="ghost" onClick={reset}>Clear</Btn>}
        {customOrder && <Btn variant="ghost" onClick={() => { setOrder(DEFAULT_ORDER); try { localStorage.removeItem(ORDER_KEY); } catch { /* storage blocked */ } setMoved("Columns reset to the default order"); }}>Reset columns</Btn>}
        <span className="sr-only" role="status">{moved}</span>
      </div>

      <div className="overflow-x-auto rounded-md border border-line">
        <table className="w-full min-w-[640px] text-sm">
          <thead className="bg-paper text-left text-xs font-semibold"><tr>
            {cols.map((c, idx) => {
              const active = sort.key === c.key;
              const Icon = !active ? ChevronsUpDown : sort.dir === "asc" ? ArrowUp : ArrowDown;
              return (
                <th key={c.key} draggable
                  onDragStart={(e) => { setDragKey(c.key); e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", c.key); }}
                  onDragOver={(e) => { if (dragKey) { e.preventDefault(); setOverKey(c.key); } }}
                  onDragLeave={() => setOverKey((k) => (k === c.key ? null : k))}
                  onDrop={(e) => { e.preventDefault(); if (dragKey && dragKey !== c.key) move(dragKey, idx); setDragKey(null); setOverKey(null); }}
                  onDragEnd={() => { setDragKey(null); setOverKey(null); }}
                  className={"cursor-grab px-3 py-2 " + (c.right ? "text-right " : "") + (dragKey === c.key ? "opacity-40 " : "") + (overKey === c.key && dragKey !== c.key ? "bg-surface shadow-[inset_2px_0_0_var(--color-primary)] " : "")}
                  aria-sort={active ? (sort.dir === "asc" ? "ascending" : "descending") : "none"} title="Drag to reorder. Keyboard: Alt + Left / Right arrow.">
                  <button type="button" onClick={() => toggle(c.key)} className={"inline-flex items-center gap-1 hover:text-ink " + (active ? "text-ink" : "")}
                    onKeyDown={(e) => { if (e.altKey && (e.key === "ArrowLeft" || e.key === "ArrowRight")) { e.preventDefault(); const btn = e.currentTarget; move(c.key, idx + (e.key === "ArrowLeft" ? -1 : 1)); requestAnimationFrame(() => btn.focus()); } }}>
                    <GripVertical size={12} className="text-ink-soft" aria-hidden />{c.label}<Icon size={12} className={active ? "" : "text-ink-soft"} aria-hidden /></button>
                </th>);
            })}</tr></thead>
          <tbody>
            {slice.length === 0 && <tr><td colSpan={cols.length} className="px-3 py-6 text-center text-sm text-ink-soft">No reels match these filters.</td></tr>}
            {slice.map((r) => (
              <tr key={r.id} className="border-t border-line">
                {cols.map((c) => <td key={c.key} className={"px-3 py-2 " + (CELLS[c.key].cls ?? "")} title={CELLS[c.key].title?.(r)}>{CELLS[c.key].f(r)}</td>)}</tr>))}
          </tbody>
        </table>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-soft">
        <span aria-live="polite">{view.length === 0 ? "0 results" : `${(cur - 1) * PAGE_SIZE + 1}–${Math.min(cur * PAGE_SIZE, view.length)} of ${num(view.length)}`}
          {filtered && ` (filtered from ${num(rows.length)})`}</span>
        <div className="flex items-center gap-1">
          <button type="button" className="btn-outline-purple rounded border p-1 disabled:opacity-40" disabled={cur <= 1} onClick={() => setPage(cur - 1)} aria-label="Previous page"><ChevronLeft size={14} /></button>
          <span className="px-2">Page {cur} of {pages}</span>
          <button type="button" className="btn-outline-purple rounded border p-1 disabled:opacity-40" disabled={cur >= pages} onClick={() => setPage(cur + 1)} aria-label="Next page"><ChevronRight size={14} /></button>
        </div>
      </div>
    </div>
  );
}

function CollectedData({ id }: { id: number }) {
  const qc = useQueryClient();
  const batch = useQuery({ queryKey: ["batch", id], queryFn: () => api<any>(`/api/ingest/batches/${id}`),
    refetchInterval: (q) => (["done", "failed"].includes(q.state.data?.status) ? false : 2000) });
  const b = batch.data;
  const done = b?.status === "done";
  const items = useQuery({ queryKey: ["batch-items", id], enabled: done, queryFn: () => api<any>(`/api/ingest/batches/${id}/items?limit=5000`) });
  useEffect(() => { if (b && ["done", "failed"].includes(b.status)) qc.invalidateQueries({ queryKey: ["batches"] }); }, [b?.status, qc]);
  const rows: any[] = items.data?.items ?? [];
  return (
    <Card title={<span>Collected data <span className="font-normal text-ink-soft">(raw reel data)</span></span>}
      actions={<span className="text-xs text-ink-soft">Batch #{id}</span>}>
      {(!b || b.status === "queued" || b.status === "running") && (
        <div className="py-6" role="status"><Loading label={b?.message || "Starting collection…"} />
          <p className="text-xs text-ink-soft">Apify runs can take a few minutes. This updates by itself.</p></div>)}
      {b?.status === "failed" && <Notice tone="warn">Collection failed: {b.message || "unknown error"}</Notice>}
      {done && (
        <>
          <p className="mb-3 text-sm text-ink-soft"><b className="text-ink">{num(b.rows_loaded)}</b> items collected
            {b.rows_rejected > 0 && <> · {num(b.rows_rejected)} rejected</>}{b.rows_duplicate > 0 && <> · {num(b.rows_duplicate)} duplicates removed</>}
            {b.message && <span className="mt-1 block text-xs text-amber-800">{b.message}</span>}</p>
          <ErrorLogPanel batchId={id} />
          {items.isLoading ? <Loading /> : rows.length === 0 ? <p className="py-4 text-sm text-ink-soft">Nothing new was loaded. Items may already exist from an earlier run, or were rejected (see Ingest history).</p> : (
            <RawTable rows={rows} />)}
          {items.data && items.data.total > rows.length && <p className="mt-2 text-xs text-ink-soft">Showing the latest {num(rows.length)} of {num(items.data.total)} collected items.</p>}
        </>)}
    </Card>
  );
}

export default function ConnectorsSection() {
  const q = useConnectors();
  const [open, setOpen] = useState<string | null>(null);
  const [watch, setWatch] = useState<number | null>(null);
  // Hidden for now: Facebook Graph API ("meta_api"). Remove it from HIDDEN_CONNECTORS to show it again.
  const HIDDEN_CONNECTORS = ["meta_api"];
  const visible = q.data?.filter((c) => !HIDDEN_CONNECTORS.includes(c.kind));
  const cur = visible?.find((c) => c.kind === open);
  // Stay visible: the run just started, else the most recent connector run (survives reloads and navigation).
  const latest = [...(visible ?? [])].filter((c) => c.last_batch_id).sort((a, b) => String(b.last_run_at).localeCompare(String(a.last_run_at)))[0]?.last_batch_id ?? null;
  const shown = watch ?? latest;
  return (
    <section aria-labelledby="connectors-h" className="space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="connectors-h" className="text-base font-semibold">API connectors</h2>
          <p className="text-sm text-ink-soft">Pull posts straight from a provider instead of uploading a file. Results go through the same cleaning, de-duplication and enrichment as uploads.</p>
        </div>
        <ErrorLogSwitch />
      </div>
      {q.isLoading && <Loading />}
      {q.isError && <ErrorBox error={q.error} />}
      <div className={"grid gap-4 " + ((visible?.length ?? 0) > 1 ? "lg:grid-cols-2" : "")}>
        {visible?.map((c) => <ConnectorCard key={c.kind} c={c} onConfigure={() => setOpen(c.kind)} onStarted={(id) => { setWatch(id); q.refetch(); }} />)}
      </div>
      {shown != null && <CollectedData key={shown} id={shown} />}
      {cur?.kind === "apify" && <ApifyForm c={cur} onClose={() => setOpen(null)} onStarted={(id) => { setWatch(id); q.refetch(); }} />}
      {cur?.kind === "meta_api" && <MetaForm c={cur} onClose={() => setOpen(null)} />}
    </section>
  );
}
