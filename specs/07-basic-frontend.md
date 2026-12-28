# Basic frontend

## Goal

Two people can plan a trip together in the browser without touching the API docs.

This replaces the start of Phase 8 for now. Plain HTML, CSS and JavaScript: no
framework, no build step, no packages. React and TypeScript come later and use the same
API, so only the `frontend/` folder is replaced then.

## Pages

| Address | Shows |
|---|---|
| `/` | Sign in or register. When signed in: your trips, and a form for a new one |
| `/#/trips/{id}` | One trip: itinerary by day, expenses, balances, people |
| `/invite#token=...` | Where the link in an invitation email leads |

The app serves the files itself, so pages and API share one address. The sign-in cookie
needs that, and no CORS setup is needed.

## Rules

- The access token is kept in a variable, never in browser storage.
- When it expires, the page gets a new one and repeats the request. The user sees nothing.
- Tabs take turns refreshing, because a refresh token works only once.
- Signing in or out in one tab reloads the others.
- Text from users is only ever added as text, never as HTML.
- Times are shown and typed in the trip's timezone, not the browser's.
- Money is converted to whole cents without using decimals.
- An edit sends only the fields that changed.
- Buttons someone may not use are hidden. The API still decides.

## Errors people will meet

| Error | What the page does |
|---|---|
| Edited by someone else | Keeps the form open and offers to load the latest version |
| Activities overlap | Names the activities it overlaps |
| Too many requests | Says how many seconds to wait |
| Signed out or expired | Shows the sign-in form, then returns to the same page |
| Server or Redis down | Says so. Does not sign the user out |

## Left out

- Live updates: reload to see what others changed.
- A list of open invitations: the API has no endpoint for it. Inviting the same address
  again offers to resend.
- Changing your name or password: the API has no endpoint for it.

## Done when

1. Two people can register, invite, join, plan, split an expense and see the balances.
2. Every row in the error table is seen working in a browser.
3. Two tabs that refresh at the same moment both stay signed in.
4. A name that contains HTML is shown as text.
5. The pages work from the Docker image.
