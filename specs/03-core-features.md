# Phase 3: trips, activities and expenses

## Goal

Members can plan a trip and split its costs, and simultaneous requests cannot corrupt
either.

## In scope, under `/api/v1`

| Endpoint | Who |
|---|---|
| POST, GET `/trips` | Signed in; the list holds only your own trips |
| GET `/trips/{id}` | Member |
| PATCH, DELETE `/trips/{id}` | Owner |
| GET `/trips/{id}/members` | Member |
| DELETE `/trips/{id}/members/{user_id}` | Owner, or yourself |
| GET, POST `/trips/{id}/activities` | Member |
| PATCH, DELETE `/trips/{id}/activities/{activity_id}` | Member |
| GET, POST `/trips/{id}/expenses` | Member |
| PATCH, DELETE `/trips/{id}/expenses/{expense_id}` | Payer or owner |
| GET `/trips/{id}/balances` | Member |

Lists take `limit` (default 20, max 100) and `offset`.

## Rules the project plan left open

- **The owner cannot leave** (409). The trip would have nobody able to manage it.
- **Currency cannot be changed.** Existing amounts would silently mean something else.
- **Filtering trips by date** returns trips that overlap `from_date` to `to_date`.
- **An activity belongs to the day it starts on**, in the trip's timezone.
- **Changing how an expense is split** means sending `amount_cents`, `split_type` and
  `splits` together. Only the resulting shares are stored, so the server cannot
  recalculate from one of them alone.
- **Unknown fields in a PATCH are refused** (422), so a typo is not silently ignored.

## Conflicts

Every 409 has `detail.code`, `detail.message` and `detail.details`.

| Code | When |
|---|---|
| `ACTIVITY_OVERLAP` | Overlaps another activity; `details.conflicts` lists their IDs |
| `VERSION_CONFLICT` | Someone else changed the record since you loaded it |
| `MEMBER_HAS_EXPENSES` | Removing someone who paid for, or shares, an expense |
| `OWNER_CANNOT_LEAVE` | The owner tries to leave |

## Waits for a later phase

- **Phase 4:** joining a trip by invitation. Until then only the owner is a member,
  except in tests, which insert members directly.
- **Phase 6:** `/trips/{id}/summary`, built together with its cache.

## Done when

1. Each endpoint is tested for outsiders, members and owners.
2. An activity or expense cannot be reached through another trip's URL.
3. Overlap, stale versions, taking turns and "expense added while the trip is deleted" are
   tested with real simultaneous transactions.
4. Shares always add up to the exact total, and balances add up to zero.
