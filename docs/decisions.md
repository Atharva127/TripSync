# Decisions

**Money is stored as integer cents.** Floats cannot represent most cent values
exactly, so sums drift. Each trip has one currency.

**Rules that must always hold live in the database.** Overlap, single owner, and
"payer and sharers are members" are constraints. A check in Python can be passed by
two requests at the same moment; a constraint cannot.

**Deleting a trip takes two steps in one transaction:** its expenses, then the trip.
Deleting only the trip fails when an expense has splits. PostgreSQL removes the
members while the splits still point to them. An expense without splits would not
block it, but every real expense has splits.

**`/health` is at the root, not under `/api/v1`.** It is for monitoring, not for API
clients, so it should not move when the API version changes. It does not query the
database, because a database outage should not look like a dead process.

**The database container uses port 5434** to avoid PostgreSQL servers already
installed on the machine.

**Two tokens.** The access token is sent with every request, so it is short-lived
(30 minutes). The refresh token lasts 7 days, so it stays in a cookie that page scripts
cannot read and that is only sent to `/api/v1/auth`.

**Every request loads the user from the database.** The token alone would prove who
they are, but then a deleted account would keep working for up to 30 minutes.

**Outsiders get 404, not 403.** A 403 would confirm that the trip exists.

**Roles are not stored in the token.** They differ per trip and can change, so they are
read from `trip_members` each time.

**No refresh rotation until Phase 6.** Issuing a new refresh token is only useful if the
old one stops working, and that needs the Redis blacklist. Until then the original
expires after 7 days and logout only clears the cookie.

**Registration reveals whether an email has an account** (409). Login does not say which
part was wrong, but hiding accounts completely would need email verification.
