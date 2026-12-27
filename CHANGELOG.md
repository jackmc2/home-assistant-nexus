# Changelog

## 0.6.8 — card startup guard

- Do not attempt schedule recovery before Home Assistant has supplied the card's `hass` object; this removes the configuration error caused by calling `callService` during initial card setup.

## 0.6.7 — card recovery and solar display fallback

- Keep the last saved schedule in browser storage as a recovery fallback and automatically re-submit it if HA returns a disabled schedule after a refresh.
- Calculate the next solar transition directly from `sun.sun` in the card when the schedule sensor has no event value.

## 0.6.6 — durable schedule storage

- Persist the schedule in a dedicated Home Assistant storage record per Nexus PC, independently of transient card state and config-entry reload timing.
- Restore the stored schedule before entities and schedulers are created, including after a Home Assistant restart.

## 0.6.5 — compatible solar event attributes

- Accept `next_dawn` and `next_dusk` as fallbacks for Home Assistant sun entities that do not expose `next_rising` or `next_setting` during startup.

## 0.6.4 — persistent schedules and solar fallback

- Reload the config entry from one update listener after schedule options are saved, so card changes survive a browser refresh.
- Calculate the next solar transition from Home Assistant's configured location when `sun.sun` is temporarily unavailable.
- Show an explicit unavailable status instead of silently hiding the next-change line.

## 0.6.3 — reliable solar next-change display

- Refresh the schedule sensor when `sun.sun` changes.
- Consider both upcoming sunrise and sunset events instead of relying only on the current sun state.

## 0.6.2 — persist card schedule changes

- Schedule the config-entry reload after Home Assistant persists the new options, avoiding a reload/write race.

## 0.6.1 — reliable schedule save feedback

- Accept both stable preset IDs and displayed preset names when the card submits a schedule.
- Show the saved schedule immediately after the service succeeds, while Home Assistant reloads the integration state.

## 0.6.0 — schedule visible and configurable from the card

- Add a schedule sensor exposing the current mode, selected presets, times, and the next transition.
- Display the active schedule and next change directly on the Nexus RGB Lovelace card.
- Add a card dialog to enable, disable, or edit sunrise/sunset and fixed-time schedules without opening the integration options.
- Keep the visual editor compatible with multiple Nexus PCs and allow an optional explicit schedule sensor.

## 0.5.0 — fixed-time and solar preset schedules

- Add a schedule mode selector: disabled, sunrise/sunset, or user-entered fixed times.
- Choose independent day/night presets and fixed local start times from the Home Assistant options flow.
- Apply the selected phase at startup and reconnection, including schedules that cross midnight; manual changes remain respected between scheduled events.
- Keep existing solar options backward compatible.

## 0.4.2 — guided certificate verification

- Show the exact Windows PowerShell command directly in the certificate verification step, using the selected HTTPS port.
- Tell users to compare the locally obtained fingerprint before continuing; no README lookup is required during setup.

## 0.4.1 — config-flow compatibility fix

- Keep the Zeroconf service type annotation out of runtime imports so the setup flow remains loadable across supported Home Assistant versions.

## 0.4.0 — local discovery groundwork

- Discover Nexus services advertised as `_nexus._tcp.local.` and pre-fill the PC address and HTTPS port in the setup flow.
- Keep certificate verification and remote pairing explicit: mDNS metadata is never trusted as a certificate pin and no pairing secret is sent before the user verifies the certificate.
- Preserve the manual IP/port setup as a fallback for PCs that do not advertise mDNS.

## 0.3.1 — versioned releases and compact card

- Publish immutable GitHub releases from the manifest version once code, browser tests and Hassfest pass on `main`.
- Responsive card header uses its actual card width: stack connection status on a narrow card, keep title and PC name legible, and compact the controls and details.
- Added regression test and narrow-card preview. The initial card and preset switching have been validated on real Home Assistant hardware.

## 0.3.0 — dedicated dashboard card and brand assets

- Original transparent Nexus RGB integration icon and light/dark wordmarks, bundled in the local Home Assistant brand directory.
- Dedicated, theme-aware Lovelace card with visual editor, device-aware entity resolution, dynamic presets, connection and engine/effect/version status.
- Serve credential-free card files locally and load the card module automatically; manual dashboard resource available for deterministic loading.
- Documented real Nexus v3.1.12 preset activation from Home Assistant.
- Browser tests for card interactions, error handling, multiple PCs, and offline behavior.

## 0.2.0 — optional solar schedule

- UI options: enable/disable sunrise/sunset switching and choose any two live Nexus presets.
- Store stable preset IDs, apply the current solar phase on startup/reconnect, and respect manual choices between events.
- Keep existing pairings; the scheduler is opt-in and does not change any preset until enabled.
- Add schedule and lifecycle tests.

## 0.1.0 — initial beta

- Local HTTPS certificate pinning and remote code pairing with explicit PC approval.
- Dynamic lighting preset selection with active-ID confirmation.
- Connection, engine status, current effect, version and redacted diagnostics.
- Reauthentication workflow, English and French translations.
- HACS custom repository layout and synthetic API tests.

