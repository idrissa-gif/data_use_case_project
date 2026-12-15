// Every call goes to /v1/* on the same origin; nginx (or the Vite dev proxy) forwards it to the Kong gateway.
const TOKEN_KEY = "market.session";

export class ApiError extends Error {
  constructor(status, code, message, details) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details || {};
  }
}

let session = null;
try {
  session = JSON.parse(sessionStorage.getItem(TOKEN_KEY) || "null");
} catch {
  session = null;
}
let onExpired = () => {};

export const getSession = () => session;
export const onSessionExpired = (fn) => (onExpired = fn);

export function setSession(s) {
  session = s;
  try {
    if (s) sessionStorage.setItem(TOKEN_KEY, JSON.stringify(s));
    else sessionStorage.removeItem(TOKEN_KEY);
  } catch {
    /* private mode: keep the session in memory only */
  }
}

// `token` overrides the staff session: a string sends that bearer token (the shop customer's), null sends none.
export async function api(path, { method = "GET", body, headers = {}, ...opts } = {}) {
  const own = "token" in opts;
  const token = own ? opts.token : session?.token;
  const res = await fetch(path, {
    method,
    headers: {
      ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...headers,
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const isJson = (res.headers.get("content-type") || "").includes("json");
  const data = isJson ? await res.json() : null;
  if (res.status === 401 && session && !own && !path.endsWith("/login")) {
    setSession(null);
    onExpired();
  }
  if (!res.ok) {
    const err = data?.error || {};
    throw new ApiError(res.status, err.code || data?.message || "http_error", err.message || data?.message || res.statusText, err.details);
  }
  return data;
}

// Multipart upload (the browser sets the boundary, so no Content-Type header here).
export async function upload(path, file) {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(path, { method: "POST", headers: session ? { Authorization: `Bearer ${session.token}` } : {}, body: form });
  const data = (res.headers.get("content-type") || "").includes("json") ? await res.json() : null;
  if (res.status === 401 && session) {
    setSession(null);
    onExpired();
  }
  if (!res.ok) {
    const err = data?.error || {};
    throw new ApiError(res.status, err.code || "http_error", err.message || res.statusText, err.details);
  }
  return data;
}

export async function gql(query, variables = {}) {
  const data = await api("/v1/graphql", { method: "POST", body: { query, variables } });
  if (data.errors?.length) {
    const e = data.errors[0];
    throw new ApiError(200, e.extensions?.code || "graphql_error", e.message);
  }
  return data.data;
}

export async function login(username, password) {
  const r = await api("/v1/auth/login", { method: "POST", body: { username, password } });
  const s = { token: r.access_token, username: r.username, role: r.role, expiresAt: Date.now() + r.expires_in * 1000 };
  setSession(s);
  return s;
}
