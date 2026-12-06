"""Optional PIN guard for LAN access.

Set LAILU_ACCESS_PIN to require an X-Lailu-Pin header on every request from a
non-loopback client. Leave it unset (the default) to keep Lailu local-only.
"""
import os
from urllib.parse import urlsplit

from fastapi import Request
from fastapi.responses import JSONResponse

LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}
EXEMPT_PATHS = {"/api/health"}


def _configured_pin() -> str:
    return os.getenv("LAILU_ACCESS_PIN", "").strip()


def _is_loopback(host: str) -> bool:
    return host in LOOPBACK_HOSTS or host.startswith("127.")


def pin_required(client_host: str) -> bool:
    """Whether a request from client_host must present the PIN."""
    if not _configured_pin():
        return False
    return not _is_loopback(client_host)


async def lan_pin_guard(request: Request, call_next):
    """Reject non-loopback requests without the configured PIN."""
    if _configured_pin():
        path = urlsplit(str(request.url)).path
        client = request.client
        host = client.host if client else ""
        if path not in EXEMPT_PATHS and pin_required(host):
            supplied = request.headers.get("x-lailu-pin", "")
            if not supplied or supplied != _configured_pin():
                return JSONResponse(
                    {"detail": "PIN required for LAN access."},
                    status_code=401,
                )
    return await call_next(request)
