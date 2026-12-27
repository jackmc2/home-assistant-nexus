"""Synthetic API tests with a local self-signed HTTPS service; no real Nexus."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import unittest

import aiohttp
from aiohttp import web

path = Path(__file__).parents[1] / "custom_components" / "nexus_rgb" / "api.py"
spec = importlib.util.spec_from_file_location("nexus_test_api", path)
api = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = api
spec.loader.exec_module(api)


class ParsingTests(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(api.normalize_host(" 127.0.0.1 "), "127.0.0.1")
        self.assertEqual(api.normalize_host("[::1]"), "::1")
        self.assertEqual(api.normalize_host("NEXUS.local"), "nexus.local")
        self.assertEqual(api.normalize_fingerprint(":".join(["AB"] * 32)), "ab" * 32)

    def test_reject_invalid_hosts(self):
        for host in ("", "https://pc", "pc/path", "user@pc", "pc:9443", "192.168.1.999", "224.0.0.1", "::", "a..b"):
            with self.subTest(host=host), self.assertRaises(ValueError):
                api.normalize_host(host)

    def test_invalid_fingerprint(self):
        with self.assertRaises(ValueError):
            api.normalize_fingerprint("abcd")

    def test_duplicate_names(self):
        pairs, active = api.parse_presets({"presets": [{"id": "1", "name": "Mode"}, {"id": "2", "name": "Mode"}], "activeId": "2"})
        self.assertEqual(active, "2")
        self.assertEqual(len({p.option for p in pairs}), 2)

    def test_unknown_active(self):
        self.assertEqual(api.parse_presets({"presets": [], "activeId": "gone"}), ((), None))

    def test_invalid_preset_records(self):
        invalid = [None, [{}], [{"id": "x", "name": ""}], [{"id": "x", "name": "A"}, {"id": "x", "name": "B"}]]
        for raw in invalid:
            with self.subTest(raw=raw), self.assertRaises(api.NexusError):
                api.parse_presets({"presets": raw})


class LocalServerTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        base = Path(cls.tmp.name)
        cls.cert, cls.key = base / "cert.pem", base / "key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj", "/CN=nexus-test", "-keyout", str(cls.key), "-out", str(cls.cert)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    async def asyncSetUp(self):
        self.active = "a"
        self.status_code = 200
        self.approved = False
        self.received = []
        self.allow_auth = True
        self.reject_activation = False
        self.session = aiohttp.ClientSession()
        self.addAsyncCleanup(self.session.close)
        app = web.Application()
        app.router.add_get("/ping", self.ping)
        app.router.add_get(api.PRESETS_PATH, self.presets)
        app.router.add_post(api.PRESETS_PATH + "/{id}/activate", self.activate)
        app.router.add_get("/lighting/status", self.lighting)
        app.router.add_post("/panel/phone/pair-code/submit", self.submit)
        app.router.add_post("/panel/phone/pair-code/confirm", self.confirm)
        app.router.add_get("/redirect", self.redirect)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        self.addAsyncCleanup(self.runner.cleanup)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(self.cert, self.key)
        site = web.TCPSite(self.runner, "127.0.0.1", 0, ssl_context=tls)
        await site.start()
        self.port = self.runner.addresses[0][1]
        self.fingerprint = await api.discover_fingerprint("127.0.0.1", self.port)
        self.client = api.NexusClient(self.session, "127.0.0.1", self.port, self.fingerprint, "synthetic-session")

    async def ping(self, request):
        self.received.append(("ping", request.headers.get("Authorization")))
        return web.json_response({"service": "nexus-service", "initialized": True, "version": "test", "machineName": "test-pc"})

    def authorized(self, request):
        self.received.append((request.path, request.headers.get("Authorization")))
        return self.allow_auth and request.headers.get("Authorization") == "Bearer synthetic-session"

    async def presets(self, request):
        if not self.authorized(request):
            return web.json_response({}, status=401)
        return web.json_response({"presets": [{"id": "a", "name": "Day"}, {"id": "b", "name": "Night"}], "activeId": self.active})

    async def activate(self, request):
        if not self.authorized(request):
            return web.json_response({}, status=401)
        if self.reject_activation:
            return web.json_response({"error": True, "msg": "Rejected"})
        self.active = request.match_info["id"]
        return web.json_response({"error": False, "msg": "Ok"})

    async def lighting(self, request):
        if not self.authorized(request):
            return web.json_response({}, status=401)
        return web.json_response({"running": True, "effect": "aurora"}, status=self.status_code)

    async def submit(self, request):
        self.received.append(("submit", request.headers.get("Authorization")))
        data = await request.json()
        if data.get("code") != "012345":
            return web.json_response({"error": "invalid-code"}, status=400)
        return web.json_response({"accepted": True, "requestId": "request", "sas": "090123"})

    async def confirm(self, request):
        self.received.append(("confirm", request.headers.get("Authorization")))
        data = await request.json()
        if data != {"requestId": "request", "approved": True}:
            return web.json_response({"status": "denied"})
        if not self.approved:
            return web.json_response({"status": "waiting-host"})
        return web.json_response({"status": "approved", "token": "synthetic-session"})

    async def redirect(self, request):
        raise web.HTTPFound(location="/ping")

    async def test_real_tls_pairing_wait_and_approve(self):
        client = api.NexusClient(self.session, "127.0.0.1", self.port, self.fingerprint)
        rid, sas = await client.submit_code("012345")
        self.assertEqual(sas, "090123")
        self.assertEqual(await client.confirm_code(rid), ("waiting-host", None))
        self.approved = True
        self.assertEqual(await client.confirm_code(rid), ("approved", "synthetic-session"))
        self.assertTrue(all(header is None for _, header in self.received))

    async def test_wrong_code(self):
        with self.assertRaises(api.NexusPairingError):
            await self.client.submit_code("654321")
        with self.assertRaises(api.NexusPairingError):
            await self.client.submit_code("12345")

    async def test_dynamic_presets_and_status(self):
        data = await self.client.get_snapshot()
        self.assertEqual(data.active_option, "Day")
        self.assertEqual(data.effect, "aurora")
        self.assertTrue(data.lighting_running)
        self.assertEqual(self.received[0], ("ping", None))
        await self.client.activate_preset("b")
        self.assertEqual((await self.client.get_snapshot()).active_option, "Night")

    async def test_rejected_activation(self):
        self.reject_activation = True
        with self.assertRaises(api.NexusError):
            await self.client.activate_preset("b")
        self.assertEqual(self.active, "a")

    async def test_wrong_pin_sends_no_http_requests(self):
        client = api.NexusClient(self.session, "127.0.0.1", self.port, "a1" * 32, "synthetic-session")
        with self.assertRaises(api.NexusCertificateError):
            await client.get_presets()
        self.assertEqual(self.received, [])

    async def test_wrong_pin_cannot_pair(self):
        client = api.NexusClient(self.session, "127.0.0.1", self.port, "a1" * 32)
        with self.assertRaises(api.NexusCertificateError):
            await client.submit_code("012345")
        self.assertEqual(self.received, [])

    async def test_no_redirects(self):
        with self.assertRaises(api.NexusHTTPError) as err:
            await self.client._request("GET", "/redirect")
        self.assertEqual(err.exception.status, 302)
        self.assertEqual(self.received, [])

    async def test_revoked_session(self):
        self.allow_auth = False
        with self.assertRaises(api.NexusAuthError):
            await self.client.get_snapshot()

    async def test_optional_status_endpoint(self):
        self.status_code = 404
        data = await self.client.get_snapshot()
        self.assertIsNone(data.effect)
        self.assertIsNone(data.lighting_running)
        self.assertEqual(data.active_option, "Day")

    async def test_disconnected_service(self):
        await self.runner.shutdown()
        await self.runner.cleanup()
        with self.assertRaises(api.NexusConnectionError):
            await self.client.get_snapshot()


if __name__ == "__main__":
    unittest.main()
