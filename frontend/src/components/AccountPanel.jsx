import { useCallback, useEffect, useRef, useState } from "react";
import { readSession, sameSession, sessionNotice } from "../lib/session";
import AccountWorkspace from "./AccountWorkspace";
import ContactPage from "./ContactPage";

async function accountRequest(action, options = {}) {
  const response = await fetch(`/api/auth/${action}`, {
    credentials: "same-origin",
    ...options,
  });
  if (response.status === 401 && (action === "me" || action === "logout")) {
    return null;
  }
  if (response.status === 204) return null;
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(
      typeof body?.detail === "string"
        ? body.detail
        : `Account request failed (${response.status}).`,
    );
  }
  if (!body?.user || !body.csrf_token) {
    throw new Error("The server did not return an account session.");
  }
  return body;
}

export default function AccountPanel({ onCatalogChange, showContact }) {
  const [session, setSession] = useState(null);
  const [mode, setMode] = useState(null);
  const [pending, setPending] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const sessionRef = useRef(null);
  const pendingRef = useRef(true);
  pendingRef.current = pending;

  const commit = useCallback((next) => {
    sessionRef.current = next;
    setSession(next);
  }, []);

  // The session cookie is shared by every tab, so this tab's copy can go
  // stale. Adopt what the server reports and say so when the account changed.
  const adopt = useCallback(
    (next) => {
      const previous = sessionRef.current;
      if (sameSession(previous, next)) return;
      commit(next);
      setNotice(sessionNotice(previous, next));
    },
    [commit],
  );

  useEffect(() => {
    async function recheck() {
      if (pendingRef.current) return;
      const current = await readSession();
      if (current !== undefined && !pendingRef.current) adopt(current);
    }
    window.addEventListener("focus", recheck);
    return () => window.removeEventListener("focus", recheck);
  }, [adopt]);

  useEffect(() => {
    const controller = new AbortController();
    async function restore() {
      try {
        const current = await accountRequest("me", {
          signal: controller.signal,
        });
        if (!controller.signal.aborted) commit(current);
      } catch {
        if (!controller.signal.aborted) {
          setError("Could not check whether you are signed in. Try reloading.");
        }
      } finally {
        if (!controller.signal.aborted) setPending(false);
      }
    }
    restore();
    return () => controller.abort();
  }, []);

  function choose(next) {
    setMode(next);
    setError("");
    setNotice("");
  }

  async function submit(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    const body = {
      username: fields.get("username").trim(),
      password: fields.get("password"),
    };
    if (mode === "register") body.email = fields.get("email").trim();
    form.elements.namedItem("password").value = "";
    setError("");
    setNotice("");
    setPending(true);
    try {
      const current = await accountRequest(mode, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      commit(current);
      setMode(null);
    } catch (e) {
      setError(e.message);
    } finally {
      setPending(false);
    }
  }

  async function signOut() {
    setError("");
    setNotice("");
    setPending(true);
    try {
      // Another tab may have replaced the cookie since this page was opened.
      const current = await accountRequest("me");
      if (current) {
        await accountRequest("logout", {
          method: "POST",
          headers: { "X-CSRF-Token": current.csrf_token },
        });
      }
      commit(null);
    } catch (e) {
      setError(e.message);
    } finally {
      setPending(false);
    }
  }

  const registering = mode === "register";
  const accountPanel = (
    <section className="account-panel" aria-label="Demo account">
      <div className="account-panel-bar">
        <div role="status">
          <strong>Demo account</strong>
          <span>
            {session
              ? `Signed in as ${session.user.username} (${session.user.role}).`
              : pending && !mode
                ? "Checking sign-in..."
                : "Use a demo account with the synthetic data."}
          </span>
        </div>
        {session ? (
          <button
            className="button secondary"
            disabled={pending}
            onClick={signOut}
          >
            {pending ? "Signing out..." : "Sign out"}
          </button>
        ) : (
          <div className="account-panel-actions">
            <button
              className="button secondary"
              disabled={pending}
              aria-expanded={mode === "login"}
              aria-controls="demo-account-form"
              onClick={() => choose(mode === "login" ? null : "login")}
            >
              Sign in
            </button>
            <button
              className="button secondary"
              disabled={pending}
              aria-expanded={registering}
              aria-controls="demo-account-form"
              onClick={() => choose(registering ? null : "register")}
            >
              Create account
            </button>
          </div>
        )}
      </div>
      <div id="demo-account-form">
        {mode && (
          <form key={mode} onSubmit={submit}>
            <fieldset disabled={pending}>
              <legend>
                {registering ? "Create a researcher account" : "Sign in"}
              </legend>
              <label>
                {registering ? "Username" : "Username or email"}
                <input
                  name="username"
                  autoComplete="username"
                  required
                  maxLength={registering ? 32 : 255}
                  pattern={registering ? "[A-Za-z0-9_.\\-]{3,32}" : undefined}
                  aria-describedby={
                    registering ? "demo-username-hint" : undefined
                  }
                />
              </label>
              {registering && (
                <>
                  <small id="demo-username-hint">
                    3 to 32 letters, numbers, dots, underscores, or hyphens.
                  </small>
                  <label>
                    Email
                    <input
                      name="email"
                      type="email"
                      autoComplete="email"
                      required
                      maxLength={255}
                    />
                  </label>
                </>
              )}
              <label>
                {registering ? "Password (at least 12 characters)" : "Password"}
                <input
                  name="password"
                  type="password"
                  autoComplete={
                    registering ? "new-password" : "current-password"
                  }
                  minLength={registering ? 12 : undefined}
                  maxLength={256}
                  required
                />
              </label>
              <button className="button primary" type="submit">
                {pending
                  ? "Submitting..."
                  : registering
                    ? "Create researcher account"
                    : "Sign in to demo"}
              </button>
            </fieldset>
          </form>
        )}
      </div>
      {notice && (
        <div className="account-notice" role="status">
          {notice}
        </div>
      )}
      {error && (
        <div className="error-box" role="alert">
          {error}
        </div>
      )}
      {session?.user.role === "viewer" && (
        <p>Viewer accounts can browse the catalog and contact the curators.</p>
      )}
      {!showContact &&
        session &&
        ["researcher", "curator"].includes(session.user.role) && (
          <AccountWorkspace
            key={session.user.user_id}
            session={session}
            onCatalogChange={onCatalogChange}
            onSessionChange={adopt}
          />
        )}
    </section>
  );
  return (
    <>
      {accountPanel}
      {showContact && <ContactPage session={session} onSessionChange={adopt} />}
    </>
  );
}
