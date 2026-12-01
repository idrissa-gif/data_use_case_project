import { useState } from "react";
import { api, getSession } from "../../api/client";
import { count, time } from "../../api/format";
import { usePolling } from "../../api/hooks";
import { Gauge } from "../../components/charts";
import { AlertList, Card, Empty, ErrorBox } from "../../components/ui";

function AdjustStock({ onDone }) {
  const [form, setForm] = useState({ product_id: "P001", warehouse_id: 1, delta: 50 });
  const [msg, setMsg] = useState(null);
  async function submit(e) {
    e.preventDefault();
    try {
      const s = await api(`/v1/inventory/${form.product_id}/${form.warehouse_id}`, { method: "PATCH", body: { delta: Number(form.delta), reason: "manual" } });
      setMsg({ ok: true, text: `${s.product_id} @ WH-${s.warehouse_id} : ${s.quantity} unités (${s.available} disponibles)` });
      onDone();
    } catch (err) {
      setMsg({ ok: false, text: `${err.message} (${err.code})` });
    }
  }
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  return (
    <Card title="Réception / correction de stock">
      <form className="form" onSubmit={submit}>
        <div className="row">
          <input aria-label="produit" value={form.product_id} onChange={set("product_id")} />
          <input aria-label="entrepôt" type="number" min="1" value={form.warehouse_id} onChange={set("warehouse_id")} />
          <input aria-label="variation" type="number" value={form.delta} onChange={set("delta")} />
          <button className="btn btn-primary">Appliquer</button>
        </div>
      </form>
      {msg && <p className={msg.ok ? "success" : "error"}>{msg.text}</p>}
      <p className="muted small">Variation positive = livraison, négative = correction. Publie un événement sur le topic Kafka « stock ».</p>
    </Card>
  );
}

export default function LogisticsPage() {
  const wh = usePolling(() => api("/v1/warehouses"), 15000);
  const proj = usePolling(() => api("/v1/inventory-projections?limit=15"), 15000);
  const low = usePolling(() => api("/v1/inventory?low_only=true&limit=20"), 15000);
  const sat = usePolling(() => api("/v1/alerts?kind=warehouse_saturation&since_minutes=180&limit=5"), 30000);
  const canAdjust = ["admin", "logistics"].includes(getSession()?.role);

  return (
    <div className="grid">
      <Card title="Taux de remplissage des entrepôts (alerte > 90 %)" className="span-2">
        <ErrorBox error={wh.error} />
        {(wh.data || []).map((w) => (
          <div className="warehouse" key={w.warehouse_id}>
            <div className="row between">
              <strong>{w.name}</strong>
              <span className={w.status === "saturation" ? "text-danger" : "muted"}>
                {w.fill_rate_pct} % · {count(w.units_stored)} / {count(w.capacity_units)} unités
              </span>
            </div>
            <Gauge pct={w.fill_rate_pct} />
          </div>
        ))}
      </Card>

      <Card title="Alertes saturation">
        <ErrorBox error={sat.error} />
        <AlertList alerts={sat.data} />
      </Card>

      <Card title="Projection de rupture (vitesse de vente vs stock)" className="span-2">
        <ErrorBox error={proj.error} />
        <Empty show={proj.data?.length === 0}>Pas encore de projection : le job Spark stock_alerts calcule une fenêtre glissante de 5 min.</Empty>
        {proj.data?.length > 0 && (
          <table>
            <thead>
              <tr><th>Produit</th><th>Entrepôt</th><th>Ventes / min</th><th>Stock restant</th><th>Rupture dans</th><th>Fenêtre</th></tr>
            </thead>
            <tbody>
              {proj.data.map((p) => (
                <tr key={`${p.product_id}-${p.warehouse_id}`} className={p.minutes_to_zero != null && Number(p.minutes_to_zero) < 120 ? "row-danger" : ""}>
                  <td className="mono">{p.product_id}</td><td>WH-{p.warehouse_id}</td><td>{Number(p.sales_per_min).toFixed(1)}</td>
                  <td>{count(p.stock_left)}</td>
                  <td>{p.minutes_to_zero == null ? "–" : `${Math.round(Number(p.minutes_to_zero))} min`}</td>
                  <td>{time(p.window_start)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <div className="stack">
        <Card title="Sous le seuil de réapprovisionnement">
          <ErrorBox error={low.error} />
          <Empty show={low.data?.length === 0}>Aucun produit sous son seuil.</Empty>
          <ul className="kv">
            {(low.data || []).map((s) => (
              <li key={`${s.product_id}-${s.warehouse_id}`}>
                <span className="mono">{s.product_id} · WH-{s.warehouse_id}</span>
                <strong className="text-danger">{s.available} / seuil {s.reorder_level}</strong>
              </li>
            ))}
          </ul>
        </Card>
        {canAdjust && <AdjustStock onDone={() => { wh.reload(); low.reload(); }} />}
      </div>
    </div>
  );
}
