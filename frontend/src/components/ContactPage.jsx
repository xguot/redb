import { useEffect, useState } from "react";
import { isStaleSession, readSession } from "../lib/session";

const PAGE_SIZE = 25;

async function request(path, { body, csrf, signal, onSessionChange } = {}) {
  const response = await fetch(`/api${path}`, {
    method: body === undefined ? "GET" : "POST",
    credentials: "same-origin",
    headers: {
      ...(body === undefined ? {} : { "Content-Type": "application/json" }),
      ...(csrf ? { "X-CSRF-Token": csrf } : {}),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  });
  const payload = await response.json().catch(() => null);
  const detail = payload?.detail;
  if (
    onSessionChange &&
    (isStaleSession(response.status, detail) || response.status === 403)
  ) {
    const current = await readSession(signal);
    if (!signal?.aborted) {
      if (current !== undefined) onSessionChange(current);
      else if (response.status === 401) onSessionChange(null);
    }
  }
  if (!response.ok || !payload) {
    const error = new Error(
      typeof detail === "string"
        ? detail
        : `Request failed (${response.status}).`,
    );
    error.status = response.status;
    throw error;
  }
  return payload;
}

function ContactForm({ user }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [receipt, setReceipt] = useState(null);

  async function send(event) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const fields = new FormData(form);
    const body = Object.fromEntries(
      ["name", "email", "subject", "body"].map((key) => [
        key,
        fields.get(key).trim(),
      ]),
    );
    setError("");
    setReceipt(null);
    if (Object.values(body).some((value) => !value)) {
      setError("Please fill in all four fields.");
      return;
    }
    setBusy(true);
    try {
      const result = await request("/contact", { body });
      form.reset();
      setReceipt(result.message_id);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="contact-card" aria-labelledby="contact-heading">
      <h2 id="contact-heading">Contact the curators</h2>
      <p>
        Ask a question or report an issue with the synthetic catalog. For demo
        messages, use sample information.
      </p>
      <form onSubmit={send}>
        <fieldset disabled={busy}>
          <label>
            Name
            <input
              name="name"
              required
              maxLength={100}
              defaultValue={user?.username ?? ""}
              autoComplete="name"
            />
          </label>
          <label>
            Email
            <input
              name="email"
              type="email"
              required
              maxLength={254}
              defaultValue={user?.email ?? ""}
              autoComplete="email"
            />
          </label>
          <label>
            Subject
            <input name="subject" required maxLength={150} />
          </label>
          <label>
            Message
            <textarea
              name="body"
              required
              maxLength={5000}
              rows={6}
              aria-describedby="contact-limit"
            />
          </label>
          <small id="contact-limit">Up to 5,000 characters.</small>
          <div>
            <button className="button primary" type="submit">
              {busy ? "Sending..." : "Send message"}
            </button>
          </div>
        </fieldset>
      </form>
      {error && (
        <p className="error-box" role="alert">
          {error}
        </p>
      )}
      <div role="status">
        {receipt !== null && (
          <p className="account-notice">Message sent. Reference #{receipt}.</p>
        )}
      </div>
    </section>
  );
}

function MessageTime({ value }) {
  return <time dateTime={value}>{new Date(value).toLocaleString()}</time>;
}

function CuratorInbox({ session, onSessionChange }) {
  const [status, setStatus] = useState("new");
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(0);
  const [list, setList] = useState(null);
  const [loadError, setLoadError] = useState("");
  const [actionError, setActionError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    const query = new URLSearchParams({ status, page, page_size: PAGE_SIZE });
    request(`/review/messages?${query}`, {
      signal: controller.signal,
      onSessionChange,
    })
      .then((data) => {
        if (controller.signal.aborted) return;
        if (!data.items.length && page > 1) setPage(page - 1);
        else setList(data);
      })
      .catch((err) => {
        if (!controller.signal.aborted) setLoadError(err.message);
      });
    return () => controller.abort();
  }, [status, page, revision, onSessionChange]);

  function reload() {
    setList(null);
    setLoadError("");
    setRevision((value) => value + 1);
  }

  function navigate(nextStatus, nextPage) {
    setStatus(nextStatus);
    setPage(nextPage);
    setActionError("");
    setNotice("");
    reload();
  }

  async function markHandled(id) {
    if (busy) return;
    setBusy(true);
    setActionError("");
    setNotice("");
    try {
      await request(`/review/messages/${id}`, {
        body: { status: "handled" },
        csrf: session.csrf_token,
        onSessionChange,
      });
      setNotice(`Message #${id} marked handled.`);
      reload();
    } catch (err) {
      setActionError(err.message);
      if (err.status === 404 || err.status === 409) reload();
    } finally {
      setBusy(false);
    }
  }

  const pages = Math.max(1, Math.ceil((list?.total ?? 0) / PAGE_SIZE));
  return (
    <section className="contact-card" aria-labelledby="inbox-heading">
      <div className="account-workspace-heading">
        <h2 id="inbox-heading">Curator inbox</h2>
        <button
          className="button secondary"
          type="button"
          onClick={reload}
          disabled={busy}
        >
          Refresh
        </button>
      </div>
      <label className="contact-filter">
        Message status
        <select
          value={status}
          disabled={busy}
          onChange={(event) => navigate(event.target.value, 1)}
        >
          <option value="new">New</option>
          <option value="handled">Handled</option>
        </select>
      </label>
      <div role="status">{notice}</div>
      {(actionError || loadError) && (
        <p className="error-box" role="alert">
          {actionError || loadError}
        </p>
      )}
      {!list && !loadError && <p role="status">Loading messages...</p>}
      {list?.total === 0 && <p>No {status} messages.</p>}
      {!!list?.items.length && (
        <ul className="account-records">
          {list.items.map((item) => (
            <li key={item.message_id}>
              <strong>
                #{item.message_id} · {item.subject}
              </strong>
              <p>
                {item.name} ({item.email})
                {item.username && ` · @${item.username}`}
              </p>
              <p>
                Received <MessageTime value={item.created_at} />
              </p>
              <p className="contact-message">{item.body}</p>
              {item.status === "new" ? (
                <button
                  className="button secondary"
                  type="button"
                  disabled={busy}
                  onClick={() => markHandled(item.message_id)}
                  aria-label={`Mark message #${item.message_id} handled`}
                >
                  Mark handled
                </button>
              ) : (
                item.handled_at && (
                  <p>
                    Handled{item.handled_by && ` by ${item.handled_by}`} on{" "}
                    <MessageTime value={item.handled_at} />
                  </p>
                )
              )}
            </li>
          ))}
        </ul>
      )}
      {list && pages > 1 && (
        <nav className="account-panel-actions" aria-label="Inbox pages">
          <button
            className="button secondary"
            type="button"
            disabled={busy || page === 1}
            onClick={() => navigate(status, page - 1)}
          >
            Previous
          </button>
          <span>
            Page {page} of {pages}
          </span>
          <button
            className="button secondary"
            type="button"
            disabled={busy || page >= pages}
            onClick={() => navigate(status, page + 1)}
          >
            Next
          </button>
        </nav>
      )}
    </section>
  );
}

export default function ContactPage({ session, onSessionChange }) {
  const user = session?.user;
  return (
    <div className="contact-page">
      <ContactForm key={user?.user_id ?? "guest"} user={user} />
      {user?.role === "curator" && (
        <CuratorInbox
          key={session.csrf_token}
          session={session}
          onSessionChange={onSessionChange}
        />
      )}
    </div>
  );
}
