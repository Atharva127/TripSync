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
