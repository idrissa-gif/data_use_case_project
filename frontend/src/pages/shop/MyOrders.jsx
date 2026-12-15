import { useEffect, useState } from "react";
import { dateTime, money } from "../../api/format";
import Icon from "../../components/icons";
import { StatusBadge } from "../../components/ui";
import { customerCall } from "./useCustomer";

// The signed-in customer's own orders (the API only ever returns the token owner's orders).
export default function MyOrders({ customer, refreshKey, onLogin, onBrowse }) {
  const [orders, setOrders] = useState(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    if (!customer) return;
    setError(false);
    customerCall("/v1/shop/orders?limit=30").then(setOrders).catch(() => setError(true));
  }, [customer, refreshKey]);

  if (!customer) {
    return (
      <div className="empty-state">
        <Icon name="orders" size={34} />
        <h3>Vos commandes</h3>
        <p className="muted">Connectez-vous pour voir vos commandes et suivre leur état.</p>
        <button className="btn btn-primary btn-lg" onClick={onLogin}><Icon name="user" size={16} /> Se connecter</button>
      </div>
    );
  }
  if (error) return <p className="error" role="alert">Impossible de charger vos commandes pour le moment.</p>;
  if (!orders) return <p className="muted">Chargement…</p>;
  if (orders.length === 0) {
    return (
      <div className="empty-state">
        <Icon name="box" size={34} />
        <h3>Aucune commande pour l'instant</h3>
        <p className="muted">Ajoutez des produits à votre panier, puis passez commande.</p>
        <button className="btn btn-primary btn-lg" onClick={onBrowse}>Voir les produits</button>
      </div>
    );
  }
  return (
    <section className="orders-list">
      {orders.map((o) => (
        <article key={o.id} className="order-card">
          <header>
            <div><strong>{o.id}</strong><span className="muted"> · {dateTime(o.created_at)}</span></div>
            <StatusBadge status={o.status} />
          </header>
          <ul>
            {o.items.map((i) => (
              <li key={i.line_no}><span>{i.quantity} × <code>{i.product_id}</code></span><span className="muted">{money(i.unit_cents)} l'unité</span><strong>{money(i.quantity * i.unit_cents)}</strong></li>
            ))}
          </ul>
          <footer><span className="muted">Total</span><strong>{money(o.total_cents)}</strong></footer>
        </article>
      ))}
    </section>
  );
}
