import { useState } from "react";
import Icon from "../../components/icons";

// Sign in or create a customer account. Only needed to place an order, never to browse.
export default function AuthDialog({ customerApi, reason, onClose }) {
  const [mode, setMode] = useState("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "login") await customerApi.signIn(email, password);
      else await customerApi.signUp(name, email, password);
      onClose(true);
    } catch (err) {
      const msg = { 401: "E-mail ou mot de passe incorrect.", 409: "Un compte existe déjà avec cet e-mail.", 422: "Vérifiez les champs (mot de passe : 8 caractères minimum).", 429: "Trop de tentatives, réessayez dans une minute." }[err.status];
      setError(msg || err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="overlay" onMouseDown={(e) => e.target === e.currentTarget && onClose(false)}>
      <form className="dialog" onSubmit={submit} role="dialog" aria-modal="true" aria-label="Connexion">
        <button type="button" className="icon-btn dialog-x" onClick={() => onClose(false)} aria-label="Fermer"><Icon name="close" /></button>
        <div className="tabs" role="tablist">
          <button type="button" role="tab" aria-selected={mode === "login"} className={mode === "login" ? "on" : ""} onClick={() => { setMode("login"); setError(null); }}>Connexion</button>
          <button type="button" role="tab" aria-selected={mode === "register"} className={mode === "register" ? "on" : ""} onClick={() => { setMode("register"); setError(null); }}>Créer un compte</button>
        </div>
        {reason && <p className="muted dialog-reason">{reason}</p>}
        {mode === "register" && (
          <label>Nom complet<input value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" required minLength={2} maxLength={80} autoFocus /></label>
        )}
        <label>E-mail<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required autoFocus={mode === "login"} /></label>
        <label>Mot de passe
          <span className="password">
            <input type={show ? "text" : "password"} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete={mode === "login" ? "current-password" : "new-password"} required minLength={mode === "register" ? 8 : 1} />
            <button type="button" className="icon-btn" onClick={() => setShow(!show)} aria-label={show ? "Masquer le mot de passe" : "Afficher le mot de passe"}><Icon name={show ? "eyeoff" : "eye"} /></button>
          </span>
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="btn btn-primary btn-lg" disabled={busy}>{busy ? "…" : mode === "login" ? "Se connecter" : "Créer mon compte"}</button>
      </form>
    </div>
  );
}
