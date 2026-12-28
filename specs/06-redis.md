# Phase 6: Redis

## Goal

Signed-out tokens stop working, nobody can flood the API, and opening a trip is fast.
If Redis is down, the app keeps working with less.

## Tokens

- Refreshing gives a new access token **and** a new refresh token. The old refresh token
  works once: `SET revoked:{jti} NX`, so also with two requests at the same instant.
- Logout revokes the access token and the refresh token.
- An entry expires together with its token, so the list cannot grow forever.
- Redis writes changes to disk (append-only file). Otherwise a restart would make every
  revoked token work again.

## Rate limits, per minute

| Limit | Counted per | Applies to |
|---|---|---|
| 100 | User | Everything that needs sign-in |
| 100 | IP address | Register, login, refresh |
| 5 | IP address and email | Login, successful or not |

Over the limit: 429 `RATE_LIMITED` with `Retry-After` in seconds. The count starts again
each minute, so a burst across the boundary can reach twice the limit.

## Summary

GET `/trips/{id}/summary`, for members: activities grouped by day, total spent, and
balances.

- Cached for 60 seconds as `trip:{id}:summary`. `X-Cache` says `hit` or `miss`.
- Membership is checked before the cache is read.
- Every change that the summary shows deletes the entry, after its commit.
- Only days that have activities are listed.

## When Redis is down

| Use | Result |
|---|---|
| Summary | Read from the database |
| Rate limits | Not applied |
| Access token of someone who signed out | Works until it expires, at most 30 minutes |
| Refresh and logout | 503, because they cannot do what they promise |

After a failure the app does not try Redis again for 10 seconds. Then one request tries
while the others still skip it. Without this, every request would wait for the timeout.

## Waits for a later phase

- **Phase 7:** behind Caddy, every request comes from Caddy's address. Uvicorn must be
  told to trust its `X-Forwarded-For`, or all users share one IP limit.
- **Phase 8:** two tabs can refresh at the same time. One gets a 401 and must try again
  with the new cookie, not send the user to the login page.

## Done when

1. A refresh token works once, also with simultaneous requests.
2. After logout, neither token works.
3. Each limit gives 429 with `Retry-After`, and users do not affect each other.
4. The second read of a summary is a hit, and every kind of change clears it.
5. With Redis stopped, trips still work and are not slow.
6. Summary latency with and without the cache is measured, with the method written down.
