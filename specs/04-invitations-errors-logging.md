# Phase 4: invitations, one error format, logging

## Goal

The owner can invite people by email, every error looks the same, and a problem report
with a request ID can be traced in the logs.

## Invitations, under `/api/v1`

| Endpoint | Who | Behavior |
|---|---|---|
| POST `/trips/{id}/invitations` | Owner | 201, then sends the email in the background |
| POST `/trips/{id}/invitations/{invite_id}/resend` | Owner | New link, valid for 7 days again |
| POST `/invitations/accept` | Signed in | Joins the trip; the email must match the invite |

- Only a hash of the token is stored, so resending has to create a new link. The old one
  stops working.
- The link puts the token after `#`. Browsers never send that part to a server, so it
  stays out of access logs.
- `sent_at` is set only after the email was handed to the mail server.
- `EMAIL_BACKEND=console` prints emails for development. `smtp` sends them. There is no
  default, so production cannot start with printing by accident.

| Code | Status | When |
|---|---|---|
| `ALREADY_MEMBER` | 409 | Inviting someone who is in the trip |
| `INVITE_EXISTS` | 409 | An unused invite exists; `details.invitation_id` says which to resend |
| `NOT_FOUND` | 404 | Unknown link, or one replaced by a resend |
| `INVITE_WRONG_EMAIL` | 403 | Signed in with a different email |
| `INVITE_USED` | 409 | Already accepted |
| `INVITE_EXPIRED` | 409 | Older than 7 days |

## Errors

```json
{"error": {"code": "...", "message": "...", "details": {}, "request_id": "..."}}
```

- Every error uses this shape, including validation, unknown URLs and crashes.
- Validation errors name the field but never repeat the submitted value.
- Crashes say nothing about the cause. The log has it, under the same request ID.

## Logs

- One JSON object per line. One line per request with request ID, user ID, method, route,
  status and duration.
- Queries slower than 200 ms are logged as SQL without their values.
- Tokens, passwords and hashes never appear, also not inside database errors.

## Waits for a later phase

- **Phase 6:** rate limits, which should also cover inviting.
- **Phase 7:** real SMTP credentials, and sending logs to CloudWatch.
- **Phase 8:** the page the invite link opens.

## Done when

1. An invited user can join with the token from the email.
2. Expired, used, replaced and wrong-email invites are refused.
3. A failed email leaves `sent_at` empty, and resending works.
4. Every kind of error has the shape above, checked by tests.
5. The logs of a full sign-in and invite flow contain no secrets.
