import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api/client";
import { usePolling } from "../api/hooks";
import Icon from "./icons";
import { ErrorBox, Thumb } from "./ui";

const STATE = { ready: ["Modèle prêt", "ok"], loading: ["Chargement du modèle…", "warn"], error: ["Modèle indisponible", "bad"], disabled: ["Réponses standard", "warn"] };
const MAX_MESSAGES = 200;
const MAX_HISTORY = 100;

function load(key) {
  try {
    return JSON.parse(localStorage.getItem(key)) || { messages: [], history: [] };
  } catch {
    return { messages: [], history: [] };
  }
}

const when = (ts) => {
  const d = new Date(ts);
  const same = new Date().toDateString() === d.toDateString();
  return same ? d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }) : d.toLocaleDateString("fr-FR", { day: "2-digit", month: "short" });
};

/**
 * Chat assistant, used docked on the side of the staff app and full width on the public shop page.
 * The conversation and the list of previous questions are kept per person in this browser (localStorage), so they
 * are still there after a reload or a new login. "Effacer" empties the conversation, "Vider l'historique" the list.
 */
export default function ChatPanel({ storageKey, path, statusPath, hello, examples, title = "Assistant", onClose, subtitle }) {
  const [data, setData] = useState(() => load(storageKey));
  const [view, setView] = useState("chat");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const end = useRef(null);
  const status = usePolling(() => api(statusPath), 6000);
  const [stateLabel, tone] = STATE[status.data?.state] || ["…", "warn"];

  useEffect(() => {
    try {
      localStorage.setItem(storageKey, JSON.stringify({ messages: data.messages.slice(-MAX_MESSAGES), history: data.history.slice(0, MAX_HISTORY) }));
    } catch {
      /* private mode or quota: the chat still works, it is just not remembered */
    }
  }, [data, storageKey]);
  useEffect(() => {
    // block body on purpose: an effect must return nothing or a cleanup function, never a DOM call's result
    end.current?.scrollIntoView({ block: "end" });
  }, [data.messages.length, busy, view]);

  // previous questions, most recent first, one line per distinct question
  const previous = useMemo(() => data.history, [data.history]);

  async function send(question) {
    const q = (question ?? text).trim();
    if (!q || busy) return;
    setText("");
    setError(null);
    setView("chat");
    setBusy(true);
    const now = Date.now();
    setData((d) => ({
      messages: [...d.messages, { id: now, from: "me", text: q, ts: now }],
      history: [{ text: q, ts: now }, ...d.history.filter((h) => h.text.toLowerCase() !== q.toLowerCase())],
    }));
    try {
      const r = await api(path, { method: "POST", body: { message: q } });
      const products = r.data?.products || (r.data?.product ? [r.data.product] : []);
      setData((d) => ({ ...d, messages: [...d.messages, { id: Date.now(), from: "bot", text: r.answer, source: r.source, model: r.model, intent: r.intent, products, ts: Date.now() }] }));
    } catch (e) {
      setError(e.status === 429 ? { ...e, message: "Trop de questions, réessayez dans une minute." } : e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="chatpanel" aria-label={title}>
      <header className="chatpanel-head">
        <div className="chatpanel-title">
          <span className="chat-avatar"><Icon name="sparkle" size={16} /></span>
          <div>
            <strong>{title}</strong>
            <span className={`status status-${tone}`}><i />{subtitle || stateLabel}</span>
          </div>
        </div>
        <div className="chatpanel-actions">
          <button className={`icon-btn ${view === "history" ? "active" : ""}`} onClick={() => setView(view === "history" ? "chat" : "history")} title="Questions précédentes" aria-label="Questions précédentes">
            <Icon name="history" />
            {previous.length > 0 && <span className="count">{previous.length}</span>}
          </button>
          <button className="icon-btn" onClick={() => setData((d) => ({ ...d, messages: [] }))} title="Effacer la conversation" aria-label="Effacer la conversation" disabled={!data.messages.length}>
            <Icon name="trash" />
          </button>
          {onClose && (
            <button className="icon-btn" onClick={onClose} title="Réduire" aria-label="Réduire l'assistant"><Icon name="close" /></button>
          )}
        </div>
      </header>

      {view === "history" ? (
        <div className="chat-history">
          <div className="between row">
            <strong>Questions précédentes</strong>
            {previous.length > 0 && <button className="link-btn" onClick={() => setData((d) => ({ ...d, history: [] }))}>Vider l'historique</button>}
          </div>
          {previous.length === 0 && <p className="muted">Rien pour l'instant : vos questions apparaîtront ici.</p>}
          <ul>
            {previous.map((h) => (
              <li key={h.text}>
                <button onClick={() => send(h.text)} disabled={busy} title="Poser à nouveau cette question">
                  <span>{h.text}</span>
                  <span className="muted small">{when(h.ts)} <Icon name="replay" size={13} /></span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <div className="chat-log" aria-live="polite">
          <div className="chat-msg bot"><p>{hello}</p></div>
          {data.messages.length === 0 && (
            <div className="chat-suggest">
              <span className="muted small">Essayez :</span>
              {examples.map((ex) => (
                <button key={ex} className="chip" onClick={() => send(ex)} disabled={busy}>{ex}</button>
              ))}
            </div>
          )}
          {data.messages.map((m) => (
            <div key={m.id} className={`chat-msg ${m.from}`}>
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
              <span className="chat-meta">
                {when(m.ts)}{m.from === "bot" && ` · ${m.source === "llm" ? m.model : "réponse standard"}`}
              </span>
            </div>
          ))}
          {busy && <div className="chat-msg bot typing"><span /><span /><span /></div>}
          <div ref={end} />
        </div>
      )}

      <footer className="chatpanel-foot">
        <ErrorBox error={error} />
        <form onSubmit={(e) => { e.preventDefault(); send(); }}>
          <input value={text} onChange={(e) => setText(e.target.value)} maxLength={500} placeholder="Posez votre question…" aria-label="message" />
          <button className="send-btn" disabled={busy || !text.trim()} aria-label="Envoyer"><Icon name="send" size={16} /></button>
        </form>
      </footer>
    </section>
  );
}
