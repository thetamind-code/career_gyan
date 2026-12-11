import { NavLink } from "react-router-dom";

const STEPS = [
  { to: "/app/upload", title: "Upload or collect", sub: "Files or Apify" },
  { to: "/app/processing", title: "Process", sub: "Filter, de-duplicate, categorise" },
  { to: "/app/dashboard", title: "Dashboard", sub: "Charts and Excel export" },
  { to: "/app/dashboard", title: "Weekly report", sub: "Ideas and a 7-day calendar" },
];

/** The weekly workflow, pinned above every page. The step for the current page is highlighted. */
export default function WeeklyLoop() {
  return (
    <nav aria-label="Weekly loop" className="border-b border-line bg-surface px-4 py-2 sm:px-8">
      <div className="flex items-center gap-4">
        <span className="hidden shrink-0 text-xs font-semibold uppercase tracking-wide text-ink-soft xl:block">Weekly loop</span>
        <ol className="grid min-w-0 flex-1 grid-cols-4 gap-2">
          {STEPS.map((s, i) => (
            <li key={s.title} className="min-w-0">
              <NavLink to={s.to} end
                className={({ isActive }) => `block rounded-md border px-3 py-1.5 transition-colors ${isActive && i !== 3 ? "border-primary bg-[#EFECFD]" : "border-line hover:border-primary"}`}>
                {({ isActive }) => (<>
                  <span className="flex items-baseline gap-2">
                    <span className="font-mono text-[11px] text-ink-soft">0{i + 1}</span>
                    <span className={`truncate text-sm font-semibold ${isActive && i !== 3 ? "text-primary" : "text-ink"}`}>{s.title}</span>
                  </span>
                  <span className="hidden truncate text-xs text-ink-soft md:block">{s.sub}</span>
                </>)}
              </NavLink>
            </li>
          ))}
        </ol>
      </div>
    </nav>
  );
}
