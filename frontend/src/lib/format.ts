export const PLATFORMS = ["instagram", "facebook", "youtube"] as const;
export type Platform = (typeof PLATFORMS)[number];
export const PLATFORM_LABEL: Record<string, string> = { instagram: "Instagram", facebook: "Facebook", youtube: "YouTube", "cross-platform": "Cross-platform" };
export const PLATFORM_COLOR: Record<string, string> = { instagram: "var(--p-instagram)", facebook: "var(--p-facebook)", youtube: "var(--p-youtube)" };

export const compact = (n: number | null | undefined) =>
  n == null ? "–" : new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(n);
export const num = (n: number | null | undefined) => (n == null ? "–" : new Intl.NumberFormat("en-IN").format(Math.round(n)));
export const pct = (n: number | null | undefined, d = 2) => (n == null ? "–" : `${(n * 100).toFixed(d)}%`);
export const pctile = (n: number | null | undefined) => (n == null ? "–" : `${Math.round(n)}`);
export const dateShort = (iso?: string | null) =>
  iso ? new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "–";
export const dateTime = (iso?: string | null) =>
  iso ? new Date(iso + (iso.endsWith("Z") ? "" : "Z")).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "–";

export function download(name: string, text: string, mime = "text/plain") {
  const url = URL.createObjectURL(new Blob([text], { type: mime }));
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  a.click();
  URL.revokeObjectURL(url);
}
