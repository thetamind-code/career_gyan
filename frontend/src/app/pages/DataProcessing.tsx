/* eslint-disable @typescript-eslint/no-explicit-any -- API payloads are untyped JSON */
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Check, Download, Filter, LayoutDashboard, Loader2, Play, Trophy } from "lucide-react";
import { api } from "../../lib/api";
import { loadRules, qs, saveRules, useExportCsv, useExportXlsx, type Rules } from "./processingShared";
import { PLATFORM_COLOR, compact, dateShort, num } from "../../lib/format";
import { Badge, Btn, Card, ErrorBox, Loading, Notice, PageTitle, inputCls } from "../../lib/ui";

const sel = inputCls.replace("w-full", "").trim();

/** Reveals the steps one after another once the numbers arrive (real counts; the pause only makes progress visible). */
function useReveal(total: number, ready: boolean, key: unknown) {
  const [n, setN] = useState(0);
  useEffect(() => {
    if (!ready) { setN(0); return; }
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) { setN(total); return; }
    setN(0);
    const t = setInterval(() => setN((v) => { if (v >= total) { clearInterval(t); return v; } return v + 1; }), 380);
    return () => clearInterval(t);
  }, [ready, total, key]);
  return n;
}

const IDLE_LABELS = ["Collect", "Keep only recent days", "Views threshold", "Remove duplicates", "Categorise", "Export"];

function StepRail({ steps, done, fetching }: { steps: any[]; done: number; fetching: boolean }) {
  const total = steps.length || 6;
  const pct = Math.round((Math.min(done, total) / total) * 100);
  return (
    <Card title="Processing steps" actions={<Badge tone={done >= total ? "good" : "brass"}>{done >= total ? "Complete" : fetching || done > 0 ? "Running" : "Ready"}</Badge>}>
      <div className="mb-4" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label="Processing progress">
        <div className="h-1.5 overflow-hidden rounded-full bg-paper"><div className="h-full rounded-full bg-primary transition-[width] duration-300" style={{ width: `${pct}%` }} /></div>
        <p className="mt-1 text-right text-[11px] text-ink-soft">{pct}%</p>
      </div>
      <ol className="space-y-0">
        {(steps.length ? steps : Array.from({ length: 6 }, () => null)).map((s, i) => {
          const state = i < done ? "done" : i === done && (fetching || done > 0 || steps.length > 0) ? "running" : "pending";
          return (
            <li key={s?.key ?? i} className="relative flex gap-3 pb-5 last:pb-0" aria-current={state === "running" ? "step" : undefined}>
              {i < total - 1 && <span className={`absolute left-[13px] top-7 h-[calc(100%-28px)] w-px ${state === "done" ? "bg-primary" : "bg-line"}`} aria-hidden />}
              <span className={`z-10 grid h-7 w-7 shrink-0 place-items-center rounded-full border text-xs font-semibold ${
                state === "done" ? "border-primary bg-primary text-white" : state === "running" ? "border-primary bg-surface text-primary" : "border-line bg-surface text-ink-soft"}`}>
                {state === "done" ? <Check className="h-4 w-4" aria-hidden /> : state === "running" ? <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden /> : i + 1}
              </span>
              <div className="min-w-0 flex-1">
                <p className={`text-sm font-medium ${state === "pending" ? "text-ink-soft" : "text-ink"}`}>{s?.label ?? IDLE_LABELS[i]}<span className="sr-only"> — {state}</span></p>
                {s && <p className="text-xs text-ink-soft">{s.detail}</p>}
                {s && state === "done" && (
                  <p className="tnum mt-1 text-xs font-medium text-ink">
                    {s.key === "collect" ? <>{num(s.out)} posts</> : s.key === "categorise" ? <>{num(s.done)} of {num(s.out)} fully categorised{s.classified_now > 0 && <span className="text-ink-soft"> ({num(s.classified_now)} classified just now)</span>}</>
                      : s.key === "export" ? <>{num(s.out)} reels ready</> : <>{num(s.in)} → {num(s.out)}{s.removed != null && s.removed > 0 && <span className="text-ink-soft"> ({num(s.removed)} removed)</span>}</>}
                  </p>)}
              </div>
            </li>);
        })}
      </ol>
    </Card>
  );
}

function Rule({ children }: { children: React.ReactNode }) {
  return <li className="flex items-start gap-2.5 text-sm"><span className="mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full bg-green-600 text-white"><Check className="h-3.5 w-3.5" aria-hidden /></span><div className="min-w-0 flex-1">{children}</div></li>;
}

function RulesCard({ draft, setDraft, run, dirty, running, cover }: { draft: Rules; setDraft: (r: Rules) => void; run: () => void; dirty: boolean; running: boolean; cover: any }) {
  const set = (p: Partial<Rules>) => setDraft({ ...draft, ...p });
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3"><Filter className="h-5 w-5 text-primary" aria-hidden /><h2 className="text-base font-semibold">Process, Filter &amp; Categorise</h2></div>
      <ul className="space-y-3">
        <Rule>
          <label className="flex flex-wrap items-center gap-2">Keep only last
            <input type="number" min={1} max={730} className={sel + " w-20"} value={draft.days} aria-label="Days to keep"
              onChange={(e) => set({ days: Math.max(1, Math.min(730, Number(e.target.value) || 1)) })} />days</label>
          <label className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-ink-soft">counted back from
            <select className={sel + " !py-1 text-xs"} value={draft.anchor} onChange={(e) => set({ anchor: e.target.value })}>
              <option value="data">latest collection date</option><option value="today">today</option></select></label>
        </Rule>
        <Rule><label className="flex flex-wrap items-center gap-2">Views &gt;
          <input type="number" min={0} step={50000} className={sel + " w-32"} value={draft.min_views} aria-label="Minimum views"
            onChange={(e) => set({ min_views: Math.max(0, Number(e.target.value) || 0) })} /></label></Rule>
        <Rule>Remove duplicates <span className="block text-xs text-ink-soft">The same reel URL is kept once (best-performing copy).</span></Rule>
        <Rule>Categorise by:
          <ul className="mt-1.5 list-disc space-y-0.5 pl-5 text-xs text-ink-soft">
            <li>Country (Germany, UK, Ireland, etc.){cover && <span className="tnum"> · {num(cover.country)}/{num(cover.n)}</span>}</li>
            <li>Topic (Scholarship, Visa, Jobs, etc.){cover && <span className="tnum"> · {num(cover.topic)}/{num(cover.n)}</span>}</li>
            <li>Audience (Student / Parent){cover && <span className="tnum"> · {num(cover.audience)}/{num(cover.n)}</span>}</li></ul></Rule>
      </ul>
      <div className="flex flex-wrap gap-2 border-t border-line pt-3">
        <label className="text-[11px] text-ink-soft">Platform
          <select className={sel + " mt-0.5 block"} value={draft.platform} onChange={(e) => set({ platform: e.target.value })}>
            <option value="all">All</option><option value="instagram">Instagram</option><option value="facebook">Facebook</option><option value="youtube">YouTube</option></select></label>
        <label className="text-[11px] text-ink-soft">Data source
          <select className={sel + " mt-0.5 block"} value={draft.dataset} onChange={(e) => set({ dataset: e.target.value })}>
            <option value="all">All data</option><option value="viral_discovery">Viral discovery</option><option value="competitor_monitoring">Competitor monitoring</option></select></label>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <Btn onClick={run} disabled={running}>{running ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <Play className="h-4 w-4" aria-hidden />}{running ? "Processing…" : "Run processing"}</Btn>
        {dirty && !running && <span className="text-xs text-amber-800" role="status">Rules changed. Run processing to apply them.</span>}
      </div>
    </div>
  );
}

function TopReels({ reels, total }: { reels: any[]; total: number }) {
  return (
    <div className="overflow-hidden rounded-lg border border-line">
      <div className="bg-green-100 px-4 py-2.5 text-sm font-semibold text-green-950">Filtered Top Reels</div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[380px] text-sm">
          <thead className="text-left text-xs font-semibold"><tr className="border-b border-line">
            <th className="px-3 py-2">Account</th><th className="px-3 py-2 text-right">Views</th><th className="px-3 py-2 text-right">Likes</th><th className="px-3 py-2">Country</th></tr></thead>
          <tbody>
            {reels.length === 0 && <tr><td colSpan={4} className="px-3 py-6 text-center text-ink-soft">No reels match these rules. Widen the days or lower the views threshold.</td></tr>}
            {reels.slice(0, 10).map((r) => (
              <tr key={r.id} className="border-t border-line">
                <td className="px-3 py-2 font-medium"><a href={r.url} target="_blank" rel="noreferrer noopener" className="inline-flex items-center gap-2 hover:underline" title={r.url}>
                  <span className="h-2 w-2 shrink-0 rounded-full" style={{ background: PLATFORM_COLOR[r.platform] }} aria-label={r.platform} /><span>@{r.creator ?? "unknown"}<span className="block text-[11px] font-normal text-ink-soft">{r.topic ?? "Unclassified"}</span></span></a></td>
                <td className="tnum px-3 py-2 text-right">{compact(r.views)}</td>
                <td className="tnum px-3 py-2 text-right">{r.likes_hidden || r.likes == null ? <span className="text-ink-soft">–</span> : compact(r.likes)}</td>
                <td className="px-3 py-2 text-xs">{r.country ?? <span className="text-ink-soft">Unclassified</span>}</td></tr>))}
          </tbody>
        </table>
      </div>
      {total > 10 && <p className="border-t border-line px-3 py-2 text-xs text-ink-soft">Top 10 of {num(total)}. All {num(total)} go into the Excel export.</p>}
    </div>
  );
}


export default function DataProcessing() {
  const [draft, setDraft] = useState<Rules>(loadRules);
  const [applied, setApplied] = useState<Rules>(loadRules);
  const [runId, setRunId] = useState(0);
  // Nothing runs on page load: the query starts only when the user presses "Run processing" (runId > 0).
  const q = useQuery({ queryKey: ["processing", applied, runId], queryFn: () => api<any>(`/api/processing/run?${qs(applied)}&classify=true`), enabled: runId > 0, staleTime: 0, gcTime: 0 });
  const d = q.data;
  const steps: any[] = d?.steps ?? [];
  const done = useReveal(steps.length || 6, !!d && !q.isFetching, d?.as_of + String(runId));
  const dirty = JSON.stringify(draft) !== JSON.stringify(applied);
  const run = () => { setApplied(draft); saveRules(draft); setRunId((v) => v + 1); };
  const finished = !!d && !q.isFetching && done >= (steps.length || 6);
  const cover = d ? { n: d.kpis.reels, ...d.kpis.categorised } : null;
  const live = useRef<HTMLParagraphElement>(null);

  const exp = useExportXlsx(applied);
  const csv = useExportCsv(applied);

  return (
    <div>
      <PageTitle title="Data Processing">
        {finished && (
          <div className="flex flex-wrap gap-2" style={{ zoom: 0.95 }}>
            <Btn variant="ghost" onClick={csv.run} disabled={csv.busy || d.kpis.reels === 0} title="Processed reels as plain CSV, ready to paste or upload into an LLM"><Download className="h-4 w-4" aria-hidden />Download CSV</Btn>
            <Btn variant="ghost" onClick={exp.run} disabled={exp.busy}><Download className="h-4 w-4" aria-hidden />Export to Excel</Btn></div>)}
      </PageTitle>
      <p ref={live} className="sr-only" role="status">{finished ? `Processing complete. ${d?.kpis.reels ?? 0} reels.` : ""}</p>
      {q.isError && <ErrorBox error={q.error} />}
      <div className="grid gap-5 lg:grid-cols-[270px_minmax(0,1fr)]">
        <StepRail steps={steps} done={done} fetching={q.isFetching} />
        <div className="min-w-0 space-y-5">
          <Card>
            <div className="grid gap-6 xl:grid-cols-[280px_minmax(0,1fr)]">
              <RulesCard draft={draft} setDraft={setDraft} run={run} dirty={dirty} running={q.isFetching || (!!d && !finished)} cover={finished ? cover : null} />
              <div className="min-w-0">{!d ? (runId === 0 ? <div className="grid h-full min-h-[200px] place-items-center rounded-lg border border-dashed border-line px-4 text-center text-sm text-ink-soft">Set the rules, then press Run processing. Nothing is processed until you do.</div> : <Loading label="Processing…" />) : finished ? <TopReels reels={d.reels} total={d.kpis.reels} /> : <div className="grid h-full min-h-[200px] place-items-center rounded-lg border border-dashed border-line text-sm text-ink-soft"><Loading label="Filtering and categorising…" /></div>}</div>
            </div>
            {finished && d.truncated && <div className="mt-4"><Notice tone="warn">More than 20,000 reels match. Only the top 20,000 by views are processed.</Notice></div>}
            {finished && d.kpis.reels === 0 && d.steps[0].out > 0 && <div className="mt-4"><Notice>
              {d.steps[1].out === 0 ? <>No posts were published in the last {d.params.days} days (counted back from {dateShort(d.as_of)}). Try a longer window.</>
                : <>{num(d.steps[1].out)} posts fall in the window but none have more than {num(d.params.min_views)} views. Try a lower threshold.</>}</Notice></div>}
            {finished && d.steps[4].no_text > 0 && <div className="mt-4"><Notice tone="warn">
              {num(d.steps[4].no_text)} of {num(d.kpis.reels)} reels have no caption text, so their country and topic cannot be detected. If your connector should return captions, check its field mapping (Upload &amp; Ingest → API connectors → Apify).</Notice></div>}
            {finished && d.steps[0].out === 0 && <div className="mt-4"><Notice>There is no collected data yet. Collect or upload posts on Upload &amp; Ingest first.</Notice></div>}
          </Card>
          {finished && d.kpis.reels > 0 && (
            <Card><div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-sm text-ink-soft"><b className="text-ink">{num(d.kpis.reels)} reels</b> are ready. Open the Dashboard to see the charts, or export the workbook.</p>
              <Link to="/app/dashboard" className="inline-flex min-h-10 items-center gap-2 rounded-md bg-primary px-4 text-sm font-medium text-white hover:bg-primary-hover"><LayoutDashboard className="h-4 w-4" aria-hidden />Open Dashboard</Link></div></Card>)}
          <p className="flex items-center gap-2 text-xs text-ink-soft"><Trophy className="h-3.5 w-3.5" aria-hidden />Views are compared as reported by each platform; as of {d ? dateShort(d.as_of) : "–"}.</p>
        </div>
      </div>
    </div>
  );
}
