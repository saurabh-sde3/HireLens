import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { api, ApiError } from "../api";
import { useSession } from "../session";
import { Logo } from "../App";

function AuthShell({ title, children, footer }: { title: string; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="auth-page">
      <Link to="/" className="brand auth-brand"><Logo /> HireLens</Link>
      <div className="card auth-card">
        <h1>{title}</h1>
        {children}
      </div>
      {footer && <div className="auth-footer">{footer}</div>}
    </div>
  );
}

function useAfterLogin() {
  const nav = useNavigate();
  const loc = useLocation();
  const from = (loc.state as { from?: string } | null)?.from || "/app";
  return () => nav(from, { replace: true });
}

export function Login() {
  const { signIn, me } = useSession();
  const done = useAfterLogin();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [needsVerify, setNeedsVerify] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (me) done();
  }, [me]); // eslint-disable-line react-hooks/exhaustive-deps

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const r = await api.login(email, password);
      await signIn(r.access_token);
    } catch (err) {
      setError((err as Error).message);
      setNeedsVerify(err instanceof ApiError && err.status === 403);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Sign in" footer={<>New to HireLens? <Link to="/signup">Create a free account</Link></>}>
      <form onSubmit={submit} className="stack">
        <label>Work email<input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <label>Password<input type="password" required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} /></label>
        {error && <div className="error">{error}</div>}
        {needsVerify && <ResendLink email={email} />}
        <button className="primary" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        <Link to="/forgot-password" className="small">Forgot your password?</Link>
      </form>
    </AuthShell>
  );
}

function ResendLink({ email }: { email: string }) {
  const [msg, setMsg] = useState("");
  return msg ? <div className="notice">{msg}</div> : (
    <button type="button" className="link" onClick={async () => setMsg((await api.resendVerification(email)).message)}>
      Send a new verification link
    </button>
  );
}

export function Signup() {
  const { signIn } = useSession();
  const nav = useNavigate();
  const [form, setForm] = useState({ full_name: "", company: "", email: "", password: "" });
  const [agree, setAgree] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const r = await api.signup(form);
      if (r.access_token) {
        await signIn(r.access_token);
        nav("/app/jobs/new", { replace: true });
      } else {
        setMessage(r.message || "Check your email to verify your account.");
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (message) {
    return (
      <AuthShell title="Check your inbox">
        <p>{message}</p>
        <p className="muted small">Did not get it? Check spam, or <ResendLink email={form.email} /></p>
      </AuthShell>
    );
  }

  return (
    <AuthShell title="Create your free account" footer={<>Already have an account? <Link to="/login">Sign in</Link></>}>
      <form onSubmit={submit} className="stack">
        <label>Your name<input required value={form.full_name} onChange={set("full_name")} autoComplete="name" /></label>
        <label>Company <span className="muted">(optional)</span><input value={form.company} onChange={set("company")} autoComplete="organization" /></label>
        <label>Work email<input type="email" required value={form.email} onChange={set("email")} autoComplete="email" /></label>
        <label>Password<input type="password" required minLength={8} value={form.password} onChange={set("password")} autoComplete="new-password" />
          <span className="hint">At least 8 characters</span></label>
        <label className="check">
          <input type="checkbox" checked={agree} onChange={(e) => setAgree(e.target.checked)} required />
          <span>I agree to the <Link to="/terms" target="_blank">Terms</Link> and <Link to="/privacy" target="_blank">Privacy Policy</Link>, and I have the right to upload the resumes I process.</span>
        </label>
        {error && <div className="error">{error}</div>}
        <button className="primary" disabled={busy || !agree}>{busy ? "Creating account…" : "Create account"}</button>
      </form>
    </AuthShell>
  );
}

export function VerifyEmail() {
  const [params] = useSearchParams();
  const { signIn } = useSession();
  const nav = useNavigate();
  const [error, setError] = useState("");
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const token = params.get("token") || "";
    api.verifyEmail(token)
      .then(async (r) => {
        await signIn(r.access_token);
        nav("/app", { replace: true });
      })
      .catch((e) => setError(e.message));
  }, [params, signIn, nav]);

  return (
    <AuthShell title="Verifying your email">
      {error ? <><div className="error">{error}</div><p><Link to="/login">Back to sign in</Link></p></> : <p className="muted">One moment…</p>}
    </AuthShell>
  );
}

export function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  return (
    <AuthShell title="Reset your password" footer={<Link to="/login">Back to sign in</Link>}>
      {msg ? <p>{msg}</p> : (
        <form className="stack" onSubmit={async (e) => {
          e.preventDefault();
          try { setMsg((await api.forgotPassword(email)).message); } catch (err) { setError((err as Error).message); }
        }}>
          <label>Work email<input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
          {error && <div className="error">{error}</div>}
          <button className="primary">Send reset link</button>
        </form>
      )}
    </AuthShell>
  );
}

export function ResetPassword() {
  const [params] = useSearchParams();
  const { signIn } = useSession();
  const nav = useNavigate();
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  return (
    <AuthShell title="Choose a new password">
      <form className="stack" onSubmit={async (e) => {
        e.preventDefault();
        try {
          const r = await api.resetPassword(params.get("token") || "", password);
          await signIn(r.access_token);
          nav("/app", { replace: true });
        } catch (err) { setError((err as Error).message); }
      }}>
        <label>New password<input type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" /></label>
        {error && <div className="error">{error}</div>}
        <button className="primary">Save password</button>
      </form>
    </AuthShell>
  );
}
