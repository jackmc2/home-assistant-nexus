/* Browser test with synthetic HA state; no connection to a real HA. */
const assert = require('node:assert/strict');
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');
const web = path.join(__dirname, '../custom_components/nexus_rgb/www');
const html = `<!doctype html><meta charset="utf-8"><style>body{margin:0;padding:24px;background:#182131;color:#e8f0f7;font-family:system-ui;--card-background-color:#222d3e;--secondary-background-color:#1d2737;--primary-text-color:#e8f0f7;--secondary-text-color:#a6b5c7;--divider-color:#3a495e;--primary-color:#50c9e8;--ha-card-border-radius:16px}nexus-rgb-card{width:360px;max-width:100%;margin:0 auto}</style><script src="/nexus_rgb/nexus-rgb-card.js"></script><nexus-rgb-card></nexus-rgb-card>`;
(async () => {
  const server = http.createServer((req, res) => {
    const parsed = new URL(req.url, 'http://localhost');
    const files = { '/nexus_rgb/nexus-rgb-card.js': ['nexus-rgb-card.js', 'text/javascript'], '/nexus_rgb/icon.png': ['icon.png', 'image/png'] };
    if (files[parsed.pathname]) {
      const [file, type] = files[parsed.pathname]; res.writeHead(200, { 'Content-Type': type }); res.end(fs.readFileSync(path.join(web, file)));
    } else { res.writeHead(200, { 'Content-Type': 'text/html' }); res.end(html); }
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  let browser;
  try {
    browser = await chromium.launch({ headless: true, ...(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {}), args: ['--no-sandbox'] });
    const page = await browser.newPage({ viewport: { width: 420, height: 410 }, deviceScaleFactor: 2 });
    const errors = []; page.on('pageerror', e => errors.push(String(e)));
    await page.goto(`http://127.0.0.1:${server.address().port}/`);
    await page.evaluate(() => {
      const state = (state, attributes = {}) => ({ state, attributes });
      const registry = (entity_id, device_id, translation_key) => ({ entity_id, device_id, translation_key, platform: 'nexus_rgb' });
      window.mock = {
        locale: { language: 'fr' },
        entities: Object.fromEntries([registry('select.pc_a_preset','pc-a','preset'),registry('binary_sensor.pc_a_connection','pc-a','connection'),registry('sensor.pc_a_effect','pc-a','effect'),registry('binary_sensor.pc_a_engine','pc-a','lighting_running'),registry('sensor.pc_a_version','pc-a','version'),registry('sensor.pc_a_schedule','pc-a','schedule'),registry('select.pc_b_preset','pc-b','preset'),registry('sensor.pc_b_effect','pc-b','effect')].map(e=>[e.entity_id,e])),
        devices: {'pc-a':{name:'PC Bureau'},'pc-b':{name:'PC Atelier'}},
        states: {'select.pc_a_preset': state('Day',{ options:['Day','Night','Gaming','Lecture'], preset_ids:{Day:'day-id',Night:'night-id'} }), 'binary_sensor.pc_a_connection':state('on'), 'sensor.pc_a_effect':state('aurora'), 'binary_sensor.pc_a_engine':state('on'), 'sensor.pc_a_version':state('v3.1.12'), 'sensor.pc_a_schedule':state('solar',{ mode:'solar', day_preset_id:'day-id', night_preset_id:'night-id', day_preset:'Day', night_preset:'Night', next_change:'2099-01-01T08:30:00+01:00', next_change_preset:'Day', preset_ids:{Day:'day-id',Night:'night-id'} }), 'select.pc_b_preset':state('Other',{options:['Other']}), 'sensor.pc_b_effect':state('wrong-device')},
        callService: async (domain, service, data) => {
          window.calls.push({domain,service,data});
          if (window.reject) throw new Error('test failure');
          window.mock.states[data.entity_id].state = data.option;
          document.querySelector('nexus-rgb-card').hass = window.mock;
        },
      };
      window.calls=[]; window.reject=false;
      const card = document.querySelector('nexus-rgb-card');
      card.setConfig({type:'custom:nexus-rgb-card',preset_entity:'select.pc_a_preset'});
      card.hass=window.mock;
    });
    const card = page.locator('nexus-rgb-card');
    assert.equal(await card.locator('.active').textContent(), 'Day');
    assert.equal(await card.locator('.status').textContent(), 'Connecté');
    assert.equal(await card.locator('.device-name').textContent(), 'PC Bureau');
    assert.match(await card.locator('.detail-grid').textContent(), /aurora/);
    assert.doesNotMatch(await card.locator('.detail-grid').textContent(), /wrong-device/);
    assert.match(await card.locator('.schedule').textContent(), /Lever \/ coucher/);
    assert.match(await card.locator('.schedule-next').textContent(), /Prochain changement/);
    if (process.env.PREVIEW_FILE) await card.screenshot({path:process.env.PREVIEW_FILE});
    // Dashboard cards can be much narrower than the browser window.
    await card.evaluate(el => {el.style.width='232px';});
    await page.waitForFunction(()=>getComputedStyle(document.querySelector('nexus-rgb-card').shadowRoot.querySelector('.header')).display==='grid');
    assert.equal(await card.locator('.title').evaluate(el=>el.scrollWidth<=el.clientWidth+1),true);
    assert.equal(await card.locator('.device-name').evaluate(el=>el.scrollWidth<=el.clientWidth+1),true);
    assert.equal(await card.locator('.status').isVisible(),true);
    if (process.env.PREVIEW_FILE) await card.screenshot({path:process.env.PREVIEW_FILE.replace(/\.png$/,'-narrow.png')});
    await card.evaluate(el => {el.style.width='360px';});
    await card.getByRole('button',{name:'Night',exact:true}).click();
    assert.equal(await card.locator('.active').textContent(), 'Night');
    assert.deepEqual(await page.evaluate(()=>window.calls), [{domain:'select',service:'select_option',data:{entity_id:'select.pc_a_preset',option:'Night'}}]);
    await page.evaluate(()=>{window.reject=true;});
    await card.getByRole('button',{name:'Day',exact:true}).click();
    assert.equal(await card.locator('.active').textContent(), 'Night');
    assert.match(await card.locator('.message').textContent(), /n’a pas pu/);
    await page.evaluate(()=>{window.mock.states['binary_sensor.pc_a_connection'].state='off';document.querySelector('nexus-rgb-card').hass=window.mock;});
    assert.equal(await card.locator('.status').textContent(), 'Hors ligne');
    assert.equal(await card.locator('.active').textContent(), '—');
    assert.equal(await card.getByRole('button',{name:'Day',exact:true}).isDisabled(), true);
    await page.evaluate(()=>{const card=document.querySelector('nexus-rgb-card');window.reject=false;window.mock.states['binary_sensor.pc_a_connection'].state='on';window.mock.states['select.pc_a_preset'].attributes.options=['Day','Night','One','Two','Three','Four','<img src=x onerror=alert(1)>'];card.setConfig({preset_entity:'select.pc_a_preset'});card.hass=window.mock;});
    assert.equal(await card.locator('.controls select').count(),1);
    await card.locator('.controls select').selectOption('Three');
    assert.equal(await card.locator('.active').textContent(),'Three');
    assert.equal(await card.locator('.controls img').count(),0);
    await page.evaluate(()=>{const card=document.querySelector('nexus-rgb-card');card.setConfig({preset_entity:'select.pc_a_preset',show_details:false});card.hass=window.mock;});
    assert.equal(await card.locator('.detail-grid').isVisible(),false);
    // Multi-PC installs should ask for the preset entity rather than selecting an arbitrary one.
    assert.equal(await page.evaluate(()=>Object.hasOwn(customElements.get('nexus-rgb-card').getStubConfig(window.mock),'preset_entity')),false);
    await page.evaluate(()=>{const ed=customElements.get('nexus-rgb-card').getConfigElement();document.body.append(ed);ed.hass=window.mock;ed.setConfig({preset_entity:'select.pc_a_preset'});window.changed=null;ed.addEventListener('config-changed',ev=>{window.changed=ev.detail.config});ed.shadowRoot.querySelector('ha-form').dispatchEvent(new CustomEvent('value-changed',{detail:{value:{title:'Bureau',preset_entity:'select.pc_a_preset',show_details:true}}}));});
    assert.equal(await page.evaluate(()=>window.changed.title),'Bureau');
    assert.equal(await page.evaluate(()=>window.changed.type),'custom:nexus-rgb-card');
    assert.deepEqual(errors,[]);
    console.log('Card browser tests passed (device isolation, preset activation, service error, offline, large list, editor).');
  } finally { if(browser) await browser.close(); await new Promise(resolve=>server.close(resolve)); }
})().catch(err=>{console.error(err); process.exitCode=1;});

