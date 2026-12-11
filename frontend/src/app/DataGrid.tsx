/* eslint-disable @typescript-eslint/no-explicit-any -- rows are untyped API JSON */
import { useMemo, useState } from "react";
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, ChevronsUpDown, GripVertical, Search } from "lucide-react";
import { num } from "../lib/format";
import { Btn, inputCls } from "../lib/ui";

export type GridCol = {
  key: string; label: string; right?: boolean;
  /** Value used for sorting (and the default for display). */
  value?: (r: any) => string | number | null | undefined;
  render?: (r: any) => React.ReactNode;
};
export type GridFilter =
  | { type: "select"; label: string; get: (r: any) => string | null | undefined; show?: (v: string) => string }
  | { type: "min"; label: string; get: (r: any) => number | null | undefined }
  | { type: "date"; label: string; get: (r: any) => string | null | undefined };

const selCls = inputCls + " !w-auto";
const PAGE_SIZE = 10;

function loadOrder(storeKey: string, keys: string[]): string[] {
  try {
    const saved = JSON.parse(localStorage.getItem(storeKey) ?? "null");
    if (Array.isArray(saved)) {
      const known = saved.filter((k) => keys.includes(k));
      return [...known, ...keys.filter((k) => !known.includes(k))];   // new columns land at the end
    }
  } catch { /* ignore */ }
  return keys;
}

/** Table with search, filters, sortable headers, 10 rows per page and drag-to-reorder columns (order is remembered). */
export default function DataGrid({ id, rows, cols, search, searchPlaceholder = "Search…", filters = [], defaultSort, empty, noun = "rows" }: {
  id: string; rows: any[]; cols: GridCol[];
  search: (r: any) => string; searchPlaceholder?: string;
  filters?: GridFilter[]; defaultSort: { key: string; dir: "asc" | "desc" };
  empty: string; noun?: string;
}) {
  const storeKey = `instaveda_grid_${id}`;
  const defaultOrder = useMemo(() => cols.map((c) => c.key), [cols]);
  const [order, setOrder] = useState<string[]>(() => loadOrder(storeKey, defaultOrder));
  const [q, setQ] = useState("");
  // One value per filter: select = chosen option, min = number text, date = "from"/"to" pair.
  const [vals, setVals] = useState<Record<string, string>>({});
  const [sort, setSort] = useState(defaultSort);
  const [page, setPage] = useState(1);
  const [dragKey, setDragKey] = useState<string | null>(null);
  const [overKey, setOverKey] = useState<string | null>(null);
  const [moved, setMoved] = useState("");

  const colOf = (k: string) => cols.find((c) => c.key === k)!;
  const shown = order.filter((k) => cols.some((c) => c.key === k)).map(colOf);
  const customOrder = shown.map((c) => c.key).join() !== defaultOrder.join();
  const valueOf = (c: GridCol, r: any) => (c.value ? c.value(r) : r[c.key]);

  const move = (key: string, to: number) => {
    const next = order.filter((k) => k !== key);
    next.splice(Math.max(0, Math.min(to, next.length)), 0, key);
    setOrder(next);
    try { localStorage.setItem(storeKey, JSON.stringify(next)); } catch { /* storage blocked */ }
    setMoved(`${colOf(key).label} moved to position ${next.indexOf(key) + 1} of ${next.length}`);
  };

  const options = useMemo(() => filters.map((f) =>
    f.type === "select" ? [...new Set(rows.map((r) => f.get(r)).filter((v): v is string => !!v))].sort() : []), [rows, filters]);

  const view = useMemo(() => {
    const term = q.trim().toLowerCase();
    const out = rows.filter((r) => {
      if (term && !search(r).toLowerCase().includes(term)) return false;
      return filters.every((f, i) => {
        if (f.type === "select") { const v = vals[`f${i}`]; return !v || f.get(r) === v; }
        if (f.type === "min") { const m = Number(vals[`f${i}`]) || 0; return !m || (f.get(r) ?? 0) >= m; }
        const day = (f.get(r) ?? "").slice(0, 10), from = vals[`f${i}a`], to = vals[`f${i}b`];
        return (!from || (!!day && day >= from)) && (!to || (!!day && day <= to));
      });
    });
    const col = cols.find((c) => c.key === sort.key) ?? cols[0];
    const d = sort.dir === "asc" ? 1 : -1;
    // Missing values always sort last, whichever direction.
    return [...out].sort((a, b) => {
      const x = valueOf(col, a), y = valueOf(col, b);
      if (x == null && y == null) return 0;
      if (x == null) return 1;
      if (y == null) return -1;
      return (typeof x === "string" || typeof y === "string" ? String(x).localeCompare(String(y)) : x - y) * d;
    });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, q, vals, sort, cols, filters, search]);

  const pages = Math.max(1, Math.ceil(view.length / PAGE_SIZE));
  const cur = Math.min(page, pages);
  const slice = view.slice((cur - 1) * PAGE_SIZE, cur * PAGE_SIZE);
  const filtered = !!q || Object.values(vals).some(Boolean);
  const setVal = (k: string, v: string) => { setVals((s) => ({ ...s, [k]: v })); setPage(1); };
  const toggle = (c: GridCol) => {
    setSort((s) => (s.key === c.key ? { key: c.key, dir: s.dir === "asc" ? "desc" : "asc" } : { key: c.key, dir: c.right ? "desc" : "asc" }));
    setPage(1);
  };

  if (!rows.length) return <p className="py-6 text-center text-sm text-ink-soft">{empty}</p>;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end gap-2">
        <label className="relative min-w-[200px] flex-1">
          <span className="sr-only">Search {noun}</span>
          <Search size={14} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-ink-soft" aria-hidden />
          <input className={inputCls + " pl-8"} placeholder={searchPlaceholder} value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        </label>
        {filters.map((f, i) => f.type === "select" ? (
          options[i].length > 1 && <label key={i} className="text-[11px] text-ink-soft">{f.label}
            <select className={selCls + " mt-0.5 block"} value={vals[`f${i}`] ?? ""} onChange={(e) => setVal(`f${i}`, e.target.value)}>
              <option value="">All</option>{options[i].map((o) => <option key={o} value={o}>{f.show ? f.show(o) : o}</option>)}</select></label>
        ) : f.type === "min" ? (
          <label key={i} className="text-[11px] text-ink-soft">{f.label}
            <input type="number" min={0} inputMode="numeric" className={selCls + " mt-0.5 block w-28"} placeholder="0" value={vals[`f${i}`] ?? ""} onChange={(e) => setVal(`f${i}`, e.target.value)} /></label>
        ) : (
          <span key={i} className="contents">
            <label className="text-[11px] text-ink-soft">{f.label} from
              <input type="date" className={selCls + " mt-0.5 block"} value={vals[`f${i}a`] ?? ""} onChange={(e) => setVal(`f${i}a`, e.target.value)} /></label>
            <label className="text-[11px] text-ink-soft">{f.label} to
              <input type="date" className={selCls + " mt-0.5 block"} value={vals[`f${i}b`] ?? ""} onChange={(e) => setVal(`f${i}b`, e.target.value)} /></label>
          </span>))}
        {filtered && <Btn variant="ghost" onClick={() => { setQ(""); setVals({}); setPage(1); }}>Clear</Btn>}
        {customOrder && <Btn variant="ghost" onClick={() => { setOrder(defaultOrder); try { localStorage.removeItem(storeKey); } catch { /* storage blocked */ } setMoved("Columns reset to the default order"); }}>Reset columns</Btn>}
        <span className="sr-only" role="status">{moved}</span>
      </div>

      <div className="overflow-x-auto rounded-md border border-line">
        <table className="w-full min-w-[560px] text-sm">
          <thead className="bg-paper text-left text-xs font-semibold"><tr>
            {shown.map((c, idx) => {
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
                  <button type="button" onClick={() => toggle(c)} className={"inline-flex items-center gap-1 hover:text-ink " + (active ? "text-ink" : "")}
                    onKeyDown={(e) => { if (e.altKey && (e.key === "ArrowLeft" || e.key === "ArrowRight")) { e.preventDefault(); const btn = e.currentTarget; move(c.key, idx + (e.key === "ArrowLeft" ? -1 : 1)); requestAnimationFrame(() => btn.focus()); } }}>
                    <GripVertical size={12} className="text-ink-soft" aria-hidden />{c.label}<Icon size={12} className={active ? "" : "text-ink-soft"} aria-hidden /></button>
                </th>);
            })}</tr></thead>
          <tbody>
            {slice.length === 0 && <tr><td colSpan={shown.length} className="px-3 py-6 text-center text-sm text-ink-soft">Nothing matches these filters.</td></tr>}
            {slice.map((r, i) => (
              <tr key={`${cur}-${i}`} className="border-t border-line">
                {shown.map((c) => <td key={c.key} className={"px-3 py-2 " + (c.right ? "tnum text-right" : "")}>{c.render ? c.render(r) : (valueOf(c, r) ?? "–")}</td>)}</tr>))}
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
