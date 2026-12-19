import { Link } from "react-router-dom";
import { Logo } from "../App";

// NOTE: starter text only. Have this reviewed by a lawyer before a public launch.

function LegalShell({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="legal">
      <Link to="/" className="brand"><Logo /> HireLens</Link>
      <h1>{title}</h1>
      {children}
    </div>
  );
}

export function Privacy() {
  return (
    <LegalShell title="Privacy Policy">
      <p className="muted">Draft. Last updated when published.</p>
      <h2>What we collect</h2>
      <p>Your account details (name, email, company), the job descriptions you add, and the resumes you upload, including the personal details in them.</p>
      <h2>How we use it</h2>
      <p>Only to provide HireLens to you: to extract skills and experience, score candidates against your jobs, and show you the results. We do not sell data and we do not use your resumes to train AI models.</p>
      <h2>AI processing</h2>
      <p>Job descriptions and resumes are processed by AI models hosted on Amazon Web Services (Amazon Bedrock). Scores are advisory. Hiring decisions are made by people.</p>
      <h2>Your responsibilities</h2>
      <p>You must have a lawful basis and, where required, the candidate's consent to upload and process their resume.</p>
      <h2>Storage and security</h2>
      <p>Data is stored on AWS, encrypted in transit and at rest. Access is limited to your workspace.</p>
      <h2>Deletion</h2>
      <p>You can delete any candidate, any job, or your whole account from inside the app. Deleted data is removed from our database and file storage; backups expire within 7 days.</p>
      <h2>Contact</h2>
      <p>Questions or requests: privacy@your-domain.example</p>
    </LegalShell>
  );
}

export function Terms() {
  return (
    <LegalShell title="Terms of Use">
      <p className="muted">Draft. Last updated when published.</p>
      <h2>The service</h2>
      <p>HireLens helps you review resumes against a job description. Scores are suggestions to support, not replace, your judgement.</p>
      <h2>Fair use</h2>
      <p>The free plan has monthly limits on jobs and resumes. Do not upload content you do not have the right to process, and do not use HireLens to discriminate against candidates on protected characteristics.</p>
      <h2>Accounts</h2>
      <p>Keep your password safe. You are responsible for activity in your account.</p>
      <h2>Availability</h2>
      <p>We work to keep HireLens available but provide it as is, without guarantees, while it is in early access.</p>
    </LegalShell>
  );
}
