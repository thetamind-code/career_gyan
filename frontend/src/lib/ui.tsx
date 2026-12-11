import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { flexRender, getCoreRowModel, useReactTable, type ColumnDef } from "@tanstack/react-table";
import { AlertTriangle, ArrowDown, ArrowUp, Info, Loader2, X } from "lucide-react";
import { PLATFORM_COLOR, PLATFORM_LABEL } from "./format";

export function useDebounced<T>(value: T, ms = 350): T {
  const [v, setV] = useState(value);
  useEffect(() => { const t = setTimeout(() => setV(value), ms); return () => clearTimeout(t); }, [value, ms]);
  return v;
}

export const inputCls = "w-full rounded-md border border-line bg-surface px-3 py-2 text-sm text-ink placeholder:text-ink-soft/60 focus:border-primary focus:outline-none";

export function Btn({ children, onClick, variant = "primary", disabled, type = "button", small, title }: {
  children: React.ReactNode; onClick?: () => void; variant?: "primary" | "ghost" | "danger" | "solid"; disabled?: boolean;
  type?: "button" | "submit"; small?: boolean; title?: string;
}) {
  const v = { primary: "btn-brass", solid: "bg-primary text-white hover:bg-primary-hover", ghost: "border border-line bg-surface text-ink hover:border-ink-soft",
    danger: "border border-red-200 bg-red-50 text-red-800 hover:bg-red-100" }[variant];
  return <button type={type} title={title} disabled={disabled} onClick={onClick} data-v={variant}
    className={`inline-flex items-center justify-center gap-2 rounded-md font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${small ? "min-h-8 px-3 text-xs" : "min-h-10 px-4 text-sm"} ${v}`}>{children}</button>;
}

export function Card({ title, children, actions, pad = true, className = "" }: { title?: React.ReactNode; children: React.ReactNode; actions?: React.ReactNode; pad?: boolean; className?: string }) {
  return (
    <section className={`rounded-lg border border-line bg-surface ${className}`}>
      {(title || actions) && (
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3.5">
          <h2 className="text-sm font-semibold text-ink">{title}</h2>{actions}
        </div>
      )}
      <div className={pad ? "p-5" : ""}>{children}</div>
    </section>
  );
}

export function PageTitle({ title, sub, children }: { title: string; sub?: string; children?: React.ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div><h1 className="sr-only">{title}</h1>{sub && <p className="max-w-2xl text-sm text-ink-soft">{sub}</p>}</div>
      {children}
    </div>
  );
}

export function PlatformBadge({ p }: { p: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-sm border border-line bg-paper px-1.5 py-0.5 text-[11px] font-medium text-ink">
      <span className="h-2 w-2 rounded-full" style={{ background: PLATFORM_COLOR[p] ?? "var(--ink-soft)" }} />{PLATFORM_LABEL[p] ?? p}
    </span>
  );
}

export function Badge({ children, tone = "neutral" }: { children: React.ReactNode; tone?: "neutral" | "good" | "warn" | "brass" }) {
  const t = { neutral: "bg-paper text-ink-soft border-line", good: "bg-green-50 text-green-800 border-green-200", warn: "bg-amber-50 text-amber-900 border-amber-200", brass: "bg-[#C9A36A]/15 text-accent border-[#C9A36A]/40" }[tone];
  return <span className={`inline-block rounded-sm border px-1.5 py-0.5 text-[11px] font-medium ${t}`}>{children}</span>;
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return <div className="flex items-center gap-2 py-10 text-sm text-ink-soft" role="status"><Loader2 className="h-4 w-4 animate-spin" />{label}</div>;
}

export function Empty({ title, hint, children }: { title: string; hint?: string; children?: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-line bg-surface px-6 py-10 text-center">
      <p className="font-medium text-ink">{title}</p>
      {hint && <p className="mx-auto mt-1 max-w-md text-sm text-ink-soft">{hint}</p>}
      {children && <div className="mt-4 flex justify-center">{children}</div>}
    </div>
  );
}

export function ErrorBox({ error }: { error: unknown }) {
  return <p role="alert" className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{error instanceof Error ? error.message : "Something went wrong."}</p>;
}

export function Notice({ children, tone = "info" }: { children: React.ReactNode; tone?: "info" | "warn" }) {
  const Icon = tone === "warn" ? AlertTriangle : Info;
  return (
    <div className={`flex items-start gap-2 rounded-md border px-3 py-2 text-sm ${tone === "warn" ? "border-amber-200 bg-amber-50 text-amber-900" : "border-line bg-paper text-ink-soft"}`}>
      <Icon className="mt-0.5 h-4 w-4 shrink-0" /><div>{children}</div>
    </div>
  );
}

export const ViewsNote = () => (
  <Notice>Views are not defined identically across platforms, so raw numbers are shown side by side for reference only. Cross-platform rankings use within-platform percentiles.</Notice>
);

export function Tabs<T extends string>({ value, onChange, tabs }: { value: T; onChange: (v: T) => void; tabs: { id: T; label: React.ReactNode }[] }) {
  return (
    <div role="tablist" className="mb-4 flex flex-wrap gap-1 border-b border-line">
      {tabs.map((t) => (
        <button key={t.id} role="tab" aria-selected={value === t.id} onClick={() => onChange(t.id)}
          className={`-mb-px min-h-10 border-b-2 px-4 text-sm font-medium transition-colors ${value === t.id ? "border-primary text-ink" : "border-transparent text-ink-soft hover:text-ink"}`}>{t.label}</button>
      ))}
    </div>
  );
}

export function Interpretation({ run }: { run?: { llm?: { summary?: string; bullets?: string[]; model?: string }; created_at?: string; run_id?: number | null } | null }) {
  if (!run?.run_id) return <Notice>No saved interpretation yet. Press <b>Run analysis</b> in the filter bar to compute it from the current data.</Notice>;
  return (
    <Card title="Interpretation" actions={<span className="text-xs text-ink-soft">{run.llm?.model} · numbers computed in SQL/pandas, the model only interprets</span>}>
      <p className="text-sm text-ink">{run.llm?.summary}</p>
      <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-ink-soft">{(run.llm?.bullets ?? []).map((b, i) => <li key={i}>{b}</li>)}</ul>
    </Card>
  );
}

export function Stat({ label, value, sub }: { label: string; value: React.ReactNode; sub?: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-line bg-surface p-4">
      <p className="eyebrow">{label}</p>
      <p className="tnum mt-1.5 text-2xl font-semibold text-ink">{value}</p>
      {sub && <div className="mt-1 text-xs text-ink-soft">{sub}</div>}
    </div>
  );
}

/* ---- toast ---- */
const ToastCtx = createContext<(msg: string, bad?: boolean) => void>(() => {});
export const useToast = () => useContext(ToastCtx);
export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [t, setT] = useState<{ msg: string; bad: boolean } | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const show = useCallback((msg: string, bad = false) => {
    setT({ msg, bad }); window.clearTimeout(timer.current); timer.current = window.setTimeout(() => setT(null), 4000);
  }, []);
  return (
    <ToastCtx.Provider value={show}>
      {children}
      {t && <div role="status" className={`fixed bottom-5 left-1/2 z-[60] max-w-[90vw] -translate-x-1/2 rounded-md px-4 py-3 text-sm text-white shadow-lg ${t.bad ? "bg-red-700" : "bg-primary"}`}>{t.msg}</div>}
    </ToastCtx.Provider>
  );
}

export function Modal({ title, onClose, children, wide }: { title: string; onClose: () => void; children: React.ReactNode; wide?: boolean }) {
  useEffect(() => { const h = (e: KeyboardEvent) => e.key === "Escape" && onClose(); window.addEventListener("keydown", h); return () => window.removeEventListener("keydown", h); }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-ink/50 sm:items-center sm:p-6" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div role="dialog" aria-modal="true" aria-label={title} className={`flex max-h-[92vh] w-full flex-col rounded-t-xl bg-surface sm:rounded-lg ${wide ? "max-w-3xl" : "max-w-xl"}`}>
        <div className="flex items-center justify-between border-b border-line px-5 py-4">
          <h2 className="font-semibold">{title}</h2>
          <button onClick={onClose} aria-label="Close" className="grid h-9 w-9 place-items-center rounded-md hover:bg-paper"><X className="h-4 w-4" /></button>
        </div>
        <div className="overflow-y-auto p-5">{children}</div>
      </div>
    </div>
  );
}

/* ---- TanStack table (optionally server-sorted) ---- */
export function DataTable<T>({ data, columns, sort, order, onSort, empty = "Nothing to show." }: {
  data: T[]; columns: ColumnDef<T, any>[]; sort?: string; order?: "asc" | "desc"; onSort?: (id: string) => void; empty?: string;
}) {
  // Columns with an empty header (action/link columns) still need a stable id.
  const withIds = columns.map((c, i) => ({ ...c, id: c.id ?? ("accessorKey" in c ? String(c.accessorKey) : typeof c.header === "string" && c.header ? c.header : `col${i}`) })) as ColumnDef<T, any>[];
  const table = useReactTable({ data, columns: withIds, getCoreRowModel: getCoreRowModel(), manualSorting: true });
  if (!data.length) return <p className="px-5 py-8 text-center text-sm text-ink-soft">{empty}</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead>
          {table.getHeaderGroups().map((hg) => (
            <tr key={hg.id} className="border-b border-line bg-paper/60">
              {hg.headers.map((h) => {
                const id = h.column.id; const sortable = !!onSort && h.column.columnDef.meta && (h.column.columnDef.meta as any).sortable;
                return (
                  <th key={h.id} scope="col" aria-sort={sort === id ? (order === "asc" ? "ascending" : "descending") : undefined}
                    className="whitespace-nowrap px-3 py-2 font-mono text-[11px] font-medium uppercase tracking-wider text-ink-soft">
                    {sortable ? (
                      <button onClick={() => onSort!(id)} className="inline-flex items-center gap-1 hover:text-ink">
                        {flexRender(h.column.columnDef.header, h.getContext())}
                        {sort === id && (order === "asc" ? <ArrowUp className="h-3 w-3" /> : <ArrowDown className="h-3 w-3" />)}
                      </button>
                    ) : flexRender(h.column.columnDef.header, h.getContext())}
                  </th>
                );
              })}
            </tr>
          ))}
        </thead>
        <tbody>
          {table.getRowModel().rows.map((r) => (
            <tr key={r.id} className="border-b border-line last:border-0 hover:bg-paper/50">
              {r.getVisibleCells().map((c) => <td key={c.id} className="px-3 py-2.5 align-top">{flexRender(c.column.columnDef.cell, c.getContext())}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
