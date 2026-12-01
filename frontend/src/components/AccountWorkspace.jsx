import { useEffect, useState } from "react";
import { isStaleSession, readSession } from "../lib/session";

const PAGE_SIZE = 10;
const REVIEW_NOTICE =
  "Demo curation of synthetic data, not scientific validation.";
const STATES = ["pending", "approved", "rejected"];
const UNITS = ["MJ/m^3", "kJ/m^3", "J/m^3", "erg/cm^3"];
const REASONS = Array.from({ length: 11 }, (_, i) =>
  String(i + 1).padStart(2, "0"),
);

async function request(
  path,
  { method = "GET", body, csrf, signal, onSessionChange } = {},
) {
  const headers = {};
  if (csrf) headers["X-CSRF-Token"] = csrf;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(`/api${path}`, {
    method,
    headers,
    credentials: "same-origin",
    signal,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (response.status === 204) return null;
  const payload = await response.json().catch(() => null);
  if (isStaleSession(response.status, payload?.detail)) {
    // Another tab may have signed in, out, or as someone else. Re-read the
    // session cookie and let the account panel replace what this tab shows.
    const current = await readSession(signal);
    if (!signal?.aborted) {
      if (current !== undefined) onSessionChange?.(current);
      else if (response.status === 401) onSessionChange?.(null);
    }
    throw new Error(
      response.status === 401
        ? "Your session has ended. Sign in again."
        : "Your session changed in another tab. Try again.",
    );
  }
  if (!response.ok || payload === null) {
    throw new Error(
      typeof payload?.detail === "string"
        ? payload.detail
        : `Request failed (${response.status}).`,
    );
  }
  return payload;
}

function ErrorMessage({ message }) {
  return message ? (
    <div className="error-box" role="alert">
      {message}
    </div>
  ) : null;
}

function SubmissionForm({ item, busy, onSave, onCancel }) {
  const [units, setUnits] = useState(item?.k1.units ?? UNITS[0]);
  const limit = {
    "MJ/m^3": 1000,
    "kJ/m^3": 1000000,
    "J/m^3": 1000000000,
    "erg/cm^3": 10000000000,
  }[units];
  function submit(event) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const curie = fields.get("curie");
    const payload = {
      structure_id: fields.get("structure").trim(),
      publication: fields.get("publication").trim(),
      k1: {
        value: Number(fields.get("k1")),
        units,
        temperature_K: Number(fields.get("temperature")),
      },
      experimental: fields.has("experimental"),
    };
    if (curie !== "")
      payload.curie_temperature = { value: Number(curie), units: "K" };
    else if (item) payload.curie_temperature = null;
    onSave(item, payload);
  }

  return (
    <form onSubmit={submit}>
      <fieldset disabled={busy}>
        <legend>
          {item ? `Edit ${item._id}` : "New synthetic measurement"}
        </legend>
        <p>
          {item
            ? "Saving an edit sends it back to pending review."
            : "Use an existing synthetic structure and fictional reference from the catalog. New submissions start pending."}
        </p>
        <label>
          Structure ID
          <input
            name="structure"
            required
            pattern={"SYN-[0-9]{6}"}
            placeholder="SYN-000001"
            defaultValue={item?.structure.structure_id}
          />
        </label>
        <label>
          Fictional reference
          <input
            name="publication"
            required
            pattern={"synthetic:publication:[0-9]{6}"}
            placeholder="synthetic:publication:000001"
            defaultValue={item?.publication.doi}
          />
        </label>
        <label>
          K1 value
          <input
            name="k1"
            type="number"
            step="any"
            min={-limit}
            max={limit}
            required
            defaultValue={item?.k1.value}
          />
        </label>
        <label>
          K1 units
          <select
            name="units"
            value={units}
            onChange={(e) => setUnits(e.target.value)}
          >
            {UNITS.map((unit) => (
              <option key={unit}>{unit}</option>
            ))}
          </select>
        </label>
        <label>
          K1 measurement temperature (K)
          <input
            name="temperature"
            type="number"
            step="any"
            max="2000"
            required
            defaultValue={item?.k1.temperature_K}
            onChange={(e) =>
              e.target.setCustomValidity(
                e.target.value !== "" && Number(e.target.value) <= 0
                  ? "Temperature must be greater than zero."
                  : "",
              )
            }
          />
        </label>
        <label>
          Curie temperature (K, optional)
          <input
            name="curie"
            type="number"
            step="any"
            max="2000"
            defaultValue={item?.curie_temperature?.value}
            onChange={(e) =>
              e.target.setCustomValidity(
                e.target.value !== "" && Number(e.target.value) <= 0
                  ? "Temperature must be greater than zero."
                  : "",
              )
            }
          />
        </label>
        <label className="account-workspace-checkbox">
          <input
            name="experimental"
            type="checkbox"
            defaultChecked={item?.experimental ?? false}
          />
          Mark as experimental (synthetic demo)
        </label>
        <div className="account-panel-actions">
          <button className="button primary" type="submit">
            {item ? "Save edit" : "Submit for review"}
          </button>
          <button className="button secondary" type="button" onClick={onCancel}>
            Cancel
          </button>
        </div>
      </fieldset>
    </form>
  );
}

function ReviewForm({ item, own, busy, onDecide }) {
  const [grade, setGrade] = useState(item.grade ?? "");
  const [reason, setReason] = useState(item.not_usable_reason_code ?? "");
  if (own) return <p>A different curator must review this submission.</p>;
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        onDecide(item, {
          decision: "approve",
          grade,
          ...(grade === "Not usable" ? { reason_code: reason } : {}),
        });
      }}
    >
      <fieldset disabled={busy}>
        <legend>Review decision for {item._id}</legend>
        <label>
          Grade
          <select
            required
            value={grade}
            onChange={(e) => setGrade(e.target.value)}
          >
            <option value="">Choose a grade</option>
            {["A", "B", "C", "Not usable"].map((value) => (
              <option key={value}>{value}</option>
            ))}
          </select>
        </label>
        {grade === "Not usable" && (
          <label>
            Reason
            <select
              required
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            >
              <option value="">Choose a reason</option>
              {REASONS.map((value) => (
                <option key={value} value={`#${value}`}>
                  #{value} - Synthetic reason {value}
                </option>
              ))}
            </select>
          </label>
        )}
        <div className="account-panel-actions">
          <button className="button primary" type="submit">
            {item.review_status === "approved" ? "Update grade" : "Approve"}
          </button>
          {item.review_status !== "rejected" && (
            <button
              className="button secondary"
              type="button"
              onClick={() => onDecide(item, { decision: "reject" })}
            >
              {item.review_status === "approved"
                ? "Retract approval"
                : "Reject"}
            </button>
          )}
        </div>
      </fieldset>
    </form>
  );
}

function AuditHistory({ id, reviewing, notice, onSessionChange }) {
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    request(`/submissions/${encodeURIComponent(id)}/history`, {
      signal: controller.signal,
      onSessionChange,
    })
      .then((payload) => {
        if (!controller.signal.aborted) setResult(payload);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => controller.abort();
  }, [id, onSessionChange]);

  return (
    <section className="account-history" aria-label={`Audit history for ${id}`}>
      <h4>Audit history: {id}</h4>
      {reviewing && <p>{notice}</p>}
      <ErrorMessage message={error} />
      {!result && !error && <p role="status">Loading history...</p>}
      {result?.entries.length === 0 && <p>No audit entries.</p>}
      {result?.entries.length > 0 && (
        <ol>
          {result.entries.map((entry, index) => (
            <li key={index}>
              <strong>{entry.action}</strong> by {entry.changed_by ?? "unknown"}{" "}
              | {entry.changed_at}
              <div>
                Status: {entry.review_status?.before ?? "none"} to{" "}
                {entry.review_status?.after ?? "none"}
              </div>
              <div>
                Grade: {entry.grade?.before ?? "none"} to{" "}
                {entry.grade?.after ?? "none"}
              </div>
              <details>
                <summary>Before and after</summary>
                <pre>
                  {JSON.stringify(
                    { before: entry.before, after: entry.after },
                    null,
                    2,
                  )}
                </pre>
              </details>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

export default function AccountWorkspace({
  session,
  onCatalogChange,
  onSessionChange,
}) {
  const [view, setView] = useState("mine");
  const [status, setStatus] = useState("pending");
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(0);
  const [pageData, setPageData] = useState(null);
  const [listError, setListError] = useState("");
  const [changeError, setChangeError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState(null);
  const [reviewId, setReviewId] = useState(null);
  const [historyId, setHistoryId] = useState(null);
  const reviewing = view === "review";
  const signedInName = session.user.username;
  const endpoint = reviewing
    ? `/review/queue?status=${status}`
    : "/submissions?";
  const url = `${endpoint}${reviewing ? "&" : ""}page=${page}&page_size=${PAGE_SIZE}`;

  useEffect(() => {
    const controller = new AbortController();
    setPageData(null);
    setListError("");
    request(url, { signal: controller.signal, onSessionChange })
      .then((payload) => {
        if (controller.signal.aborted) return;
        if (!payload.items.length && page > 1) setPage(page - 1);
        else setPageData(payload);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setListError(e.message);
      });
    return () => controller.abort();
  }, [url, revision, page, onSessionChange]);

  function navigate(nextView, nextStatus, nextPage = 1) {
    setView(nextView);
    setStatus(nextStatus);
    setPage(nextPage);
    setRevision((value) => value + 1);
    setForm(null);
    setHistoryId(null);
    setReviewId(null);
    setMessage("");
    setChangeError("");
  }

  async function change(path, method, body, success, affectsCatalog = false) {
    setBusy(true);
    setChangeError("");
    setMessage("");
    try {
      const result = await request(path, {
        method,
        body,
        csrf: session.csrf_token,
        onSessionChange,
      });
      setMessage(success(result));
      setForm(null);
      setReviewId(null);
      setRevision((value) => value + 1);
      if (affectsCatalog) onCatalogChange();
    } catch (e) {
      setChangeError(e.message);
    } finally {
      setBusy(false);
    }
  }

  function save(item, payload) {
    change(
      item ? `/submissions/${item._id}` : "/submissions",
      item ? "PATCH" : "POST",
      payload,
      (result) => `${result._id} is pending review.`,
      item?.review_status === "approved",
    );
  }

  function remove(item) {
    if (
      !window.confirm(
        `Delete ${item._id}? Its audit history will still be available.`,
      )
    )
      return;
    change(
      `/submissions/${item._id}`,
      "DELETE",
      undefined,
      () => {
        setHistoryId(item._id);
        return `${item._id} deleted. Its audit history is shown below.`;
      },
      item.review_status === "approved",
    );
  }

  function decide(item, decision) {
    if (
      decision.decision === "reject" &&
      !window.confirm(`Reject ${item._id} and keep it out of the catalog?`)
    )
      return;
    change(
      `/review/${item._id}`,
      "POST",
      decision,
      (result) =>
        `${result._id}: ${result.review_status}${result.grade ? ` (grade ${result.grade})` : ""}.`,
      true,
    );
  }

  const notice = pageData?.notice ?? REVIEW_NOTICE;
  return (
    <section className="account-workspace" aria-label="Measurement workspace">
      <div className="account-panel-actions">
        <button
          className="button secondary"
          disabled={busy}
          aria-pressed={!reviewing}
          onClick={() => navigate("mine", "pending")}
        >
          My submissions
        </button>
        {session.user.role === "curator" && (
          <button
            className="button secondary"
            disabled={busy}
            aria-pressed={reviewing}
            onClick={() => navigate("review", "pending")}
          >
            Curator review queue
          </button>
        )}
      </div>
      <div className="account-workspace-heading">
        <h3>{reviewing ? "Curator review queue" : "My submissions"}</h3>
        <button
          className="button secondary"
          disabled={busy}
          onClick={() => setRevision((value) => value + 1)}
        >
          Refresh
        </button>
      </div>
      {reviewing ? (
        <>
          <p className="synthetic-banner">{notice}</p>
          <label>
            Review status{" "}
            <select
              value={status}
              disabled={busy}
              onChange={(e) => navigate(view, e.target.value)}
            >
              {STATES.map((state) => (
                <option key={state}>{state}</option>
              ))}
            </select>
          </label>
        </>
      ) : (
        <button
          className="button primary"
          disabled={busy}
          onClick={() => {
            setForm("new");
            setChangeError("");
          }}
        >
          New submission
        </button>
      )}
      {form && (
        <SubmissionForm
          key={form === "new" ? "new" : form._id}
          busy={busy}
          item={form === "new" ? null : form}
          onSave={save}
          onCancel={() => setForm(null)}
        />
      )}
      <div role="status">{message}</div>
      <ErrorMessage message={changeError || listError} />
      {!pageData && !listError && (
        <p role="status">
          Loading {reviewing ? "review queue" : "submissions"}...
        </p>
      )}
      {pageData?.items.length === 0 && (
        <p>
          {reviewing
            ? `No ${status} submissions.`
            : "You have no submissions yet."}
        </p>
      )}
      <ul className="account-records">
        {pageData?.items.map((item) => (
          <li key={item._id}>
            <strong>
              {item.structure.formula} | {item._id}
            </strong>
            <p>
              {item.review_status}
              {item.grade ? ` | Grade ${item.grade}` : ""}
              {item.not_usable_reason_code
                ? ` (${item.not_usable_reason_code}: ${item.grade_reason ?? "Synthetic reason"})`
                : ""}
              {reviewing ? ` | Submitted by ${item.submitted_by}` : ""}
            </p>
            <p>
              {item.structure.structure_id} | {item.publication.doi} | K1:{" "}
              {item.k1.value} {item.k1.units} at {item.k1.temperature_K} K
            </p>
            {item.curie_temperature && (
              <p>Curie temperature: {item.curie_temperature.value} K</p>
            )}
            <div className="account-panel-actions">
              {reviewing ? (
                <button
                  className="button secondary"
                  disabled={busy}
                  aria-expanded={reviewId === item._id}
                  onClick={() =>
                    setReviewId(reviewId === item._id ? null : item._id)
                  }
                >
                  Review {item._id}
                </button>
              ) : (
                <>
                  <button
                    className="button secondary"
                    disabled={busy}
                    onClick={() => {
                      setForm(item);
                      setChangeError("");
                    }}
                  >
                    Edit {item._id}
                  </button>
                  <button
                    className="button secondary"
                    disabled={busy}
                    onClick={() => remove(item)}
                  >
                    Delete {item._id}
                  </button>
                </>
              )}
              <button
                className="button secondary"
                disabled={busy}
                onClick={() => setHistoryId(item._id)}
              >
                History for {item._id}
              </button>
            </div>
            {reviewing && reviewId === item._id && (
              <ReviewForm
                item={item}
                own={item.submitted_by === signedInName}
                busy={busy}
                onDecide={decide}
              />
            )}
          </li>
        ))}
      </ul>
      {pageData && pageData.total > PAGE_SIZE && (
        <div className="account-panel-actions">
          <button
            className="button secondary"
            disabled={busy || page <= 1}
            onClick={() => navigate(view, status, page - 1)}
          >
            Previous
          </button>
          <span>
            Page {page} of {Math.ceil(pageData.total / PAGE_SIZE)}
          </span>
          <button
            className="button secondary"
            disabled={busy || page * PAGE_SIZE >= pageData.total}
            onClick={() => navigate(view, status, page + 1)}
          >
            Next
          </button>
        </div>
      )}
      <form
        onSubmit={(event) => {
          event.preventDefault();
          setHistoryId(new FormData(event.currentTarget).get("id").trim());
        }}
      >
        <fieldset disabled={busy}>
          <legend>Find audit history by ID</legend>
          <label>
            Submission ID
            <input
              name="id"
              required
              maxLength={16}
              pattern={"meas-[0-9]+"}
              placeholder="meas-4658"
            />
          </label>
          <button className="button secondary" type="submit">
            Find history
          </button>
        </fieldset>
      </form>
      {historyId && (
        <AuditHistory
          key={`${historyId}:${revision}`}
          id={historyId}
          reviewing={reviewing}
          notice={notice}
          onSessionChange={onSessionChange}
        />
      )}
    </section>
  );
}
