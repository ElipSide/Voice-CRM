from __future__ import annotations

import base64
import hmac
import json
import time
from hashlib import sha256
from urllib.parse import quote

from starlette.datastructures import URL
from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from config import settings


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode((data + padding).encode("ascii"))


def _sign(payload: str) -> str:
    secret = settings.AUTH_SESSION_SECRET.encode("utf-8")
    return hmac.new(secret, payload.encode("utf-8"), sha256).hexdigest()


def create_session_token(login: str) -> str:
    payload = {
        "login": login,
        "iat": int(time.time()),
    }
    payload_raw = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signature = _sign(payload_raw)
    return f"{payload_raw}.{signature}"


def verify_session_token(token: str | None) -> dict | None:
    if not token or "." not in token:
        return None

    payload_raw, signature = token.rsplit(".", 1)
    expected = _sign(payload_raw)
    if not hmac.compare_digest(signature, expected):
        return None

    try:
        payload = json.loads(_b64url_decode(payload_raw).decode("utf-8"))
    except Exception:
        return None

    iat = int(payload.get("iat") or 0)
    if iat <= 0:
        return None

    if int(time.time()) - iat > settings.AUTH_SESSION_MAX_AGE_SECONDS:
        return None

    if payload.get("login") != settings.AUTH_LOGIN:
        return None

    return payload


def _safe_compare_text(left: str | None, right: str | None) -> bool:
    """Constant-time compare for UTF-8 strings, including Cyrillic passwords."""
    return hmac.compare_digest(
        str(left or "").encode("utf-8"),
        str(right or "").encode("utf-8"),
    )


def check_credentials(login: str, password: str) -> bool:
    return (
        _safe_compare_text(login, settings.AUTH_LOGIN)
        and _safe_compare_text(password, settings.AUTH_PASSWORD)
    )


def is_authenticated(request: Request) -> bool:
    token = request.cookies.get(settings.AUTH_SESSION_COOKIE)
    return verify_session_token(token) is not None


def set_auth_cookie(response, login: str):
    response.set_cookie(
        key=settings.AUTH_SESSION_COOKIE,
        value=create_session_token(login),
        max_age=settings.AUTH_SESSION_MAX_AGE_SECONDS,
        httponly=True,
        secure=settings.AUTH_COOKIE_SECURE,
        samesite="lax",
        path="/",
    )


def clear_auth_cookie(response):
    response.delete_cookie(settings.AUTH_SESSION_COOKIE, path="/")


def _strip_root_path(path: str) -> str:
    root = (settings.APP_ROOT_PATH or "").rstrip("/")
    if root and path == root:
        return "/"
    if root and path.startswith(root + "/"):
        return path[len(root):] or "/"
    return path


def _is_static(path: str) -> bool:
    return path.startswith("/static/") or path.startswith("/favicon") or path.startswith("/assets/")


def _is_public_path(path: str) -> bool:
    if path in ["/login", "/logout"]:
        return True

    if _is_static(path):
        return True

    # External voice-bot endpoints must stay open, because the dialer calls them
    # without a browser session.
    public_api_prefixes = [
        "/api/dialer/conversation-result",
        "/api/dialer/result",
        "/api/dialer/webhook",
        "/api/dialer/prompts/",
        "/api/dialer/prompt/",
    ]
    return any(path == prefix.rstrip("/") or path.startswith(prefix) for prefix in public_api_prefixes)


def _accepts_html(headers) -> bool:
    accept = headers.get("accept", "")
    return "text/html" in accept or "*/*" in accept


class AuthMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if not settings.AUTH_ENABLED or scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive=receive)
        path = _strip_root_path(scope.get("path") or "/")

        if _is_public_path(path):
            await self.app(scope, receive, send)
            return

        if is_authenticated(request):
            await self.app(scope, receive, send)
            return

        if path.startswith("/api/"):
            response = JSONResponse({"ok": False, "error": "auth_required"}, status_code=401)
        else:
            root = (settings.APP_ROOT_PATH or "").rstrip("/")
            # nginx strips /crm_call before proxying, so `path` here is the internal
            # path (e.g. "/" or "/queue"). Rebuild the PUBLIC path with the prefix,
            # otherwise the browser would redirect to "/" — the wrong upstream app.
            next_url = (root + path) if root else path
            query = scope.get("query_string", b"").decode("utf-8")
            if query:
                next_url += "?" + query
            login_path = f"{root}/login" if root else "/login"
            response = RedirectResponse(url=f"{login_path}?next={quote(next_url)}", status_code=303)

        await response(scope, receive, send)
