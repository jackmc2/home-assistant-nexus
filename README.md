# Nexus RGB for Home Assistant

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="custom_components/nexus_rgb/brand/dark_logo.png">
  <img src="custom_components/nexus_rgb/brand/logo.png" alt="Nexus RGB" width="300">
</picture>

Unofficial local integration for [Nexus](https://hellonexus.com/). It controls Nexus lighting presets from Home Assistant — the opposite direction of the Home Assistant application inside Nexus. No additional Windows service, scripts, cloud account or port forwarding needed.

**Beta (0.6.7).** Installed successfully in Home Assistant with Nexus v3.1.12: the six entities report state, preset activation from Home Assistant has been verified on real hardware, and the dedicated dashboard card has been validated. Nexus PCs advertising `_nexus._tcp.local.` are now discovered automatically and their address/port are pre-filled during setup. Certificate verification and PC approval remain explicit; the mDNS announcement is never treated as a trust anchor. Schedule changes are stored in a dedicated persistent Home Assistant record, with a browser recovery fallback; the card displays the next solar transition using both the schedule sensor and `sun.sun`. Other Nexus versions/platforms remain unverified.

## Features

- Lighting preset selector populated dynamically from Nexus.
- Connection binary sensor, with reconnection when Nexus comes back online.
- Lighting engine running, lighting effect and service version sensors (engine running does **not** prove that physical LEDs emit light).
- HTTPS certificate SHA-256 pin verified by the user before sending credentials, remote pairing code and on-PC approval, automatic reauthentication prompt if the session is rejected or the certificate changes.
- Optional automatic sunrise/sunset switching, with user-selected presets from Nexus, applied also at startup and reconnection.
- Dedicated Lovelace card with live preset control, connection, effect, engine, version and schedule status. The schedule can be edited directly from the card; multiple PCs are supported.
- Automatic local discovery of Nexus services through mDNS, with manual IP/port setup retained as a fallback.
- Original brand artwork bundled for Home Assistant 2026.3 and newer.
- English and French configuration and entity names. A 30-second polling interval.

## Install in HACS

1. Open HACS → menu → Custom repositories, add `https://github.com/jackmc2/home-assistant-nexus` as **Integration**.
2. Download the latest versioned Nexus RGB release (if installed from `main`, choose the release tag when re-downloading), then restart Home Assistant. For manual installation, copy only `custom_components/nexus_rgb` into your HA configuration's `custom_components` folder and restart.
3. Go to Settings → Devices & services → Add integration → Nexus RGB.
4. Enter your PC's LAN IP and HTTPS port (default `9443`). Keep **Pair Remote** enabled on Nexus. Do not forward the port to the Internet.
5. Independently obtain the SHA-256 certificate fingerprint on the PC (see below). Enter that fingerprint into the HA setup form, which compares it with the certificate presented on the network.
6. In Nexus, open **Pair Remote** and generate a six-digit manual pairing code. Enter it in HA, compare the verification code displayed in HA with the one in Nexus, then approve on the PC and confirm in HA.
7. Rename the newly paired remote device in Nexus if desired. Disable its power and screen-capture permissions; they are not needed. Revoke the temporary test session from Nexus if no longer used.

The paired Nexus session token is stored locally in the HA config entry. Do not publish `.storage/core.config_entries`, backups, or pairing codes. Diagnostics omit the token, fingerprint, IP and preset names. No credentials are sent until the HTTPS pin is verified, and redirects are disabled. Pairing may expire after inactivity (current Nexus source: 30 days for HTTPS); use HA's reauthentication prompt to pair again. Certificate replacements require independent fingerprint verification again. If the PC is stopped when HA starts, HA retries the integration setup until it becomes reachable.

### Obtain the trusted fingerprint (Windows PowerShell)

Execute **on the PC where Nexus runs**, using its loopback endpoint. Modify 9443 if necessary. This reads the certificate only — no token, pairing code, or API command is sent.

```powershell
$tcp = [Net.Sockets.TcpClient]::new("127.0.0.1",9443)
$tls = [Net.Security.SslStream]::new($tcp.GetStream(),$false,({$true}))
$tls.AuthenticateAsClient("localhost")
$sha = [Security.Cryptography.SHA256]::Create()
[BitConverter]::ToString($sha.ComputeHash($tls.RemoteCertificate.GetRawCertData())).Replace("-","")
$sha.Dispose()
$tls.Dispose()
$tcp.Dispose()
```

Compare the result with what HA displays rather than blindly trusting the remote fingerprint. The integration uses that pin on every API request.

When a PC advertises Nexus on the local network, Home Assistant offers it as a discovered integration and pre-fills the address and port. The discovered TXT fingerprint is informational only: setup still reads the certificate presented over HTTPS and requires an independently obtained fingerprint before pairing.

## Nexus RGB dashboard card

<img src="docs/card-preview.png" alt="Nexus RGB dashboard card preview in French using synthetic demo data" width="360">

After updating the integration, restart Home Assistant and reload the browser. Edit a dashboard → Add card → search for **Nexus RGB**. Select the Nexus preset entity for the PC you want to control. If only one Nexus PC is configured, the card can identify it automatically; if you have several, explicitly choose the correct PC. The related sensors are found by device registry, with optional manual selectors in the visual card editor.

The card is loaded automatically by the integration. For dashboards that need deterministic loading, or if the card is not found after refreshing, add this URL in Settings → Dashboards → Resources as a **JavaScript module** (one-time, then reload the browser):

```text
/nexus_rgb/nexus-rgb-card.js
```

A minimal YAML card configuration (replace the example entity ID with yours):

```yaml
type: custom:nexus-rgb-card
preset_entity: select.example_pc_lighting_preset
show_details: true
```

Optional keys: `title`, `connection_entity`, `effect_entity`, `engine_entity`, `version_entity`, `schedule_entity`. The card displays the schedule mode, selected day/night presets, and the next transition. Use **Configurer** on the card to switch between disabled, sunrise/sunset, and fixed-time schedules; the dialog validates the selected live presets and writes only the integration options. Theme-aware and available in English and French.

## Day/night automation

The built-in schedule is **disabled by default**. Create and save your preferred presets in Nexus, then open **Settings → Devices & services → Nexus RGB → Configure**. Choose one of three modes: disabled, sunrise/sunset, or fixed times. For either automatic mode, select a daylight preset and a nighttime preset from the live list. Fixed-time mode also asks for the local start time for day and night, including schedules that cross midnight. There are no hardcoded names. The integration stores preset IDs, so renaming a preset does not break the schedule. Deleted presets are never silently replaced; select another preset in the options.

Home Assistant calculates the solar events for its configured location. The current phase is applied when the schedule is enabled, HA/integration starts, or Nexus reconnects, and at sunrise/sunset. Normal polling never continuously re-applies the presets: manual changes are respected until the next scheduled event or reconnection. The PC is not woken when it is off. Disable the option at any time, including if Nexus is offline.

The schedule sensor is named **Preset schedule** (or **Planification des presets** in French). Its attributes include `mode`, `day_preset`, `night_preset`, `day_time`, `night_time`, `next_change`, and `next_change_preset`, which can also be used in other dashboard cards or automations. Alternatively, leave the schedule disabled and build your own Home Assistant automation with `select.select_option`, the Nexus connection sensor, and your desired triggers.

## Release process

Versions are declared in `manifest.json` and documented in `CHANGELOG.md`. After tests, the browser checks and Hassfest pass on `main`, the validation workflow publishes an immutable GitHub release/tag `vX.Y.Z` for that commit (skips existing releases). The project is still pre-1.0 beta; these versioned releases allow the Marketplace to show version numbers instead of commit hashes. The separate HACS catalog checks remain required before submitting to the default catalog.

## Development

```sh
python -m pip install aiohttp
python -m unittest discover -s tests -v
python -m compileall -q custom_components
node --check custom_components/nexus_rgb/www/nexus-rgb-card.js
# Browser tests (optional): npm install --no-save playwright && npx playwright install chromium
node tests/test_card.cjs
```

The API uses Nexus's local `/ping`, `/panel/phone/pair-code/submit`, `/panel/phone/pair-code/confirm`, `/devices/lighting-devices/layout-presets`, its `/activate` endpoint, and `/lighting/status`. Based on the [public Nexus server API](https://github.com/hello-nexus/nexus-service), not affiliated with Nexus or Home Assistant. No Nexus code or assets are bundled. Original integration artwork is included under `custom_components/nexus_rgb/brand/` for HA 2026.3+; the marketplace catalog listing and simplified discovery/pairing are planned after beta validation. Until then install as a custom repository.

## Français

Intégration non officielle de Nexus dans Home Assistant. Ajoutez ce dépôt dans HACS comme **Intégration**, installez-le, redémarrez HA puis ajoutez « Nexus RGB » dans Appareils et services. Si Nexus annonce le service mDNS `_nexus._tcp.local.`, Home Assistant propose directement le PC et préremplit son adresse et son port ; la configuration manuelle reste disponible. L'appairage se fait depuis l'interface : empreinte SHA-256 obtenue avec PowerShell ci-dessus, code d'appairage Nexus, puis validation du code de sécurité sur le PC. Tous les presets sont découverts automatiquement, sans script Windows. Les noms d'entités dépendent de la configuration de Home Assistant. Pour automatiser Day/Night, ouvrez **Configurer** dans l'intégration, activez la bascule lever/coucher du soleil et sélectionnez vos deux profils. Les noms sont libres. La planification est désactivée par défaut ; elle s'applique également lors d'une reconnexion du PC. L'activation des presets depuis Home Assistant a été validée sur Nexus v3.1.12. La carte et la planification doivent encore être testées en conditions réelles. Après mise à jour et redémarrage, ajoutez la carte **Nexus RGB** depuis l'éditeur de tableau de bord. Au besoin, ajoutez `/nexus_rgb/nexus-rgb-card.js` comme ressource JavaScript. La découverte automatique et l'appairage simplifié sont suivis dans l'issue #1.

The schedule recovery fallback is scoped to the configured Nexus card entity.\n