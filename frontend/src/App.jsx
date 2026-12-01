import { useEffect, useState } from "react";
import { getSession, onSessionExpired, setSession } from "./api/client";
import { ROLE_LABELS } from "./api/format";
import Login from "./components/Login";
import CatalogPage from "./pages/catalog/CatalogPage";
import LogisticsPage from "./pages/logistics/LogisticsPage";
import ObservabilityPage from "./pages/observability/ObservabilityPage";
import OrdersPage from "./pages/orders/OrdersPage";
import OverviewPage from "./pages/overview/OverviewPage";

const TABS = [
  { id: "overview", label: "Vue d'ensemble", page: OverviewPage },
  { id: "orders", label: "Commandes", page: OrdersPage },
  { id: "catalog", label: "Catalogue", page: CatalogPage },
  { id: "logistics", label: "Logistique", page: LogisticsPage },
  { id: "observability", label: "Observabilité", page: ObservabilityPage },
];

const tabFromHash = () => TABS.find((t) => `#${t.id}` === window.location.hash)?.id || "overview";

export default function App() {
  const [session, setLocalSession] = useState(() => {
    const s = getSession();
    return s && s.expiresAt > Date.now() ? s : null;
  });
  const [tab, setTab] = useState(tabFromHash);

  useEffect(() => onSessionExpired(() => setLocalSession(null)), []);
  useEffect(() => {
    const h = () => setTab(tabFromHash());
    window.addEventListener("hashchange", h);
    return () => window.removeEventListener("hashchange", h);
  }, []);

  if (!session) return <Login onLogin={setLocalSession} />;

  const Page = TABS.find((t) => t.id === tab).page;
  return (
    <>
      <header className="topbar">
        <div className="brand">
          <span className="logo">M</span> Market
        </div>
        <nav className="tabs">
          {TABS.map((t) => (
            <a key={t.id} href={`#${t.id}`} className={t.id === tab ? "active" : ""} aria-current={t.id === tab ? "page" : undefined}>
              {t.label}
            </a>
          ))}
        </nav>
        <div className="user">
          <span>
            {session.username} <span className="muted small">· {ROLE_LABELS[session.role]}</span>
          </span>
          <button className="btn btn-ghost" onClick={() => { setSession(null); setLocalSession(null); }}>
            Déconnexion
          </button>
        </div>
      </header>
      <main className="content">
        <Page />
      </main>
    </>
  );
}
