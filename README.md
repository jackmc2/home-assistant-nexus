# Nexus RGB for Home Assistant

Unofficial local integration for [Nexus](https://hellonexus.com/). It controls Nexus lighting presets from Home Assistant — the opposite direction of the Home Assistant application inside Nexus. No additional Windows service, scripts, cloud account or port forwarding needed.

**Early beta (0.1.0).** Tested API: Nexus v3.1.12 on Windows (manual HTTPS pairing and preset listing). The implementation's local API tests simulate activation and availability. Full Home Assistant installation, real remote activation and other Nexus versions/platforms still need validation.

## Features

- Lighting preset selector populated dynamically from Nexus.
- Connection binary sensor, with reconnection when Nexus comes back online.
- Lighting engine running, lighting effect and service version sensors (engine running does **not** prove that physical LEDs emit light).
- HTTPS certificate SHA-256 pin verified by the user before sending credentials, remote pairing code and on-PC approval, automatic reauthentication prompt if the session is rejected or the certificate changes.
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

Nexus presets are not hardcoded. Create and save your preferred presets in Nexus, then choose them using Home Assistant's `select.select_option` action. To automate by sunlight, trigger at sunrise, sunset, and on the Nexus connection sensor changing to `on`; choose the desired preset based on `sun.sun` (`above_horizon` vs. `below_horizon`). Replace entity IDs and preset names with the actual values in your installation. This allows manual overrides until the next sunset, sunrise or reconnection. If the PC is offline, wait for reconnection rather than waking it.

## Development

```sh
python -m pip install aiohttp
python -m unittest discover -s tests -v
python -m compileall -q custom_components
```

The API uses Nexus's local `/ping`, `/panel/phone/pair-code/submit`, `/panel/phone/pair-code/confirm`, `/devices/lighting-devices/layout-presets`, its `/activate` endpoint, and `/lighting/status`. Based on the [public Nexus server API](https://github.com/hello-nexus/nexus-service), not affiliated with Nexus or Home Assistant. No Nexus code or assets are bundled. The HACS default catalog submission and Home Assistant Brands artwork are planned after real-world validation; until then install as a custom repository.

## Français

Intégration non officielle de Nexus dans Home Assistant. Ajoutez ce dépôt dans HACS comme **Intégration**, installez-le, redémarrez HA puis ajoutez « Nexus RGB » dans Appareils et services. L'appairage se fait depuis l'interface : adresse du PC, empreinte SHA-256 obtenue avec PowerShell ci-dessus, code d'appairage Nexus, puis validation du code de sécurité sur le PC. Tous les presets sont découverts automatiquement, sans script Windows. Les noms d'entités dépendent de la configuration de Home Assistant. Pour automatiser Day/Night, utilisez le sélecteur de preset, `sun.sun` et le capteur de connexion. Il s'agit d'une version bêta : l'activation réelle et l'installation HA doivent encore être validées.
