import { useCallback, useEffect, useState } from "react";
import { api } from "../../api/client";

// The shop customer has their own session, separate from the staff one: signing in here never signs anyone into the team app.
const KEY = "market.shop.session";

function read() {
  try {
    const s = JSON.parse(sessionStorage.getItem(KEY) || "null");
    return s && s.expiresAt > Date.now() ? s : null;
  } catch {
    return null;
  }
}

const listeners = new Set();
function write(s) {
  try {
    if (s) sessionStorage.setItem(KEY, JSON.stringify(s));
    else sessionStorage.removeItem(KEY);
  } catch {
    /* private mode */
  }
  listeners.forEach((fn) => fn(s));
}

const toSession = (r) => ({ token: r.access_token, name: r.full_name || r.username, email: r.username, expiresAt: Date.now() + r.expires_in * 1000 });

export const customerCall = (path, opts = {}) => {
  const s = read();
  return api(path, { ...opts, token: s ? s.token : null }).catch((e) => {
    if (e.status === 401 && s) write(null); // expired token: back to signed-out
    throw e;
  });
};

export function useCustomer() {
  const [customer, setCustomer] = useState(read);
  useEffect(() => {
    listeners.add(setCustomer);
    return () => listeners.delete(setCustomer);
  }, []);
  const signIn = useCallback(async (email, password) => {
    write(toSession(await api("/v1/auth/login", { method: "POST", body: { username: email.trim().toLowerCase(), password }, token: null })));
  }, []);
  const signUp = useCallback(async (fullName, email, password) => {
    write(toSession(await api("/v1/auth/register", { method: "POST", body: { full_name: fullName, email: email.trim(), password }, token: null })));
  }, []);
  return { customer, signIn, signUp, signOut: () => write(null) };
}
