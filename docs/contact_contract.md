# Contact form API (#22, used by #12)

Anyone can send a message to the curators. Only signed-in curators can read and close them.
Errors use the API-wide `{"detail": "<string>"}` body ([api_contract.md](api_contract.md)).

| Route | Who | Purpose |
| --- | --- | --- |
| `POST /api/contact` | Anyone | Send a message |
| `GET /api/review/messages?status=new&page=1&page_size=25` | Curators | List messages in one state (`new` by default, or `handled`), oldest first |
| `POST /api/review/messages/{id}` | Curators | Mark a message handled |

There is no route to edit or delete a message. Messages stay on file after they are handled.

## Sending a message

```http
POST /api/contact
Content-Type: application/json

{"name": "Ada Lovelace", "email": "ada@example.org", "subject": "Question about a record",
 "body": "Where does the K1 value for SYN-000001 come from?"}
```

| Field | Rule |
| --- | --- |
| `name` | 1 to 100 characters, one line |
| `email` | Up to 254 characters, in the form `name@domain.tld` with no spaces. Stored in lowercase. |
| `subject` | 1 to 150 characters, one line |
| `body` | 1 to 5000 characters. New lines are allowed. |

- Leading and trailing whitespace is trimmed first, so a field of only spaces counts as empty.
- The body must be JSON. Any other content type is a 422.
- Any other field is a 422, so a client cannot send `user_id`, `status` or `handled_by`.
- Count characters, not bytes. Show the limits in the form (for example with `maxlength`).

Success is `201`:

```json
{"message_id": 7, "status": "new", "created_at": "2026-11-30T02:11:16Z"}
```

**Signed-in senders.** If the browser has a valid session cookie, the message is linked to that
account (`user_id`). Otherwise it is stored without one. The UI does not send anything extra:
no token, no user ID. You can pre-fill `name` and `email` from `GET /api/auth/me`.

**No CSRF token.** This route is public, like registration, so it does not take the
`X-CSRF-Token` header. Browsers are still protected: the API rejects any `/api` write whose
`Origin` header names a different host with `403 Cross-site request rejected`. Post from the
same origin that serves the page.

## Rate limit

Each email address can send at most **5 messages per rolling hour**. The address is compared
after trimming and lowercasing, so `Ada@Example.org` and `ada@example.org` share one limit. The
sixth message gets `429` and nothing is stored. A slot frees up one hour after each message was
sent. The limit is counted in the database, so it is the same on every Cloud Run instance, and
eight simultaneous requests for one address store exactly five.

Show the `detail` text to the user. The API sends no `Retry-After` header.

## Reading the inbox

```http
GET /api/review/messages?status=new&page=1&page_size=25
```

`status` is `new` (default) or `handled`. `page` starts at 1 and `page_size` is 1 to 100. Items
are oldest first, so the longest waiting message is on top.

```json
{"status": "new", "total": 1, "page": 1, "page_size": 25,
 "items": [{"message_id": 7, "name": "Ada Lovelace", "email": "ada@example.org",
            "subject": "Question about a record",
            "body": "Where does the K1 value for SYN-000001 come from?",
            "status": "new", "created_at": "2026-11-30T02:11:16Z",
            "user_id": 6, "username": "alice_demo",
            "handled_by": null, "handled_at": null}]}
```

- `user_id` and `username` are the sender's account, or `null` for an anonymous sender (or if
  the account was deleted later).
- `handled_by` is the curator's username, and `handled_at` the time. Both are `null` until the
  message is handled.
- `name`, `subject` and `body` are plain text typed by the public. Render them as text, never
  as HTML.

## Marking a message handled

```http
POST /api/review/messages/7
Content-Type: application/json
X-CSRF-Token: <csrf_token>

{"status": "handled"}
```

`handled` is the only value allowed. The response is the updated item, in the shape above, with
`"status": "handled"`, `handled_by` set to the curator who clicked, and `handled_at` set. A message
cannot be reopened, and the first curator to handle it stays on record.

## Errors

| Status | `detail` | When |
| --- | --- | --- |
| 401 | `Sign in required` | Curator routes, signed out |
| 403 | `This action requires the curator role` | Curator routes, researcher or viewer |
| 403 | `Missing or invalid CSRF token` | Marking handled without `X-CSRF-Token` |
| 403 | `Cross-site request rejected` | A write whose `Origin` is another site |
| 404 | `Message not found` | Marking an unknown ID handled |
| 409 | `Message is already handled` | Marking a handled message handled again |
| 422 | `body.email: ...` and similar | Any field breaks a rule above, a field is missing or unknown, or the body is not JSON |
| 422 | `status: ...`, `page: ...`, `message_id: ...` | A bad filter, page or ID |
| 429 | `Too many messages from this email address. Try again later.` | Sixth message in an hour |
| 503 | `Could not send the message right now. Try again shortly.` | Another request for the same address held the lock for 5 seconds. Nothing was stored. |
| 503 | `Database unavailable` | The database could not be reached |

Validation errors never repeat the text the user typed.

## Who can do what

| | Anonymous | Viewer | Researcher | Curator |
| --- | --- | --- | --- | --- |
| Send a message | Yes | Yes | Yes | Yes |
| List messages | 401 | 403 | 403 | Yes |
| Mark handled | 401 | 403 | 403 | Yes, with CSRF token |

## Guarantees

- A rejected request (validation, rate limit, lock timeout) writes nothing.
- The count and the insert run in one transaction under a MySQL named lock for that address
  (`GET_LOCK`, 5 seconds), released after the commit. Different addresses never wait for each
  other.
- Handling is one `UPDATE ... WHERE status = 'new'` in one transaction, so two curators clicking
  at once give one `200` and one `409`.
- Messages live in Cloud SQL (`Contact_Message`, migration `010`). If an account is deleted, its
  messages stay, with `user_id` or `handled_by` set to `null`.
- The database refuses blank text, a malformed email, a bad `status`, and a `status` that
  disagrees with `handled_at`, even if the API had a bug. The runtime database role can
  `INSERT` and `UPDATE` this table but not `DELETE` ([db_security.md](db_security.md)).
