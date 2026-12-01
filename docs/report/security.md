# Security: application and database (draft)

Draft sections for the RareEarth final report (issue #23, DOC-1). Everything here describes the synthetic demonstration only.

## Scope and status

| Section | What it covers | Describes | Code state |
| --- | --- | --- | --- |
| Application security | How the website and API protect accounts, sessions and data | [#18](https://github.com/xguot/redb/pull/18) (accounts, sessions, CSRF), [#20](https://github.com/xguot/redb/pull/20) (submissions, audit), [#21](https://github.com/xguot/redb/pull/21) (curator review) | Merged into `main`. Snippets, file paths and line numbers were checked against `main` at `49163a1`. |
| Database security | What each MySQL account may do, whatever the API code does | [#19](https://github.com/xguot/redb/pull/19) | Merged into `main`. `db/security/roles.sql` and `docs/db_security.md` were checked against `main` at `32e336c` plus the scoped-revoke change that lets the script run on Cloud SQL. |

All four PRs are merged into `main`. The two layers are meant to be read together: the application decides what a signed-in person may do, and the database then refuses anything outside what the API's own account may do, even if the application code had a bug.

Every snippet and claim was re-checked on 2026-12-01 against `main` at `32e336c` plus the scoped-revoke change to `db/security/roles.sql` that makes the script run on Cloud SQL. Line numbers in the captions refer to that state and will move if those files change.

## Application security

### 1. Argon2id password hashing

**What it is.** Passwords are never stored. `User.password_hash` holds an Argon2id hash made with the `argon2-cffi` defaults (the code comments call this the RFC 9106 low-memory profile, 64 MiB per hash). Argon2id is deliberately slow and memory-hungry, which makes guessing passwords from a stolen table expensive. A semaphore lets only four hashes run at once, so a burst of sign-ins cannot exhaust a small Cloud Run instance.

`backend/app/security.py`, lines 21-32:

```python
_hasher = PasswordHasher()
# Each hash uses 64 MiB. Bound concurrent hashing so a burst of sign-ins
# cannot exhaust a small Cloud Run instance; extra requests wait their turn.
_hash_slots = threading.BoundedSemaphore(4)
# Checked when an account has no usable hash, so an unknown username or a
# disabled fixture account takes as long to reject as a wrong password.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


def hash_password(password):
    with _hash_slots:
        return _hasher.hash(password)
```

Login also compares against a dummy hash when the username is unknown or the account is a disabled seed fixture, so those cases take as long to reject as a wrong password:

`backend/app/security.py`, lines 39-47:

```python
def verify_password(stored_hash, password):
    """True only when stored_hash is an Argon2 hash of password."""
    usable = is_usable_hash(stored_hash)
    try:
        with _hash_slots:
            matched = _hasher.verify(stored_hash if usable else _DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        return False
    return usable and matched
```

**Attack it stops.** A leaked database does not leak passwords, and the response does not reveal whether a username exists (same 401 message, similar time).

### 2. SQL-backed sessions: digests only, with expiry and revocation

**What it is.** A session token is 256 random bits. The browser keeps the token in a cookie. The database keeps only its SHA-256 digest in `Session.token_hash`, so reading the table does not give an attacker a usable cookie. Sessions live in Cloud SQL, not in memory, so they survive a Cloud Run restart and work across instances.

`backend/app/security.py`, lines 54-59:

```python
def new_session_token():
    return secrets.token_urlsafe(32)


def token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()
```

A session counts only if its row is unrevoked and unexpired, checked in SQL against the database clock so every instance agrees:

`backend/app/auth.py`, lines 62-69:

```python
def load_session_user(connection, token):
    row = connection.execute(text("""
        SELECT u.user_id, u.username, u.email, u.role
        FROM `Session` s JOIN `User` u ON u.user_id = s.user_id
        WHERE s.token_hash = :digest
          AND s.revoked_at IS NULL
          AND s.expires_at > CURRENT_TIMESTAMP
    """), {"digest": token_digest(token)}).first()
```

Rows are created with an expiry (`SESSION_HOURS`, default 12) and revoked by setting `revoked_at`:

`backend/app/auth.py`, lines 126-134:

```python
def create_session(connection, user_id, hours):
    """Insert a session and return its raw token. Call inside a transaction."""
    token = new_session_token()
    connection.execute(text("""
        INSERT INTO `Session` (token_hash, user_id, created_at, expires_at)
        VALUES (:digest, :user_id, CURRENT_TIMESTAMP,
                CURRENT_TIMESTAMP + INTERVAL :hours HOUR)
    """), {"digest": token_digest(token), "user_id": user_id, "hours": hours})
    return token
```

`backend/app/auth.py`, lines 137-141:

```python
def revoke_session(connection, token):
    connection.execute(text("""
        UPDATE `Session` SET revoked_at = CURRENT_TIMESTAMP
        WHERE token_hash = :digest AND revoked_at IS NULL
    """), {"digest": token_digest(token)})
```

Sessions are revoked on logout, on every new login (the old pre-login token is revoked so it cannot be reused, which stops session fixation), and when an operator resets an account with `app/provision.py`.

**Attack it stops.** Database read access does not become account takeover; a stolen cookie stops working at expiry or logout; an attacker cannot plant a known session ID before login.

### 3. The `__Host-` HttpOnly, Secure, SameSite=Strict cookie

**What it is.** The session cookie is named `__Host-redb_session`. Browsers accept a `__Host-` cookie only if it is `Secure`, has no `Domain`, and has `Path=/`, so a sibling domain cannot set or read it. `HttpOnly` hides it from page JavaScript. `SameSite=Strict` stops the browser sending it on requests started from another site.

`backend/app/config.py`, lines 54-58:

```python
    @property
    def session_cookie(self):
        # The __Host- prefix makes browsers refuse the cookie unless it is Secure,
        # host-only, and Path=/, so a sibling domain cannot set or read it.
        return "__Host-redb_session" if self.cookie_secure else "redb_session"
```

`backend/app/auth.py`, lines 160-163:

```python
def set_session_cookie(response: Response, settings, token):
    response.set_cookie(settings.session_cookie, token, max_age=settings.session_hours * 3600,
                        path="/", secure=settings.cookie_secure, httponly=True,
                        samesite="strict")
```

**Local development exception.** Plain HTTP cannot hold a `Secure` cookie, so `SESSION_COOKIE_SECURE=false` switches to the name `redb_session` without the `Secure` flag. That setting is for a laptop only and must never be set on Cloud Run (`docs/auth_contract.md`).

**Attack it stops.** Script injection cannot read the session (`HttpOnly`), network eavesdroppers on HTTP never see it (`Secure`), and other sites and sibling subdomains cannot ride on or overwrite it.

### 4. Session-bound CSRF token and the `Origin` check

**What it is.** Two layers protect browser writes (`POST`, `PUT`, `PATCH`, `DELETE`).

1. **CSRF token.** `GET /api/auth/me` and the login response return `csrf_token`, an HMAC-SHA256 keyed by the session token. It needs no storage. A page on another site cannot compute it, because it cannot read the HttpOnly cookie. Every write must send it in the `X-CSRF-Token` header.

`backend/app/security.py`, lines 62-67:

```python
def csrf_token(session_token):
    return hmac.new(session_token.encode(), b"redb-csrf-v1", hashlib.sha256).hexdigest()


def csrf_matches(session_token, supplied):
    return bool(supplied) and hmac.compare_digest(csrf_token(session_token), supplied)
```

`backend/app/auth.py`, lines 97-100:

```python
def check_csrf(request, user):
    if request.method in UNSAFE_METHODS and not csrf_matches(
            user.session_token, request.headers.get(CSRF_HEADER)):
        raise HTTPException(403, "Missing or invalid CSRF token")
```

2. **`Origin` check.** A middleware rejects any `/api` write whose `Origin` host differs from the `Host` it was sent to. This also covers login and registration, which have no session and so no CSRF token yet.

`backend/app/main.py`, lines 56-68:

```python
    # ---- Cross-site write guard (#8) ----
    # Browsers send Origin on cross-origin writes. Reject any /api write whose
    # Origin host differs from the Host it was sent to, before routing. This
    # covers login and registration, which have no session (and so no CSRF
    # token) yet. Clients without Origin (curl, server-to-server) are not CSRF
    # vectors and pass through to the normal session and CSRF checks.
    @app.middleware("http")
    async def same_origin_writes(request, call_next):
        if request.method in UNSAFE_METHODS and request.url.path.startswith("/api/"):
            origin = request.headers.get("origin")
            if origin is not None and urlsplit(origin).netloc != request.headers.get("host"):
                return JSONResponse({"detail": "Cross-site request rejected"}, status_code=403)
        return await call_next(request)
```

**Limits, stated plainly.** A request with no `Origin` header (curl, server-to-server) passes this middleware and still needs the session cookie and the CSRF header to do anything that requires sign-in. Login and registration have no CSRF token, so they rely on the `Origin` check (and `SameSite=Strict` for the cookie that follows).

**Attack it stops.** Cross-site request forgery: a hostile page that makes the victim's browser send a write to the API cannot supply the token and usually cannot pass the `Origin` check.

### 5. Role checks come from the database

**What it is.** There are three roles: `curator`, `researcher`, `viewer`. The role is read from the `User` row behind the session on every request, by the same query shown in section 2. It is never read from the request body or a cookie. `require_role("curator")` rejects other roles with 403 and then enforces the CSRF token. Registration always creates a `researcher`, and the request model forbids extra fields, so a client cannot send `"role": "curator"` (422). Curator accounts come only from the operator command `app/provision.py`.

`backend/app/auth.py`, lines 109-121:

```python
def require_role(*roles):
    unknown = set(roles) - set(ROLES)
    if unknown:
        raise ValueError(f"Unknown roles: {sorted(unknown)}")

    def dependency(request: Request, user: CurrentUser = Depends(require_user),
                   _: str | None = Depends(csrf_header)):
        if user.role not in roles:
            raise HTTPException(403, f"This action requires the {' or '.join(roles)} role")
        check_csrf(request, user)
        return user

    return dependency
```

`backend/app/routers/review.py`, lines 29-30:

```python
router = APIRouter(prefix="/api/review", tags=["review"])
curator = require_role("curator")
```

**Attack it stops.** Privilege escalation by editing a request, and a forged or stale client-side idea of who the user is.

### 6. Ownership is enforced in SQL `WHERE` clauses

**What it is.** The owner of a submission is the signed-in user from the session, never a field the client sends. Every read, update and delete carries the owner in its `WHERE` clause, so a researcher cannot touch someone else's row even with a valid ID. A foreign ID and an unknown ID both return 404, so IDs reveal nothing. Seed examples (`match_index_4648` not null) match no one's `OWNED` clause, so the API never edits them.

`backend/app/routers/submissions.py`, lines 30-31:

```python
# Rows this user created through the app; seed examples are never "mine".
OWNED = "m.submitted_by = :owner AND m.match_index_4648 IS NULL"
```

`backend/app/routers/submissions.py`, lines 86-94:

```python
def _owned_for_update(connection, measurement_id, owner):
    """Lock the caller's own submission row, or 404."""
    row = connection.execute(text(f"""
        SELECT m.measurement_id, m.structure_id, m.raw_properties FROM Measurement m
        WHERE m.measurement_id = :id AND {OWNED} FOR UPDATE
    """), {"id": measurement_id, "owner": owner}).first()
    if row is None:
        raise HTTPException(404, "Submission not found")
    return row._mapping
```

The `UPDATE` and `DELETE` repeat the predicate and check `rowcount`, after the row is locked with `FOR UPDATE`. Curator review follows the same idea: the decision `UPDATE` re-checks the current review state in its `WHERE`, and a curator cannot review their own submission:

`backend/app/routers/review.py`, lines 96-107:

```python
    with transaction() as connection:
        row = connection.execute(text(f"""
            SELECT m.submitted_by, m.review_status FROM Measurement m
            WHERE m.measurement_id = :id AND {APP_SUBMISSION} FOR UPDATE
        """), {"id": measurement_id}).first()
        if row is None:
            raise HTTPException(404, "Submission not found")
        owner, current = int(row[0]), row[1]
        if owner == user.user_id:
            raise HTTPException(403, "Curators cannot review their own submissions")
        if current not in ALLOWED_FROM[target]:
            raise HTTPException(409, f"Cannot {body.decision} a submission that is {current}")
```

**Attack it stops.** Insecure direct object references (change the ID in the URL), and two requests racing to change the same row.

### 7. Server-built JSON and input validation

**What it is.** Clients send small, typed fields. The server builds the stored JSON itself, so a client cannot store arbitrary JSON blobs, owners, grades or review states. Pydantic models use `extra="forbid"`, restricted units (`Literal`), numeric ranges and regular expressions for IDs, so unknown fields such as `grade` or `submitted_by` get a 422. Every query goes through `sqlalchemy.text()` with bound parameters.

`backend/app/routers/submissions.py`, lines 34-44:

```python
class K1(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: float = Field(allow_inf_nan=False)
    units: Literal["MJ/m^3", "kJ/m^3", "J/m^3", "erg/cm^3"]
    temperature_K: float = Field(gt=0, le=2000, allow_inf_nan=False)

    @model_validator(mode="after")
    def within_range(self):
        if abs(k1_si(self.value, self.units)) > MAX_ABS_K1_J_M3:
            raise ValueError("K1 must be within ±1000 MJ/m^3")
        return self
```

`backend/app/routers/submissions.py`, lines 57-64:

```python
class SubmissionCreate(BaseModel):
    # extra="forbid": grade, review_status, submitted_by and the like are rejected.
    model_config = ConfigDict(extra="forbid")
    structure_id: str = Field(pattern=STRUCTURE_CODE)
    publication: str = Field(pattern=REFERENCE_ID)
    k1: K1
    curie_temperature: CurieTemperature | None = None
    experimental: bool = False
```

`backend/app/measurements.py`, lines 50-58:

```python
def build_raw(structure, k1, curie_temperature, experimental):
    raw = {"synthetic": True, "dataset": SUBMISSION_DATASET, "experimental": bool(experimental),
           "canonical_formula": structure["canonical_formula"],
           "material_name": f"Synthetic submission for {structure['source_code']}",
           "k1": {"value": k1["value"], "units": k1["units"],
                  "temperature_K": k1["temperature_K"]}}
    if curie_temperature is not None:
        raw["curie_temperature"] = {"value": curie_temperature["value"], "units": "K"}
    return raw
```

The curator's decision is validated the same way, including the rule that a `Not usable` grade needs a reason code and no other grade may carry one:

`backend/app/routers/review.py`, lines 38-53:

```python
class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "reject"]
    grade: Literal["A", "B", "C", "Not usable"] | None = None
    reason_code: str | None = Field(default=None, pattern=r"^#(0[1-9]|1[01])$")

    @model_validator(mode="after")
    def consistent(self):
        if self.decision == "reject":
            if self.grade is not None or self.reason_code is not None:
                raise ValueError("a rejection takes no grade or reason code")
        elif self.grade is None:
            raise ValueError("approving requires a grade")
        elif (self.grade == "Not usable") != (self.reason_code is not None):
            raise ValueError("a reason code is required for the Not usable grade, and only for it")
        return self
```

**Limit, stated plainly.** Two queries use an f-string. One splices in the constant `OWNED` or `APP_SUBMISSION` predicate. The other, in `routers/auth.py`, splices a column name that code chooses from two literals (`email` or `username`). User values are always bound parameters.

**Attack it stops.** SQL injection, mass assignment (sending `role`, `grade`, `submitted_by`), and absurd or malformed values reaching the database.

### 8. One transaction per change, with audit snapshots

**What it is.** Each create, edit, delete and review runs inside one database transaction (`with transaction()`), which commits on success and rolls back on any error. In the same transaction the code writes an `Audit_Snapshot` row holding the full before and after state of the measurement. If anything fails, neither the data nor the audit row changes. Audit rows have no foreign key, so history outlives a deleted submission.

`backend/app/measurements.py`, lines 131-137:

```python
def record_audit(connection, measurement_id, action, before, after, user_id):
    connection.execute(text("""
        INSERT INTO Audit_Snapshot (table_name, record_id, action, before_state, after_state,
                                    changed_by)
        VALUES ('Measurement', :id, :action, CAST(:before AS JSON), CAST(:after AS JSON), :user_id)
    """), {"id": measurement_id, "action": action, "before": before, "after": after,
           "user_id": user_id})
```

Review shows the pattern: take the "before" snapshot, change the row, record the audit, all in one transaction:

`backend/app/routers/review.py`, lines 108-117:

```python
        before = snapshot(connection, measurement_id)
        connection.execute(text(f"""
            UPDATE Measurement m SET m.review_status = :target, m.grade = :grade,
              m.not_usable_reason_code = :reason, m.reviewed_by = :reviewer,
              m.reviewed_at = CURRENT_TIMESTAMP
            WHERE m.measurement_id = :id AND {APP_SUBMISSION} AND m.review_status = :current
        """), {"target": target, "grade": body.grade, "reason": body.reason_code,
               "reviewer": user.user_id, "id": measurement_id, "current": current})
        record_audit(connection, measurement_id, "review", before,
                     snapshot(connection, measurement_id), user.user_id)
```

Delete records the audit entry first, then removes the data:

`backend/app/routers/submissions.py`, lines 191-205:

```python
@router.delete("/{submission_id}", status_code=204)
def delete_submission(submission_id: str = ID_PATH, user: CurrentUser = Depends(submitter)):
    measurement_id = parse_measurement_id(submission_id)
    with transaction() as connection:
        _owned_for_update(connection, measurement_id, user.user_id)
        record_audit(connection, measurement_id, "delete", snapshot(connection, measurement_id),
                     None, user.user_id)
        connection.execute(text("DELETE FROM Normalized_Property WHERE measurement_id = :id"),
                           {"id": measurement_id})
        result = connection.execute(
            text(f"DELETE m FROM Measurement m WHERE m.measurement_id = :id AND {OWNED}"),
            {"id": measurement_id, "owner": user.user_id})
        if result.rowcount != 1:
            raise HTTPException(404, "Submission not found")
    return Response(status_code=204)
```

The database layer adds a second guarantee: the API's account may only `INSERT` into `Audit_Snapshot`, never update or delete it (see the database section below).

**Attack it stops.** Half-finished changes after a crash, and silently rewriting history (the application never edits an audit row, and the API account is not allowed to).

### 9. Secret Manager for credentials

**What exists today, exactly.** The code reads the database password from the `DB_PASSWORD` environment variable and passes it separately from the connection URL, so it does not appear in the URL string. The documented plan is that Cloud Run injects `DB_PASSWORD` from Secret Manager. There is **no deployment configuration in the repository yet**, because the Cloud Run deployment ([#13](https://github.com/xguot/redb/issues/13)) is not done. So Secret Manager is documented and designed for, not exercised end to end in this repository.

`backend/app/config.py`, lines 60-63:

```python
    @property
    def database_url(self):
        # The password is passed separately (connect_args), never in the URL.
        return f"mysql+pymysql://{self.db_user}@/{self.db_name}?charset=utf8mb4"
```

What is written down about Secret Manager:

| Where | What it says |
| --- | --- |
| `backend/app/config.py` (module docstring) | On Cloud Run, inject `DB_PASSWORD` from Secret Manager. |
| `backend/README.md` | `DB_PASSWORD`, from Secret Manager. |
| `docs/auth_contract.md`, `backend/app/provision.py` | `python -m app.provision ... --generate \| gcloud secrets versions add redb-demo-curator-password --data-file=-`. Only the generated password is written to stdout, with no trailing newline when piped, so a secret store gets the exact value. |
| `docs/db_security.md` (PR #19) | Developer passwords are issued through Secret Manager. The admin password is a separate secret that the app's service account cannot read. |

Other credential hygiene that is in the code: the engine hides SQL parameters (`hide_parameters=True` in `backend/app/db.py`), database errors are logged by class name only, and tokens, hashes and passwords are never returned (`docs/auth_contract.md`). Seed fixture accounts have disabled passwords and cannot sign in.

**Attack it stops.** Credentials committed to Git or baked into an image, and secrets leaking through logs or API responses.

## Database security

This section describes PR #19, now merged into `main`: `db/security/roles.sql` and `docs/db_security.md` as of `main` at `32e336c`, plus the scoped-revoke change that lets the script run on Cloud SQL.

### What and why

Application checks are only as good as the code. MySQL accounts and roles add a second line of defense: each connection may do only what its job needs. The API connects as `redb_app`. If the API had an injection bug or a mistake, the database would still refuse anything outside that account's role, such as changing the schema, deleting users, or erasing audit history. This is separate from the website roles (`researcher`, `curator`, `viewer`) stored in the `User` table.

### Developers or end users?

Both, with different mechanisms.

- **Developers** get personal MySQL accounts (`redb_dev_tommy`, `redb_dev_roy`, `redb_dev_jose`, `redb_dev_isaac`) with the `redb_developer` role: data changes and schema evolution in the demo database, but no `DROP`, no `GRANT` and nothing outside that database.
- **End users** never get MySQL accounts. They act through the API, which connects as `redb_app` with the narrow `redb_app_runtime` role. The application layer (sessions, roles, ownership, described above) decides what each end user may do, and the database role limits what the API itself may do.
- **Graders and reports** use `redb_reader` with the read-only `redb_readonly` role.

### Role matrix

Copied from `docs/db_security.md`:

| Account | Role | Who uses it | Can | Cannot |
| --- | --- | --- | --- | --- |
| `redb_app` | `redb_app_runtime` | The API on Cloud Run, acting for every end user | `SELECT` everything. Insert/update `User`. Insert/update/delete `Session`, `Measurement`, `Normalized_Property`. **Insert only** on `Audit_Snapshot`. Insert/update `Contact_Message` (contact form messages). | Change the schema, delete accounts, delete contact messages, edit catalog tables (`Structure`, `Publication`, ...), or edit or erase audit history |
| `redb_dev_tommy`, `redb_dev_roy`, `redb_dev_jose`, `redb_dev_isaac` | `redb_developer` | Team members | Query and change data. `CREATE`, `ALTER`, indexes, views, triggers and routines in this database | `DROP` tables, `GRANT` access to anyone, touch other databases, the `mysql` schema or server settings |
| `redb_reader` | `redb_readonly` | Graders, reports, screenshots | `SELECT` and `SHOW VIEW` on everything | Change anything |

### The GRANT and REVOKE statements

Three roles are created, then each gets its privileges (`ON *` means every table in the selected `*_demo` database).

`db/security/roles.sql`, lines 18-19:

```sql
DROP ROLE IF EXISTS 'redb_app_runtime', 'redb_developer', 'redb_readonly';
CREATE ROLE 'redb_app_runtime', 'redb_developer', 'redb_readonly';
```

The runtime role is deliberately narrow. Note that `Audit_Snapshot` gets `INSERT` only:

`db/security/roles.sql`, lines 29-36:

```sql
GRANT SELECT ON * TO 'redb_app_runtime';
GRANT INSERT, UPDATE ON `User` TO 'redb_app_runtime';
GRANT INSERT, UPDATE, DELETE ON `Session` TO 'redb_app_runtime';
GRANT INSERT, UPDATE, DELETE ON `Measurement` TO 'redb_app_runtime';
GRANT INSERT, UPDATE, DELETE ON `Normalized_Property` TO 'redb_app_runtime';
GRANT INSERT ON `Audit_Snapshot` TO 'redb_app_runtime';
-- Contact messages (#22) are sent and marked handled, never deleted.
GRANT INSERT, UPDATE ON `Contact_Message` TO 'redb_app_runtime';
```

The read-only role and the developer role:

`db/security/roles.sql`, line 23:

```sql
GRANT SELECT, SHOW VIEW ON * TO 'redb_readonly';
```

`db/security/roles.sql`, lines 43-48:

```sql
GRANT SELECT, INSERT, UPDATE, DELETE,
      CREATE, ALTER, INDEX, REFERENCES,
      CREATE VIEW, SHOW VIEW, TRIGGER,
      CREATE ROUTINE, ALTER ROUTINE, EXECUTE,
      CREATE TEMPORARY TABLES, LOCK TABLES
  ON * TO 'redb_developer';
```

Accounts are created locked, with no password in the file:

`db/security/roles.sql`, lines 53-54:

```sql
CREATE USER IF NOT EXISTS 'redb_app'@'%' ACCOUNT LOCK;
CREATE USER IF NOT EXISTS 'redb_reader'@'%' ACCOUNT LOCK;
```

The `REVOKE` step strips anything an account already holds directly on the selected database, plus Cloud SQL's broad `cloudsqlsuperuser` role, so each account ends up with exactly its role. The revokes are scoped to the selected database (`ON *`) instead of using the global `REVOKE ALL PRIVILEGES, GRANT OPTION FROM ...` form. The global form also walks the protected system schemas (`mysql`, `sys`, `performance_schema`), where Cloud SQL's admin role holds no privileges, so the server rejects it there. The scoped form needs only the admin's own rights on the application database:

`db/security/roles.sql`, lines 77-85:

```sql
REVOKE IF EXISTS ALL PRIVILEGES ON *
  FROM 'redb_app'@'%', 'redb_reader'@'%', 'redb_dev_tommy'@'%', 'redb_dev_roy'@'%',
       'redb_dev_jose'@'%', 'redb_dev_isaac'@'%';
REVOKE IF EXISTS GRANT OPTION ON *
  FROM 'redb_app'@'%', 'redb_reader'@'%', 'redb_dev_tommy'@'%', 'redb_dev_roy'@'%',
       'redb_dev_jose'@'%', 'redb_dev_isaac'@'%';
REVOKE IF EXISTS 'cloudsqlsuperuser'
  FROM 'redb_app'@'%', 'redb_reader'@'%', 'redb_dev_tommy'@'%', 'redb_dev_roy'@'%',
       'redb_dev_jose'@'%', 'redb_dev_isaac'@'%';
```

Then each account is given its role, and the role is made active at login:

`db/security/roles.sql`, lines 90-96:

```sql
GRANT 'redb_app_runtime' TO 'redb_app'@'%';
GRANT 'redb_readonly' TO 'redb_reader'@'%';
GRANT 'redb_developer'
  TO 'redb_dev_tommy'@'%', 'redb_dev_roy'@'%', 'redb_dev_jose'@'%', 'redb_dev_isaac'@'%';
SET DEFAULT ROLE ALL
  TO 'redb_app'@'%', 'redb_reader'@'%', 'redb_dev_tommy'@'%', 'redb_dev_roy'@'%',
     'redb_dev_jose'@'%', 'redb_dev_isaac'@'%';
```

(The developer accounts `redb_dev_tommy`, `redb_dev_roy`, `redb_dev_jose` and `redb_dev_isaac` are created and granted the same way as `redb_dev_jose`. The script is safe to rerun, but it rebuilds the roles, so run it during setup and not mid-demo.)

### Evidence

Captured on 2026-11-30 (UTC) against the **local synthetic demo database** `rareeart_demo` on **MySQL 8.4.13** (Docker container, not Cloud SQL), after `roles.sql` had been applied. `roles.sql` is merged into `main`. On 2026-12-01 the teammate who administers Cloud SQL applied the scoped grants there and verified that the runtime account cannot delete contact messages. The scoped revoke in this change makes the checked-in script itself run on Cloud SQL, so the team can rerun it there. That rerun has not been done yet.

**`SHOW GRANTS`** (the command from `docs/db_security.md`, plus the account list). MySQL expands each role into table-level grants on `rareeart_demo`:

```text
-- SHOW GRANTS captured 2026-11-30 against local synthetic demo, MySQL 8.4.13, database rareeart_demo

mysql> SHOW GRANTS FOR 'redb_app'@'%' USING 'redb_app_runtime';
GRANT USAGE ON *.* TO `redb_app`@`%`
GRANT SELECT ON `rareeart_demo`.* TO `redb_app`@`%`
GRANT INSERT ON `rareeart_demo`.`Audit_Snapshot` TO `redb_app`@`%`
GRANT INSERT, UPDATE, DELETE ON `rareeart_demo`.`Measurement` TO `redb_app`@`%`
GRANT INSERT, UPDATE, DELETE ON `rareeart_demo`.`Normalized_Property` TO `redb_app`@`%`
GRANT INSERT, UPDATE, DELETE ON `rareeart_demo`.`Session` TO `redb_app`@`%`
GRANT INSERT, UPDATE ON `rareeart_demo`.`User` TO `redb_app`@`%`
GRANT `redb_app_runtime`@`%` TO `redb_app`@`%`

mysql> SHOW GRANTS FOR 'redb_reader'@'%' USING 'redb_readonly';
GRANT USAGE ON *.* TO `redb_reader`@`%`
GRANT SELECT, SHOW VIEW ON `rareeart_demo`.* TO `redb_reader`@`%`
GRANT `redb_readonly`@`%` TO `redb_reader`@`%`

mysql> SHOW GRANTS FOR 'redb_dev_jose'@'%' USING 'redb_developer';
GRANT USAGE ON *.* TO `redb_dev_jose`@`%`
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, REFERENCES, INDEX, ALTER, CREATE TEMPORARY TABLES, LOCK TABLES, EXECUTE, CREATE VIEW, SHOW VIEW, CREATE ROUTINE, ALTER ROUTINE, TRIGGER ON `rareeart_demo`.* TO `redb_dev_jose`@`%`
GRANT `redb_developer`@`%` TO `redb_dev_jose`@`%`

mysql> SELECT user, account_locked FROM mysql.user WHERE user LIKE 'redb%' ORDER BY user;
user	account_locked
redb_app	N
redb_app_runtime	Y
redb_dev_isaac	Y
redb_dev_jose	Y
redb_dev_roy	Y
redb_dev_tommy	Y
redb_developer	Y
redb_reader	Y
redb_readonly	Y
```

Reading it: `redb_app` has `SELECT` on everything and `INSERT, UPDATE, DELETE` only on `Measurement`, `Normalized_Property` and `Session`, `INSERT, UPDATE` on `User`, and `INSERT` only on `Audit_Snapshot`. `redb_reader` has `SELECT, SHOW VIEW`. The developer has data and schema-change privileges but no `DROP` and no `GRANT OPTION`. Every account except `redb_app` is locked (`account_locked = Y`). Roles also appear in `mysql.user` as locked entries, which is normal.

**Denied `DELETE FROM Audit_Snapshot`.** The `redb_app` account already has a password that was not available when this was captured, and changing it would have broken the shared setup. So the statement was run through a temporary account, `redb_evidence_tmp`, that was given **only the `redb_app_runtime` role** (the exact role `redb_app` receives). That account was dropped right afterwards. This is why the error names `redb_evidence_tmp` and not `redb_app`. The statements ran inside an uncommitted transaction as a safeguard, and nothing was written:

```text
-- captured 2026-11-30 against local synthetic demo, MySQL 8.4.13
-- account: temporary redb_evidence_tmp holding only the redb_app_runtime role (same role as redb_app), dropped afterwards
mysql> SELECT CURRENT_USER(), CURRENT_ROLE();
CURRENT_USER()	CURRENT_ROLE()
redb_evidence_tmp@%	`redb_app_runtime`@`%`

mysql> DELETE FROM Audit_Snapshot;
ERROR 1142 (42000) at line 1: DELETE command denied to user 'redb_evidence_tmp'@'172.17.0.1' for table 'Audit_Snapshot'

mysql> UPDATE Audit_Snapshot SET action = 'delete';
ERROR 1142 (42000) at line 1: UPDATE command denied to user 'redb_evidence_tmp'@'172.17.0.1' for table 'Audit_Snapshot'
```

`ERROR 1142` is MySQL's "command denied" error. The same refusal for `redb_app` is asserted by the automated test below.

## How we tested it

The application checks have unit tests (no database) and live tests (real MySQL, two researchers, a viewer, a curator and an anonymous client). The database matrix has its own test that logs in as each account. On 2026-12-01 I reran the suites on `main` at `32e336c` plus the scoped-revoke change to `roles.sql`, against the local Docker MySQL 8.4.13 server (not Cloud SQL), using the suites' own throwaway databases. The backend suite (`backend/tests`, unit and live tests) ran 108 tests and passed as `root`. It also passed (108 tests, 1 skipped because the test account cannot delete accounts) as a temporary account holding only the `redb_app_runtime` role. The `redb_app` password was not available, so the temporary account stood in for it and was dropped afterwards. The root `tests/` suite (including `tests/test_migrations.py`) ran 36 tests and passed with `REDB_TEST_DB_SECURITY=1`, with all 5 database-role tests in `tests/test_db_security.py` running and none skipped. One of them runs `roles.sql` as a temporary admin that holds privileges only on the test database plus account and role management, with nothing on the system schemas, as on Cloud SQL. These tests connect with the administrator account because they create the databases and accounts they check, so they cannot run as the runtime role. `make check` also passed (36 tests, 6 of them skipped because it runs without `REDB_TEST_DB_SECURITY=1`). The live tests need a MySQL server; the role test runs only with `REDB_TEST_DB_SECURITY=1` because it changes server-wide accounts, so never point it at Cloud SQL.

| Claim | Test |
| --- | --- |
| Argon2id hashes; fixture and garbage hashes never verify | `backend/tests/test_auth_unit.py::PasswordTests::test_argon2id_round_trip`, `::test_unusable_hashes_never_verify` |
| Wrong password, unknown user and disabled fixture fail identically | `backend/tests/test_auth_live.py::LiveAuthTests::test_login_failures_are_indistinguishable` |
| Only a 64-hex SHA-256 digest is stored; pre-login session is gone | `backend/tests/test_auth_unit.py::TokenTests::test_digest_is_stable_sha256_hex`, `backend/tests/test_auth_live.py::LiveAuthTests::test_register_login_me_logout` |
| Expired and revoked sessions are rejected; sessions survive a restart | `backend/tests/test_auth_live.py::LiveAuthTests::test_expired_and_revoked_sessions_are_rejected`, `::test_sessions_survive_restart_and_are_independent` |
| An operator reset revokes sessions | `backend/tests/test_auth_live.py::LiveAuthTests::test_provisioned_curator_can_log_in_and_reset_revokes_sessions` |
| Cookie is `__Host-`, `HttpOnly`, `Secure`, `Path=/`, `SameSite=strict`, no `Domain`; local-dev switch | `backend/tests/test_auth_live.py::LiveAuthTests::test_register_login_me_logout`, `backend/tests/test_auth_unit.py::ConfigTests::test_cookie_name_and_secure_flag` |
| CSRF token is bound to its session; writes without it get 403 | `backend/tests/test_auth_unit.py::TokenTests::test_csrf_token_is_bound_to_session`, `backend/tests/test_auth_live.py::LiveAuthTests::test_register_login_me_logout` (logout without header), `backend/tests/test_review_live.py::LiveReviewTests::test_only_other_curators_can_review` |
| Cross-site `Origin` is rejected | `backend/tests/test_auth_unit.py::RouteGuardTests::test_cross_site_writes_are_rejected` |
| Clients cannot pick a role; unknown roles are a programming error | `backend/tests/test_auth_unit.py::RegistrationModelTests::test_client_cannot_choose_role`, `::RouteGuardTests::test_role_field_rejected_before_database`, `::ConfigTests::test_unknown_role_is_a_programming_error`, `backend/tests/test_auth_live.py::LiveAuthTests::test_duplicates_and_role_escalation_are_rejected` |
| Viewers and anonymous users cannot submit; only other curators can review | `backend/tests/test_submissions_live.py::LiveSubmissionTests::test_viewers_and_anonymous_users_cannot_submit`, `backend/tests/test_review_live.py::LiveReviewTests::test_only_other_curators_can_review`, `backend/tests/test_submissions_unit.py::RouteGuardTests`, `backend/tests/test_review_unit.py::RouteGuardTests` |
| Ownership: other researchers get 404 on read, history, edit and delete; seed rows are never editable | `backend/tests/test_submissions_live.py::LiveSubmissionTests::test_owners_are_isolated`, `::test_seed_rows_are_never_editable` |
| Validation: unknown fields, bad units, ranges and references are 422 and change nothing | `backend/tests/test_submissions_live.py::LiveSubmissionTests::test_invalid_writes_change_nothing`, `backend/tests/test_submissions_unit.py::ModelTests::test_review_fields_are_not_accepted`, `::test_k1_bounds`, `backend/tests/test_review_unit.py::DecisionTests::test_invalid_decisions`, `backend/tests/test_review_live.py::LiveReviewTests::test_grades_and_reason_codes` |
| One transaction with audit: create is audited; delete keeps history; failed reviews leave the row and audit count unchanged | `backend/tests/test_submissions_live.py::LiveSubmissionTests::test_create_is_pending_private_normalized_and_audited`, `::test_delete_removes_data_but_keeps_history`, `backend/tests/test_review_live.py::LiveReviewTests::test_only_other_curators_can_review`, `::test_transitions_and_resubmission` |
| Secret Manager | **No automated test.** It is documentation and configuration only for now. |
| Database roles are active at login; runtime can do exactly what the API needs and is denied `DELETE`/`UPDATE` on `Audit_Snapshot`, `DELETE` on `User`, schema changes and `mysql.user`; reader is read-only; developer can evolve schema but not `DROP` or `GRANT` | `tests/test_db_security.py::DatabaseRoleTests::test_roles_are_active_at_login`, `::test_runtime_can_do_exactly_what_the_api_needs`, `::test_reader_is_read_only`, `::test_developer_can_evolve_schema_but_not_drop_or_grant` |

## Rubric mapping

This mapping follows the course rubric. Each row lists the report and demo lines the item supports.

| Item | Rubric line(s) it supports |
| --- | --- |
| Argon2id password hashing | Report: application-level security, discussion and snippets; Demo: application-level security; Demo: returning users' data |
| SQL sessions, digests, expiry, revocation | Report: application-level security, discussion and snippets; Demo: application-level security; Demo: simultaneous users; Demo: returning users' data |
| `__Host-` HttpOnly, Secure, SameSite cookie | Report: application-level security, discussion and snippets; Demo: application-level security |
| CSRF token and `Origin` check | Report: application-level security, discussion and snippets; Demo: application-level security |
| Role checks from the database | Report: application-level security, discussion and snippets; Demo: application-level security |
| Ownership in SQL `WHERE` | Report: application-level security, discussion and snippets; Demo: application-level security; Demo: simultaneous users; Demo: returning users' data |
| Server-built JSON, input validation | Report: application-level security, discussion and snippets; Demo: application-level security |
| One transaction (with row locks), audit snapshots | Report: application-level security, discussion and snippets; Demo: application-level security; Demo: simultaneous users |
| Secret Manager for credentials | Report: application-level security, discussion and snippets; Demo: application-level security |
| Database roles: who gets what (developers and end users) | Report: database-level security, access control (developers and end users); Demo: database-level security |
| `GRANT` and `REVOKE` statements from `roles.sql` | Report: database-level security, privilege SQL; Demo: database-level security |
| `SHOW GRANTS` and denied `DELETE` evidence | Report: database-level security, privilege SQL; Demo: database-level security |
