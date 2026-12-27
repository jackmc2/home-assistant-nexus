"""Configure Nexus using its interactive remote pairing flow."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers import selector

from .api import (
    NexusCertificateError,
    NexusClient,
    NexusConnectionError,
    NexusError,
    NexusPairingError,
    discover_fingerprint,
    normalize_fingerprint,
    normalize_host,
)
from .const import (
    CONF_DAY_PRESET, CONF_FINGERPRINT, CONF_MACHINE_NAME, CONF_NIGHT_PRESET,
    CONF_SOLAR_ENABLED, CONF_TOKEN, DEFAULT_PORT, DOMAIN,
)

if TYPE_CHECKING:
    from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo


class NexusConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Set up a locally paired Nexus RGB service."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry):
        return NexusOptionsFlow()

    def __init__(self) -> None:
        self._host = ""
        self._port = DEFAULT_PORT
        self._fingerprint = ""
        self._machine_name = "Nexus"
        self._request_id = ""
        self._sas = ""
        self._reauth_entry: config_entries.ConfigEntry | None = None
        self._discovered_name = ""

    def _client(self, token: str | None = None) -> NexusClient:
        return NexusClient(async_get_clientsession(self.hass), self._host, self._port, self._fingerprint, token)

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        """Enter the HTTPS address."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                self._host = normalize_host(user_input[CONF_HOST])
                self._port = int(user_input[CONF_PORT])
                if not 1 <= self._port <= 65535:
                    raise ValueError("Invalid port")
                if self._reauth_entry is None and self.unique_id is None:
                    await self.async_set_unique_id(f"{self._host}:{self._port}")
                    self._abort_if_unique_id_configured()
                return await self.async_step_certificate()
            except (TypeError, ValueError):
                errors["base"] = "invalid_host"
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required(CONF_HOST, default=self._host): str,
                vol.Required(CONF_PORT, default=self._port): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
            }),
            errors=errors,
        )

    async def async_step_zeroconf(self, discovery_info: ZeroconfServiceInfo):
        """Handle a Nexus service announced on the local network.

        mDNS is used only to discover and pre-fill the address. The TXT
        fingerprint is deliberately not trusted: the certificate step still
        requires an independently verified certificate fingerprint before any
        pairing code or credential is sent.
        """
        host = discovery_info.host
        if not host and discovery_info.addresses:
            host = discovery_info.addresses[0]
        try:
            self._host = normalize_host(host)
            self._port = int(discovery_info.port or DEFAULT_PORT)
            if not 1 <= self._port <= 65535:
                raise ValueError("Invalid port")
        except (TypeError, ValueError):
            return self.async_abort(reason="invalid_discovery")

        properties = discovery_info.properties or {}
        advertised_name = properties.get(b"name") or properties.get("name")
        if isinstance(advertised_name, bytes):
            advertised_name = advertised_name.decode("utf-8", "replace")
        self._discovered_name = str(advertised_name or discovery_info.name or "Nexus").removesuffix("._nexus._tcp.local.")
        await self.async_set_unique_id(f"{self._host}:{self._port}")
        self._abort_if_unique_id_configured()
        return await self.async_step_user()

    async def async_step_certificate(self, user_input: dict[str, Any] | None = None):
        """Compare a trusted local fingerprint before sending secrets."""
        errors: dict[str, str] = {}
        if not self._fingerprint:
            try:
                self._fingerprint = await discover_fingerprint(self._host, self._port)
            except NexusError:
                return self.async_abort(reason="cannot_connect")
        if user_input is not None:
            try:
                verified = normalize_fingerprint(user_input[CONF_FINGERPRINT])
                if verified != self._fingerprint:
                    errors[CONF_FINGERPRINT] = "fingerprint_mismatch"
                else:
                    ping = await self._client().ping()
                    self._machine_name = str(ping.get("machineName") or "Nexus")
                    return await self.async_step_pair()
            except ValueError:
                errors[CONF_FINGERPRINT] = "fingerprint_mismatch"
            except NexusCertificateError:
                return self.async_abort(reason="certificate_changed")
            except NexusError:
                errors["base"] = "cannot_connect"
        return self.async_show_form(
            step_id="certificate",
            description_placeholders={
                "fingerprint": self._fingerprint.upper(),
                "command": (
                    "$tcp = [Net.Sockets.TcpClient]::new(\"127.0.0.1\","
                    f"{self._port})\n"
                    "$tls = [Net.Security.SslStream]::new($tcp.GetStream(),$false,({$true}))\n"
                    "$tls.AuthenticateAsClient(\"localhost\")\n"
                    "$sha = [Security.Cryptography.SHA256]::Create()\n"
                    "[BitConverter]::ToString($sha.ComputeHash($tls.RemoteCertificate.GetRawCertData())).Replace(\"-\",\"\")\n"
                    "$sha.Dispose(); $tls.Dispose(); $tcp.Dispose()"
                ),
            },
            data_schema=vol.Schema({vol.Required(CONF_FINGERPRINT): str}),
            errors=errors,
        )

    async def async_step_pair(self, user_input: dict[str, Any] | None = None):
        """Submit a code generated in Nexus on the PC."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                self._request_id, self._sas = await self._client().submit_code(user_input["code"])
                return await self.async_step_approve()
            except NexusPairingError:
                errors["base"] = "invalid_code"
            except NexusCertificateError:
                return self.async_abort(reason="certificate_changed")
            except NexusError:
                errors["base"] = "cannot_connect"
        return self.async_show_form(
            step_id="pair",
            data_schema=vol.Schema({vol.Required("code"): selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD))}),
            errors=errors,
        )

    async def async_step_approve(self, user_input: dict[str, Any] | None = None):
        """Ask the user to compare the SAS and approve on the PC."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if not user_input["confirmed"]:
                errors["base"] = "not_confirmed"
            else:
                try:
                    status, token = await self._client().confirm_code(self._request_id)
                    if status == "waiting-host":
                        errors["base"] = "waiting_host"
                    elif status != "approved" or not token:
                        return self.async_abort(reason="pairing_expired")
                    else:
                        await self._client(token).get_presets()
                        entry_data = {
                            CONF_HOST: self._host, CONF_PORT: self._port,
                            CONF_FINGERPRINT: self._fingerprint, CONF_TOKEN: token,
                            CONF_MACHINE_NAME: self._machine_name,
                        }
                        if self._reauth_entry is not None:
                            return self.async_update_reload_and_abort(self._reauth_entry, data_updates=entry_data)
                        return self.async_create_entry(title=self._machine_name, data=entry_data)
                except NexusCertificateError:
                    return self.async_abort(reason="certificate_changed")
                except NexusError:
                    # Confirm is single-use; do not loop an already consumed request.
                    return self.async_abort(reason="pairing_failed")
        return self.async_show_form(
            step_id="approve",
            description_placeholders={"sas": self._sas},
            data_schema=vol.Schema({vol.Required("confirmed", default=False): bool}),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: dict[str, Any]):
        """Re-pair expired or revoked sessions, verifying the certificate again."""
        self._reauth_entry = self._get_reauth_entry()
        self._host = entry_data[CONF_HOST]
        self._port = entry_data[CONF_PORT]
        self._fingerprint = ""
        return await self.async_step_certificate()


class NexusOptionsFlow(config_entries.OptionsFlowWithReload):
    """Allow users to opt in and choose their own day/night presets."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        """Enable or disable the optional scheduler, even if the PC is offline."""
        options = self.config_entry.options
        if user_input is not None:
            if not user_input[CONF_SOLAR_ENABLED]:
                return self.async_create_entry(
                    title="", data={**options, CONF_SOLAR_ENABLED: False}
                )
            return await self.async_step_solar_profiles()
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({
                vol.Required(CONF_SOLAR_ENABLED, default=options.get(CONF_SOLAR_ENABLED, False)): bool,
            }),
        )

    async def async_step_solar_profiles(self, user_input: dict[str, Any] | None = None):
        """Retrieve live presets, display labels, persist stable IDs."""
        entry = self.config_entry
        client = NexusClient(
            async_get_clientsession(self.hass), entry.data[CONF_HOST], entry.data[CONF_PORT],
            entry.data[CONF_FINGERPRINT], entry.data[CONF_TOKEN],
        )
        try:
            presets, _ = await client.get_presets()
        except NexusError:
            return self.async_abort(reason="cannot_connect")
        if not presets:
            return self.async_abort(reason="no_presets")
        ids = {preset.id for preset in presets}
        errors: dict[str, str] = {}
        if user_input is not None:
            for key in (CONF_DAY_PRESET, CONF_NIGHT_PRESET):
                if user_input.get(key) not in ids:
                    errors[key] = "preset_missing"
            if not errors:
                return self.async_create_entry(title="", data={
                    **entry.options,
                    CONF_SOLAR_ENABLED: True,
                    CONF_DAY_PRESET: user_input[CONF_DAY_PRESET],
                    CONF_NIGHT_PRESET: user_input[CONF_NIGHT_PRESET],
                })
        choices = [selector.SelectOptionDict(value=pr.id, label=pr.option) for pr in presets]
        dropdown = selector.SelectSelector(selector.SelectSelectorConfig(
            options=choices, mode=selector.SelectSelectorMode.DROPDOWN,
            multiple=False, custom_value=False,
        ))
        schema = {}
        for key in (CONF_DAY_PRESET, CONF_NIGHT_PRESET):
            selected = (user_input or {}).get(key, entry.options.get(key))
            schema[vol.Required(key, **({"default": selected} if selected in ids else {}))] = dropdown
        return self.async_show_form(step_id="solar_profiles", data_schema=vol.Schema(schema), errors=errors)
