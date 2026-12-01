import test from "node:test";
import assert from "node:assert/strict";
import {
  CSRF_DETAIL,
  isStaleSession,
  sameSession,
  sessionNotice,
} from "./session.js";

const session = (id, name, csrf = "token") => ({
  user: { user_id: id, username: name, role: "researcher" },
  csrf_token: csrf,
});

test("only a 401 or a CSRF rejection marks the session stale", () => {
  assert.equal(isStaleSession(401, undefined), true);
  assert.equal(isStaleSession(403, CSRF_DETAIL), true);
  assert.equal(
    isStaleSession(403, "This action requires the curator role"),
    false,
  );
  assert.equal(isStaleSession(422, CSRF_DETAIL), false);
  assert.equal(isStaleSession(200, undefined), false);
});

test("sessions compare by user and CSRF token", () => {
  assert.equal(sameSession(null, null), true);
  assert.equal(sameSession(session(1, "a"), null), false);
  assert.equal(sameSession(session(1, "a"), session(1, "a")), true);
  assert.equal(sameSession(session(1, "a"), session(2, "b")), false);
  assert.equal(sameSession(session(1, "a", "x"), session(1, "a", "y")), false);
});

test("notices name the new account and stay quiet for a token refresh", () => {
  assert.equal(
    sessionNotice(session(1, "alice"), session(2, "bob")),
    "You are now signed in as bob in another tab.",
  );
  assert.equal(
    sessionNotice(null, session(2, "bob")),
    "You are now signed in as bob in another tab.",
  );
  assert.equal(
    sessionNotice(session(1, "alice", "x"), session(1, "alice", "y")),
    "",
  );
  assert.match(sessionNotice(session(1, "alice"), null), /signed out/);
  assert.equal(sessionNotice(null, null), "");
});
