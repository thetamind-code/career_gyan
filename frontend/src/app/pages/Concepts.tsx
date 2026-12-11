/* eslint-disable @typescript-eslint/no-explicit-any -- API payloads are untyped JSON */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Pencil, RefreshCw } from "lucide-react";
import { api } from "../../lib/api";
import { download, PLATFORM_LABEL } from "../../lib/format";
import { useFilters } from "../../lib/filters";
import { Badge, Btn, Card, Empty, ErrorBox, Loading, Modal, PageTitle, PlatformBadge, inputCls, useToast } from "../../lib/ui";

const FIELDS: [string, string, boolean][] = [["title", "Title", false], ["platform", "Platform (instagram, facebook, youtube, cross-platform)", false], ["format", "Format", false],
  ["hook", "Hook (first 3 seconds)", true], ["visual_cue", "Visual cue", true], ["outline", "Outline", true], ["cta", "CTA", false], ["target_country", "Target country", false],
  ["audience", "Audience (student or parent)", false], ["rationale", "Why it should work", true]];

export default function Concepts() {
  const { q } = useFilters();
  const qc = useQueryClient();
  const toast = useToast();
  const [edit, setEdit] = useState<any | null>(null);
  const list = useQuery({ queryKey: ["concepts"], queryFn: () => api<any[]>("/api/concepts") });
  const gen = useMutation({ mutationFn: () => api<any>(`/api/concepts/generate?${q}`, { method: "POST" }),
    onSuccess: (r) => { toast(`Generated ${r.concepts.length} concepts with ${r.model}.`); qc.invalidateQueries({ queryKey: ["concepts"] }); }, onError: (e: Error) => toast(e.message, true) });
  const save = useMutation({ mutationFn: (c: any) => api(`/api/concepts/${c.id}`, { method: "PUT", body: c }), onSuccess: () => { setEdit(null); qc.invalidateQueries({ queryKey: ["concepts"] }); toast("Saved."); }, onError: (e: Error) => toast(e.message, true) });

  const exportCsv = () => {
    const rows = list.data ?? []; const cols = ["title", "platform", "format", "hook", "visual_cue", "outline", "cta", "target_country", "audience", "rationale", "repurpose_on"];
    const esc = (v: any) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    download("instaveda_concepts.csv", [cols.join(","), ...rows.map((r) => cols.map((c) => esc(r[c])).join(","))].join("\n"), "text/csv");
  };

  return (
    <div className="space-y-5">
      <PageTitle title="Concepts" sub="Ten original ideas for Indian study-abroad creators, grounded in the current findings. At least two are built to be repurposed across platforms.">
        <div className="flex gap-2">
          <Btn variant="ghost" onClick={exportCsv} disabled={!list.data?.length}><Download className="h-4 w-4" />Export CSV</Btn>
          <Btn onClick={() => gen.mutate()} disabled={gen.isPending}><RefreshCw className={`h-4 w-4 ${gen.isPending ? "animate-spin" : ""}`} />{list.data?.length ? "Regenerate" : "Generate 10 concepts"}</Btn>
        </div>
      </PageTitle>
      {list.isLoading && <Loading />}
      {list.isError && <ErrorBox error={list.error} />}
      {list.data && !list.data.length && <Empty title="No concepts yet" hint="Upload data, press Run analysis, then generate. Concepts use the current filters' viral data and the competitor gap view." />}
      <div className="grid gap-4 md:grid-cols-2">
        {(list.data ?? []).map((c, i) => (
          <article key={c.id} className="flex flex-col rounded-lg border border-line bg-surface p-5">
            <div className="flex items-start justify-between gap-3">
              <div><span className="font-mono text-xs text-ink-soft">{String(i + 1).padStart(2, "0")}</span><h3 className="text-base font-semibold leading-snug text-ink">{c.title}</h3></div>
              <button onClick={() => setEdit(c)} aria-label={`Edit ${c.title}`} className="rounded-md p-2 text-ink-soft hover:bg-paper hover:text-ink"><Pencil className="h-4 w-4" /></button>
            </div>
            <div className="mt-2 flex flex-wrap items-center gap-1.5">
              {c.platform === "cross-platform" ? <Badge tone="brass">Cross-platform · {c.repurpose_on || "all"}</Badge> : <PlatformBadge p={c.platform} />}
              <Badge>{c.format}</Badge><Badge>{c.target_country}</Badge><Badge tone={c.audience === "parent" ? "brass" : "neutral"}>{c.audience}</Badge>
            </div>
            <dl className="mt-3 space-y-2 text-sm">
              <div><dt className="eyebrow">Hook</dt><dd className="text-ink">{c.hook}</dd></div>
              <div><dt className="eyebrow">Visual cue</dt><dd className="text-ink-soft">{c.visual_cue}</dd></div>
              <div><dt className="eyebrow">Outline</dt><dd className="text-ink-soft">{c.outline}</dd></div>
              <div><dt className="eyebrow">CTA</dt><dd className="text-ink">{c.cta}</dd></div>
              <div><dt className="eyebrow">Why it should work</dt><dd className="text-ink-soft">{c.rationale}</dd></div>
            </dl>
          </article>))}
      </div>
      {edit && (
        <Modal title="Edit concept" onClose={() => setEdit(null)} wide>
          <div className="space-y-3">
            {FIELDS.map(([k, label, long]) => (
              <label key={k} className="block text-sm font-medium text-ink">{label}
                {long ? <textarea rows={3} className={`${inputCls} mt-1`} value={edit[k] ?? ""} onChange={(e) => setEdit({ ...edit, [k]: e.target.value })} />
                  : <input className={`${inputCls} mt-1`} value={edit[k] ?? ""} onChange={(e) => setEdit({ ...edit, [k]: e.target.value })} />}</label>))}
            <div className="flex justify-end gap-2"><Btn variant="ghost" onClick={() => setEdit(null)}>Cancel</Btn><Btn onClick={() => save.mutate(edit)} disabled={save.isPending}>Save</Btn></div>
          </div>
        </Modal>)}
      <Card><p className="text-xs text-ink-soft">Platforms: {Object.values(PLATFORM_LABEL).join(", ")}. Concepts are saved with the analysis run and findings they were built from.</p></Card>
    </div>
  );
}
