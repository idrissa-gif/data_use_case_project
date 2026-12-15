import { useRef, useState } from "react";
import { money } from "../../api/format";
import Icon from "../../components/icons";
import { Thumb } from "../../components/ui";
import { customerCall } from "./useCustomer";

const newKey = () => (crypto.randomUUID ? crypto.randomUUID() : `k${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`);

function explain(err) {
  if (err.status === 409) return "Stock insuffisant pour un des articles. Réduisez la quantité et réessayez.";
  if (err.status === 503) return "Un service est momentanément indisponible, votre panier est conservé : réessayez dans un instant.";
  if (err.status === 401 || err.status === 403) return "Votre session a expiré, reconnectez-vous.";
  return err.message || "La commande n'a pas pu être passée.";
}

export default function CartDrawer({ cart, customer, onLogin, onClose, onOrdered }) {
  const key = useRef(newKey()); // same key on a retry, so a double click or a network retry never orders twice
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);

  async function order() {
    setBusy(true);
    setError(null);
    try {
      const o = await customerCall("/v1/shop/orders", {
        method: "POST",
        headers: { "Idempotency-Key": key.current },
        body: { items: cart.lines.map((l) => ({ product_id: l.id, quantity: l.qty })) },
      });
      key.current = newKey();
      cart.clear();
      setResult(o);
      onOrdered();
    } catch (err) {
      setError(explain(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="overlay overlay-right" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <aside className="drawer" role="dialog" aria-modal="true" aria-label="Panier">
        <header className="drawer-head">
          <h2>Mon panier</h2>
          <button className="icon-btn" onClick={onClose} aria-label="Fermer"><Icon name="close" /></button>
        </header>

        {result ? (
          <div className="drawer-done">
            <span className={`done-icon ${result.status === "paid" ? "ok" : "ko"}`}><Icon name={result.status === "paid" ? "check" : "close"} size={26} /></span>
            <h3>{result.status === "paid" ? "Commande confirmée" : "Paiement refusé"}</h3>
            <p className="muted">
              {result.status === "paid" ? <>Merci ! Votre commande <code>{result.id}</code> de {money(result.total_cents)} est payée.</> : <>La commande <code>{result.id}</code> n'a pas été payée (plafond de paiement dépassé). Le stock a été libéré.</>}
            </p>
            <button className="btn btn-primary btn-lg" onClick={onClose}>Continuer mes achats</button>
          </div>
        ) : cart.lines.length === 0 ? (
          <div className="drawer-done"><Icon name="cart" size={34} /><p className="muted">Votre panier est vide.</p><button className="btn" onClick={onClose}>Voir les produits</button></div>
        ) : (
          <>
            <ul className="cart-lines">
              {cart.lines.map((l) => (
                <li key={l.id}>
                  <Thumb url={l.image} name={l.name} />
                  <div className="cart-info">
                    <strong title={l.name}>{l.name}</strong>
                    <span className="muted">{money(l.price)} · {l.id}</span>
                  </div>
                  <div className="qty">
                    <button className="icon-btn" onClick={() => cart.setQty(l.id, l.qty - 1)} aria-label="Retirer un"><Icon name={l.qty === 1 ? "trash" : "minus"} size={14} /></button>
                    <span>{l.qty}</span>
                    <button className="icon-btn" onClick={() => cart.setQty(l.id, l.qty + 1)} aria-label="Ajouter un"><Icon name="plus" size={14} /></button>
                  </div>
                </li>
              ))}
            </ul>
            <footer className="drawer-foot">
              <div className="cart-total"><span>Total</span><strong>{money(cart.total)}</strong></div>
              {error && <p className="error" role="alert">{error}</p>}
              {customer ? (
                <button className="btn btn-primary btn-lg" disabled={busy} onClick={order}>{busy ? "Commande en cours…" : `Commander · ${money(cart.total)}`}</button>
              ) : (
                <button className="btn btn-primary btn-lg" onClick={onLogin}><Icon name="user" size={16} /> Se connecter pour commander</button>
              )}
              <p className="muted small">Vous pouvez parcourir et remplir votre panier sans compte. La connexion n'est demandée qu'au moment de commander.</p>
            </footer>
          </>
        )}
      </aside>
    </div>
  );
}
