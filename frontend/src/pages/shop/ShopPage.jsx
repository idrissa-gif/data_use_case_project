import ChatPanel from "../../components/ChatPanel";
import Icon from "../../components/icons";

const SHOP_CHAT = {
  path: "/v1/chat/shop",
  statusPath: "/v1/chat/shop/status",
  hello: "Bonjour et bienvenue ! Je peux vous aider à trouver un produit, vérifier sa disponibilité ou suivre une commande.",
  examples: ["Une tasse à moins de 10 euros", "Quelles catégories avez-vous ?", "P012 est-il disponible ?", "Commande ORD-538056, client 17198"],
};

// Public customer side: no login, no staff data, only the read-only /v1/chat/shop assistant.
export default function ShopPage() {
  return (
    <div className="storefront">
      <header className="store-top">
        <div className="brand"><span className="logo">M</span> Market</div>
        <a className="btn btn-ghost" href="#">Espace équipe</a>
      </header>
      <main className="store-main">
        <section className="store-hero">
          <span className="eyebrow"><Icon name="sparkle" size={14} /> Assistant boutique</span>
          <h1>Besoin d'aide pour choisir&nbsp;?</h1>
          <p>Décrivez ce que vous cherchez : produit, budget, disponibilité. Vous pouvez aussi suivre une commande avec son numéro et votre numéro de client.</p>
          <ul>
            <li>Recherche par mot-clé et par prix</li>
            <li>Disponibilité en temps réel</li>
            <li>Suivi de commande</li>
          </ul>
        </section>
        <div className="store-chat">
          <ChatPanel storageKey="market.chat.v1.shop" title="Assistant Market" {...SHOP_CHAT} />
        </div>
      </main>
    </div>
  );
}
