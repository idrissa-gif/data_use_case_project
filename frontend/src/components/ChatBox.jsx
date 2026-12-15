import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import { ErrorBox } from "./ui";
import { Thumb } from "../pages/catalog/CatalogPage";

// Conversation UI shared by the staff "Assistant" tab and the public shop page.
export default function ChatBox({ path, hello, examples }) {
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const end = useRef(null);

  useEffect(() => end.current?.scrollIntoView({ block: "end" }), [messages.length, busy]);

  async function send(question) {
    const q = (question ?? text).trim();
    if (!q || busy) return;
    setText("");
    setError(null);
    setBusy(true);
    setMessages((m) => [...m, { from: "me", text: q }]);
    try {
      const r = await api(path, { method: "POST", body: { message: q } });
      setMessages((m) => [...m, { from: "bot", text: r.answer, source: r.source, model: r.model, intent: r.intent, products: r.data?.products || (r.data?.product ? [r.data.product] : []) }]);
    } catch (e) {
      setError(e.status === 429 ? { ...e, message: "Trop de questions, réessayez dans une minute." } : e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="chat-log" aria-live="polite">
        <div className="chat-msg bot"><p>{hello}</p></div>
        {messages.map((m, i) => (
          <div key={i} className={`chat-msg ${m.from}`}>
            <p>{m.text}</p>
            {m.products?.length > 0 && (
              <div className="chat-products">
                {m.products.map((p) => (
                  <div key={p.id} className="chat-product">
                    <Thumb url={p.image} name={p.name} />
                    <span><strong>{p.name}</strong><br /><span className="muted small">{p.id} · {p.price}</span></span>
                  </div>
                ))}
              </div>
            )}
            {m.from === "bot" && (
              <span className="muted small">
                {m.source === "llm" ? `Rédigé par ${m.model}` : "Réponse standard"} · {m.intent}
              </span>
            )}
          </div>
        ))}
        {busy && <div className="chat-msg bot"><p className="muted">…</p></div>}
        <div ref={end} />
      </div>
      <ErrorBox error={error} />
      <div className="row chat-examples">
        {examples.map((ex) => (
          <button key={ex} className="btn btn-ghost small" onClick={() => send(ex)} disabled={busy}>{ex}</button>
        ))}
      </div>
      <form className="row chat-form" onSubmit={(e) => { e.preventDefault(); send(); }}>
        <input value={text} onChange={(e) => setText(e.target.value)} maxLength={500} placeholder="Posez votre question…" aria-label="message" />
        <button className="btn btn-primary" disabled={busy || !text.trim()}>Envoyer</button>
      </form>
    </>
  );
}
