import { useState } from "react";
import { ALERT_LABELS, STATUS_LABELS, dateTime } from "../api/format";

export function Card({ title, actions, children, className = "" }) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <header className="card-head">
          <h2>{title}</h2>
          <div className="card-actions">{actions}</div>
        </header>
      )}
      {children}
    </section>
  );
}

export function Kpi({ label, value, hint, tone }) {
  return (
    <div className={`kpi ${tone ? `kpi-${tone}` : ""}`}>
      <span className="kpi-label">{label}</span>
      <strong className="kpi-value">{value}</strong>
      {hint && <span className="kpi-hint">{hint}</span>}
    </div>
  );
}

export function ErrorBox({ error }) {
  if (!error) return null;
  const text =
    error.status === 403
      ? "Votre rôle ne donne pas accès à ces données."
      : error.status === 0 || error instanceof TypeError
        ? "Gateway injoignable."
        : error.message;
  return (
    <p className="error" role="alert">
      {text} {error.code && error.status !== 403 && <code>{error.code}</code>}
    </p>
  );
}

export function Loading({ show }) {
  return show ? <p className="muted">Chargement…</p> : null;
}

export function Empty({ show, children }) {
  return show ? <p className="muted">{children}</p> : null;
}

export function StatusBadge({ status }) {
  return <span className={`badge badge-${status}`}>{STATUS_LABELS[status] || status}</span>;
}

export function SeverityBadge({ severity }) {
  return <span className={`badge sev-${severity}`}>{severity}</span>;
}

export function AlertList({ alerts }) {
  if (!alerts?.length) return <p className="muted">Aucune alerte sur la période.</p>;
  return (
    <ul className="alerts">
      {alerts.map((a) => (
        <li key={a.id} className={`alert sev-border-${a.severity}`}>
          <div>
            <strong>{ALERT_LABELS[a.kind] || a.kind}</strong> <span className="mono">{a.subject}</span>
            <div className="muted small">{Object.entries(a.detail || {}).map(([k, v]) => `${k}: ${v}`).join(" · ")}</div>
          </div>
          <div className="alert-meta">
            <SeverityBadge severity={a.severity} />
            <span className="muted small">{dateTime(a.created_at)}</span>
          </div>
        </li>
      ))}
    </ul>
  );
}

// Product picture with a placeholder when there is none or the image store is unreachable.
export function Thumb({ url, name }) {
  const [broken, setBroken] = useState(false);
  if (!url || broken) return <span className="thumb thumb-empty" title="Pas d'image">▢</span>;
  return <img className="thumb" src={url} alt={name} loading="lazy" onError={() => setBroken(true)} />;
}
