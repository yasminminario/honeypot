import { type FormEvent, useState } from "react";
import { api, ApiError } from "../api/client";

export function Login({ onLogin }: { onLogin: (username: string) => void }) {
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    setError("");
    setLoading(true);
    try {
      const { username } = await api<{ username: string }>("/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      });
      onLogin(username);
    } catch (failure) {
      setError(failure instanceof ApiError && failure.status === 401
        ? "Invalid username or password." : "Login request failed.");
    } finally {
      setLoading(false);
    }
  }

  return <form className="login-form" onSubmit={submit} aria-busy={loading}>
    <h2>Sign in</h2>
    <p className="muted">Use your CyberBee operator credentials.</p>
    <label className="field">Username <input name="username" autoComplete="username" required /></label>
    <label className="field">Password <input name="password" type="password" autoComplete="current-password" required /></label>
    <button type="submit" disabled={loading}>{loading ? "Signing in…" : "Sign in"}</button>
    {error && <p className="alert" role="alert">{error}</p>}
  </form>;
}
