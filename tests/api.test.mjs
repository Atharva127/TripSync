// Run with: node --test tests/*.mjs

import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { SIGNED_IN, api, logIn } from "../frontend/api.js";

// A small stand-in for the API and the parts of a browser that api.js uses.
// Every refresh gives token-1, token-2 and so on, and only the newest one works.
let validToken, refreshes, refreshStatus;
const storage = new Map();

globalThis.localStorage = {
  getItem: (key) => storage.get(key) ?? null,
  setItem: (key, value) => storage.set(key, value),
  removeItem: (key) => storage.delete(key),
};
Object.defineProperty(globalThis, "navigator", {
  value: { locks: { request: (name, action) => action() } },
});

function answer(status, data) {
  return new Response(JSON.stringify(data), { status });
}

const failure = (status) =>
  answer(status, { error: { code: "TEST", message: "Test", details: {} } });

globalThis.fetch = async (url, { headers }) => {
  await new Promise((resolve) => setTimeout(resolve, 5));
  if (url.endsWith("/auth/login")) return answer(200, { access_token: validToken });
  if (url.endsWith("/auth/refresh")) {
    refreshes += 1;
    if (refreshStatus !== 200) return failure(refreshStatus);
    validToken = `token-${refreshes}`;
    return answer(200, { access_token: validToken });
  }
  if (headers.Authorization !== `Bearer ${validToken}`) return failure(401);
  return answer(200, { id: "me", url });
};

beforeEach(async () => {
  validToken = "first";
  refreshes = 0;
  refreshStatus = 200;
  await logIn("a@example.com", "password");
  validToken = "the first one has expired";
});

test("requests that expire together share one refresh and all succeed", async () => {
  const paths = ["/a", "/b", "/c", "/d"];
  const results = await Promise.all(paths.map((path) => api("GET", path)));
  assert.deepEqual(
    results.map((result) => result.url),
    paths.map((path) => `/api/v1${path}`),
  );
  assert.equal(refreshes, 1);
});

test("a refused refresh signs out, after one more try", async () => {
  refreshStatus = 401;
  await assert.rejects(api("GET", "/a"), { code: "SIGNED_OUT" });
  assert.equal(refreshes, 2);
  assert.equal(storage.has(SIGNED_IN), false);
});

test("an unavailable server does not sign out", async () => {
  refreshStatus = 503;
  await assert.rejects(api("GET", "/a"), { status: 503 });
  assert.equal(storage.has(SIGNED_IN), true);
  // And it works again as soon as the server does
  refreshStatus = 200;
  assert.equal((await api("GET", "/a")).url, "/api/v1/a");
});
