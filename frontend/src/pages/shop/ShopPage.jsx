import { api } from "../../api/client";
import { usePolling } from "../../api/hooks";
import ChatBox from "../../components/ChatBox";
import { MODES, STATE_LABEL, stateBadge } from "../chat/ChatPage";

// Public customer side: no login, no staff data. Only the read-only /v1/chat/shop assistant.
export default function ShopPage() {
  const status = usePolling(() => api("/v1/chat/shop/status"), 5000);
  const state = status.data?.state;
  const m = MODES.customer;
  return (
    <>
      <header className="topbar">
        <div className="brand"><span className="logo">M</span> Market</div>
        <span className="muted">Boutique en ligne</span>
        <div className="user">
          <span className={`badge ${stateBadge(state)}`}>{STATE_LABEL[state] || "…"}</span>
          <a className="btn btn-ghost" href="#">Espace équipe</a>
        </div>
      </header>
      <main className="content shop">
        <section className="card">
          <h1 className="shop-title">Besoin d'aide pour choisir ?</h1>
          <p className="muted">Posez vos questions à notre assistant : recherche de produits, disponibilité, suivi de commande.</p>
          <ChatBox path={m.path} hello={m.hello} examples={m.examples} />
        </section>
      </main>
    </>
  );
}
