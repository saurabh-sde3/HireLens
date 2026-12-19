import { Link } from "react-router-dom";
import { Logo } from "../App";
import { useSession } from "../session";

export default function Landing() {
  const { me } = useSession();
  return (
    <div className="landing">
      <header className="landing-nav">
        <span className="brand"><Logo /> HireLens</span>
        <nav>
          {me ? <Link to="/app" className="button primary">Open app</Link> : <>
            <Link to="/login">Sign in</Link>
            <Link to="/signup" className="button primary">Start free</Link>
          </>}
        </nav>
      </header>

      <section className="hero">
        <h1>Shortlist the right candidates in minutes, and see exactly why.</h1>
        <p className="lead">
          Paste a job description, drop in a pile of resumes, and HireLens ranks every candidate with a clear score:
          which must-have skills they have, what is missing, and how their experience compares.
        </p>
        <div className="hero-cta">
          <Link to="/signup" className="button primary big">Create a free account</Link>
          <span className="muted small">No credit card. Built for technical recruiters and HR teams.</span>
        </div>
      </section>

      <section className="steps">
        <div className="step"><span className="num">1</span><h3>Scan the JD</h3>
          <p>HireLens reads the job description and lists the must-have skills, nice-to-haves, experience and education. You can edit them.</p></div>
        <div className="step"><span className="num">2</span><h3>Upload resumes</h3>
          <p>Drag in PDF, Word or text resumes, many at once. Each one is read in the background in seconds.</p></div>
        <div className="step"><span className="num">3</span><h3>Get a ranked shortlist</h3>
          <p>Every candidate gets a score from 0 to 100 with matched and missing skills. Shortlist, add notes and export to CSV.</p></div>
      </section>

      <section className="features">
        <div><h3>Scores you can explain</h3><p>Each score is broken down into must-have skills, experience, nice-to-haves, overall fit and education. No black box.</p></div>
        <div><h3>You stay in control</h3><p>Change how much each factor counts, edit requirements, or override a score with a reason. Final decisions are always yours.</p></div>
        <div><h3>Fairer by design</h3><p>Names, contact details and photos are kept out of the scoring. Only skills, experience and education count.</p></div>
        <div><h3>Your data, your call</h3><p>Resumes are stored encrypted. Delete a candidate, a job or your whole account at any time.</p></div>
      </section>

      <footer className="landing-footer">
        <span>© {new Date().getFullYear()} HireLens</span>
        <Link to="/privacy">Privacy</Link>
        <Link to="/terms">Terms</Link>
      </footer>
    </div>
  );
}
