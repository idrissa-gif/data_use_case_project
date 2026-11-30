// Small dependency-free SVG charts.

export function BarSeries({ data, valueKey, labelKey, height = 160, color = "var(--accent)", secondaryKey, secondaryColor = "var(--danger)" }) {
  if (!data?.length) return <p className="muted">Pas encore de données (les jobs Spark écrivent une fenêtre par minute).</p>;
  const max = Math.max(1, ...data.map((d) => d[valueKey] || 0));
  const w = 100 / data.length;
  return (
    <svg className="chart" viewBox={`0 0 100 ${height}`} preserveAspectRatio="none" role="img" aria-label="histogramme">
      {data.map((d, i) => {
        const h = ((d[valueKey] || 0) / max) * (height - 4);
        const h2 = secondaryKey ? ((d[secondaryKey] || 0) / max) * (height - 4) : 0;
        return (
          <g key={i}>
            <title>{`${d[labelKey]} : ${d[valueKey]}${secondaryKey ? ` (dont ${d[secondaryKey]} échecs)` : ""}`}</title>
            <rect x={i * w + w * 0.1} y={height - h} width={w * 0.8} height={h} fill={color} rx="0.6" />
            {h2 > 0 && <rect x={i * w + w * 0.1} y={height - h2} width={w * 0.8} height={h2} fill={secondaryColor} rx="0.6" />}
          </g>
        );
      })}
    </svg>
  );
}

export function Gauge({ pct, danger = 90 }) {
  const v = Math.max(0, Math.min(100, Number(pct) || 0));
  return (
    <div className="gauge" aria-label={`${v} %`}>
      <div className={`gauge-fill ${v > danger ? "gauge-danger" : v > danger - 15 ? "gauge-warn" : ""}`} style={{ width: `${v}%` }} />
      <span className="gauge-mark" style={{ left: `${danger}%` }} />
    </div>
  );
}
