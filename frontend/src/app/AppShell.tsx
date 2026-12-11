import { Suspense, lazy, useEffect, useState } from "react";
import { Navigate, NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { Home, LayoutDashboard, LogOut, Menu, Settings as Cog, Upload, UserRound, Workflow, X } from "lucide-react";
import { api, token } from "../lib/api";
import { FilterProvider } from "../lib/filters";
import { Loading, ToastProvider } from "../lib/ui";
import FilterBar from "./FilterBar";
import WeeklyLoop from "./WeeklyLoop";

const page = (f: () => Promise<{ default: React.ComponentType }>) => lazy(f);
const Overview = page(() => import("./pages/Overview"));
const UploadPage = page(() => import("./pages/Upload"));
const Hooks = page(() => import("./pages/Hooks"));
const Audience = page(() => import("./pages/Audience"));
const Gaps = page(() => import("./pages/Gaps"));
const Platforms = page(() => import("./pages/Platforms"));
const Concepts = page(() => import("./pages/Concepts"));
const DashboardPage = page(() => import("./pages/Dashboard"));
const DataProcessing = page(() => import("./pages/DataProcessing"));
const SettingsPage = page(() => import("./pages/Settings"));
const ProfilePage = page(() => import("./pages/Profile"));

const NAV = [
  { to: "/app", label: "Overview", icon: Home, end: true, filters: true },
  { to: "/app/upload", label: "Upload & Ingest", icon: Upload },
  { to: "/app/processing", label: "Data Processing", icon: Workflow },
  { to: "/app/dashboard", label: "Dashboard", icon: LayoutDashboard },
  // hidden for now: { to: "/app/hooks", label: "Hooks & Storytelling", filters: true },
  // hidden for now: { to: "/app/audience", label: "Parents vs Students", filters: true },
  // hidden for now: { to: "/app/gaps", label: "Gaps & Opportunities", filters: true },
  // hidden for now: { to: "/app/platforms", label: "Platform Comparison", filters: true },
  // hidden for now: { to: "/app/concepts", label: "Concepts" },
  { to: "/app/settings", label: "Settings", icon: Cog },
];

type User = { id: number; email: string; name: string; first_name?: string; last_name?: string };

export default function AppShell() {
  const [user, setUser] = useState<User | null>(null);
  const [checking, setChecking] = useState(!!token.get());
  const nav = useNavigate();
  useEffect(() => {
    document.title = "Dashboard | Career Gyan";
    if (token.get()) api<User>("/api/auth/me").then(setUser).catch(() => { /* api() already clears the token on 401; keep it on network errors */ }).finally(() => setChecking(false));
    const out = () => { setUser(null); nav("/login", { replace: true }); };
    const upd = (e: Event) => setUser((e as CustomEvent<User>).detail);
    window.addEventListener("iv-logout", out);
    window.addEventListener("iv-profile", upd);
    return () => { window.removeEventListener("iv-logout", out); window.removeEventListener("iv-profile", upd); };
  }, [nav]);
  if (checking) return <div className="min-h-screen" aria-busy="true"><Loading /></div>;
  if (!token.get() || !user) return <Navigate to="/login" replace />;
  return <ToastProvider><FilterProvider><Shell user={user} /></FilterProvider></ToastProvider>;
}

function Shell({ user }: { user: User }) {
  const [open, setOpen] = useState(false);
  const nav = useNavigate();
  const onProfile = useLocation().pathname.replace(/\/$/, "") === "/app/profile";   // the profile page has no weekly-loop header
  const logout = () => { token.clear(); nav("/login"); };
  const links = (
    <nav className="space-y-0.5 p-3" aria-label="Dashboard">
      {NAV.map((n) => (
        <NavLink key={n.to} to={n.to} end={n.end} onClick={() => setOpen(false)}
          className={({ isActive }) => `flex min-h-10 items-center gap-3 rounded-md px-3 text-sm transition-colors ${isActive ? "bg-paper font-medium text-ink" : "text-ink-soft hover:bg-paper hover:text-ink"}`}>
          <n.icon className="h-[18px] w-[18px]" />{n.label}
        </NavLink>
      ))}
    </nav>
  );
  const bar = (
    <Routes>{NAV.filter((n) => n.filters).map((n) => <Route key={n.to} path={n.to.replace("/app", "") || "/"} element={<FilterBar />} />)}</Routes>
  );
  return (
    <div className="min-h-screen md:grid md:grid-cols-[250px_1fr]">
      <aside className="hidden border-r border-line bg-white md:block">
        <div className="sticky top-0 flex h-screen flex-col">
          <div className="border-b border-line px-4 py-4"><img src="/brand/logo.png" alt="Career Gyan" className="mx-auto h-11 w-auto" /></div>
          <div className="flex-1 overflow-y-auto">{links}</div>
          <div className="border-t border-line p-3">
            <button onClick={logout} className="flex min-h-10 w-full items-center gap-3 rounded-md px-3 text-sm text-ink-soft hover:bg-paper hover:text-ink"><LogOut className="h-[18px] w-[18px]" />Sign out</button>
            <NavLink to="/app/profile" title="Your profile" aria-label="Your profile" className={({ isActive }) => `mt-1 flex items-center gap-2.5 rounded-md px-3 py-2 text-xs ${isActive ? "bg-paper text-ink" : "text-ink-soft hover:bg-paper hover:text-ink"}`}>
              <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-[#EFECFD] text-primary"><UserRound className="h-4 w-4" /></span>
              <span className="min-w-0"><span className="block truncate font-medium text-ink">{user.name || "Profile"}</span><span className="block truncate">{user.email}</span></span>
            </NavLink>
          </div>
        </div>
      </aside>
      <div className="sticky top-0 z-40 flex h-14 items-center justify-between border-b border-line bg-white px-4 md:hidden">
        <img src="/brand/logo.png" alt="Career Gyan" className="h-7 w-auto" />
        <button onClick={() => setOpen(!open)} aria-label="Menu" aria-expanded={open} className="grid h-10 w-10 place-items-center text-ink">{open ? <X /> : <Menu />}</button>
      </div>
      {open && <div className="fixed inset-x-0 bottom-0 top-14 z-40 overflow-y-auto bg-white md:hidden">{links}<div className="border-t border-line p-3"><NavLink to="/app/profile" onClick={() => setOpen(false)} className="flex min-h-10 w-full items-center gap-3 px-3 text-sm text-ink-soft"><UserRound className="h-[18px] w-[18px]" />Profile</NavLink><button onClick={logout} className="flex min-h-10 w-full items-center gap-3 px-3 text-sm text-ink-soft"><LogOut className="h-[18px] w-[18px]" />Sign out</button></div></div>}
      <div className="min-w-0">
        {!onProfile && <div className="sticky top-14 z-30 bg-paper md:top-0"><WeeklyLoop /></div>}
        <main className="px-4 py-6 sm:px-8">
          <div className="mx-auto max-w-6xl">
            {bar}
            <Suspense fallback={<Loading />}>
              <Routes>
                <Route index element={<Overview />} />
                <Route path="upload" element={<UploadPage />} />
                <Route path="processing" element={<DataProcessing />} />
                <Route path="dashboard" element={<DashboardPage />} />
                <Route path="hooks" element={<Hooks />} />
                <Route path="audience" element={<Audience />} />
                <Route path="gaps" element={<Gaps />} />
                <Route path="platforms" element={<Platforms />} />
                <Route path="concepts" element={<Concepts />} />
                <Route path="settings" element={<SettingsPage />} />
                <Route path="profile" element={<ProfilePage />} />
                <Route path="*" element={<Overview />} />
              </Routes>
            </Suspense>
          </div>
        </main>
      </div>
    </div>
  );
}
