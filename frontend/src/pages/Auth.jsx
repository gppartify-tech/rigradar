import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { Bell, Radar, Store, Wrench } from "lucide-react";
import { ErrorBox, Field } from "../components/ui";
import { useAuth } from "../lib/auth";

const PERKS = [
  [Bell, "Price alerts", "We tell you when a part reaches your price."],
  [Wrench, "Whole-build tracking", "Plan a PC and follow the price of every part."],
  [Store, "Your own shop", "List what you sell on a page anyone can open."],
];

function AuthCard({ title, subtitle, children }) {
  return (
    <div className="container-page py-10 sm:py-14">
      <div className="card mx-auto grid max-w-4xl overflow-hidden lg:grid-cols-[1fr_1.2fr]">
        <aside className="hidden bg-brand-900 p-8 text-white lg:block dark:bg-brand-950">
          <Radar className="h-10 w-10 text-accent-400" aria-hidden="true" />
          <ul className="mt-10 space-y-6">
            {PERKS.map(([Icon, name, text]) => (
              <li key={name} className="flex gap-3">
                <Icon className="mt-0.5 h-5 w-5 shrink-0 text-brand-300" aria-hidden="true" />
                <span>
                  <span className="block font-display font-bold">{name}</span>
                  <span className="text-sm text-brand-100">{text}</span>
                </span>
              </li>
            ))}
          </ul>
        </aside>
        <div className="p-6 sm:p-10">
          <h1 className="text-3xl font-bold tracking-tight">{title}</h1>
          <p className="mb-6 mt-1 text-sm text-ink-600 dark:text-ink-300">{subtitle}</p>
          {children}
        </div>
      </div>
    </div>
  );
}

function useNext() {
  const [params] = useSearchParams();
  const next = params.get("next") || "/";
  return next.startsWith("/") && !next.startsWith("//") ? next : "/"; // only local redirects
}

export function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const next = useNext();
  const [form, setForm] = useState({ login: "", password: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(form.login, form.password);
      navigate(next, { replace: true });
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };
  return (
    <AuthCard title="Welcome back" subtitle="Log in to see your price alerts and listings.">
      <form onSubmit={submit} className="space-y-4">
        <Field label="E-mail or username"><input className="input" required autoComplete="username" value={form.login} onChange={(e) => setForm({ ...form, login: e.target.value })} /></Field>
        <Field label="Password"><input type="password" className="input" required autoComplete="current-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></Field>
        <ErrorBox error={error} />
        <button className="btn btn-primary w-full" disabled={busy}>{busy ? "Logging in…" : "Log in"}</button>
      </form>
      <p className="mt-4 text-center text-sm text-ink-500 dark:text-ink-400">
        New here? <Link to={`/register?next=${encodeURIComponent(next)}`} className="link">Create an account</Link>
      </p>
    </AuthCard>
  );
}

export function Register() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const next = useNext();
  const [form, setForm] = useState({ email: "", username: "", display_name: "", password: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await register({ ...form, display_name: form.display_name || undefined });
      navigate(next, { replace: true });
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };
  return (
    <AuthCard title="Create your account" subtitle="Track prices, get alerts and sell your old parts.">
      <form onSubmit={submit} className="space-y-4">
        <Field label="E-mail"><input type="email" className="input" required autoComplete="email" value={form.email} onChange={set("email")} /></Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Username" hint="Letters, numbers, _ and ."><input className="input" required minLength={3} maxLength={30} pattern="[A-Za-z0-9_.]+" autoComplete="username" value={form.username} onChange={set("username")} /></Field>
          <Field label="Display name"><input className="input" maxLength={60} value={form.display_name} onChange={set("display_name")} placeholder="Optional" /></Field>
        </div>
        <Field label="Password" hint="At least 8 characters"><input type="password" className="input" required minLength={8} autoComplete="new-password" value={form.password} onChange={set("password")} /></Field>
        <ErrorBox error={error} />
        <button className="btn btn-primary w-full" disabled={busy}>{busy ? "Creating account…" : "Create account"}</button>
      </form>
      <p className="mt-4 text-center text-sm text-ink-500 dark:text-ink-400">
        Already have an account? <Link to={`/login?next=${encodeURIComponent(next)}`} className="link">Log in</Link>
      </p>
    </AuthCard>
  );
}
