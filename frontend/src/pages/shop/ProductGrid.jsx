import { useEffect, useRef, useState } from "react";
import { api } from "../../api/client";
import { money } from "../../api/format";
import Icon from "../../components/icons";

const PAGE = 24;

function Picture({ url, name }) {
  const [broken, setBroken] = useState(false);
  if (!url || broken) return <div className="pcard-img pcard-empty"><Icon name="box" size={34} /></div>;
  return <img className="pcard-img" src={url} alt={name} loading="lazy" onError={() => setBroken(true)} />;
}

// Public product list: no login needed to browse. Search and category filter run on the server.
export default function ProductGrid({ cart }) {
  const [categories, setCategories] = useState([]);
  const [category, setCategory] = useState("");
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [state, setState] = useState("loading");
  const [added, setAdded] = useState(null);
  const seq = useRef(0);

  useEffect(() => {
    api("/v1/shop/categories", { token: null }).then((r) => setCategories(r.categories)).catch(() => {});
  }, []);

  useEffect(() => {
    const t = setTimeout(() => setQuery(q.trim()), 300);
    return () => clearTimeout(t);
  }, [q]);

  async function load(offset) {
    const me = ++seq.current;
    setState(offset ? "more" : "loading");
    const qs = new URLSearchParams({ limit: PAGE, offset });
    if (category) qs.set("category", category);
    if (query) qs.set("q", query);
    try {
      const r = await api(`/v1/shop/products?${qs}`, { token: null });
      if (me !== seq.current) return; // a newer search replaced this one
      setItems((cur) => (offset ? [...cur, ...r.items] : r.items));
      setTotal(r.total);
      setState("ready");
    } catch {
      if (me === seq.current) setState("error");
    }
  }

  useEffect(() => {
    load(0);
  }, [category, query]); // eslint-disable-line react-hooks/exhaustive-deps

  function add(p) {
    cart.add(p);
    setAdded(p.product_id);
    setTimeout(() => setAdded((a) => (a === p.product_id ? null : a)), 900);
  }

  return (
    <section className="products">
      <div className="shop-toolbar">
        <label className="searchbox">
          <Icon name="search" size={16} />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Rechercher un produit (mug, bag, candle…)" aria-label="Rechercher" />
        </label>
        <select value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Catégorie">
          <option value="">Toutes les catégories</option>
          {categories.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
        <span className="muted count">{state === "loading" ? "…" : `${total} produit${total > 1 ? "s" : ""}`}</span>
      </div>

      {state === "error" && <p className="error" role="alert">Le catalogue est momentanément indisponible. <button className="btn" onClick={() => load(0)}>Réessayer</button></p>}
      {state === "ready" && items.length === 0 && <p className="muted">Aucun produit ne correspond à votre recherche.</p>}

      <div className="pgrid">
        {state === "loading" && Array.from({ length: 8 }, (_, i) => <div key={i} className="pcard skeleton" />)}
        {state !== "loading" && items.map((p) => (
          <article key={p.product_id} className="pcard">
            <Picture url={p.image_url} name={p.name} />
            <div className="pcard-body">
              <span className="pcard-cat">{p.category}</span>
              <h3 title={p.name}>{p.name}</h3>
              <div className="pcard-foot">
                <strong>{money(p.price_cents)}</strong>
                <button className={`btn ${added === p.product_id ? "btn-ok" : "btn-primary"}`} onClick={() => add(p)}>
                  <Icon name={added === p.product_id ? "check" : "plus"} size={15} /> {added === p.product_id ? "Ajouté" : "Ajouter"}
                </button>
              </div>
            </div>
          </article>
        ))}
      </div>

      {state !== "loading" && items.length < total && (
        <div className="center">
          <button className="btn" disabled={state === "more"} onClick={() => load(items.length)}>{state === "more" ? "Chargement…" : "Voir plus de produits"}</button>
        </div>
      )}
    </section>
  );
}
