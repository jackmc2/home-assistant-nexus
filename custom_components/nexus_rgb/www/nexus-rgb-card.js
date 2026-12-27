/* Nexus RGB — dependency-free Lovelace card for the local integration. */
(() => {
  'use strict';
  const TYPE = 'nexus-rgb-card';
  const EDITOR = 'nexus-rgb-card-editor';
  const VERSION = '0.3.1';
  const STRINGS = {
    en: { title: 'Nexus RGB', connected: 'Online', offline: 'Offline', unknown: 'Unavailable', active: 'Active preset', presets: 'Lighting presets', effect: 'Effect', engine: 'Lighting engine', version: 'Version', running: 'Running', stopped: 'Stopped', select: 'Choose a Nexus preset entity', noPresets: 'No presets available', pending: 'Applying…', error: 'Preset could not be applied.', name: 'Card title', presetEntity: 'Nexus preset entity', connectionEntity: 'Connection sensor (optional)', effectEntity: 'Effect sensor (optional)', engineEntity: 'Engine sensor (optional)', versionEntity: 'Version sensor (optional)', showDetails: 'Show effect, engine and version', description: 'Select and monitor your Nexus lighting presets.' },
    fr: { title: 'Nexus RGB', connected: 'Connecté', offline: 'Hors ligne', unknown: 'Indisponible', active: 'Preset actif', presets: 'Presets d’éclairage', effect: 'Effet', engine: 'Moteur RGB', version: 'Version', running: 'Actif', stopped: 'Arrêté', select: 'Choisis une entité de preset Nexus', noPresets: 'Aucun preset disponible', pending: 'Application…', error: 'Le preset n’a pas pu être appliqué.', name: 'Titre de la carte', presetEntity: 'Entité preset Nexus', connectionEntity: 'Capteur de connexion (facultatif)', effectEntity: 'Capteur de l’effet (facultatif)', engineEntity: 'Capteur du moteur (facultatif)', versionEntity: 'Capteur de version (facultatif)', showDetails: 'Afficher effet, moteur et version', description: 'Piloter et surveiller les presets d’éclairage Nexus.' },
  };
  const t = (hass) => STRINGS[String(hass?.locale?.language || hass?.language || 'en').split('-')[0]] || STRINGS.en;
  const registry = (hass) => Object.values(hass?.entities || {});
  const presetEntities = (hass) => registry(hass).filter((e) => e?.platform === 'nexus_rgb' && e?.entity_id?.startsWith('select.') && (!e.translation_key || e.translation_key === 'preset'));
  const isStateAvailable = (state) => Boolean(state && !['unknown', 'unavailable'].includes(state.state));
  const knownValue = (state) => isStateAvailable(state) ? state.state : null;

  function resolveEntities(hass, config) {
    const candidates = presetEntities(hass);
    // Never silently select another PC when the configured entity is missing.
    const preset = config.preset_entity || (candidates.length === 1 ? candidates[0].entity_id : undefined);
    const owner = registry(hass).find((e) => e.entity_id === preset);
    const ids = { preset };
    for (const [field, key] of Object.entries({ connection: 'connection', effect: 'effect', engine: 'lighting_running', version: 'version' })) {
      ids[field] = config[`${field}_entity`] || (owner?.device_id ? registry(hass).find((e) => e.platform === 'nexus_rgb' && e.device_id === owner.device_id && e.translation_key === key)?.entity_id : undefined);
    }
    return ids;
  }

  function model(hass, config) {
    const ids = resolveEntities(hass, config);
    const get = (key) => hass?.states?.[ids[key]];
    const preset = get('preset');
    const device = hass?.devices?.[registry(hass).find((e) => e.entity_id === ids.preset)?.device_id];
    const deviceName = device?.name_by_user || device?.name || '';
    const connection = knownValue(get('connection'));
    const status = connection === 'on' ? 'online' : connection === 'off' ? 'offline' : isStateAvailable(preset) ? 'online' : 'unknown';
    return {
      ids, status, active: status === 'online' ? knownValue(preset) : null, options: Array.isArray(preset?.attributes?.options) ? [...new Set(preset.attributes.options.filter((v) => typeof v === 'string'))] : [],
      effect: status === 'online' ? knownValue(get('effect')) : null, engine: status === 'online' ? knownValue(get('engine')) : null, version: status === 'online' ? knownValue(get('version')) : null,
      enabled: status === 'online' && isStateAvailable(preset) && Boolean(ids.preset?.startsWith('select.')),
      title: (typeof config.title === 'string' && config.title.trim()) || t(hass).title, deviceName,
      details: config.show_details !== false,
    };
  }

  class NexusRGBCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: 'open' });
      this._config = {};
      this._pending = false;
      this._error = false;
      this._last = '';
      this.shadowRoot.innerHTML = `<style>
      :host{display:block;color:var(--primary-text-color,#edf4fa);font-family:var(--paper-font-body1_-_font-family,system-ui,sans-serif);--nexus-accent:var(--primary-color,#47cbe3)}
      ha-card{display:block;box-sizing:border-box;overflow:hidden;container-type:inline-size;padding:18px;background:var(--ha-card-background,var(--card-background-color,#212b3b));border-radius:var(--ha-card-border-radius,16px)}
      .header{display:flex;align-items:center;gap:12px;min-width:0;margin-bottom:16px}.logo{width:42px;height:42px;object-fit:contain;flex:0 0 42px}.headings{flex:1;min-width:0}.device-name{font-size:11px;color:var(--secondary-text-color,#99aab9);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:3px}.title{font-size:17px;font-weight:650;line-height:1.2;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:1;margin:0}.status{border:1px solid currentColor;border-radius:20px;padding:4px 8px;display:inline-flex;align-items:center;gap:5px;font-size:11px;font-weight:650;white-space:nowrap}.status::before{content:'';width:7px;height:7px;border-radius:50%;background:currentColor}.online{color:var(--success-color,#45c78a)}.offline{color:var(--error-color,#ed7377)}.unknown{color:var(--secondary-text-color,#9ba9b7)}
      .current{border:1px solid var(--divider-color,#36465d);border-radius:12px;padding:12px 14px;min-width:0;display:grid;grid-template-columns:4px 1fr;gap:12px;align-items:center;background:var(--secondary-background-color,rgba(127,149,174,.08))}.rail{width:4px;align-self:stretch;border-radius:6px;background:linear-gradient(180deg,#43d7e8 0%,#aa8df7 52%,#ff726e 100%)}.overline{font-size:11px;color:var(--secondary-text-color,#99aab9);font-weight:550;letter-spacing:.045em}.active{font-size:27px;font-weight:700;line-height:1.15;overflow-wrap:anywhere;margin-top:3px}.active.muted{font-size:17px;color:var(--secondary-text-color,#99aab9)}
      .controls{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,108px),1fr));gap:7px;margin:12px 0 0}.preset{font:inherit;font-size:13px;font-weight:600;line-height:1.3;min-height:43px;max-width:100%;border:1px solid var(--divider-color,#405168);background:transparent;color:inherit;padding:8px 11px;border-radius:9px;overflow-wrap:anywhere;cursor:pointer;transition:background .15s,border-color .15s}.preset[aria-pressed=true]{border-color:var(--nexus-accent);background:color-mix(in srgb,var(--nexus-accent) 15%,transparent);color:var(--primary-text-color,#edf4fa)}.preset:focus-visible,select:focus-visible{outline:2px solid var(--nexus-accent);outline-offset:2px}.preset:not(:disabled):hover{background:color-mix(in srgb,var(--nexus-accent) 10%,transparent)}.preset:disabled{opacity:.55;cursor:default}.preset[aria-pressed=true]:disabled{opacity:1}select{grid-column:1/-1;width:100%;font:inherit;min-height:44px;background:var(--card-background-color,#212b3b);color:inherit;border:1px solid var(--divider-color,#405168);padding:6px 12px;border-radius:9px;box-sizing:border-box}
      .detail-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,90px),1fr));gap:8px;padding-top:12px;margin-top:14px;border-top:1px solid var(--divider-color,#405168)}.detail{min-width:0}.detail span{display:block;font-size:11px;color:var(--secondary-text-color,#99aab9);line-height:1.3}.detail strong{display:block;font-size:13px;font-weight:600;line-height:1.35;overflow-wrap:anywhere;margin-top:4px}.detail strong.running{color:var(--success-color,#45c78a)}.message{font-size:12px;color:var(--secondary-text-color,#99aab9);margin:10px 0 0}.message.error{color:var(--error-color,#ed7377)}[hidden]{display:none!important}
      @container (max-width: 275px){.header{display:grid;grid-template-columns:36px minmax(0,1fr);grid-template-areas:"logo headings" "status status";gap:7px 10px;margin-bottom:12px}.logo{grid-area:logo;width:36px;height:36px}.headings{grid-area:headings}.title{font-size:16px;white-space:normal;overflow-wrap:anywhere}.device-name{white-space:normal;overflow-wrap:anywhere}.status{grid-area:status;justify-self:start}.controls{grid-template-columns:repeat(2,minmax(0,1fr))}.detail-grid{grid-template-columns:1fr;gap:8px}.detail{display:flex;justify-content:space-between;align-items:baseline;gap:10px}.detail strong{margin:0;text-align:right}.active{font-size:24px}}
      @container (max-width: 145px){.controls{grid-template-columns:1fr}.detail{display:block}.detail strong{text-align:left;margin-top:3px}}
      </style><ha-card><div class="header"><img class="logo" alt="" src="/nexus_rgb/icon.png?v=${VERSION}"><div class="headings"><h2 class="title"></h2><div class="device-name" hidden></div></div><span class="status unknown" role="status"></span></div><div class="current"><div class="rail"></div><div><div class="overline"></div><div class="active"></div></div></div><div class="controls" role="group"></div><div class="message" role="status" aria-live="polite" hidden></div><div class="detail-grid"></div></ha-card>`;
    }
    static getConfigElement() { return document.createElement(EDITOR); }
    static getStubConfig(hass) {
      const entries = presetEntities(hass);
      return { type: `custom:${TYPE}`, ...(entries.length === 1 ? { preset_entity: entries[0].entity_id } : {}), show_details: true };
    }
    setConfig(config) {
      if (!config || typeof config !== 'object') throw new Error('Invalid Nexus RGB card configuration');
      this._config = { ...config };
      this._error = false;
      this._last = '';
      this._render();
    }
    set hass(value) { this._hass = value; this._render(); }
    getCardSize() { return this._config.show_details === false ? 3 : 4; }
    getGridOptions() { return { columns: 12, min_columns: 6, rows: 'auto' }; }
    _render() {
      const hass = this._hass;
      const strings = t(hass);
      const m = model(hass, this._config);
      const signature = JSON.stringify([m, strings.title, this._pending, this._error]);
      if (signature === this._last) return;
      this._last = signature;
      const $ = (sel) => this.shadowRoot.querySelector(sel);
      $('.title').textContent = m.title;
      const deviceName = $('.device-name'); deviceName.textContent = m.deviceName; deviceName.hidden = !m.deviceName || m.deviceName === m.title;
      const status = $('.status');
      status.className = `status ${m.status}`;
      status.textContent = m.status === 'online' ? strings.connected : m.status === 'offline' ? strings.offline : strings.unknown;
      $('.overline').textContent = strings.active;
      $('.active').textContent = m.active || '—';
      $('.active').classList.toggle('muted', !m.active);
      const controls = $('.controls');
      controls.setAttribute('aria-label', strings.presets);
      controls.replaceChildren();
      const disabled = !m.enabled || this._pending;
      if (m.options.length > 6) {
        const select = document.createElement('select');
        select.setAttribute('aria-label', strings.presets);
        if (!m.options.includes(m.active)) { const placeholder = document.createElement('option'); placeholder.value = ''; placeholder.textContent = '—'; placeholder.disabled = true; placeholder.selected = true; select.append(placeholder); }
        for (const option of m.options) { const opt = document.createElement('option'); opt.value = option; opt.textContent = option; opt.selected = option === m.active; select.append(opt); }
        select.disabled = disabled;
        select.addEventListener('change', () => this._choose(m.ids.preset, select.value));
        controls.append(select);
      } else {
        for (const option of m.options) {
          const button = document.createElement('button');
          button.type = 'button'; button.className = 'preset'; button.textContent = option;
          button.setAttribute('aria-pressed', String(m.active === option));
          button.disabled = disabled || m.active === option;
          button.addEventListener('click', () => this._choose(m.ids.preset, option));
          controls.append(button);
        }
      }
      const notice = $('.message');
      const message = this._error ? strings.error : this._pending ? strings.pending : !m.ids.preset ? strings.select : !m.options.length ? strings.noPresets : '';
      notice.hidden = !message; notice.textContent = message; notice.classList.toggle('error', this._error);
      const details = $('.detail-grid'); details.replaceChildren();
      if (m.details) {
        for (const [label, value, running] of [[strings.effect, m.effect, false], [strings.engine, m.engine === 'on' ? strings.running : m.engine === 'off' ? strings.stopped : null, m.engine === 'on'], [strings.version, m.version, false]]) {
          const item = document.createElement('div'); item.className = 'detail';
          const name = document.createElement('span'); name.textContent = label;
          const val = document.createElement('strong'); val.textContent = value || '—'; if (running) val.className = 'running';
          item.append(name, val); details.append(item);
        }
      }
      details.hidden = !m.details;
    }
    async _choose(entityId, option) {
      const current = model(this._hass, this._config);
      if (this._pending || !current.enabled || current.ids.preset !== entityId || !current.options.includes(option) || current.active === option) return;
      this._pending = true; this._error = false; this._render();
      try {
        await this._hass.callService('select', 'select_option', { entity_id: entityId, option });
      } catch (_) {
        this._error = true;
      } finally {
        this._pending = false; this._render();
      }
    }
  }

  class NexusRGBCardEditor extends HTMLElement {
    constructor() {
      super();
      this._config = {};
      this.attachShadow({ mode: 'open' });
      this._form = document.createElement('ha-form');
      this.shadowRoot.append(this._form);
      this._form.addEventListener('value-changed', (event) => {
        const config = { ...this._config, ...event.detail.value, type: `custom:${TYPE}` };
        for (const key of ['title','preset_entity','connection_entity','effect_entity','engine_entity','version_entity']) if (!config[key]) delete config[key];
        this._config = config;
        this.dispatchEvent(new CustomEvent('config-changed', { detail: { config }, bubbles: true, composed: true }));
      });
    }
    set hass(value) { this._hass = value; this._form.hass = value; this._update(); }
    setConfig(config) { this._config = { ...config }; this._update(true); }
    _update(force = false) {
      const strings = t(this._hass);
      if (!force && this._strings === strings) return;
      this._strings = strings;
      const labels = { title: strings.name, preset_entity: strings.presetEntity, connection_entity: strings.connectionEntity, effect_entity: strings.effectEntity, engine_entity: strings.engineEntity, version_entity: strings.versionEntity, show_details: strings.showDetails };
      this._form.hass = this._hass;
      const entity = (name, domain) => ({ name, selector: { entity: { filter: [{ domain, integration: 'nexus_rgb' }] } } });
      this._form.schema = [ { name: 'title', selector: { text: {} } }, entity('preset_entity','select'), entity('connection_entity','binary_sensor'), entity('effect_entity','sensor'), entity('engine_entity','binary_sensor'), entity('version_entity','sensor'), { name: 'show_details', selector: { boolean: {} } } ];
      this._form.computeLabel = (schema) => labels[schema.name] || schema.name;
      this._form.data = { show_details: true, ...this._config };
    }
  }

  if (!customElements.get(TYPE)) customElements.define(TYPE, NexusRGBCard);
  if (!customElements.get(EDITOR)) customElements.define(EDITOR, NexusRGBCardEditor);
  window.customCards = window.customCards || [];
  if (!window.customCards.some((entry) => entry.type === TYPE)) window.customCards.push({ type: TYPE, name: 'Nexus RGB', description: 'Select and monitor your Nexus RGB lighting presets.', preview: true, documentationURL: 'https://github.com/jackmc2/home-assistant-nexus' });
})();
