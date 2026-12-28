// Talks to the API and keeps the user signed in.

// Only in memory: anything in browser storage could be read by an injected script.
// The refresh token is in a cookie that no script can read.
let accessToken = null;

// Holds the user's ID while signed in, never a token. It saves a pointless request when
// nobody is signed in, and changing it tells the other tabs (see the end of app.js).
export const SIGNED_IN = "signed_in";

export class ApiError extends Error {
  constructor(status, { code, message, details = {} }) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

async function send(method, path, body, options = {}) {
  const headers = {};
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      headers,
      body: JSON.stringify(body),
      ...options,
    });
  } catch {
    throw new ApiError(0, {
      code: "NO_CONNECTION",
      message: "Cannot reach the server. Check your connection and try again.",
    });
  }
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (response.ok && data !== null) return data;
  // Something in front of the API, such as a proxy, can answer without our error format
  const unknown = { code: "UNKNOWN", message: "Something went wrong. Try again." };
  throw new ApiError(response.status, data?.error ?? unknown);
}

// For everything that needs sign-in
export async function api(method, path, body) {
  if (!accessToken) await refresh();
  const tokenUsed = accessToken;
  try {
    return await send(method, path, body);
  } catch (error) {
    if (error.status !== 401) throw error;
  }
  // A 401 means nothing was done, so repeating the request is safe.
  // Another request may have replaced the token while this one was waiting. If not, or
  // if that is still going on, wait for the refresh.
  if (accessToken === tokenUsed) accessToken = null;
  if (!accessToken) await refresh();
  return send(method, path, body);
}

// The API returns at most 100 items at a time
export async function getAll(path) {
  const items = [];
  while (true) {
    const page = await api("GET", `${path}?limit=100&offset=${items.length}`);
    items.push(...page);
    if (page.length < 100) return items;
  }
}

let refreshing = null;

function refresh() {
  // A refresh token works once. So requests in this tab share one refresh, and the lock
  // makes tabs take turns: the next one then sends the cookie the last one received.
  refreshing ??= navigator.locks
    .request("refresh", getNewToken)
    .finally(() => (refreshing = null));
  return refreshing;
}

async function getNewToken() {
  if (localStorage.getItem(SIGNED_IN)) {
    // keepalive: finish even if the page is closed or reloaded meanwhile. Otherwise the
    // server uses up the old token and the browser never stores the new one.
    const attempt = () =>
      send("POST", "/auth/refresh", undefined, { keepalive: true });
    try {
      let data;
      try {
        data = await attempt();
      } catch (error) {
        if (error.status !== 401) throw error;
        // Such a leftover refresh may still be on its way. Try once more with its cookie.
        await new Promise((resolve) => setTimeout(resolve, 500));
        data = await attempt();
      }
      accessToken = data.access_token;
      return;
    } catch (error) {
      // Only a 401 means signed out. The server being down does not.
      if (error.status !== 401) throw error;
      localStorage.removeItem(SIGNED_IN);
    }
  }
  throw signedOut();
}

function signedOut() {
  return new ApiError(401, {
    code: "SIGNED_OUT",
    message: "You are signed out. Sign in again.",
  });
}

export function register(details) {
  return send("POST", "/auth/register", details);
}

export async function logIn(email, password) {
  const data = await send("POST", "/auth/login", { email, password });
  accessToken = data.access_token;
  const user = await send("GET", "/users/me");
  localStorage.setItem(SIGNED_IN, user.id);
}

export async function logOut() {
  try {
    await api("POST", "/auth/logout");
  } catch (error) {
    if (error.status !== 401) throw error; // 401: already signed out
  }
  accessToken = null;
  localStorage.removeItem(SIGNED_IN);
}
