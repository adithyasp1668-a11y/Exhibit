# Exhibit API 1.0 browser sessions

Use the same-origin proxy for both /api/v1 and /api. Forward Cookie, Set-Cookie,
Origin and X-CSRF-Token. Set FRONTEND_ORIGIN to the browser origin, including
the scheme and port. HTTPS deployments use Secure cookies. The local HTTP
exception covers localhost:3000 and 127.0.0.1:3000.

- POST /api/v1/session accepts JSON with username and password. Use the name
  and token from EXHIBIT_REVIEWERS. A successful login replaces the previous
  session and sets the HttpOnly, SameSite=Strict exhibit_session cookie.
- GET /api/v1/session returns the current actor_id, roles and csrf_token.
  Use it after a page refresh. Both responses use Cache-Control: no-store.
- Send X-CSRF-Token with the current token on every authenticated write,
  including DELETE /api/v1/session. Logout revokes the session and returns 204.
  A missing or expired session returns 401. A failed CSRF or scope check returns 403.

Sessions expire eight hours after login. Restarting the single API process
or removing the credential invalidates the session. Keep the CSRF token in
memory and retrieve it again after refresh.

EXHIBIT_ROLES accepts comma-separated actor:role pairs. Repeat an actor to
grant multiple roles. All roles allow ordinary reads. Review requires reviewer,
other user writes require operator and lab routes require lab_operator.
With no role mapping, existing credentials receive viewer, reviewer and
operator. When a mapping is present, unmapped users are denied.

Existing bearer clients use the same role checks. A session cookie takes
precedence over Authorization. Checkout intake uses its independent EVENT_TOKEN.
Both Alertmanager routes require a distinct ALERTMANAGER_TOKEN of at least 32 characters.
