import { api } from "../../api/client";
import { usePolling } from "../../api/hooks";
import { AlertList, Card, ErrorBox } from "../../components/ui";

const SERVICES = ["auth", "orders", "inventory", "payments", "catalog"];
const TOOLS = [
  { name: "Grafana", url: "http://localhost:3001", what: "Tableau de bord « Market – platform overview »" },
  { name: "Prometheus", url: "http://localhost:9090/alerts", what: "Métriques et règles d'alerte" },
  { name: "Jaeger", url: "http://localhost:16686", what: "Traces distribuées (OpenTelemetry)" },
  { name: "Spark", url: "http://localhost:8080", what: "Jobs Structured Streaming" },
  { name: "MinIO", url: "http://localhost:9001", what: "Zones du lakehouse" },
];

async function probe(service) {
  const t0 = performance.now();
  try {
    await api(`/v1/health/${service}`);
    return { service, up: true, ms: Math.round(performance.now() - t0) };
  } catch (e) {
    return { service, up: false, ms: Math.round(performance.now() - t0), error: e.message };
  }
}

export default function ObservabilityPage() {
  const health = usePolling(() => Promise.all(SERVICES.map(probe)), 10000);
  const failures = usePolling(() => api("/v1/alerts?kind=payment_failure&since_minutes=120&limit=5"), 15000);
  const spikes = usePolling(() => api("/v1/alerts?kind=order_spike&since_minutes=120&limit=5"), 15000);

  return (
    <div className="grid">
      <Card title="Santé des services (via la gateway, rafraîchi toutes les 10 s)" className="span-3">
        <div className="health">
          {(health.data || SERVICES.map((s) => ({ service: s }))).map((h) => (
            <div key={h.service} className={`health-item ${h.up === undefined ? "" : h.up ? "up" : "down"}`}>
              <span className="health-dot" />
              <strong>{h.service}</strong>
              <span className="muted small">{h.up === undefined ? "…" : h.up ? `${h.ms} ms` : "indisponible"}</span>
            </div>
          ))}
        </div>
      </Card>
      <Card title="Échecs de paiement (fenêtres Spark)">
        <ErrorBox error={failures.error} />
        <AlertList alerts={failures.data} />
      </Card>
      <Card title="Pics de commandes">
        <ErrorBox error={spikes.error} />
        <AlertList alerts={spikes.data} />
      </Card>
      <Card title="Outils">
        <ul className="kv">
          {TOOLS.map((t) => (
            <li key={t.name}>
              <a href={t.url} target="_blank" rel="noreferrer">{t.name}</a>
              <span className="muted small">{t.what}</span>
            </li>
          ))}
          {SERVICES.filter((s) => s !== "catalog").map((s) => (
            <li key={s}>
              <a href={`/v1/${s}/docs`} target="_blank" rel="noreferrer">API {s}</a>
              <span className="muted small">contrat OpenAPI</span>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
