/* AITMS API client — all data comes from the FastAPI backend. */
const TOKEN_KEY = "aitms.token";
const USER_KEY = "aitms.user";

export class ApiError extends Error {
  constructor(message, status = 0, payload = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.payload = payload;
  }
}

function readToken() {
  try { return localStorage.getItem(TOKEN_KEY) || ""; } catch { return ""; }
}

function readUser() {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch { return null; }
}

export const auth = {
  token: readToken,
  user: readUser,
  setSession(token, user) {
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(USER_KEY, JSON.stringify(user));
    this.user = user;
  },
  clear() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    this.user = null;
  },
  isSignedIn() { return Boolean(readToken()); },
};

function detailMessage(payload, fallback) {
  if (!payload) return fallback;
  if (typeof payload === "string") return payload;
  const detail = payload.detail ?? payload.message;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((item) => {
      if (typeof item === "string") return item;
      const loc = Array.isArray(item.loc) ? item.loc.filter((x) => x !== "body").join(".") : "";
      return `${loc ? loc + ": " : ""}${item.msg || JSON.stringify(item)}`;
    }).join("; ");
  }
  return fallback;
}

function queryString(params = {}) {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  });
  const text = search.toString();
  return text ? `?${text}` : "";
}

async function request(path, options = {}) {
  const { method = "GET", body, form, headers = {}, raw = false } = options;
  const finalHeaders = { Accept: "application/json", ...headers };
  const token = readToken();
  if (token) finalHeaders.Authorization = `Bearer ${token}`;

  let payload = body;
  if (form) {
    payload = form;
  } else if (body !== undefined) {
    finalHeaders["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(path, { method, headers: finalHeaders, body: payload });
  } catch (error) {
    throw new ApiError(
      "The AITMS server could not be reached. Check that the local application is still running.",
      0,
      null,
    );
  }

  if (response.status === 401) {
    auth.clear();
    if (!location.pathname.endsWith("/login.html")) {
      location.replace(`/login.html?next=${encodeURIComponent(location.pathname + location.hash)}`);
    }
  }

  if (!response.ok) {
    let parsed = null;
    const type = response.headers.get("content-type") || "";
    try {
      parsed = type.includes("application/json") ? await response.json() : await response.text();
    } catch { /* response body may be empty */ }
    throw new ApiError(detailMessage(parsed, `Request failed (HTTP ${response.status})`), response.status, parsed);
  }

  if (raw) return response;
  if (response.status === 204) return null;
  const type = response.headers.get("content-type") || "";
  if (!type.includes("application/json")) return response.text();
  return response.json();
}

export const api = {
  request,
  get(path, params) { return request(path + queryString(params)); },
  post(path, body, params) { return request(path + queryString(params), { method: "POST", body }); },
  put(path, body, params) { return request(path + queryString(params), { method: "PUT", body }); },
  del(path, params) { return request(path + queryString(params), { method: "DELETE" }); },
  upload(path, form) { return request(path, { method: "POST", form }); },

  async login(username, password) {
    const data = await request("/api/auth/login", { method: "POST", body: { username, password } });
    auth.setSession(data.access_token, data.user);
    return data;
  },
  async register(payload) {
    const data = await request("/api/auth/register", { method: "POST", body: payload });
    auth.setSession(data.access_token, data.user);
    return data;
  },
  me() { return request("/api/auth/me"); },
  async restoreSession() {
    if (!readToken()) return null;
    try {
      const user = await this.me();
      auth.setSession(readToken(), user);
      return user;
    } catch (error) {
      if (error.status === 401) auth.clear();
      throw error;
    }
  },
  logout() {
    auth.clear();
    location.replace("/login.html");
  },

  async download(path, filename) {
    const response = await request(path, { raw: true });
    const blob = await response.blob();
    const disposition = response.headers.get("content-disposition") || "";
    const match = disposition.match(/filename="?([^";]+)"?/i);
    const finalName = match ? match[1] : filename;
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = finalName;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2500);
    return finalName;
  },
};

export { queryString };
