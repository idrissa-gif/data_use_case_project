import { useState } from "react";
import { login } from "../api/client";
import Icon from "./icons";
import ThemeToggle from "./ThemeToggle";

const DEMO = [
  ["admin", "Administrateur"],
  ["analyst", "Analyste"],
  ["logistics", "Logistique"],
  ["catalog", "Catalogue"],
];

export default function Login({ onLogin }) {
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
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
    <main className="auth">
      <section className="auth-hero">
        <div className="brand brand-lg"><span className="logo">M</span> Market</div>
        <h1>Gardez toujours le bon stock, au bon endroit.</h1>
        <p>Suivi des commandes en temps réel, alertes de rupture et un assistant qui répond à vos questions sur les données de la plateforme.</p>
        <ul>
          <li><span>◔</span> Alertes de rupture calculées en continu</li>
          <li><span>▣</span> Catalogue, stocks et entrepôts réunis</li>
          <li><span>✦</span> Assistant intégré, avec l'historique de vos questions</li>
        </ul>
      </section>

      <section className="auth-panel">
        <span className="auth-theme"><ThemeToggle /></span>
        <form className="auth-card" onSubmit={submit}>
          <div>
            <h2>Connexion</h2>
            <p className="muted">Espace équipe</p>
          </div>
          <label>
            Utilisateur
            <input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required />
          </label>
          <label>
            Mot de passe
            <span className="password">
              <input type={show ? "text" : "password"} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
              <button type="button" className="icon-btn" onClick={() => setShow(!show)} aria-label={show ? "Masquer le mot de passe" : "Afficher le mot de passe"}>
                <Icon name={show ? "eyeoff" : "eye"} />
              </button>
            </span>
          </label>
          {error && <p className="error" role="alert">{error}</p>}
          <button className="btn btn-primary btn-lg" disabled={busy}>{busy ? "Connexion…" : "Se connecter"}</button>

          <div className="demo">
            <span className="muted small">Comptes de démonstration</span>
            <div>
              {DEMO.map(([u, label]) => (
                <button type="button" key={u} className={`chip ${username === u ? "chip-on" : ""}`} onClick={() => setUsername(u)} title={label}>{u}</button>
              ))}
            </div>
            <span className="muted small">Mot de passe : <code>DEMO_USERS_PASSWORD</code> du fichier .env</span>
          </div>
          <a className="shop-link" href="#shop"><Icon name="store" size={16} /> Vous êtes client ? Accéder à la boutique</a>
        </form>
      </section>
    </main>
  );
}
