import { useState } from "react";
import { getSession, gql, upload } from "../../api/client";
import { money } from "../../api/format";
import { usePolling } from "../../api/hooks";
import { Card, Empty, ErrorBox, Loading } from "../../components/ui";

const SEARCH = `query($category: String, $search: String, $offset: Int) {
  products(category: $category, search: $search, limit: 25, offset: $offset) {
    total items { productId name category priceCents attributes imageUrl }
  }
  categories
}`;
const UPDATE_PRICE = `mutation($id: String!, $price: Int!) { updateProduct(productId: $id, input: {priceCents: $price}) { productId priceCents } }`;

export function Thumb({ url, name }) {
  const [broken, setBroken] = useState(false);
  if (!url || broken) return <span className="thumb thumb-empty" title="Pas d'image">▢</span>;
  return <img className="thumb" src={url} alt={name} loading="lazy" onError={() => setBroken(true)} />;
}

function ImageEditor({ product, onSaved }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  async function pick(e) {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      await upload(`/v1/products/${product.productId}/image`, file);
      onSaved();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }
  return (
    <span className="stack-sm">
      <label className="btn btn-ghost small file-btn">
        {busy ? "Envoi…" : product.imageUrl ? "Changer" : "Ajouter"}
        <input type="file" accept="image/jpeg,image/png,image/webp" onChange={pick} disabled={busy} hidden />
      </label>
      {error && <span className="error small">{error.status === 503 ? "Stockage d'images indisponible." : error.message}</span>}
    </span>
  );
}

function PriceEditor({ product, onSaved }) {
  const [value, setValue] = useState((product.priceCents / 100).toFixed(2));
  const [error, setError] = useState(null);
  async function save() {
    try {
      await gql(UPDATE_PRICE, { id: product.productId, price: Math.round(Number(value) * 100) });
      setError(null);
      onSaved();
    } catch (e) {
      setError(e);
    }
  }
  return (
    <span className="row">
      <input className="price" type="number" step="0.01" min="0" value={value} onChange={(e) => setValue(e.target.value)} aria-label="prix" />
      <button className="btn btn-ghost" onClick={save}>OK</button>
      {error && <span className="error small">{error.message}</span>}
    </span>
  );
}

export default function CatalogPage() {
  const [category, setCategory] = useState("");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const canEdit = ["admin", "catalog_manager"].includes(getSession()?.role);
  const r = usePolling(() => gql(SEARCH, { category: category || null, search: query || null, offset }), 0, [category, query, offset]);
  const page = r.data?.products;

  return (
    <div className="grid">
      <Card
        title={`Catalogue (GraphQL · MongoDB)${page ? ` — ${page.total} produits` : ""}`}
        className="span-3"
        actions={
          <form className="row" onSubmit={(e) => { e.preventDefault(); setOffset(0); setQuery(search); }}>
            <input placeholder="Rechercher…" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="recherche" />
            <select value={category} onChange={(e) => { setOffset(0); setCategory(e.target.value); }} aria-label="catégorie">
              <option value="">Toutes catégories</option>
              {(r.data?.categories || []).map((c) => <option key={c}>{c}</option>)}
            </select>
          </form>
        }
      >
        <ErrorBox error={r.error} />
        <Loading show={r.loading && !r.data} />
        <Empty show={page?.items.length === 0}>Aucun produit.</Empty>
        {page?.items.length > 0 && (
          <table>
            <thead>
              <tr><th></th><th>ID</th><th>Nom</th><th>Catégorie</th><th>Attributs (variables par catégorie)</th><th>Prix</th></tr>
            </thead>
            <tbody>
              {page.items.map((p) => (
                <tr key={p.productId}>
                  <td className="row"><Thumb url={p.imageUrl} name={p.name} />{canEdit && <ImageEditor product={p} onSaved={r.reload} />}</td>
                  <td className="mono">{p.productId}</td>
                  <td>{p.name}</td>
                  <td><span className="badge">{p.category}</span></td>
                  <td className="small muted">{Object.entries(p.attributes || {}).map(([k, v]) => `${k}: ${v}`).join(" · ")}</td>
                  <td>{canEdit ? <PriceEditor key={p.priceCents} product={p} onSaved={r.reload} /> : money(p.priceCents)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {page && page.total > 25 && (
          <div className="row pager">
            <button className="btn btn-ghost" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 25))}>← Précédent</button>
            <span className="muted">{offset + 1}–{Math.min(offset + 25, page.total)} / {page.total}</span>
            <button className="btn btn-ghost" disabled={offset + 25 >= page.total} onClick={() => setOffset(offset + 25)}>Suivant →</button>
          </div>
        )}
      </Card>
    </div>
  );
}
