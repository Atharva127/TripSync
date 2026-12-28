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

**A refresh token works once.** Refreshing revokes the old one and gives a new one. If a
stolen token is used, the real user's next refresh fails and they have to sign in again.
Revoking with `SET NX` is also the check, so two simultaneous requests cannot both pass.

**Registration reveals whether an email has an account** (409). Login does not say which
part was wrong, but hiding accounts completely would need email verification.

**Activity overlap has three layers.** Changing an activity first locks the trip row, so
changes within one trip take turns. Then a query finds conflicts, to list them in the
409. Last, `ex_activity_overlap` in the database refuses anything that skipped the lock.
The constraint is the guarantee; the lock prevents deadlocks.

The original plan had no lock and retried once after a deadlock. In a stress test, 10
simultaneous inserts gave nine 500s after 26 seconds, even with three attempts, because
the retries deadlocked again. With the lock, 27 bursts of up to 20 gave no errors.

**Edits use optimistic locking, activities also a pessimistic lock.** Two people rarely
edit the same record at once, so edits do not lock while someone is typing: the loser
gets a 409 and reloads. The trip lock lasts only for one short transaction.

**Changing only an expense's splits still raises its version.** Splits are rows in
another table, so SQLAlchemy would not notice, and two people could overwrite each other.

**Deleting a trip locks it first,** so nobody can add an expense between its two steps.

**Days are worked out in Python, not SQL.** PostgreSQL's Docker image does not know older
timezone names such as `Asia/Calcutta`, which some browsers still report.

**Invite emails are sent by a background task in the web process.** The owner does not
wait for the mail server. The cost: if the process stops first, the email is lost.
`sent_at` then stays empty and the owner can resend. A queue would survive a crash and
could retry, but needs another service to run. It becomes worth it when losing an email
matters more, or when many are sent.

**The request commits last, before the email is sent.** FastAPI keeps the request's
session open until background tasks finish. Any query after the commit would hold a
database connection while waiting for the mail server.

**The invite token is after `#` in the link.** Browsers do not send that part, so the
token stays out of server logs. Accepting is a POST, for the same reason.

**All invitation changes lock the trip,** like activity changes. One lock for everything
means two requests cannot lock the same things in opposite order and deadlock.

**Secrets are kept out of logs in five places:** request logs hold no bodies or headers,
slow queries are logged without values, database errors hide their parameters, settings
errors hide their input, and validation errors do not repeat what was sent.

**Migrations run in their own container before the app starts.** If the app ran them at
startup, several copies could do it at once, and a failed migration would look like a
crashing app. This way the app is simply not started.

**Two health endpoints.** `/health` says the process is alive, and Docker uses it.
`/ready` also checks PostgreSQL and Redis, and deploys will use it. If Docker used
`/ready`, a database outage would mark every working app container as unhealthy.

**`.dockerignore` lists what is allowed, not what is forbidden.** A new secret file is
then left out of the image without anyone having to remember it.

**Test tools are in `requirements-dev.txt`,** so the production image has less to
download, and less that could have a security hole.

**What happens without Redis depends on what is at stake.** The summary, rate limits and
the check for revoked access tokens carry on without it, because an outage of a helper
should not stop the app. Refresh and logout answer 503, because going on would accept
used tokens or claim a sign-out that did not happen.

**After a Redis failure, the app leaves it alone for 10 seconds.** Then one request tries
again. Measured with Redis stopped: that request took 7 seconds, because Docker Desktop
is slow to look up a stopped container. The others took about 15 ms. Without the pause,
every request would wait. This pattern is called a circuit breaker.

**Redis saves every change to disk.** Its data is mostly temporary, but forgetting the
revoked tokens would bring them back to life.

**The cached summary can be up to 60 seconds old.** Every change deletes it, but a slow
reader can put an older version back just after that, and nothing is deleted while Redis
is unreachable. The expiry limits both. That is fine for a summary. The balances
endpoint always reads the database.

**Rate limits count per fixed minute.** That is one counter per user, but allows up to
twice the limit across the boundary between two minutes. A sliding window would be
exact and needs more memory and code.

**The issue time of a token is not checked.** Clocks get corrected by up to a second,
also in Docker, and the JWT library refuses tokens "from the future". That gave new,
valid tokens a 401 now and then. The expiry time is what matters for security.

**The first frontend has no framework.** It is small enough for plain HTML, CSS and
JavaScript, and it needs no build step. The app serves it, so pages and API share one
address, as the `SameSite=Strict` sign-in cookie needs. A React version can replace
`frontend/` without changing the API.

**Refreshing in the browser needs three safeguards,** because each refresh token works
once. Requests in one tab share a single refresh. Tabs take turns through a browser lock,
so each sends the newest cookie. A refresh is allowed to finish when the page is reloaded,
and the new page tries a second time if it was too early. Testing with a slow server and
without that last safeguard signed the user out.

**The browser keeps the user's ID in its storage, never a token.** It says whether trying to
refresh makes sense, and changing it tells other tabs that someone signed in or out.
