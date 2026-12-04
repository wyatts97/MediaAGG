import { useState } from "react";
import { ApiError, login } from "../api";

export function Login({ onSuccess }: { onSuccess: () => void }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(password);
      onSuccess();
    } catch (err) {
      setError(err instanceof ApiError && err.status === 401 ? "Incorrect password" : "Could not sign in");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-bg p-4">
      <form onSubmit={submit} className="w-full max-w-sm rounded-xl border border-line bg-panel p-6 shadow-2xl">
        <h1 className="mb-1 text-xl font-bold tracking-tight"><span className="text-accent">◉</span> Aggregator</h1>
        <p className="mb-5 text-sm text-muted">Enter your password to continue.</p>
        <label htmlFor="pw" className="mb-1 block text-xs font-medium text-muted">Password</label>
        <input
          id="pw"
          type="password"
          autoFocus
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          className="mb-3 w-full rounded-md border border-line bg-bg px-3 py-2 text-ink focus:border-accent focus:outline-none"
        />
        {error && <p role="alert" className="mb-3 text-sm text-bad">{error}</p>}
        <button
          type="submit"
          disabled={busy || !password}
          className="w-full rounded-md bg-accent px-3 py-2 font-semibold text-bg transition hover:brightness-110 disabled:opacity-50"
        >
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </main>
  );
}
