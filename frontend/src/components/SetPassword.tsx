import { ArrowRight, LockKeyhole } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Brand } from "./Brand";
import { supabase } from "../lib/supabase";

interface SetPasswordProps {
  onComplete: () => void;
}

export function SetPassword({ onComplete }: SetPasswordProps) {
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    if (password.length < 8) {
      setError("Choose a password with at least 8 characters.");
      return;
    }
    if (password !== confirmation) {
      setError("The passwords do not match.");
      return;
    }

    setLoading(true);
    try {
      const { error: updateError } = await supabase.auth.updateUser({ password });
      if (updateError) throw updateError;
      onComplete();
    } catch (submitError) {
      setError(
        submitError instanceof Error
          ? submitError.message
          : "Unable to set your password. Please try again.",
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="login-screen">
      <section className="login-card" aria-label="Set your Canta password">
        <div className="login-showcase">
          <div className="login-brand">
            <Brand variant="login" />
          </div>
          <div className="login-showcase-copy">
            <span className="login-kicker">
              <LockKeyhole size={14} aria-hidden="true" /> YOUR PRIVATE WORKSPACE
            </span>
            <h1>Make this workspace yours.</h1>
            <p>Create a password to finish accepting your Canta invitation.</p>
          </div>
          <p className="login-showcase-footnote">Thoughtful by design. Always yours to approve.</p>
        </div>

        <div className="login-form-panel">
          <div className="login-form-heading">
            <div className="login-mobile-brand">
              <Brand variant="mobile" />
            </div>
            <span className="login-welcome">COMPLETE YOUR INVITATION</span>
            <h2>Set your password</h2>
            <p>Use at least 8 characters. You’ll use this to sign in next time.</p>
          </div>

          {error && (
            <div className="login-error" role="alert">
              <span className="login-error-icon" aria-hidden="true">!</span>
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="login-form">
            <div className="login-field">
              <label htmlFor="new-password">Password</label>
              <input
                id="new-password"
                type="password"
                autoComplete="new-password"
                minLength={8}
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
            </div>
            <div className="login-field">
              <label htmlFor="confirm-password">Confirm password</label>
              <input
                id="confirm-password"
                type="password"
                autoComplete="new-password"
                minLength={8}
                required
                value={confirmation}
                onChange={(event) => setConfirmation(event.target.value)}
              />
            </div>
            <button className="login-submit" type="submit" disabled={loading}>
              <span>{loading ? "Saving password..." : "Set password and continue"}</span>
              {!loading && <ArrowRight size={17} aria-hidden="true" />}
              {loading && <span className="login-submit-spinner" aria-hidden="true" />}
            </button>
          </form>

          <div className="login-security-note">
            <LockKeyhole size={15} aria-hidden="true" />
            <span>Your password is managed securely by Supabase.</span>
          </div>
          <p className="login-copyright">Canta Social Copilot <span>·</span> Create with intention.</p>
        </div>
      </section>
    </main>
  );
}
