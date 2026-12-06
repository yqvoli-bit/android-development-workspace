"""Tests for the optional LAN access PIN guard."""
import os
import unittest
from unittest import mock

from fastapi import Request
from fastapi.responses import JSONResponse

from backend.app.core.lan_guard import lan_pin_guard, pin_required


def _request(host: str, path: str = "/api/agents/tools", pin: str | None = None) -> Request:
    headers = []
    if pin is not None:
        headers.append((b"x-lailu-pin", pin.encode()))
    scope = {
        "type": "http",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "server": ("0.0.0.0", 8000),
        "client": (host, 41234),
        "headers": headers,
        "app": None,
    }
    return Request(scope)


async def _ok(request):
    return JSONResponse({"ok": True})


class LanPinGuardTests(unittest.IsolatedAsyncioTestCase):
    async def test_loopback_never_needs_pin(self):
        with mock.patch.dict(os.environ, {"LAILU_ACCESS_PIN": "secret"}):
            self.assertFalse(pin_required("127.0.0.1"))
            response = await lan_pin_guard(_request("127.0.0.1"), _ok)
        self.assertEqual(response.status_code, 200)

    async def test_lan_requires_configured_pin(self):
        with mock.patch.dict(os.environ, {"LAILU_ACCESS_PIN": "secret"}):
            response = await lan_pin_guard(_request("192.168.1.7"), _ok)
        self.assertEqual(response.status_code, 401)

    async def test_lan_with_correct_pin_passes(self):
        with mock.patch.dict(os.environ, {"LAILU_ACCESS_PIN": "secret"}):
            response = await lan_pin_guard(_request("192.168.1.7", pin="secret"), _ok)
        self.assertEqual(response.status_code, 200)

    async def test_lan_with_wrong_pin_blocks(self):
        with mock.patch.dict(os.environ, {"LAILU_ACCESS_PIN": "secret"}):
            response = await lan_pin_guard(_request("192.168.1.7", pin="nope"), _ok)
        self.assertEqual(response.status_code, 401)

    async def test_unset_pin_keeps_lan_open(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(pin_required("192.168.1.7"))
            response = await lan_pin_guard(_request("192.168.1.7"), _ok)
        self.assertEqual(response.status_code, 200)

    async def test_health_is_always_exempt(self):
        with mock.patch.dict(os.environ, {"LAILU_ACCESS_PIN": "secret"}):
            response = await lan_pin_guard(_request("192.168.1.7", path="/api/health"), _ok)
        self.assertEqual(response.status_code, 200)
