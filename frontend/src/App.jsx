import { useEffect, useState } from "react";
import { getSession, onSessionExpired, setSession } from "./api/client";
import { ROLE_LABELS } from "./api/format";
import ThemeToggle from "./components/ThemeToggle";
import ChatPanel from "./components/ChatPanel";
import Icon from "./components/icons";
import Login from "./components/Login";
import CatalogPage from "./pages/catalog/CatalogPage";
import LogisticsPage from "./pages/logistics/LogisticsPage";
import ObservabilityPage from "./pages/observability/ObservabilityPage";
import OrdersPage from "./pages/orders/OrdersPage";
import OverviewPage from "./pages/overview/OverviewPage";
import ShopPage from "./pages/shop/ShopPage";

const TABS = [
  { id: "overview", label: "Vue d'ensemble", icon: "overview", sub: "Activité en temps réel et alertes de stock", page: OverviewPage },
  { id: "orders", label: "Commandes", icon: "orders", sub: "Suivi des commandes et des paiements", page: OrdersPage },
  { id: "catalog", label: "Catalogue", icon: "catalog", sub: "Produits, prix et images", page: CatalogPage },
  { id: "logistics", label: "Logistique", icon: "logistics", sub: "Stocks, entrepôts et réapprovisionnement", page: LogisticsPage },
  { id: "observability", label: "Observabilité", icon: "observability", sub: "Santé des services et traces", page: ObservabilityPage },
];

const STAFF_CHAT = {
  path: "/v1/chat",
  statusPath: "/v1/chat/status",
  hello: "Bonjour ! Je réponds à partir des données de la plateforme, dans la limite de votre rôle.",
  examples: ["Stock de P012", "Quelles sont les alertes ?", "Remplissage des entrepôts", "Chiffre d'affaires du jour", "Stocks bas"],
};

const tabFromHash = () => TABS.find((t) => `#${t.id}` === window.location.hash)?.id || "overview";
const OPEN_KEY = "market.chat.open";
const initialOpen = () => {
  const saved = localStorage.getItem(OPEN_KEY);
  return saved === null ? window.innerWidth >= 1280 : saved === "1";
};

export default function App() {
  const [session, setLocalSession] = useState(() => {
    const s = getSession();
    return s && s.expiresAt > Date.now() ? s : null;
  });
  const [tab, setTab] = useState(tabFromHash);
  const [shop, setShop] = useState(() => window.location.hash === "#shop");
  const [chatOpen, setChatOpen] = useState(initialOpen);

  useEffect(() => onSessionExpired(() => setLocalSession(null)), []);
  useEffect(() => {
    const h = () => { setShop(window.location.hash === "#shop"); setTab(tabFromHash()); };
    window.addEventListener("hashchange", h);
    return () => window.removeEventListener("hashchange", h);
  }, []);
  useEffect(() => {
    localStorage.setItem(OPEN_KEY, chatOpen ? "1" : "0");
  }, [chatOpen]);

  if (shop) return <ShopPage />;
  if (!session) return <Login onLogin={setLocalSession} />;

  const current = TABS.find((t) => t.id === tab);
  const Page = current.page;
  return (
    <div className={`shell ${chatOpen ? "with-chat" : ""}`}>
      <aside className="sidebar">
        <div className="brand"><span className="logo">M</span> Market</div>
        <nav className="nav" aria-label="Navigation principale">
          {TABS.map((t) => (
            <a key={t.id} href={`#${t.id}`} className={t.id === tab ? "active" : ""} aria-current={t.id === tab ? "page" : undefined}>
              <Icon name={t.icon} /> <span>{t.label}</span>
            </a>
          ))}
          <a href="#shop" target="_blank" rel="noreferrer" className="nav-secondary"><Icon name="store" /> <span>Boutique client ↗</span></a>
        </nav>
        <div className="sidebar-user">
          <span className="avatar">{session.username.slice(0, 1).toUpperCase()}</span>
          <div>
            <strong>{session.username}</strong>
            <span>{ROLE_LABELS[session.role] || session.role}</span>
          </div>
          <ThemeToggle className="dark" />
          <button className="icon-btn dark" title="Déconnexion" aria-label="Déconnexion" onClick={() => { setSession(null); setLocalSession(null); }}>
            <Icon name="logout" />
          </button>
        </div>
      </aside>

      <div className="main">
        <header className="pagehead">
          <div>
            <h1>{current.label}</h1>
            <p>{current.sub}</p>
          </div>
          {!chatOpen && (
            <button className="btn btn-primary chat-open-btn" onClick={() => setChatOpen(true)}>
              <Icon name="chat" size={16} /> Assistant
            </button>
          )}
        </header>
        <main className="content"><Page /></main>
      </div>

      {chatOpen && (
        <aside className="chat-dock">
          <ChatPanel key={session.username} storageKey={`market.chat.v1.${session.username}`} {...STAFF_CHAT} onClose={() => setChatOpen(false)} />
        </aside>
      )}
    </div>
  );
}
