import { token } from "../../lib/api";
import { useState } from "react";
import { useToast } from "../../lib/ui";

export type Rules = { days: number; min_views: number; platform: string; dataset: string; anchor: string };
export const DEFAULTS: Rules = { days: 7, min_views: 500_000, platform: "all", dataset: "all", anchor: "data" };
export const qs = (r: Rules) => new URLSearchParams(Object.entries(r).map(([k, v]) => [k, String(v)])).toString();

const KEY = "instaveda_processing_rules";
/** The rules last run in Data Processing, so the Dashboard and the Excel export use the same ones. */
export function loadRules(): Rules {
  try { const v = JSON.parse(localStorage.getItem(KEY) ?? "null"); if (v && typeof v === "object") return { ...DEFAULTS, ...v }; } catch { /* storage blocked or bad JSON */ }
  return DEFAULTS;
}
export function saveRules(r: Rules) { try { localStorage.setItem(KEY, JSON.stringify(r)); } catch { /* storage blocked */ } }

/** Downloads a generated file from /api/processing/<path> using the given rules. */
function useDownload(path: string, rules: Rules, fallbackName: string, okMsg: string) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const run = async () => {
    setBusy(true);
    try {
      const res = await fetch(`/api/processing/${path}?${qs(rules)}`, { headers: { Authorization: `Bearer ${token.get()}` } });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(typeof body?.detail === "string" ? body.detail : `Download failed (${res.status})`);
      }
      const name = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") ?? "")?.[1] ?? fallbackName;
      const url = URL.createObjectURL(await res.blob());
      Object.assign(document.createElement("a"), { href: url, download: name }).click();
      URL.revokeObjectURL(url);
      toast(okMsg);
    } catch (e) { toast(e instanceof Error ? e.message : "Download failed", true); } finally { setBusy(false); }
  };
  return { run, busy };
}

export const useExportXlsx = (rules: Rules) => useDownload("export.xlsx", rules, "Career_Gyan_Viral_Reel_Intelligence.xlsx", "Excel file downloaded.");
export const useWeeklyReport = (rules: Rules) => useDownload("report.docx", rules, "Career_Gyan_Weekly_Viral_Reel_Report.docx", "Weekly report generated.");
export const useExportCsv = (rules: Rules) => useDownload("export.csv", rules, "Career_Gyan_Processed_Reels.csv", "CSV downloaded.");
