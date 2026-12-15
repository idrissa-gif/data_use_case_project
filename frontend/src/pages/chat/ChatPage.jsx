import { useState } from "react";
import { api } from "../../api/client";
import { usePolling } from "../../api/hooks";
import { Card } from "../../components/ui";
import ChatBox from "../../components/ChatBox";

// Staff mode calls /v1/chat with the user's JWT (each answer respects their role).
// Customer mode previews the public /v1/chat/shop assistant (see the #shop page).
export const MODES = {
  staff: {
    label: "Équipe",
    path: "/v1/chat",
    hello: "Bonjour ! Je réponds à partir des données de la plateforme, dans la limite de votre rôle.",
    examples: ["Stock de P012", "Quelles sont les alertes ?", "Remplissage des entrepôts", "Chiffre d'affaires du jour", "Stocks bas"],
  },
  customer: {
    label: "Client (aperçu)",
    path: "/v1/chat/shop",
    hello: "Bonjour et bienvenue ! Que cherchez-vous aujourd'hui ?",
    examples: ["Une tasse rouge à moins de 10 euros", "Quelles catégories avez-vous ?", "P012 est-il disponible ?", "Commande ORD-538056, client 17198"],
  },
};

export const STATE_LABEL = { ready: "Modèle prêt", loading: "Chargement du modèle…", error: "Modèle indisponible", disabled: "Modèle désactivé" };
export const stateBadge = (s) => (s === "ready" ? "badge-paid" : s === "error" ? "badge-cancelled" : "badge-pending");

export default function ChatPage() {
  const [mode, setMode] = useState("staff");
  const status = usePolling(() => api("/v1/chat/status"), 5000);
  const state = status.data?.state;
  const m = MODES[mode];
  return (
    <div className="grid">
      <Card
        title="Assistant (modèle Hugging Face)"
        className="span-3"
        actions={
          <span className="row">
            {Object.entries(MODES).map(([id, x]) => (
              <button key={id} className={`btn ${mode === id ? "btn-primary" : "btn-ghost"}`} onClick={() => setMode(id)}>{x.label}</button>
            ))}
            <a className="btn btn-ghost" href="#shop" target="_blank" rel="noreferrer">Ouvrir la boutique ↗</a>
            <span className={`badge ${stateBadge(state)}`}>{STATE_LABEL[state] || "…"}</span>
          </span>
        }
      >
        <ChatBox key={mode} path={m.path} hello={m.hello} examples={m.examples} />
      </Card>
    </div>
  );
}
