import { useEffect, useState } from "react";
import ChatPanel from "../../components/ChatPanel";
import Icon from "../../components/icons";
import ThemeToggle from "../../components/ThemeToggle";
import AuthDialog from "./AuthDialog";
import CartDrawer from "./CartDrawer";
import MyOrders from "./MyOrders";
import ProductGrid from "./ProductGrid";
import { useCart } from "./useCart";
import { useCustomer } from "./useCustomer";

const CHAT_KEY = "market.shop.chat.open";
const SHOP_CHAT = {
  path: "/v1/chat/shop",
  statusPath: "/v1/chat/shop/status",
  hello: "Bonjour et bienvenue ! Je peux vous aider à trouver un produit, vérifier sa disponibilité ou suivre une commande.",
  examples: ["Une tasse à moins de 10 euros", "Quelles catégories avez-vous ?", "P012 est-il disponible ?"],
};

// Public storefront. Browsing needs no account; signing in is only asked when the customer places an order.
export default function ShopPage() {
  const cart = useCart();
  const account = useCustomer();
  const { customer } = account;
  const [tab, setTab] = useState("products");
  const [dialog, setDialog] = useState(null); // null | { reason }
  const [cartOpen, setCartOpen] = useState(false);
  const [ordersKey, setOrdersKey] = useState(0);
  const [chatOpen, setChatOpen] = useState(() => {
    const saved = localStorage.getItem(CHAT_KEY);
    return saved ? saved === "1" : window.innerWidth >= 1180;
  });

  useEffect(() => {
    localStorage.setItem(CHAT_KEY, chatOpen ? "1" : "0");
  }, [chatOpen]);

  return (
    <div className="shop">
      <header className="shop-top">
        <div className="brand"><span className="logo">M</span> Market</div>
        <nav className="shop-nav" aria-label="Boutique">
          <button className={tab === "products" ? "on" : ""} onClick={() => setTab("products")}><Icon name="store" size={16} /> Produits</button>
          <button className={tab === "orders" ? "on" : ""} onClick={() => setTab("orders")}><Icon name="orders" size={16} /> Mes commandes</button>
        </nav>
        <div className="shop-actions">
          <ThemeToggle />
          <button className={`btn ${chatOpen ? "btn-soft" : ""}`} onClick={() => setChatOpen(!chatOpen)} aria-pressed={chatOpen} title={chatOpen ? "Masquer l'assistant" : "Afficher l'assistant"}>
            <Icon name="chat" size={16} /> <span className="hide-sm">Assistant</span>
          </button>
          <button className="btn cart-btn" onClick={() => setCartOpen(true)} aria-label={`Panier, ${cart.count} article${cart.count > 1 ? "s" : ""}`}>
            <Icon name="cart" size={16} /> <span className="hide-sm">Panier</span>
            {cart.count > 0 && <span className="count-pill">{cart.count}</span>}
          </button>
          {customer ? (
            <span className="whoami">
              <span className="avatar">{customer.name.slice(0, 1).toUpperCase()}</span>
              <span className="hide-sm">{customer.name}</span>
              <button className="icon-btn" onClick={account.signOut} aria-label="Se déconnecter" title="Se déconnecter"><Icon name="logout" size={16} /></button>
            </span>
          ) : (
            <button className="btn btn-primary" onClick={() => setDialog({})}><Icon name="user" size={16} /> <span className="hide-sm">Connexion</span></button>
          )}
        </div>
      </header>

      <div className={`shop-body ${chatOpen ? "with-chat" : ""}`}>
        <main className="shop-main">
          {tab === "products" ? (
            <>
              <section className="shop-hero">
                <h1>Trouvez le bon produit</h1>
                <p>Parcourez le catalogue librement. Connectez-vous seulement quand vous êtes prêt à commander.</p>
              </section>
              <ProductGrid cart={cart} />
            </>
          ) : (
            <>
              <section className="shop-hero"><h1>Mes commandes</h1><p>Le suivi de vos achats.</p></section>
              <MyOrders customer={customer} refreshKey={ordersKey} onLogin={() => setDialog({})} onBrowse={() => setTab("products")} />
            </>
          )}
        </main>

        {chatOpen && (
          <aside className="shop-chat" aria-label="Assistant">
            <ChatPanel storageKey="market.chat.v1.shop" title="Assistant Market" {...SHOP_CHAT} onClose={() => setChatOpen(false)} />
          </aside>
        )}
      </div>

      {cartOpen && (
        <CartDrawer cart={cart} customer={customer} onLogin={() => setDialog({ reason: "Connectez-vous pour finaliser votre commande. Votre panier est conservé." })}
          onClose={() => setCartOpen(false)} onOrdered={() => setOrdersKey((k) => k + 1)} />
      )}
      {dialog && <AuthDialog customerApi={account} reason={dialog.reason} onClose={() => setDialog(null)} />}
    </div>
  );
}
