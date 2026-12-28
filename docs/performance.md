# Summary cache: measured latency

GET `/api/v1/trips/{id}/summary`, in milliseconds. Measured on 28 December 2026.

| Trip | Cache off, median | Cache on, median | Cache off, p95 | Cache on, p95 |
|---|---|---|---|---|
| Typical: 4 members, 15 activities, 25 expenses | 14.6 | 7.9 | 24.1 | 12.7 |
| Large: 10 members, 100 activities, 500 expenses | 20.4 | 8.1 | 33.4 | 13.5 |

## Method

- Five runs of 1,000 requests per row, one request at a time, after 20 to warm up. The
  table shows the middle one of the five results.
- "Cache off" deletes the cached entry before every request, so each one is a miss.
- The script runs inside the app container and measures the whole HTTP request,
  including authentication, the rate limit and the membership check.
- App, PostgreSQL and Redis in Docker Desktop on one laptop (Intel i5-11300H).

## What it means

- The cache saves 7 ms on a typical trip and 12 ms on a large one. Nobody would notice
  that. What it mainly does is save PostgreSQL work when many people open trips.
- About 8 ms remain with the cache on. That is the work done for every request, which
  includes two database queries: loading the user and checking membership.
- On AWS the database is on another machine, so each query costs more. Measure again
  there before quoting these numbers as production numbers.

## Run it yourself

```powershell
docker compose up --build -d --wait
docker compose cp scripts/measure_summary.py app:/tmp/measure_summary.py
docker compose exec -e PYTHONPATH=/app app python /tmp/measure_summary.py
```
