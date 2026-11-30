import { useState } from "react";
import { api, getSession } from "../../api/client";
import { STATUS_LABELS, dateTime, money } from "../../api/format";
import { usePolling } from "../../api/hooks";
import { Card, Empty, ErrorBox, Loading, StatusBadge } from "../../components/ui";

function NewOrder({ onCreated }) {
  const customers = usePolling(() => api("/v1/customers?limit=50"));
  const [customerId, setCustomerId] = useState("");
  const [lines, setLines] = useState([{ product_id: "P001", quantity: 1 }]);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);

  const update = (i, patch) => setLines(lines.map((l, j) => (j === i ? { ...l, ...patch } : l)));

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setResult(null);
    try {
      const order = await api("/v1/orders", {
        method: "POST",
        // A fresh key per click: retrying the same request (network glitch) never creates two orders.
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: { customer_id: Number(customerId || customers.data?.[0]?.id), items: lines.map((l) => ({ ...l, quantity: Number(l.quantity) })) },
      });
      setResult({ ok: order.status === "paid", order });
      onCreated();
    } catch (error) {
      setResult({ ok: false, error });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Nouvelle commande (Saga)">
      <form className="form" onSubmit={submit}>
        <label>
          Client
          <select value={customerId} onChange={(e) => setCustomerId(e.target.value)}>
            {(customers.data || []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.full_name}
              </option>
            ))}
          </select>
        </label>
        {lines.map((l, i) => (
          <div className="row" key={i}>
            <input aria-label="produit" value={l.product_id} onChange={(e) => update(i, { product_id: e.target.value.toUpperCase() })} placeholder="P001" />
            <input aria-label="quantité" type="number" min="1" value={l.quantity} onChange={(e) => update(i, { quantity: e.target.value })} />
            {lines.length > 1 && (
              <button type="button" className="btn btn-ghost" onClick={() => setLines(lines.filter((_, j) => j !== i))}>
                ✕
              </button>
            )}
          </div>
        ))}
        <div className="row">
          <button type="button" className="btn btn-ghost" onClick={() => setLines([...lines, { product_id: "", quantity: 1 }])}>
            + ligne
          </button>
          <button className="btn btn-primary" disabled={busy}>
            {busy ? "Envoi…" : "Commander"}
          </button>
        </div>
      </form>
      <ErrorBox error={customers.error} />
      {result?.order && (
        <p className={result.ok ? "success" : "error"}>
          {result.order.id} : <StatusBadge status={result.order.status} /> {money(result.order.total_cents)}
          {!result.ok && " — stock libéré (compensation)"}
        </p>
      )}
      {result?.error && (
        <p className="error">
          {result.error.code === "insufficient_stock"
            ? `Stock insuffisant : ${(result.error.details.items || []).map((i) => `${i.product_id} (${i.available} dispo)`).join(", ")}`
            : result.error.message}{" "}
          <code>{result.error.code}</code>
        </p>
      )}
      <p className="muted small">Plafond de paiement : 200 € (au-delà, le paiement est refusé et le stock libéré).</p>
    </Card>
  );
}

function OrderDetail({ id, onClose }) {
  const o = usePolling(() => api(`/v1/orders/${id}`), 0, [id]);
  return (
    <Card title={`Commande ${id}`} actions={<button className="btn btn-ghost" onClick={onClose}>Fermer</button>}>
      <ErrorBox error={o.error} />
      {o.data && (
        <>
          <p>
            <StatusBadge status={o.data.status} /> client #{o.data.customer_id} · {dateTime(o.data.created_at)} · <strong>{money(o.data.total_cents)}</strong>
          </p>
          <table>
            <thead>
              <tr><th>#</th><th>Produit</th><th>Qté</th><th>Prix unitaire</th><th>Total</th></tr>
            </thead>
            <tbody>
              {o.data.items.map((i) => (
                <tr key={i.line_no}>
                  <td>{i.line_no}</td><td className="mono">{i.product_id}</td><td>{i.quantity}</td>
                  <td>{money(i.unit_cents)}</td><td>{money(i.quantity * i.unit_cents)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </Card>
  );
}

export default function OrdersPage() {
  const [status, setStatus] = useState("");
  const [selected, setSelected] = useState(null);
  const orders = usePolling(() => api(`/v1/orders?limit=50${status ? `&status=${status}` : ""}`), 15000, [status]);
  const canOrder = ["admin", "service_account"].includes(getSession()?.role);

  return (
    <div className="grid">
      <Card
        title="Commandes"
        className="span-2"
        actions={
          <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="statut">
            <option value="">Tous les statuts</option>
            {Object.entries(STATUS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        }
      >
        <ErrorBox error={orders.error} />
        <Loading show={orders.loading && !orders.data} />
        <Empty show={orders.data?.length === 0}>Aucune commande.</Empty>
        {orders.data?.length > 0 && (
          <table className="clickable">
            <thead>
              <tr><th>Commande</th><th>Client</th><th>Statut</th><th>Total</th><th>Date</th></tr>
            </thead>
            <tbody>
              {orders.data.map((o) => (
                <tr key={o.id} onClick={() => setSelected(o.id)} className={selected === o.id ? "selected" : ""}>
                  <td className="mono">{o.id}</td><td>#{o.customer_id}</td><td><StatusBadge status={o.status} /></td>
                  <td>{money(o.total_cents)}</td><td>{dateTime(o.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
      <div className="stack">
        {selected && <OrderDetail id={selected} onClose={() => setSelected(null)} />}
        {canOrder ? <NewOrder onCreated={orders.reload} /> : <Card title="Nouvelle commande"><p className="muted">Réservé au rôle admin.</p></Card>}
      </div>
    </div>
  );
}
