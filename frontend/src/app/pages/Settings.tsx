/* eslint-disable @typescript-eslint/no-explicit-any -- API payloads are untyped JSON */
import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { Badge, Btn, Card, Notice, PageTitle, inputCls, useToast } from "../../lib/ui";

export default function Settings() {
  const toast = useToast(); const qc = useQueryClient();
  const done = (m: string) => () => { toast(m); qc.invalidateQueries(); };
  const fail = (e: Error) => toast(e.message, true);
  const ps = useQuery({ queryKey: ["ps"], queryFn: () => api<any[]>("/api/config/platform-settings") });
  const filt = useQuery({ queryKey: ["filt"], queryFn: () => api<any>("/api/config/filters") });
  const kw = useQuery({ queryKey: ["kw"], queryFn: () => api<any[]>("/api/config/keywords") });
  const th = useQuery({ queryKey: ["th"], queryFn: () => api<any[]>("/api/config/audience-themes") });
  const co = useQuery({ queryKey: ["co"], queryFn: () => api<any[]>("/api/config/countries") });
  const map = useQuery({ queryKey: ["mapping"], queryFn: () => api<any>("/api/config/column-mapping") });
  const llm = useQuery({ queryKey: ["llm"], queryFn: () => api<any>("/api/config/llm") });

  const [rows, setRows] = useState<any[]>([]); const [presets, setPresets] = useState<any[]>([]);
  const [kwText, setKwText] = useState(""); const [thText, setThText] = useState(""); const [coText, setCoText] = useState(""); const [aliases, setAliases] = useState<Record<string, string>>({});
  useEffect(() => { if (ps.data) setRows(ps.data); }, [ps.data]);
  useEffect(() => { if (filt.data) setPresets(filt.data.presets); }, [filt.data]);
  useEffect(() => { if (kw.data) setKwText(kw.data.map((k) => `${k.keyword}, ${k.weight}`).join("\n")); }, [kw.data]);
  useEffect(() => { if (th.data) setThText(th.data.map((t) => `${t.audience}: ${t.theme}`).join("\n")); }, [th.data]);
  useEffect(() => { if (co.data) { const g: Record<string, string[]> = {}; co.data.forEach((c) => (g[c.country] ??= []).push(c.alias)); setCoText(Object.entries(g).map(([k, v]) => `${k}: ${v.join(", ")}`).join("\n")); } }, [co.data]);
  useEffect(() => { if (map.data) setAliases(Object.fromEntries(Object.entries<string[]>(map.data.aliases).map(([k, v]) => [k, v.join(", ")]))); }, [map.data]);

  const savePs = useMutation({ mutationFn: async () => { await api("/api/config/platform-settings", { method: "PUT", body: rows }); await api("/api/config/filters/presets", { method: "PUT", body: presets }); }, onSuccess: done("Thresholds saved."), onError: fail });
  const saveKw = useMutation({ mutationFn: () => api("/api/config/keywords", { method: "PUT", body: kwText.split("\n").filter(Boolean).map((l) => { const [k, w] = l.split(","); return { keyword: k.trim(), weight: Number(w) || 1 }; }) }), onSuccess: done("Keywords saved. They apply to future uploads."), onError: fail });
  const saveTh = useMutation({ mutationFn: () => api("/api/config/audience-themes", { method: "PUT", body: thText.split("\n").filter(Boolean).map((l) => { const [a, t] = l.split(":"); return { audience: a.trim().toLowerCase(), theme: (t ?? "").trim() }; }) }), onSuccess: done("Audience themes saved. Re-run enrichment to apply."), onError: fail });
  const saveCo = useMutation({ mutationFn: () => api("/api/config/countries", { method: "PUT", body: coText.split("\n").filter(Boolean).flatMap((l) => { const [c, a] = l.split(":"); return [c, ...(a ?? "").split(",")].map((x) => x.trim()).filter(Boolean).map((alias) => ({ country: c.trim(), alias })); }) }), onSuccess: done("Countries saved."), onError: fail });
  const saveMap = useMutation({ mutationFn: () => api("/api/config/column-mapping", { method: "PUT", body: { aliases: Object.fromEntries(Object.entries(aliases).map(([k, v]) => [k, v.split(",").map((x) => x.trim()).filter(Boolean)])) } }), onSuccess: done("Column mapping saved."), onError: fail });

  return (
    <div className="space-y-5">
      <PageTitle title="Settings" />
      <Card title="Classifier and connectors">
        <p className="text-sm">Classifier: <Badge tone={llm.data?.live ? "good" : "warn"}>{llm.data?.provider}</Badge> {llm.data?.live && <span className="text-xs text-ink-soft">bulk {llm.data.bulk_model}, analysis {llm.data.analysis_model}</span>}</p>
        {!llm.data?.live && <div className="mt-2"><Notice>No <code>ANTHROPIC_API_KEY</code> is set, so an offline rule-based classifier is used. Set the key (and optionally model names) in the backend environment to switch to Claude. YouTube API: {llm.data?.youtube_api ? "configured" : "not configured"}.</Notice></div>}
      </Card>
      <Card title="Viral-discovery thresholds (per platform)" actions={<Btn small onClick={() => savePs.mutate()} disabled={savePs.isPending}>Save</Btn>}>
        <div className="grid gap-3 sm:grid-cols-3">{rows.map((r, i) => (
          <div key={r.platform} className="rounded-md border border-line p-3"><p className="mb-2 text-sm font-semibold capitalize">{r.platform}</p>
            <label className="text-xs text-ink-soft">Min views<input className={`${inputCls} mt-1`} type="number" min={0} value={r.min_views} onChange={(e) => setRows(rows.map((x, j) => j === i ? { ...x, min_views: Number(e.target.value) } : x))} /></label>
            <label className="mt-2 block text-xs text-ink-soft">Window (days)<input className={`${inputCls} mt-1`} type="number" min={1} value={r.window_days} onChange={(e) => setRows(rows.map((x, j) => j === i ? { ...x, window_days: Number(e.target.value) } : x))} /></label>
            <label className="mt-2 flex items-center gap-2 text-xs text-ink-soft"><input type="checkbox" checked={r.include_long_form} onChange={(e) => setRows(rows.map((x, j) => j === i ? { ...x, include_long_form: e.target.checked } : x))} />Include long-form by default</label></div>))}</div>
        <p className="mt-4 text-xs font-medium text-ink-soft">Fallback presets (offered when strict returns fewer than {filt.data?.fallback_min_items ?? 20} items on a platform)</p>
        <div className="mt-2 grid gap-3 sm:grid-cols-2">{presets.map((p, i) => (
          <div key={p.name} className="flex items-end gap-3 rounded-md border border-line p-3"><span className="w-16 text-sm font-semibold capitalize">{p.name}</span>
            <label className="flex-1 text-xs text-ink-soft">Min views<input className={`${inputCls} mt-1`} type="number" value={p.min_views} onChange={(e) => setPresets(presets.map((x, j) => j === i ? { ...x, min_views: Number(e.target.value) } : x))} /></label>
            <label className="flex-1 text-xs text-ink-soft">Days<input className={`${inputCls} mt-1`} type="number" value={p.window_days} onChange={(e) => setPresets(presets.map((x, j) => j === i ? { ...x, window_days: Number(e.target.value) } : x))} /></label></div>))}</div>
        {filt.data?.notes && <ul className="mt-4 list-disc space-y-1 pl-5 text-xs text-ink-soft">{Object.values<string>(filt.data.notes).map((n) => <li key={n}>{n}</li>)}</ul>}
      </Card>
      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Relevance keywords (keyword, weight)" actions={<Btn small onClick={() => saveKw.mutate()}>Save</Btn>}>
          <textarea className={`${inputCls} font-mono text-xs`} rows={12} value={kwText} onChange={(e) => setKwText(e.target.value)} aria-label="Keywords" />
          <p className="mt-1 text-xs text-ink-soft">Stage A: items whose summed weight reaches 2.0 go on to the classifier.</p></Card>
        <Card title="Audience themes (audience: theme)" actions={<Btn small onClick={() => saveTh.mutate()}>Save</Btn>}>
          <textarea className={`${inputCls} font-mono text-xs`} rows={12} value={thText} onChange={(e) => setThText(e.target.value)} aria-label="Audience themes" />
          <p className="mt-1 text-xs text-ink-soft">Seeded from your brief. Edit freely, then re-run enrichment.</p></Card>
      </div>
      <Card title="Countries and aliases (country: alias, alias)" actions={<Btn small onClick={() => saveCo.mutate()}>Save</Btn>}>
        <textarea className={`${inputCls} font-mono text-xs`} rows={8} value={coText} onChange={(e) => setCoText(e.target.value)} aria-label="Countries" /></Card>
      <Card title="Column mapping (canonical field: aliases)" actions={<Btn small onClick={() => saveMap.mutate()}>Save</Btn>}>
        <div className="grid gap-x-4 gap-y-2 md:grid-cols-2">{Object.entries(aliases).map(([k, v]) => (
          <label key={k} className="text-xs font-medium text-ink-soft"><span className="font-mono">{k}</span>{map.data?.required.includes(k) && <span className="text-red-700"> *</span>}
            <input className={`${inputCls} mt-1`} value={v} onChange={(e) => setAliases({ ...aliases, [k]: e.target.value })} /></label>))}</div>
      </Card>
    </div>
  );
}
