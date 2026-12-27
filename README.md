# Nexus RGB for Home Assistant

Unofficial local integration for [Nexus](https://hellonexus.com/). It controls Nexus lighting presets from Home Assistant — the opposite direction of the Home Assistant application inside Nexus. No additional Windows service, scripts, cloud account or port forwarding needed.

**Beta (0.2.0).** The initial 0.1.0 integration was installed successfully in Home Assistant with Nexus v3.1.12 and the five entities reporting state. The local API tests simulate activation and availability. Real remote activation, the new solar scheduler, and other Nexus versions/platforms still need validation.

## Features

- Lighting preset selector populated dynamically from Nexus.
- Connection binary sensor, with reconnection when Nexus comes back online.
- Lighting engine running, lighting effect and service version sensors (engine running does **not** prove that physical LEDs emit light).
- HTTPS certificate SHA-256 pin verified by the user before sending credentials, remote pairing code and on-PC approval, automatic reauthentication prompt if the session is rejected or the certificate changes.
- Optional automatic sunrise/sunset switching, with user-selected presets from Nexus, applied also at startup and reconnection.
- English and French configuration and entity names. A 30-second polling interval.

## Install in HACS

1. Open HACS → menu → Custom repositories, add `https://github.com/jackmc2/home-assistant-nexus` as **Integration**.
2. Download Nexus RGB and restart Home Assistant. For manual installation, copy only `custom_components/nexus_rgb` into your HA configuration's `custom_components` folder and restart.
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

## Day/night automation

The built-in schedule is **disabled by default**. Create and save your preferred presets in Nexus, then open **Settings → Devices & services → Nexus RGB → Configure**, enable automatic sunrise/sunset switching and choose a daylight preset and a nighttime preset from the live list. There are no hardcoded names. The integration stores the preset IDs, so renaming a preset does not break the schedule. Deleted presets are never silently replaced; select another preset in the options.

Home Assistant calculates the solar events for its configured location. The current phase is applied when the schedule is enabled, HA/integration starts, or Nexus reconnects, and at sunrise/sunset. Normal polling never continuously re-applies the presets: manual changes are respected until the next scheduled event or reconnection. The PC is not woken when it is off. Disable the option at any time, including if Nexus is offline.

Alternatively, leave the schedule disabled and build your own Home Assistant automation with `select.select_option`, the Nexus connection sensor, and your desired triggers.

## Development

```sh
python -m pip install aiohttp
python -m unittest discover -s tests -v
python -m compileall -q custom_components
```

The API uses Nexus's local `/ping`, `/panel/phone/pair-code/submit`, `/panel/phone/pair-code/confirm`, `/devices/lighting-devices/layout-presets`, its `/activate` endpoint, and `/lighting/status`. Based on the [public Nexus server API](https://github.com/hello-nexus/nexus-service), not affiliated with Nexus or Home Assistant. No Nexus code or assets are bundled. The HACS default catalog submission and Home Assistant Brands artwork are planned after real-world validation; until then install as a custom repository.

## Français

Intégration non officielle de Nexus dans Home Assistant. Ajoutez ce dépôt dans HACS comme **Intégration**, installez-le, redémarrez HA puis ajoutez « Nexus RGB » dans Appareils et services. L'appairage se fait depuis l'interface : adresse du PC, empreinte SHA-256 obtenue avec PowerShell ci-dessus, code d'appairage Nexus, puis validation du code de sécurité sur le PC. Tous les presets sont découverts automatiquement, sans script Windows. Les noms d'entités dépendent de la configuration de Home Assistant. Pour automatiser Day/Night, ouvrez **Configurer** dans l'intégration, activez la bascule lever/coucher du soleil et sélectionnez vos deux profils. Les noms sont libres. La planification est désactivée par défaut ; elle s'applique également lors d'une reconnexion du PC. Il s'agit d'une version bêta : la planification et l'activation réelle doivent encore être validées.
