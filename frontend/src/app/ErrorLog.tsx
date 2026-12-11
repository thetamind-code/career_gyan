/* eslint-disable @typescript-eslint/no-explicit-any -- API payloads are untyped JSON */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, Download, ScrollText } from "lucide-react";
import { api } from "../lib/api";
import { num } from "../lib/format";
import { Btn, useToast } from "../lib/ui";
import DataGrid, { type GridCol, type GridFilter } from "./DataGrid";

const SOURCE: Record<string, string> = { dataset: "Skipped by provider", row: "Rejected row" };
const typeOf = (r: any) => SOURCE[r.source] ?? r.source;

/** On/off switch for the error log (saved on the server, so it applies to every run and every user). */
export function ErrorLogSwitch() {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["error-log-setting"], queryFn: () => api<{ enabled: boolean }>("/api/ingest/error-log") });
  const m = useMutation({
    mutationFn: (enabled: boolean) => api<{ enabled: boolean }>("/api/ingest/error-log", { method: "PUT", body: { enabled } }),
    onSuccess: (r) => {
      qc.setQueryData(["error-log-setting"], r);
      qc.invalidateQueries({ queryKey: ["error-log"] });
      toast(r.enabled ? "Error log is on. Skipped and rejected items will be recorded." : "Error log is off. Errors are still counted but no longer recorded.");
    },
    onError: (e: Error) => toast(e.message, true),
  });
  const on = q.data?.enabled ?? true;
  return (
    <label className="inline-flex shrink-0 cursor-pointer items-center gap-2 text-sm text-ink" title="When on, every item that is skipped or rejected during a collection or upload is saved with the reason and its raw data. Counts are always kept.">
      <ScrollText className="h-4 w-4 text-primary" aria-hidden />
      <span>Error log</span>
      <button type="button" role="switch" aria-checked={on} aria-label="Error log" disabled={q.isLoading || m.isPending} onClick={() => m.mutate(!on)}
        className={`relative h-5 w-9 rounded-full transition-colors disabled:opacity-60 ${on ? "bg-primary" : "bg-line"}`}>
        <span className={`absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition-all ${on ? "left-[18px]" : "left-0.5"}`} />
      </button>
      <span className="w-6 text-xs text-ink-soft">{on ? "On" : "Off"}</span>
    </label>
  );
}

const COLS: GridCol[] = [
  { key: "row_number", label: "Row", right: true },
  { key: "type", label: "Type", value: typeOf },
  { key: "reason", label: "Reason" },
  { key: "logged_at", label: "Logged", value: (r) => r.logged_at, render: (r) => (r.logged_at ? new Date(r.logged_at).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "–") },
  { key: "raw", label: "Details", value: () => null, render: (r) => (r.raw_row == null ? "–" : (
    <details><summary className="cursor-pointer text-xs text-primary">View data</summary>
      <pre className="mt-1 max-h-48 max-w-md overflow-auto whitespace-pre-wrap break-all rounded bg-paper p-2 text-[11px] text-ink">{JSON.stringify(r.raw_row, null, 2)}</pre></details>)) },
];
const FILTERS: GridFilter[] = [{ type: "select", label: "Type", get: typeOf }];

const csvCell = (v: unknown) => `"${String(v ?? "").replace(/"/g, '""')}"`;
function downloadCsv(batchId: number, items: any[]) {
  const head = ["Row", "Type", "Reason", "Logged at", "Raw data"];
  const lines = [head.map(csvCell).join(","), ...items.map((r) => [r.row_number, typeOf(r), r.reason, r.logged_at ?? "", r.raw_row == null ? "" : JSON.stringify(r.raw_row)].map(csvCell).join(","))];
  const url = URL.createObjectURL(new Blob([lines.join("\r\n")], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url; a.download = `error-log-batch-${batchId}.csv`; a.click();
  URL.revokeObjectURL(url);
}

/** The errors recorded for one collection run: items the provider returned as errors, and rows that failed validation. */
export function ErrorLogPanel({ batchId }: { batchId: number }) {
  const [open, setOpen] = useState(false);
  const q = useQuery({ queryKey: ["error-log", batchId], queryFn: () => api<any>(`/api/ingest/batches/${batchId}/error-log?limit=2000`) });
  if (!q.data) return null;
  const { total, enabled, items } = q.data;
  if (total === 0) {
    return <p className="mb-3 text-xs text-ink-soft">{enabled ? "Error log: no errors were recorded for this run." : "Error log is off, so no error details were recorded for this run."}</p>;
  }
  const kinds = [...new Set(items.map(typeOf))].join(" and ").toLowerCase();
  return (
    <div className="mb-3 rounded-md border border-amber-200 bg-amber-50/60">
      <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
        <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className="inline-flex items-center gap-2 text-sm font-medium text-amber-900">
          <ScrollText className="h-4 w-4" aria-hidden />Error log · {num(total)} {total === 1 ? "entry" : "entries"}
          <span className="font-normal text-amber-800">({kinds})</span>
          <ChevronDown className={`h-4 w-4 transition-transform ${open ? "rotate-180" : ""}`} aria-hidden /></button>
        <Btn small variant="ghost" onClick={() => downloadCsv(batchId, items)}><Download className="h-3.5 w-3.5" aria-hidden />Download log</Btn>
      </div>
      {open && (
        <div className="border-t border-amber-200 bg-surface p-3">
          <DataGrid id="error_log" noun="errors" empty="No errors." rows={items} cols={COLS} filters={FILTERS}
            search={(r) => `${r.reason} ${typeOf(r)} ${JSON.stringify(r.raw_row ?? "")}`} searchPlaceholder="Search reason or data…" defaultSort={{ key: "row_number", dir: "asc" }} />
          {total > items.length && <p className="mt-2 text-xs text-ink-soft">Showing the first {num(items.length)} of {num(total)} entries.</p>}
          {!enabled && <p className="mt-2 text-xs text-ink-soft">The error log is currently off. New runs will not add entries.</p>}
        </div>)}
    </div>
  );
}
