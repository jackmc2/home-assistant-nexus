"""Local Nexus HTTPS API, with an explicitly verified certificate pin."""
from __future__ import annotations

import asyncio
from collections import Counter
from dataclasses import dataclass
import hashlib
import ipaddress
import re
import ssl
from typing import Any
from urllib.parse import quote

import aiohttp

PRESETS_PATH = "/devices/lighting-devices/layout-presets"


class NexusError(Exception):
    """Nexus request or response failed."""


class NexusConnectionError(NexusError):
    """Host unavailable or request timed out."""


class NexusCertificateError(NexusError):
    """The server certificate does not match the confirmed pin."""


class NexusHTTPError(NexusError):
    """Unexpected HTTP response."""

    def __init__(self, status: int) -> None:
        self.status = status
        super().__init__(f"Nexus returned HTTP {status}")


class NexusAuthError(NexusHTTPError):
    """The paired session is no longer authorized."""


class NexusPairingError(NexusError):
    """Nexus refused the supplied pairing code."""


def normalize_host(host: str) -> str:
    """Accept only a bare IP or hostname, not a URL or credentials."""
    host = host.strip().removeprefix("[").removesuffix("]")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_unspecified or ip.is_multicast or getattr(ip, "scope_id", None):
            raise ValueError("Invalid address")
        return str(ip)
    except ValueError:
        if re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?", host) and all(
            label and len(label) <= 63 and not label.startswith("-") and not label.endswith("-")
            for label in host.split(".")
        ) and not re.fullmatch(r"[0-9.]+", host):
            return host.lower()
        raise ValueError("Invalid Nexus hostname or address") from None


def normalize_fingerprint(value: str) -> str:
    """Normalize SHA-256 hexadecimal fingerprints."""
    value = value.replace(":", "").replace("-", "").replace(" ", "").lower()
    if not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("Invalid SHA-256 fingerprint")
    return value


async def discover_fingerprint(host: str, port: int) -> str:
    """Read an unauthenticated certificate for explicit out-of-band verification.

    No code, token or API request is sent on this connection. All subsequent
    API calls use aiohttp.Fingerprint, including pairing and authentication.
    """
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    writer = None
    try:
        async with asyncio.timeout(8):
            _, writer = await asyncio.open_connection(host, port, ssl=context, server_hostname=host)
            tls = writer.get_extra_info("ssl_object")
            cert = tls.getpeercert(binary_form=True) if tls else None
            if not cert:
                raise NexusCertificateError("Nexus did not present a certificate")
            return hashlib.sha256(cert).hexdigest()
    except (OSError, TimeoutError, ssl.SSLError) as exc:
        raise NexusConnectionError("Cannot connect to Nexus HTTPS") from exc
    finally:
        if writer is not None:
            writer.close()
            try:
                async with asyncio.timeout(2):
                    await writer.wait_closed()
            except (OSError, TimeoutError):
                pass


@dataclass(frozen=True, slots=True)
class Preset:
    id: str
    name: str
    option: str


@dataclass(frozen=True, slots=True)
class NexusData:
    machine_name: str
    version: str | None
    presets: tuple[Preset, ...]
    active_id: str | None
    effect: str | None
    lighting_running: bool | None

    @property
    def active_option(self) -> str | None:
        return next((preset.option for preset in self.presets if preset.id == self.active_id), None)


def parse_presets(data: dict[str, Any]) -> tuple[tuple[Preset, ...], str | None]:
    """Map preset IDs to labels, even if the configured names are duplicated."""
    raw = data.get("presets")
    if not isinstance(raw, list):
        raise NexusError("Invalid preset list")
    rows: list[tuple[str, str]] = []
    ids: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            raise NexusError("Invalid preset record")
        ident, name = item.get("id"), item.get("name")
        if not isinstance(ident, str) or not ident or not isinstance(name, str) or not name.strip() or ident in ids:
            raise NexusError("Invalid or duplicated preset ID/name")
        ids.add(ident)
        rows.append((ident, name))
    counts = Counter(name for _, name in rows)
    used: set[str] = set()
    presets: list[Preset] = []
    for ident, name in rows:
        label = name if counts[name] == 1 else f"{name} ({ident})"
        while label in used:
            label = f"{label} ({ident})"
        used.add(label)
        presets.append(Preset(ident, name, label))
    active = data.get("activeId")
    return tuple(presets), active if isinstance(active, str) and active in ids else None


class NexusClient:
    """Use HTTPS only, with the exact user-confirmed SHA-256 certificate."""

    def __init__(self, session: aiohttp.ClientSession, host: str, port: int, fingerprint: str, token: str | None = None) -> None:
        self.session = session
        host = normalize_host(host)
        self.base = f"https://{'[' + host + ']' if ':' in host else host}:{port}"
        self.pin = aiohttp.Fingerprint(bytes.fromhex(normalize_fingerprint(fingerprint)))
        self.token = token

    async def _request(self, method: str, path: str, *, payload: dict[str, Any] | None = None, authenticated: bool = True) -> dict[str, Any]:
        headers = {"User-Agent": "Home Assistant Nexus RGB", "Accept": "application/json"}
        if authenticated:
            if not self.token:
                raise NexusAuthError(401)
            headers["Authorization"] = f"Bearer {self.token}"
        kwargs = {"json": payload} if payload is not None else {}
        try:
            async with self.session.request(
                method, self.base + path, headers=headers, ssl=self.pin,
                timeout=aiohttp.ClientTimeout(total=10), allow_redirects=False, **kwargs,
            ) as response:
                if authenticated and response.status in (401, 403):
                    raise NexusAuthError(response.status)
                if response.status >= 300:
                    raise NexusHTTPError(response.status)
                data = await response.json(content_type=None)
        except aiohttp.ServerFingerprintMismatch as exc:
            raise NexusCertificateError("Nexus certificate changed; verify it again") from exc
        except (aiohttp.ClientConnectionError, TimeoutError) as exc:
            raise NexusConnectionError("Nexus is unreachable") from exc
        except (aiohttp.ClientError, ValueError, UnicodeError) as exc:
            raise NexusError("Invalid Nexus response") from exc
        if not isinstance(data, dict):
            raise NexusError("Invalid Nexus JSON response")
        return data

    async def ping(self) -> dict[str, Any]:
        data = await self._request("GET", "/ping", authenticated=False)
        if data.get("service") != "nexus-service":
            raise NexusError("This is not a Nexus service")
        if data.get("initialized") is not True:
            raise NexusConnectionError("Nexus is starting")
        return data

    async def submit_code(self, code: str) -> tuple[str, str]:
        if not re.fullmatch(r"[0-9]{6}", code):
            raise NexusPairingError("Pairing code must contain six digits")
        try:
            data = await self._request("POST", "/panel/phone/pair-code/submit", payload={"code": code}, authenticated=False)
        except NexusHTTPError as exc:
            if exc.status in (400, 403, 429):
                raise NexusPairingError("Pairing rejected; generate a new code") from exc
            raise
        request_id, sas = data.get("requestId"), data.get("sas")
        if data.get("accepted") is not True or not isinstance(request_id, str) or not request_id or not isinstance(sas, (str, int)):
            raise NexusPairingError("Nexus rejected pairing")
        return request_id, str(sas).zfill(6)

    async def confirm_code(self, request_id: str, *, approved: bool = True) -> tuple[str, str | None]:
        data = await self._request("POST", "/panel/phone/pair-code/confirm", payload={"requestId": request_id, "approved": approved}, authenticated=False)
        status = data.get("status")
        token = data.get("token")
        if status == "approved" and isinstance(token, str) and token:
            return status, token
        if status == "waiting-host":
            return status, None
        if status in {"denied", "expired", "unknown"}:
            return status, None
        raise NexusPairingError("Unexpected pairing response")

    async def get_presets(self) -> tuple[tuple[Preset, ...], str | None]:
        return parse_presets(await self._request("GET", PRESETS_PATH))

    async def get_snapshot(self) -> NexusData:
        ping = await self.ping()
        presets, active_id = await self.get_presets()
        try:
            lighting = await self._request("GET", "/lighting/status")
        except NexusHTTPError as exc:
            # Some releases may expose preset control but not the engine status.
            if exc.status not in (403, 404, 405):
                raise
            lighting = {}
        version, name = ping.get("version"), ping.get("machineName")
        effect, running = lighting.get("effect"), lighting.get("running")
        return NexusData(
            name if isinstance(name, str) and name else "Nexus",
            version if isinstance(version, str) else None,
            presets, active_id, effect if isinstance(effect, str) else None,
            running if isinstance(running, bool) else None,
        )

    async def activate_preset(self, preset_id: str) -> None:
        data = await self._request("POST", f"{PRESETS_PATH}/{quote(preset_id, safe='')}/activate")
        if data.get("error") is not False:
            raise NexusError("Nexus rejected preset activation")
