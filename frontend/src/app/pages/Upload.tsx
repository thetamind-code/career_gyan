/* eslint-disable @typescript-eslint/no-explicit-any -- API payloads are untyped JSON */
import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileUp } from "lucide-react";
import { api, ApiError } from "../../lib/api";
import { dateTime, num } from "../../lib/format";
import ConnectorsSection from "./Connectors";
import { Badge, Btn, Card, DataTable, ErrorBox, Notice, PageTitle, PlatformBadge, inputCls, useToast } from "../../lib/ui";

export default function UploadPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [dataset, setDataset] = useState("viral_discovery");
  const [override, setOverride] = useState<Record<string, string>>({});
  const [watch, setWatch] = useState<number | null>(null);
  const [rejectsFor, setRejectsFor] = useState<number | null>(null);

  const form = () => { const fd = new FormData(); fd.append("file", file!); fd.append("dataset_type", dataset); fd.append("mapping", JSON.stringify(override)); return fd; };
  const preview = useMutation({ mutationFn: () => api<any>("/api/ingest/preview", { form: form() }), onError: (e: Error) => toast(e.message, true) });
  const ingest = useMutation({
    mutationFn: () => api<any>("/api/ingest/file", { form: form() }),
    onSuccess: (r) => { setWatch(r.batch_id); toast("Upload accepted. Processing in the background…"); qc.invalidateQueries({ queryKey: ["batches"] }); },
    onError: (e: Error) => toast(e.message, true),
  });
  const batches = useQuery({ queryKey: ["batches"], queryFn: () => api<any[]>("/api/ingest/batches"),
    refetchInterval: (q) => (q.state.data?.some((b: any) => b.status === "queued" || b.status === "running") ? 1500 : false) });
  const rejects = useQuery({ queryKey: ["rejects", rejectsFor], enabled: rejectsFor != null, queryFn: () => api<any[]>(`/api/ingest/batches/${rejectsFor}/rejects`) });
  const enrich = useMutation({ mutationFn: () => api("/api/contents/enrich?force=true", { method: "POST" }), onSuccess: () => toast("Enrichment started in the background."), onError: (e: Error) => toast(e.message, true) });
  const llm = useQuery({ queryKey: ["llm"], queryFn: () => api<any>("/api/config/llm") });
  const mapping = useQuery({ queryKey: ["mapping"], queryFn: () => api<any>("/api/config/column-mapping") });

  const p = preview.data;
  const finished = watch != null && batches.data?.find((b: any) => b.id === watch && (b.status === "done" || b.status === "failed"));
  if (finished && watch != null) { setTimeout(() => { setWatch(null); qc.invalidateQueries(); }, 0); }

  return (
    <div className="ui-purple space-y-5">
      <PageTitle title="Upload & Ingest" />
      <Card title="1. Choose a file">
        <div className="grid gap-4 md:grid-cols-[1fr_auto]">
          <div className="flex flex-wrap items-center gap-3">
            <input ref={fileRef} type="file" accept=".csv,.xlsx,.xlsm" className="sr-only" id="file" onChange={(e) => { setFile(e.target.files?.[0] ?? null); setOverride({}); preview.reset(); }} />
            <label htmlFor="file" className="btn-outline-purple inline-flex min-h-10 cursor-pointer items-center gap-2 rounded-md border px-4 text-sm font-medium"><FileUp className="h-4 w-4" />{file ? file.name : "Select .csv or .xlsx"}</label>
            <div className="inline-flex rounded-md border border-line p-0.5" role="group" aria-label="Dataset type">
              {([["viral_discovery", "Viral discovery"], ["competitor_monitoring", "Competitor monitoring"]] as const).map(([v, l]) => (
                <button key={v} aria-pressed={dataset === v} onClick={() => setDataset(v)} className={`min-h-9 rounded px-3 text-sm font-medium ${dataset === v ? "bg-[#5E43E6] text-white" : "text-ink-soft hover:text-ink"}`}>{l}</button>
              ))}
            </div>
          </div>
          <div className="flex gap-2"><Btn variant="ghost" disabled={!file || preview.isPending} onClick={() => preview.mutate()}>{preview.isPending ? "Checking…" : "Preview"}</Btn>
            <Btn disabled={!file || ingest.isPending || (p && !p.ok)} onClick={() => ingest.mutate()}>Ingest</Btn></div>
        </div>
        {ingest.isError && ingest.error instanceof ApiError && (ingest.error.detail as any)?.missing && (
          <div className="mt-3"><Notice tone="warn">The whole batch was rejected. Missing required column(s): <b>{(ingest.error.detail as any).missing.join(", ")}</b>. Map them below after a preview, or add them to the file.</Notice></div>)}
        <p className="mt-3 text-xs text-ink-soft">{dataset === "viral_discovery" ? "Viral discovery: short-form, in the date window, 500K+ views (configurable), relevant to Indian students." : "Competitor monitoring: tracked accounts, no minimum views, relevance is flagged not filtered."}</p>
      </Card>

      {preview.isError && <ErrorBox error={preview.error} />}
      {p && (
        <Card title="2. Detected mapping and validation" actions={<Badge tone={p.ok ? "good" : "warn"}>{p.ok ? "Ready to ingest" : "Required columns missing"}</Badge>}>
          {!p.ok && <div className="mb-3"><Notice tone="warn">Missing required column(s): <b>{p.missing.join(", ")}</b>. Select the matching file column below.</Notice></div>}
          <div className="grid gap-x-6 gap-y-2 sm:grid-cols-2 lg:grid-cols-3">
            {(mapping.data?.canonical ?? []).slice(0, 15).map((c: string) => {
              const required = mapping.data?.required.includes(c);
              const current = override[c] ?? p.mapping[c] ?? "";
              return (
                <label key={c} className="text-xs font-medium text-ink-soft">{c}{required && <span className="text-red-700"> *</span>}
                  <select className={`${inputCls} mt-1 !py-1.5`} value={current} onChange={(e) => { setOverride({ ...override, [c]: e.target.value }); setTimeout(() => preview.mutate(), 0); }}>
                    <option value="">{required ? "— select —" : "(not mapped)"}</option>
                    {p.columns.map((col: string) => <option key={col} value={col}>{col}</option>)}
                  </select></label>);
            })}
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-4 text-sm">
            <span><b className="tnum">{num(p.rows_ok)}</b> rows OK</span><span><b className="tnum">{num(p.rows_rejected)}</b> would be rejected</span><span><b className="tnum">{num(p.duplicates)}</b> duplicates merged</span>
            <span className="flex items-center gap-1.5">{Object.entries<number>(p.platforms).map(([k, v]) => <span key={k} className="inline-flex items-center gap-1"><PlatformBadge p={k} /><span className="tnum text-xs">{v}</span></span>)}</span>
          </div>
          {p.reject_sample.length > 0 && <ul className="mt-3 list-disc pl-5 text-xs text-ink-soft">{p.reject_sample.slice(0, 6).map((r: any) => <li key={r.row_number}>Row {r.row_number}: {r.reason}</li>)}</ul>}
        </Card>)}

      <ConnectorsSection />

      <Card title="Ingest history" pad={false} actions={
        <div className="flex items-center gap-2"><span className="text-xs text-ink-soft">Classifier: {llm.data?.provider}</span><Btn small variant="ghost" onClick={() => enrich.mutate()}>Re-run enrichment</Btn></div>}>
        <DataTable data={batches.data ?? []} empty="No uploads yet." columns={[
          { header: "#", accessorKey: "id" }, { header: "File", cell: ({ row }) => <span className="max-w-[220px] truncate">{row.original.filename}</span> },
          { header: "Dataset", cell: ({ row }) => <Badge>{row.original.dataset_type === "viral_discovery" ? "viral" : "competitor"}</Badge> },
          { header: "Status", cell: ({ row }) => <Badge tone={row.original.status === "done" ? "good" : row.original.status === "failed" ? "warn" : "neutral"}>{row.original.status}</Badge> },
          { header: "Rows", cell: ({ row }) => <span className="tnum">{num(row.original.rows_loaded)} / {num(row.original.rows_total)}</span> },
          { header: "Rejected", cell: ({ row }) => row.original.rows_rejected ? <button className="tnum text-primary underline" onClick={() => setRejectsFor(row.original.id)}>{row.original.rows_rejected}</button> : <span className="tnum">0</span> },
          { header: "Dupes", cell: ({ row }) => <span className="tnum">{row.original.rows_duplicate}</span> },
          { header: "Per platform", cell: ({ row }) => <span className="text-xs">{Object.entries<any>(row.original.stats?.per_platform ?? {}).map(([k, v]) => `${k.slice(0, 2)} ${v.loaded}`).join(" · ")}</span> },
          { header: "When", cell: ({ row }) => <span className="whitespace-nowrap text-xs">{dateTime(row.original.created_at)}{row.original.stats?.duration_sec != null && ` · ${row.original.stats.duration_sec}s`}</span> },
          { header: "Note", cell: ({ row }) => <span className="text-xs text-red-800">{row.original.message}</span> },
        ]} />
      </Card>
      {rejectsFor != null && (
        <Card title={`Reject report for batch #${rejectsFor}`} pad={false} actions={<Btn small variant="ghost" onClick={() => setRejectsFor(null)}>Close</Btn>}>
          <DataTable data={rejects.data ?? []} columns={[{ header: "Row", accessorKey: "row_number" }, { header: "Reason", accessorKey: "reason" },
            { header: "Raw row", cell: ({ row }) => <code className="block max-w-[420px] truncate text-xs">{JSON.stringify(row.original.raw_row)}</code> }]} />
        </Card>)}
    </div>
  );
}
