import { Link, Navigate, NavLink, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { SessionProvider, useSession } from "./session";
import Landing from "./pages/Landing";
import { ForgotPassword, Login, ResetPassword, Signup, VerifyEmail } from "./pages/AuthPages";
import Jobs from "./pages/Jobs";
import NewJob from "./pages/NewJob";
import JobDetail from "./pages/JobDetail";
import Settings from "./pages/Settings";
import { Privacy, Terms } from "./pages/Legal";

export default function App() {
  return (
    <SessionProvider>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<Login />} />
        <Route path="/signup" element={<Signup />} />
        <Route path="/verify-email" element={<VerifyEmail />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route path="/privacy" element={<Privacy />} />
        <Route path="/terms" element={<Terms />} />
        <Route path="/app" element={<RequireAuth />}>
          <Route index element={<Jobs />} />
          <Route path="jobs/new" element={<NewJob />} />
          <Route path="jobs/:jobId" element={<JobDetail />} />
          <Route path="settings" element={<Settings />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </SessionProvider>
  );
}

function RequireAuth() {
  const { me, loading, signOut } = useSession();
  const loc = useLocation();
  if (loading) return <div className="center muted">Loading…</div>;
  if (!me) return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  return (
    <div className="app">
      <header className="topbar">
        <Link to="/app" className="brand"><Logo /> HireLens</Link>
        <nav>
          <NavLink to="/app" end>Jobs</NavLink>
          <NavLink to="/app/settings">Account</NavLink>
        </nav>
        <div className="topbar-right">
          <span className="muted small">{me.workspace_name}</span>
          <button className="link" onClick={signOut}>Sign out</button>
        </div>
      </header>
      <main className="container">
        <Outlet />
      </main>
    </div>
  );
}

export function Logo() {
  return (
    <svg width="22" height="22" viewBox="0 0 32 32" aria-hidden="true">
      <circle cx="14" cy="14" r="9" fill="none" stroke="currentColor" strokeWidth="3" />
      <path d="M21 21l7 7" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
    </svg>
  );
}
