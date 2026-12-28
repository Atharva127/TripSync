# Phase 2: authentication and authorization

## Goal

The API knows who is calling (authentication) and what they may do in a trip
(authorization).

## In scope

| Endpoint, under `/api/v1` | Behavior |
|---|---|
| POST `/auth/register` | 201 with the new user; 409 if the email is taken in any letter case |
| POST `/auth/login` | Access token in the body, refresh token in a cookie; 401 if wrong |
| POST `/auth/refresh` | New access token from the refresh cookie |
| POST `/auth/logout` | 204, clears the refresh cookie |
| GET `/users/me` | The signed-in user |

- Argon2 password hashes
- JWTs signed with HS256: access lasts 30 minutes, refresh lasts 7 days, each has a `jti`
- Refresh cookie is `HttpOnly`, `Secure`, `SameSite=Strict`, and only sent to `/api/v1/auth`
- `require_member`: 404 for anyone outside the trip
- `require_owner`: 403 for members who are not the owner

## Waits for a later phase

- **Phase 3:** "lists show only own trips", because there are no trip endpoints yet.
  The two trip checks are tested here on small test-only routes.
- **Phase 4:** the shared error format. It must not repeat submitted values, as FastAPI's
  default 422 does: that sends a rejected password back to the caller, and returns a 500
  when the value contains broken Unicode (`\ud800`).
- **Phase 6, needs Redis:** refresh rotation, single-use refresh tokens, revoking tokens
  at logout, and login rate limits. Until then, a copied token works until it expires,
  even after logout.

## Done when

1. Register, login, wrong password, expired token, refresh and logout are tested.
2. A refresh token is refused as an access token, and the other way round.
3. A forged or tampered token gets 401.
4. Outsider gets 404, member gets 403 on an owner action, owner gets through.
5. No response ever contains a password hash.
