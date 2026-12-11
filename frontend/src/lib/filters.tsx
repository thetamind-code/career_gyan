import { createContext, useContext, useEffect, useMemo, useState } from "react";

export type FilterState = {
  platform: string[]; days: number | "custom"; date_from: string; date_to: string; min_views: string;
  include_long_form: boolean; country: string; category: string; audience: "" | "student" | "parent";
  dataset_type: "viral_discovery" | "competitor_monitoring"; tier: "strict" | "relaxed";
};

export const DEFAULT_FILTERS: FilterState = {
  platform: ["instagram", "facebook", "youtube"], days: 7, date_from: "", date_to: "", min_views: "",
  include_long_form: false, country: "", category: "", audience: "", dataset_type: "viral_discovery", tier: "strict",
};

export function toQuery(f: FilterState, extra: Record<string, string | number | boolean | undefined> = {}): string {
  const p = new URLSearchParams();
  f.platform.forEach((x) => p.append("platform", x));
  if (f.days === "custom") { if (f.date_from) p.set("date_from", f.date_from); if (f.date_to) p.set("date_to", f.date_to); }
  else p.set("days", String(f.days));
  if (f.min_views.trim()) p.set("min_views", f.min_views.replace(/[^0-9]/g, ""));
  if (f.include_long_form) p.set("include_long_form", "true");
  if (f.country) p.set("country", f.country);
  if (f.category) p.set("category", f.category);
  if (f.audience) p.set("audience", f.audience);
  p.set("dataset_type", f.dataset_type);
  p.set("tier", f.tier);
  Object.entries(extra).forEach(([k, v]) => v !== undefined && p.set(k, String(v)));
  return p.toString();
}

const Ctx = createContext<{ f: FilterState; set: (p: Partial<FilterState>) => void; reset: () => void; q: string }>(null as never);
const KEY = "iv_filters_v1";

export function FilterProvider({ children }: { children: React.ReactNode }) {
  const [f, setF] = useState<FilterState>(() => {
    try { return { ...DEFAULT_FILTERS, ...JSON.parse(localStorage.getItem(KEY) || "{}") }; } catch { return DEFAULT_FILTERS; }
  });
  useEffect(() => { try { localStorage.setItem(KEY, JSON.stringify(f)); } catch { /* ignore */ } }, [f]);
  const value = useMemo(() => ({
    f, q: toQuery(f), set: (p: Partial<FilterState>) => setF((o) => ({ ...o, ...p })), reset: () => setF(DEFAULT_FILTERS),
  }), [f]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
export const useFilters = () => useContext(Ctx);
