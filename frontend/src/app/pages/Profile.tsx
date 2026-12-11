import { useEffect, useState } from "react";
import { Eye, EyeOff, KeyRound, UserRound } from "lucide-react";
import { api } from "../../lib/api";
import { Btn, Card, Loading, PageTitle, inputCls, useToast } from "../../lib/ui";

type Me = { id: number; email: string; name: string; first_name: string; last_name: string };

function Field({ label, children, hint }: { label: string; children: React.ReactNode; hint?: string }) {
  return <label className="block text-sm font-medium text-ink">{label}<div className="mt-1">{children}</div>{hint && <span className="mt-1 block text-xs font-normal text-ink-soft">{hint}</span>}</label>;
}

function PasswordInput({ value, onChange, autoComplete, label }: { value: string; onChange: (v: string) => void; autoComplete: string; label: string }) {
  const [show, setShow] = useState(false);
  return (
    <div className="relative">
      <input type={show ? "text" : "password"} className={`${inputCls} pr-10`} value={value} autoComplete={autoComplete} aria-label={label} onChange={(e) => onChange(e.target.value)} />
      <button type="button" onClick={() => setShow(!show)} aria-label={show ? "Hide password" : "Show password"} className="absolute inset-y-0 right-0 grid w-10 place-items-center text-ink-soft hover:text-ink">
        {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}</button>
    </div>
  );
}

export default function Profile() {
  const toast = useToast();
  const [me, setMe] = useState<Me | null>(null);
  const [form, setForm] = useState({ first_name: "", last_name: "", email: "" });
  const [saving, setSaving] = useState(false);
  const [pw, setPw] = useState({ current: "", next: "", again: "" });
  const [pwBusy, setPwBusy] = useState(false);
  const [pwError, setPwError] = useState("");

  const load = (u: Me) => { setMe(u); setForm({ first_name: u.first_name, last_name: u.last_name, email: u.email }); };
  useEffect(() => { api<Me>("/api/auth/me").then(load).catch((e: Error) => toast(e.message, true)); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, []);

  if (!me) return <Loading />;
  const dirty = form.first_name !== me.first_name || form.last_name !== me.last_name || form.email !== me.email;

  const save = async () => {
    setSaving(true);
    try {
      const u = await api<Me>("/api/auth/profile", { method: "PUT", body: form });
      load(u);
      window.dispatchEvent(new CustomEvent("iv-profile", { detail: u }));   // keeps the sidebar in step
      toast("Profile updated.");
    } catch (e) { toast((e as Error).message, true); } finally { setSaving(false); }
  };

  const changePw = async () => {
    setPwError("");
    if (!pw.current) return setPwError("Enter your current password.");
    if (pw.next.length < 10) return setPwError("The new password must be at least 10 characters.");
    if (pw.next !== pw.again) return setPwError("The new password and its confirmation do not match.");
    setPwBusy(true);
    try {
      await api("/api/auth/password", { method: "POST", body: { current: pw.current, new: pw.next } });
      setPw({ current: "", next: "", again: "" });
      toast("Password changed.");
    } catch (e) { setPwError((e as Error).message); } finally { setPwBusy(false); }
  };

  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <PageTitle title="Profile" />
      <Card title={<span className="inline-flex items-center gap-2"><UserRound className="h-4 w-4 text-primary" />Your details</span>}>
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); if (dirty && !saving) void save(); }}>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="First name"><input className={inputCls} value={form.first_name} maxLength={80} autoComplete="given-name" onChange={(e) => setForm({ ...form, first_name: e.target.value })} /></Field>
            <Field label="Last name"><input className={inputCls} value={form.last_name} maxLength={80} autoComplete="family-name" onChange={(e) => setForm({ ...form, last_name: e.target.value })} /></Field>
          </div>
          <Field label="Email" hint="You sign in with this address."><input type="email" className={inputCls} value={form.email} autoComplete="email" onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>
          <div className="flex items-center gap-3">
            <Btn type="submit" disabled={!dirty || saving || !form.first_name.trim() || !form.email.trim()}>{saving ? "Saving…" : "Save changes"}</Btn>
            {dirty && !saving && <Btn variant="ghost" onClick={() => load(me)}>Discard</Btn>}
          </div>
        </form>
      </Card>
      <Card title={<span className="inline-flex items-center gap-2"><KeyRound className="h-4 w-4 text-primary" />Change password</span>}>
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); if (!pwBusy) void changePw(); }}>
          <Field label="Current password"><PasswordInput label="Current password" value={pw.current} autoComplete="current-password" onChange={(v) => setPw({ ...pw, current: v })} /></Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="New password" hint="At least 10 characters."><PasswordInput label="New password" value={pw.next} autoComplete="new-password" onChange={(v) => setPw({ ...pw, next: v })} /></Field>
            <Field label="Confirm new password"><PasswordInput label="Confirm new password" value={pw.again} autoComplete="new-password" onChange={(v) => setPw({ ...pw, again: v })} /></Field>
          </div>
          {pwError && <p className="text-sm text-red-700" role="alert">{pwError}</p>}
          <Btn type="submit" disabled={pwBusy || !pw.current || !pw.next || !pw.again}>{pwBusy ? "Updating…" : "Change password"}</Btn>
        </form>
      </Card>
    </div>
  );
}
