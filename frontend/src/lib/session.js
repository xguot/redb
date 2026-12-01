export const CSRF_DETAIL = "Missing or invalid CSRF token";

// A 401, or the server rejecting the CSRF token, means this tab's idea of the
// signed-in account no longer matches the session cookie.
export function isStaleSession(status, detail) {
  return status === 401 || (status === 403 && detail === CSRF_DETAIL);
}

export function sameSession(a, b) {
  if (!a || !b) return a === b;
  return a.user.user_id === b.user.user_id && a.csrf_token === b.csrf_token;
}

// Reads the current session cookie: the session, null when signed out, or
// undefined when the server could not be asked (the caller keeps what it has).
export async function readSession(signal) {
  try {
    const response = await fetch("/api/auth/me", {
      credentials: "same-origin",
      signal,
    });
    if (response.status === 401) return null;
    if (!response.ok) return undefined;
    const body = await response.json();
    return body?.user && body.csrf_token ? body : undefined;
  } catch {
    return undefined;
  }
}

export function sessionNotice(previous, next) {
  if (!next) {
    return previous
      ? "You are signed out. Your session ended or was closed in another tab."
      : "";
  }
  if (previous?.user.user_id === next.user.user_id) return "";
  return `You are now signed in as ${next.user.username} in another tab.`;
}
