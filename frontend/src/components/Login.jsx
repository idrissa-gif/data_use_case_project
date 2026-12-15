import { useState } from "react";
import { login } from "../api/client";

const DEMO = ["admin", "analyst", "logistics", "catalog"];

export default function Login({ onLogin }) {
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onLogin(await login(username, password));
    } catch (err) {
      setError(err.status === 401 ? "Identifiants invalides." : err.status === 429 ? "Trop de tentatives, réessayez dans une minute." : err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login">
      <form className="card login-card" onSubmit={submit}>
        <div className="brand brand-lg">
          <span className="logo">M</span> Market
        </div>
        <p className="muted">Gestion intelligente des stocks</p>
        <label>
          Utilisateur
          <input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required />
        </label>
        <label>
          Mot de passe
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
        </label>
        {error && <p className="error">{error}</p>}
        <a className="muted small" href="#shop">Vous êtes client ? Accéder à la boutique</a>
        <button className="btn btn-primary" disabled={busy}>
          {busy ? "Connexion…" : "Se connecter"}
        </button>
        <p className="muted small">
          Comptes de démo : {DEMO.map((u) => <code key={u}>{u}</code>).reduce((a, b) => [a, " ", b])} (mot de passe :
          <code>DEMO_USERS_PASSWORD</code> du fichier .env)
        </p>
      </form>
    </main>
  );
}
