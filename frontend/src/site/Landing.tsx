// Public landing page: the first thing a signed-out visitor sees, then "Log in" goes to /login.
// Structure follows the Tsheet HomePage (sticky header, hero + product frame, feature grid, "how it works",
// tabbed screen tour, closing CTA, footer) using this app's paper / navy / brass theme tokens.
// The screen tour uses lightweight illustrative mock panels (labelled as such), not real data.
import { useState } from "react";
import { Link } from "react-router-dom";
import { BarChart3, FileSpreadsheet, GitCompare, Lightbulb, ShieldCheck, Users } from "lucide-react";

const FEATURES = [
  { icon: FileSpreadsheet, title: "Bring your own data", description: "Upload CSV or XLSX exports from Instagram, Facebook and YouTube. Column names are auto-detected, bad rows are reported, never silently dropped." },
  { icon: BarChart3, title: "What actually goes viral", description: "Top short-form content per platform, ranked by likes, with hooks, storytelling formats and destination countries worked out for you." },
  { icon: GitCompare, title: "Fair cross-platform view", description: "Views mean different things on each platform, so comparisons use within-platform percentiles, never raw numbers side by side." },
  { icon: Users, title: "Students vs parents", description: "See which themes pull each audience: scholarships and part-time jobs for students, ROI and safety for parents." },
  { icon: ShieldCheck, title: "Competitor watchlist", description: "Track 30 to 50 accounts, find the most consistent ones, who is growing, and which topics they repeat." },
  { icon: Lightbulb, title: "Ten ideas, grounded in data", description: "Original concepts with a hook, outline, CTA and target platform, built from the gaps competitors leave open." },
];

const STEPS = [
  { step: "1", title: "Upload", description: "Drop in a viral-discovery or competitor-monitoring file. Instaveda checks the columns and cleans every row." },
  { step: "2", title: "Filter and classify", description: "Short-form, last 7 days, 500K+ views, relevant to Indian students. Then hooks, topics and audiences are tagged." },
  { step: "3", title: "Act on it", description: "Read the rankings, spot the gaps, and generate ten concepts your creators can shoot this week." },
];

type Tab = "top" | "countries" | "audience" | "platforms";
const TABS: { id: Tab; label: string }[] = [
  { id: "top", label: "Top 20" }, { id: "countries", label: "Countries" }, { id: "audience", label: "Parents vs Students" }, { id: "platforms", label: "Platforms" },
];

function Bar({ label, value, max, color = "var(--primary)", right }: { label: string; value: number; max: number; color?: string; right?: string }) {
  return (
    <div className="flex items-center gap-3 text-xs">
      <span className="w-28 shrink-0 truncate text-ink-soft">{label}</span>
      <div className="h-2.5 flex-1 rounded-sm bg-line"><div className="h-full rounded-sm" style={{ width: `${(value / max) * 100}%`, background: color }} /></div>
      <span className="tnum w-14 text-right text-ink">{right ?? value}</span>
    </div>
  );
}

function MockPanel({ tab }: { tab: Tab }) {
  if (tab === "top") {
    const rows = [["Germany scholarships you can still apply for", "Instagram", "1.2M", "84K"], ["Real cost of studying in Canada (₹)", "YouTube", "910K", "41K"], ["Is the UK still worth it? ROI breakdown", "Facebook", "780K", "22K"], ["3 part-time jobs that pay above minimum wage", "Instagram", "640K", "52K"]];
    return (
      <table className="w-full text-left text-xs">
        <thead><tr className="text-ink-soft"><th className="py-1.5">#</th><th>Hook</th><th>Platform</th><th className="text-right">Views</th><th className="text-right">Likes</th></tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i} className="border-t border-line"><td className="py-2 font-mono text-ink-soft">{i + 1}</td><td className="pr-3 text-ink">{r[0]}</td><td>{r[1]}</td><td className="tnum text-right">{r[2]}</td><td className="tnum text-right">{r[3]}</td></tr>)}</tbody>
      </table>
    );
  }
  if (tab === "countries") {
    return <div className="space-y-2.5">{[["Germany", 92], ["Canada", 81], ["USA", 74], ["UK", 52], ["Australia", 38], ["Ireland", 21]].map(([c, v]) => <Bar key={c as string} label={c as string} value={v as number} max={100} right={`${v}K likes`} />)}</div>;
  }
  if (tab === "audience") {
    return (
      <div className="grid gap-6 sm:grid-cols-2">
        <div><p className="eyebrow mb-3">Students</p><div className="space-y-2.5">{[["Scholarships", 88], ["Part-time jobs", 71], ["University selection", 55]].map(([c, v]) => <Bar key={c as string} label={c as string} value={v as number} max={100} />)}</div></div>
        <div><p className="eyebrow mb-3">Parents</p><div className="space-y-2.5">{[["Financial security", 76], ["Tuition and living", 69], ["Return on investment", 49]].map(([c, v]) => <Bar key={c as string} label={c as string} value={v as number} max={100} color="var(--accent)" />)}</div></div>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      {[["Instagram", "var(--p-instagram)", [82, 64, 71]], ["Facebook", "var(--p-facebook)", [48, 55, 40]], ["YouTube", "var(--p-youtube)", [70, 77, 88]]].map(([p, c, v]) => (
        <div key={p as string}><p className="mb-1.5 text-xs font-medium text-ink">{p as string} <span className="font-normal text-ink-soft">percentile within platform</span></p>
          <div className="space-y-1.5">{["Views", "Like rate", "Comment rate"].map((m, i) => <Bar key={m} label={m} value={(v as number[])[i]} max={100} color={c as string} />)}</div></div>
      ))}
    </div>
  );
}

function Frame({ children }: { children: React.ReactNode }) {
  return (
    <div className="overflow-hidden rounded-xl border border-line bg-surface shadow-[0_12px_32px_-12px_rgba(22,33,58,0.25)]">
      <div className="flex h-8 items-center gap-1.5 border-b border-line bg-paper px-3.5">
        {[0, 1, 2].map((i) => <span key={i} className="h-2.5 w-2.5 rounded-full bg-line" />)}
        <span className="ml-3 font-mono text-[10px] uppercase tracking-wider text-ink-soft">Illustrative sample, not live data</span>
      </div>
      <div className="min-h-[250px] p-5">{children}</div>
    </div>
  );
}

export default function Landing() {
  const [tab, setTab] = useState<Tab>("top");
  return (
    <div className="min-h-screen bg-paper [&_button]:cursor-pointer">
      <header className="sticky top-0 z-30 border-b border-white/10 bg-dark">
        <div className="mx-auto flex h-[72px] max-w-6xl items-center justify-between px-6">
          <img src="/brand/logo-light.png" alt="Career Gyan" className="h-9 w-auto" />
          <nav className="hidden items-center gap-8 text-sm font-medium text-paper/70 md:flex" aria-label="Main">
            <a href="#features" className="transition-colors hover:text-white">Features</a>
            <a href="#how-it-works" className="transition-colors hover:text-white">How it works</a>
            <a href="#tour" className="transition-colors hover:text-white">Screens</a>
          </nav>
          <div className="flex items-center gap-3">
            <Link to="/login" className="text-sm font-medium text-paper/70 transition-colors hover:text-white">Log in</Link>
            <Link to="/login" className="btn-brass inline-flex h-9 items-center rounded-md px-4 text-sm font-semibold transition-colors">Try for free</Link>
          </div>
        </div>
      </header>

      <section className="relative">
        <div className="bg-grid absolute inset-0 -z-0 opacity-70" aria-hidden />
        <div className="relative mx-auto grid max-w-6xl items-center gap-12 px-6 pb-20 pt-16 lg:grid-cols-2">
          <div>
            <span className="eyebrow mb-5 inline-block rounded-sm bg-[#C9A36A]/15 px-2.5 py-1">Study-abroad content research</span>
            <h1 className="mb-5 text-4xl font-semibold leading-tight text-ink sm:text-5xl">Know what Indian students watch before you shoot</h1>
            <p className="mb-8 max-w-lg text-lg leading-relaxed text-ink-soft">
              Instaveda turns Instagram, Facebook and YouTube exports into a ranked view of what is going viral for study-abroad audiences, what competitors are missing, and ten ideas to make next.
            </p>
            <div className="flex flex-wrap items-center gap-5">
              <Link to="/login" className="btn-brass inline-flex h-11 items-center rounded-md px-6 text-sm font-semibold transition-colors">Try for free</Link>
              <a href="#how-it-works" className="text-sm font-semibold text-ink transition-colors hover:text-primary">See how it works →</a>
            </div>
          </div>
          <Frame><MockPanel tab="top" /></Frame>
        </div>
      </section>

      <section id="features" className="border-y border-line bg-surface">
        <div className="mx-auto max-w-6xl px-6 py-20">
          <div className="mb-12 max-w-xl">
            <h2 className="mb-3 text-2xl font-semibold text-ink sm:text-3xl">Everything a content team needs, nothing it doesn't</h2>
            <p className="leading-relaxed text-ink-soft">Built around one weekly loop: upload, filter, learn, create.</p>
          </div>
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map(({ icon: Icon, title, description }) => (
              <div key={title} className="rounded-lg border border-line bg-paper p-5">
                <div className="mb-4 flex h-9 w-9 items-center justify-center rounded-md bg-primary/10 text-primary"><Icon size={18} /></div>
                <h3 className="mb-1.5 text-sm font-semibold text-ink">{title}</h3>
                <p className="text-sm leading-relaxed text-ink-soft">{description}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section id="how-it-works" className="mx-auto max-w-6xl px-6 py-20">
        <h2 className="mb-12 max-w-xl text-2xl font-semibold text-ink sm:text-3xl">From a raw export to ten shootable ideas in three steps</h2>
        <div className="grid gap-8 sm:grid-cols-3">
          {STEPS.map(({ step, title, description }) => (
            <div key={step}>
              <div className="mb-4 flex h-9 w-9 items-center justify-center rounded-full bg-dark font-mono text-sm font-semibold text-[#C9A36A]">{step}</div>
              <h3 className="mb-2 text-base font-semibold text-ink">{title}</h3>
              <p className="text-sm leading-relaxed text-ink-soft">{description}</p>
            </div>
          ))}
        </div>
      </section>

      <section id="tour" className="bg-dark">
        <div className="mx-auto max-w-6xl px-6 py-20">
          <div className="mb-10 max-w-xl">
            <h2 className="mb-3 text-2xl font-semibold text-paper sm:text-3xl">See Instaveda in action</h2>
            <p className="leading-relaxed text-paper/70">A quick look at the screens your team will use every week.</p>
          </div>
          <div className="mb-6 flex flex-wrap gap-2" role="tablist">
            {TABS.map((t) => (
              <button key={t.id} role="tab" aria-selected={tab === t.id} onClick={() => setTab(t.id)}
                className={`h-9 rounded-md px-4 text-sm font-medium transition-colors ${tab === t.id ? "bg-white/10 text-white" : "text-paper/60 hover:bg-white/5 hover:text-white"}`}>{t.label}</button>
            ))}
          </div>
          <Frame><MockPanel tab={tab} /></Frame>
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-6 py-20 text-center">
        <h2 className="mb-4 text-2xl font-semibold text-ink sm:text-3xl">Ready to plan next week's content from real data?</h2>
        <p className="mx-auto mb-8 max-w-md text-ink-soft">Sign in and upload your first file in minutes.</p>
        <Link to="/login" className="btn-brass inline-flex h-11 items-center rounded-md px-7 text-sm font-semibold transition-colors">Try for free</Link>
      </section>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-8">
          <img src="/brand/logo.png" alt="Career Gyan" className="h-8 w-auto" />
          <p className="text-xs text-ink-soft">© {new Date().getFullYear()} Instaveda for Career Gyan. Data comes from files you upload and approved APIs; nothing is scraped.</p>
        </div>
      </footer>
    </div>
  );
}
