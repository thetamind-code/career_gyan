import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, token } from "../lib/api";
import { Btn, inputCls } from "../lib/ui";

export default function Login() {
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault(); setErr(""); setBusy(true);
    try {
      const r = await api<{ token: string }>("/api/auth/login", { body: { email, password } });
      token.set(r.token);
      nav("/app", { replace: true });
    } catch (x) { setErr(x instanceof Error ? x.message : "Could not sign in"); }
    setBusy(false);
  }
  return (
    <div className="grid min-h-screen place-items-center bg-paper px-5">
      <div className="w-full max-w-sm">
        <Link to="/" className="mb-6 inline-block text-sm text-ink-soft hover:text-ink">← Back to home</Link>
        <form onSubmit={submit} className="rounded-lg border border-line bg-surface p-7">
          <img src="/brand/logo.png" alt="Career Gyan" className="mx-auto h-16 w-auto" />
          <h1 className="mt-6 text-center text-xl font-semibold text-ink">Sign in</h1>
          <p className="mt-1 text-center text-sm text-ink-soft">Study-abroad content research for Career Gyan.</p>
          <div className="mt-6 space-y-4">
            <label className="block text-sm font-medium text-ink">Email
              <input className={`${inputCls} mt-1.5`} type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required /></label>
            <label className="block text-sm font-medium text-ink">Password
              <input className={`${inputCls} mt-1.5`} type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required /></label>
          </div>
          {err && <p role="alert" className="mt-4 rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">{err}</p>}
          <div className="mt-6"><Btn type="submit" disabled={busy || !email || !password}>{busy ? "Signing in…" : "Sign in"}</Btn></div>
        </form>
      </div>
    </div>
  );
}
