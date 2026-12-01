import { api } from "../../api/client";
import { ALERT_LABELS, STATUS_LABELS, count, money, time } from "../../api/format";
import { usePolling } from "../../api/hooks";
import { BarSeries } from "../../components/charts";
import { AlertList, Card, ErrorBox, Kpi } from "../../components/ui";

export default function OverviewPage() {
  const stats = usePolling(() => api("/v1/orders/stats?hours=24&window_minutes=60"), 10000);
  const summary = usePolling(() => api("/v1/alerts/summary?since_minutes=60"), 10000);
  const alerts = usePolling(() => api("/v1/alerts?since_minutes=60&limit=12"), 10000);

  const s = stats.data;
  const windows = (s?.windows || []).map((w) => ({ ...w, label: time(w.window_start) }));
  const last = windows.at(-1);
  const counts = summary.data?.counts || {};
  const stockRisk = counts.stock_out_risk || 0;

  return (
    <div className="grid">
      <div className="kpis">
        <Kpi label="Commandes / min (dernière fenêtre)" value={count(last?.orders_count)} hint={last ? `fenêtre ${last.label}` : "flux Spark"} />
        <Kpi label="CA dernière minute" value={money(last?.revenue_cents)} />
        <Kpi label="Commandes API (24 h)" value={count(s?.orders_recent)} hint={`${money(s?.revenue_recent_cents)} payées`} />
        <Kpi label="Risques de rupture (1 h)" value={count(stockRisk)} tone={stockRisk ? "danger" : "ok"} />
      </div>

      <Card title="Commandes par minute (Spark Structured Streaming)" className="span-2">
        <ErrorBox error={stats.error} />
        <BarSeries data={windows} valueKey="orders_count" labelKey="label" secondaryKey="failed_payments" />
        <p className="legend">
          <span className="dot dot-accent" /> commandes <span className="dot dot-danger" /> paiements échoués
        </p>
      </Card>

      <Card title="Alertes par type (1 h)">
        <ErrorBox error={summary.error} />
        <ul className="kv">
          {Object.keys(ALERT_LABELS).map((k) => (
            <li key={k}>
              <span>{ALERT_LABELS[k]}</span>
              <strong className={counts[k] ? "text-danger" : ""}>{count(counts[k] || 0)}</strong>
            </li>
          ))}
        </ul>
      </Card>

      <Card title="Commandes par statut (base orders)">
        <ErrorBox error={stats.error} />
        <ul className="kv">
          {Object.entries(s?.by_status || {}).map(([k, v]) => (
            <li key={k}>
              <span>{STATUS_LABELS[k] || k}</span>
              <strong>{count(v)}</strong>
            </li>
          ))}
        </ul>
      </Card>

      <Card title="Dernières alertes" className="span-2">
        <ErrorBox error={alerts.error} />
        <AlertList alerts={alerts.data} />
      </Card>
    </div>
  );
}
