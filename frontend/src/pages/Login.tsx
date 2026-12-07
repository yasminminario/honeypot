import { type FormEvent, useState } from "react";
import { api, ApiError } from "../api/client";

export function Login({ onLogin }: { onLogin: () => void }) {
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    setError("");
    setLoading(true);
    try {
      await api("/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      });
      onLogin();
    } catch (failure) {
      setError(failure instanceof ApiError && failure.status === 401
        ? "Invalid username or password." : "Login request failed.");
    } finally {
      setLoading(false);
    }
  }

  return <form onSubmit={submit}>
    <h2>Login</h2>
    <p><label>Username <input name="username" autoComplete="username" required /></label></p>
    <p><label>Password <input name="password" type="password" autoComplete="current-password" required /></label></p>
    <button disabled={loading}>{loading ? "Signing in…" : "Login"}</button>
    {error && <p role="alert">{error}</p>}
  </form>;
}
