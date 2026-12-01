# Accounts and sessions API (#8, used by #9, #10, #12)

See also: [researcher submissions](submissions_contract.md) (#9).

These routes sit next to the [public catalog API](api_contract.md) on the same origin. Errors
use the same `{"detail": "<string>"}` body. Every response from these routes has
`Cache-Control: no-store`.

| Route | Purpose | Success |
| --- | --- | --- |
| `POST /api/auth/register` | Create a researcher account and sign in | 201 + session |
| `POST /api/auth/login` | Sign in with username or email | 200 + session |
| `POST /api/auth/logout` | Revoke the current session | 204 |
| `GET /api/auth/me` | The signed-in user and a CSRF token | 200, or 401 when signed out |

## Session payload

`register`, `login` and `me` return the same shape:

```json
{
  "user": {"user_id": 6, "username": "alice_demo", "email": "alice@example.org", "role": "researcher"},
  "csrf_token": "b714ae1a7452fcc159b223cccef463b7d4a47c11fe9ca4381651f8de63cd490b"
}
```

`role` is `researcher`, `curator` or `viewer`. Keep `csrf_token` in memory (not
`localStorage`). After a page reload, call `GET /api/auth/me` to get it again.

## Requests

```http
POST /api/auth/register
Content-Type: application/json

{"username": "alice_demo", "email": "alice@example.org", "password": "at least 12 characters"}
```

- `username`: 3-32 letters, digits, `.`, `_` or `-`. Unique, ignoring case.
- `email`: stored in lowercase. Unique.
- `password`: 12-256 characters.
- Any other field, including `role`, is rejected with 422. Sign-up always creates a
  researcher.

```http
POST /api/auth/login
Content-Type: application/json

{"username": "alice_demo or alice@example.org", "password": "..."}
```

## Errors

| Status | `detail` | When |
| --- | --- | --- |
| 401 | `Invalid username or password` | Wrong password, unknown user, or a disabled seed fixture account. All three look identical. |
| 401 | `Sign in required` | No valid session (missing, expired, revoked, or logged out) |
| 403 | `Missing or invalid CSRF token` | A signed-in write without the right `X-CSRF-Token` header |
| 403 | `Cross-site request rejected` | A write whose `Origin` is a different site |
| 403 | `This action requires the curator role` | Role check failed (#10 routes) |
| 409 | `That username or email is already registered` | Duplicate registration |
| 422 | `<field>: <reason>` | Validation failure, including a `role` field on sign-up |

## Browser integration (#12)

Same-origin `fetch` sends the session cookie automatically. Every write
(`POST`, `PUT`, `PATCH`, `DELETE`) made while signed in must send the CSRF header:

```js
const session = await fetch("/api/auth/me").then((r) => (r.ok ? r.json() : null));

await fetch("/api/auth/logout", {
  method: "POST",
  headers: { "X-CSRF-Token": session.csrf_token },
});
```

`login` and `register` need no CSRF header, because there is no session yet. They are
protected by the `Origin` check and by requiring a JSON body, which a cross-site HTML form
cannot send.

## How it works

| Concern | Implementation |
| --- | --- |
| Password storage | Argon2id (`argon2-cffi` defaults: 64 MiB, 3 passes, 4 lanes) in `User.password_hash`. Hashes upgrade automatically at login if the parameters change. |
| Session token | 256 random bits in an `HttpOnly`, `Secure`, `SameSite=Strict`, `Path=/` cookie named `__Host-redb_session`. Lifetime is `SESSION_HOURS` (default 12). |
| Session storage | Only the token's SHA-256 digest is stored, in `Session.token_hash`, with `expires_at` and `revoked_at`. A session is valid only while it is unexpired and unrevoked, checked against the database clock, so every Cloud Run instance agrees and restarts do not sign anyone out. |
| Logout | Sets `revoked_at`. Logging in again revokes any pre-login token (no session fixation) and deletes that user's dead sessions. |
| CSRF | `csrf_token` is HMAC-SHA256 keyed by the session token. Another site cannot compute it, because it cannot read the HttpOnly cookie. |
| Cross-site writes | Middleware rejects any `/api` write whose `Origin` host differs from `Host`. |
| Roles | Read from the `User` row behind the session on every request, never from the request body. |
| Logging | Tokens, hashes, passwords and connection details are never logged or returned. |

## Demo accounts

The five seed fixture accounts have disabled passwords and cannot sign in. Curator and other
demo logins come from a deliberate operator command (run from `backend/`, with the usual
`DB_*` variables):

```sh
# Generate a password; only the password goes to stdout, straight into Secret Manager.
python -m app.provision --username demo_curator --role curator --generate \
  | gcloud secrets versions add redb-demo-curator-password --data-file=-

# Or supply one on stdin.
python -m app.provision --username demo_researcher_1 --role researcher --password-stdin
```

Resetting an existing account replaces its hash and role and revokes all of its sessions.
`etl_system` is refused: it owns the seed review history and never signs in.

## Local development

Browsers do not keep `Secure` cookies on plain HTTP everywhere, so set
`SESSION_COOKIE_SECURE=false` locally. The cookie is then named `redb_session` and has no
`Secure` flag. Never set it on Cloud Run.

## For the #9 and #10 routers

```python
from app.auth import CurrentUser, require_role, require_user, require_writer

@router.get("/mine")
def mine(user: CurrentUser = Depends(require_user)): ...             # signed in

@router.post("")
def create(user: CurrentUser = Depends(require_writer)): ...         # signed in + CSRF

@router.post("/{id}/review")
def review(user: CurrentUser = Depends(require_role("curator"))): ...  # role + CSRF
```
