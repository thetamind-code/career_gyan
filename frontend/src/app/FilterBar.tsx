import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Play, RotateCcw, SlidersHorizontal } from "lucide-react";
import { api } from "../lib/api";
import { PLATFORMS, PLATFORM_LABEL, PLATFORM_COLOR, compact, dateShort } from "../lib/format";
import { useFilters } from "../lib/filters";
import { Btn, inputCls, useToast } from "../lib/ui";
import { useApi } from "../lib/Query";

export default function FilterBar() {
  const { f, set, reset, q } = useFilters();
  const toast = useToast();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const facets = useQuery({ queryKey: ["facets"], queryFn: () => api<any>("/api/contents/facets") });
  const kp = useApi<any>("/api/contents/kpis");

  const run = useMutation({
    mutationFn: async () => {
      await api("/api/contents/enrich", { method: "POST" });
      for (let i = 0; i < 40; i++) { const s = await api<any>("/api/contents/enrich/status"); if (!s.running) break; await new Promise((r) => setTimeout(r, 750)); }
      for (const ex of ["A", "C", "D", "B"]) await api(`/api/exercises/${ex}/run?${q}`, { method: "POST" });
    },
    onSuccess: () => { toast("Analysis complete. Interpretations are updated on each page."); qc.invalidateQueries(); },
    onError: (e: Error) => toast(e.message, true),
  });

  const togglePlatform = (p: string) => {
    const has = f.platform.includes(p);
    const next = has ? f.platform.filter((x) => x !== p) : [...f.platform, p];
    set({ platform: next.length ? next : [p] });
  };
  const viral = f.dataset_type === "viral_discovery";
  const win = kp.data ? `${dateShort(kp.data.window?.[0])} – ${dateShort(kp.data.window?.[1])}` : "";
  const mv = kp.data?.min_views as Record<string, number> | undefined;

  return (
    <div className="mb-5 mt-5 overflow-hidden rounded-lg border border-line bg-surface">
      <div className="flex flex-wrap items-center gap-2 px-4 py-2.5">
        <div className="inline-flex rounded-md border border-line p-0.5" role="group" aria-label="Dataset">
          {([["viral_discovery", "Viral Discovery"], ["competitor_monitoring", "Competitor Monitoring"]] as const).map(([v, l]) => (
            <button key={v} aria-pressed={f.dataset_type === v} onClick={() => set({ dataset_type: v })}
              className={`min-h-8 rounded px-3 text-xs font-medium ${f.dataset_type === v ? "bg-primary text-white" : "text-ink-soft hover:text-ink"}`}>{l}</button>
          ))}
        </div>
        <div className="flex items-center gap-1" role="group" aria-label="Platforms">
          {PLATFORMS.filter((p) => p === "instagram").map((p) => (
            <button key={p} aria-pressed={f.platform.includes(p)} onClick={() => togglePlatform(p)}
              className={`inline-flex min-h-8 items-center gap-1.5 rounded-md border px-2.5 text-xs font-medium ${f.platform.includes(p) ? "border-ink-soft bg-paper text-ink" : "border-line text-ink-soft/70"}`}>
              <span className="h-2 w-2 rounded-full" style={{ background: f.platform.includes(p) ? PLATFORM_COLOR[p] : "var(--line)" }} />{PLATFORM_LABEL[p]}
            </button>
          ))}
        </div>
        <select aria-label="Date range" className={`${inputCls} !w-auto !py-1.5`} value={String(f.days)} onChange={(e) => set({ days: e.target.value === "custom" ? "custom" : Number(e.target.value) })}>
          <option value="7">Last 7 days</option><option value="14">Last 14 days</option><option value="30">Last 30 days</option><option value="custom">Custom</option>
        </select>
        {f.days === "custom" && <>
          <input aria-label="From" type="date" className={`${inputCls} !w-auto !py-1.5`} value={f.date_from} onChange={(e) => set({ date_from: e.target.value })} />
          <input aria-label="To" type="date" className={`${inputCls} !w-auto !py-1.5`} value={f.date_to} onChange={(e) => set({ date_to: e.target.value })} />
        </>}
        <button onClick={() => setOpen(!open)} aria-expanded={open} className="inline-flex min-h-8 items-center gap-1.5 rounded-md border border-line px-2.5 text-xs font-medium text-ink-soft hover:text-ink">
          <SlidersHorizontal className="h-3.5 w-3.5" />More filters
        </button>
        <div className="ml-auto flex items-center gap-2">
          <Btn small variant="ghost" onClick={reset} title="Reset filters"><RotateCcw className="h-3.5 w-3.5" /></Btn>
          <Btn small onClick={() => run.mutate()} disabled={run.isPending}><Play className="h-3.5 w-3.5" />{run.isPending ? "Running…" : "Run analysis"}</Btn>
        </div>
      </div>
      {open && (
        <div className="grid gap-3 border-t border-line px-4 py-3 sm:grid-cols-2 sm:px-8 lg:grid-cols-5">
          <label className="text-xs font-medium text-ink-soft">Minimum views
            <input className={`${inputCls} mt-1`} inputMode="numeric" disabled={!viral} placeholder={viral ? "per-platform default (500,000)" : "not used for monitoring"} value={f.min_views} onChange={(e) => set({ min_views: e.target.value })} /></label>
          <label className="text-xs font-medium text-ink-soft">Country
            <select className={`${inputCls} mt-1`} value={f.country} onChange={(e) => set({ country: e.target.value })}><option value="">All countries</option>{facets.data?.countries.map((c: string) => <option key={c}>{c}</option>)}</select></label>
          <label className="text-xs font-medium text-ink-soft">Category
            <select className={`${inputCls} mt-1`} value={f.category} onChange={(e) => set({ category: e.target.value })}><option value="">All categories</option>{facets.data?.categories.map((c: string) => <option key={c}>{c}</option>)}</select></label>
          <label className="text-xs font-medium text-ink-soft">Audience
            <select className={`${inputCls} mt-1`} value={f.audience} onChange={(e) => set({ audience: e.target.value as "" | "student" | "parent" })}><option value="">All</option><option value="student">Students</option><option value="parent">Parents</option></select></label>
          <label className="flex items-end gap-2 pb-2 text-xs font-medium text-ink-soft"><input type="checkbox" checked={f.include_long_form} onChange={(e) => set({ include_long_form: e.target.checked })} />Include long-form videos</label>
        </div>
      )}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-line bg-paper/60 px-4 py-1.5 text-xs text-ink-soft">
        <span className="font-medium text-ink">{viral ? "Viral discovery" : "Competitor monitoring"}</span>
        <span>Tier: <b className="text-ink">{f.tier}</b>{f.tier === "relaxed" && <button className="ml-2 underline" onClick={() => set({ tier: "strict" })}>back to strict</button>}</span>
        {win && <span>Window: {win}</span>}
        {viral && mv && <span>Min views: {f.platform.filter((p) => p === "instagram").map((p) => `${PLATFORM_LABEL[p]} ${compact(mv[p])}`).join(" · ")}</span>}
        <span>{f.include_long_form ? "Short + long-form" : "Short-form only"}</span>
        {f.country && <span>Country: {f.country}</span>}{f.category && <span>Category: {f.category}</span>}{f.audience && <span>Audience: {f.audience}</span>}
      </div>
    </div>
  );
}
