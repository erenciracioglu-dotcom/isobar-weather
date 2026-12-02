"""Forecast accuracy card: past forecasts against what happened (mocked previous-runs, single-runs and archive APIs)."""
import sys, json, time, subprocess, pathlib, contextlib, datetime as dt
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from mocks import Router

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = ROOT / 'test' / 'shots4'; SHOTS.mkdir(parents=True, exist_ok=True)
URL = 'http://127.0.0.1:8768/index.html'
GEO = {'latitude': 40.4031, 'longitude': 27.3040}
only = set(sys.argv[1:])
server = subprocess.Popen([sys.executable, '-m', 'http.server', '8768', '--bind', '127.0.0.1'], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(0.8)
R = {}
TODAY = (dt.datetime.utcnow() + dt.timedelta(hours=3)).date()

@contextlib.contextmanager
def session(p, name, viewport=(1366, 1500), mobile=False, storage=None):
    b = p.chromium.launch()
    ctx = b.new_context(viewport={'width': viewport[0], 'height': viewport[1]}, device_scale_factor=1 if not mobile else 2, is_mobile=mobile, has_touch=mobile,
                        geolocation=GEO, permissions=['geolocation'], locale='tr-TR', timezone_id='Europe/Istanbul')
    if storage: ctx.add_init_script(f"try {{ localStorage.setItem('isobar:settings', {json.dumps(json.dumps(storage))}); }} catch (e) {{}}")
    r = Router(); ctx.route('**/*', r.handle)
    page = ctx.new_page(); errs = []
    page.on('pageerror', lambda e: errs.append('PAGEERROR ' + str(e)))
    page.on('console', lambda m: errs.append(f'{m.type}: {m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    try: yield page, errs, r
    finally:
        R[name + '_errors'] = errs
        b.close()

def want(n): return not only or n in only
STATE = """() => { const c = document.querySelector('#advVerify'); const ch = Charts.get('verify');
  return { pressed: [...c.querySelectorAll('[data-vervar]')].filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.dataset.vervar),
    from: c.querySelector('#verFrom').value, to: c.querySelector('#verTo').value, lead: c.querySelector('#verLead').value,
    head: c.querySelector('.ver-lh') ? c.querySelector('.ver-lh').textContent : null,
    chips: [...c.querySelectorAll('.vchip')].map(b => ({ id: b.dataset.verm, on: b.getAttribute('aria-pressed') === 'true', dis: b.disabled, best: b.classList.contains('best'), val: b.querySelector('b') ? b.querySelector('b').textContent : (b.querySelector('em') ? b.querySelector('em').textContent : '') })),
    series: ch && ch.host.isConnected ? ch.cfg.panels[0].series.map(s => s.label) : null, title: ch && ch.host.isConnected ? ch.cfg.panels[0].title + ' ' + ch.cfg.panels[0].unit : null,
    points: ch && ch.host.isConnected ? ch.cfg.times.length : 0, note: c.querySelector('.note') ? c.querySelector('.note').textContent : null } }"""

def wait_chart(page, timeout=15000):
    page.wait_for_function("() => { const ch = Charts.get('verify'); return ch && ch.host.isConnected && ch.cfg.times.length > 1 }", timeout=timeout)

def calls(r, host):
    return [parse_qs(urlparse(u).query) for u in r.urls if urlparse(u).netloc == host]

with sync_playwright() as p:
    if want('desk'):
        with session(p, 'desk') as (page, errs, r):
            page.goto(URL); page.wait_for_selector('#details .dc', timeout=20000)
            page.click('#modeSegTop [data-mode="advanced"]'); page.wait_for_selector('#advVerify', timeout=10000)
            page.evaluate("document.querySelector('#advVerify').scrollIntoView({ block: 'start' })")
            wait_chart(page)
            page.wait_for_function("() => { const b = document.querySelector('#advVerify [data-verm=ecmwf_ifs025] b'); return !!b }", timeout=15000)
            page.wait_for_timeout(300)
            R['order'] = page.evaluate("[...document.querySelectorAll('.adv-grid > section')].map(s => s.id)")
            R['gust'] = page.evaluate(STATE)
            pr = calls(r, 'previous-runs-api.open-meteo.com'); ar = calls(r, 'archive-api.open-meteo.com'); sr = calls(r, 'single-runs-api.open-meteo.com')
            R['requests'] = {'prev': len(pr), 'prevHourly': pr[0]['hourly'][0] if pr else None, 'prevRange': [pr[0]['start_date'][0], pr[0]['end_date'][0]] if pr else None,
                             'archive': len(ar), 'single': len(sr), 'singleRuns': sorted(x['run'][0] for x in sr)[:3], 'expectFrom': str(TODAY - dt.timedelta(days=7)), 'expectTo': str(TODAY)}
            page.locator('#advVerify').screenshot(path=str(SHOTS / 'verify-gust.png'))
            # hide a model and the actual line, then bring the model back
            first = [c['id'] for c in R['gust']['chips'] if c['id'] != 'actual' and not c['dis']][0]
            page.click(f'#advVerify [data-verm="{first}"]'); page.wait_for_timeout(150)
            page.click('#advVerify [data-verm="actual"]'); page.wait_for_timeout(150)
            R['hidden'] = {**page.evaluate(STATE), 'saved': page.evaluate("JSON.parse(localStorage.getItem('isobar:settings')).adv.verHide")}
            page.click(f'#advVerify [data-verm="{first}"]'); page.click('#advVerify [data-verm="actual"]'); page.wait_for_timeout(150)
            R['shown'] = page.evaluate(STATE)['series']
            # temperature, then precipitation
            page.click('#advVerify [data-vervar="temp"]'); page.wait_for_timeout(200); R['temp'] = page.evaluate(STATE)
            page.click('#advVerify [data-vervar="precip"]'); page.wait_for_timeout(200); R['precip'] = page.evaluate(STATE)
            page.locator('#advVerify').screenshot(path=str(SHOTS / 'verify-precip.png'))
            page.click('#advVerify [data-vervar="wind"]'); page.wait_for_timeout(200); R['wind'] = page.evaluate(STATE)
            # forecasts made 3 days before
            n0 = len(r.urls); page.select_option('#verLead', '3'); wait_chart(page); page.wait_for_timeout(400)
            R['lead3'] = {'state': page.evaluate(STATE), 'asked': [parse_qs(urlparse(u).query)['hourly'][0] for u in r.urls[n0:] if 'previous-runs' in u]}
            # a 60-day period is cut to 31 days
            start = str(TODAY - dt.timedelta(days=60))
            n0 = len(r.urls)
            page.fill('#verFrom', start); page.evaluate("document.querySelector('#verFrom').dispatchEvent(new Event('change', { bubbles: true }))")
            page.evaluate("document.querySelector('#verFrom').blur()")
            page.wait_for_timeout(900); wait_chart(page); page.wait_for_timeout(300)
            R['long'] = {'state': page.evaluate(STATE), 'asked': [[parse_qs(urlparse(u).query)['start_date'][0], parse_qs(urlparse(u).query)['end_date'][0]] for u in r.urls[n0:] if 'previous-runs' in u], 'expectFrom': str(TODAY - dt.timedelta(days=30))}
            page.locator('#advVerify').screenshot(path=str(SHOTS / 'verify-long.png'))
            # full screen: the chart grows
            h0 = page.evaluate("Charts.get('verify').H")
            page.hover('#advVerify'); page.click('#advVerify > .fs-btn'); page.wait_for_timeout(700)
            R['full'] = {'h0': h0, 'h1': page.evaluate("Charts.get('verify').H"), 'vh': page.evaluate('innerHeight')}
            page.screenshot(path=str(SHOTS / 'verify-full.png'))
            page.keyboard.press('Escape'); page.wait_for_timeout(400)

    if want('phone'):
        with session(p, 'phone', viewport=(390, 844), mobile=True) as (page, errs, r):
            page.goto(URL); page.wait_for_selector('#details .dc', timeout=20000)
            page.click('#modeSegMob [data-mode="advanced"]'); page.wait_for_selector('#advVerify', timeout=10000)
            page.evaluate("document.querySelector('#advVerify').scrollIntoView({ block: 'start' })")
            wait_chart(page); page.wait_for_timeout(1500)
            R['phone'] = {'state': page.evaluate(STATE), 'overflow': page.evaluate('document.documentElement.scrollWidth - innerWidth'), 'cardW': page.evaluate("Math.round(document.querySelector('#advVerify').getBoundingClientRect().width)")}
            page.locator('#advVerify').screenshot(path=str(SHOTS / 'verify-phone.png'))

    if want('tips'):
        TIP = """() => { const t = [...document.querySelectorAll('.tc-tip')].find(x => !x.hidden); if (!t) return null; const r = t.getBoundingClientRect(), h = t.closest('.tc').getBoundingClientRect();
          return { host: t.closest('.card').id, cls: t.className, w: Math.round(r.width), h: Math.round(r.height), chartW: Math.round(h.width), chartH: Math.round(h.height), top: Math.round(r.top - h.top), rows: [...t.querySelectorAll('.r span')].map(x => x.textContent) } }"""
        with session(p, 'tips', viewport=(390, 844), mobile=True) as (page, errs, r):
            page.goto(URL); page.wait_for_selector('#details .dc', timeout=20000)
            page.click('#modeSegMob [data-mode="advanced"]'); page.wait_for_selector('#advVerify', timeout=10000)
            page.evaluate("document.querySelector('#advVerify').scrollIntoView({ block: 'start' })")
            wait_chart(page); page.wait_for_timeout(2500)
            page.evaluate("document.querySelector('#verHost').scrollIntoView({ block: 'center' })"); page.wait_for_timeout(300)
            b = page.locator('#verHost .tc-scroll').bounding_box(); x, y = b['x'] + b['width'] * 0.35, b['y'] + b['height'] * 0.5
            page.touchscreen.tap(x, y); page.wait_for_timeout(250)
            R['tip_open'] = page.evaluate(TIP)
            page.screenshot(path=str(SHOTS / 'tip-phone-verify.png'))
            page.touchscreen.tap(x + 4, y + 10); page.wait_for_timeout(250); R['tip_sameSpot'] = page.evaluate(TIP)
            page.touchscreen.tap(x, y); page.wait_for_timeout(200)
            tl = page.evaluate("(() => { const r = [...document.querySelectorAll('.tc-tip')].find(x => !x.hidden).getBoundingClientRect(); return r.left })()")
            x2 = b['x'] + 70 if tl > x else b['x'] + b['width'] - 70          # a spot the readout does not cover
            page.touchscreen.tap(x2, y); page.wait_for_timeout(250); R['tip_moved'] = page.evaluate(TIP)
            tb = page.evaluate("(() => { const r = [...document.querySelectorAll('.tc-tip')].find(x => !x.hidden).getBoundingClientRect(); return [r.x + r.width / 2, r.y + 8] })()")
            page.touchscreen.tap(tb[0], tb[1]); page.wait_for_timeout(250); R['tip_tapTip'] = page.evaluate(TIP)
            page.touchscreen.tap(x, y); page.wait_for_timeout(200)
            ib = page.locator('#advVerify .card-sub').bounding_box(); page.touchscreen.tap(ib['x'] + 20, ib['y'] + 5); page.wait_for_timeout(250); R['tip_outside'] = page.evaluate(TIP)
            page.touchscreen.tap(x, y); page.wait_for_timeout(200); page.evaluate('window.scrollBy(0, 120)'); page.wait_for_timeout(300); R['tip_scrolled'] = page.evaluate(TIP)
            # a swipe over the chart scrolls the page and opens nothing
            page.evaluate("document.querySelector('#verHost').scrollIntoView({ block: 'center' })"); page.wait_for_timeout(300)
            b = page.locator('#verHost .tc-scroll').bounding_box(); x, y = b['x'] + b['width'] * 0.5, b['y'] + b['height'] * 0.6
            cdp = page.context.new_cdp_session(page)
            cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y}]})
            for i in range(1, 9): page.wait_for_timeout(16); cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': x, 'y': y - i * 22}]})
            cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []}); page.wait_for_timeout(500)
            R['tip_swipe'] = page.evaluate(TIP)
            # meteogram: a tap lists only the panel tapped, next to it
            page.evaluate("document.querySelector('#meteoHost').scrollIntoView({ block: 'start' }); scrollBy(0, -60)"); page.wait_for_timeout(400)
            mb = page.locator('#meteoHost .tc-scroll').bounding_box(); panels = page.evaluate("Charts.get('meteo').rects.map(r => [Math.round(r.y0), Math.round(r.bot), r.P.title])")
            last = panels[-1]; page.touchscreen.tap(mb['x'] + mb['width'] * 0.3, mb['y'] + (last[0] + last[1]) / 2); page.wait_for_timeout(250)
            R['tip_meteo'] = {'panels': panels, 'tip': page.evaluate(TIP)}
            page.screenshot(path=str(SHOTS / 'tip-phone-meteo.png'))
        with session(p, 'tipsDesk') as (page, errs, r):
            page.goto(URL); page.wait_for_selector('#details .dc', timeout=20000)
            page.click('#modeSegTop [data-mode="advanced"]'); page.wait_for_selector('#advVerify', timeout=10000)
            page.evaluate("document.querySelector('#advVerify').scrollIntoView({ block: 'start' })"); wait_chart(page); page.wait_for_timeout(2500)
            b = page.locator('#verHost .tc-scroll').bounding_box(); page.mouse.move(b['x'] + b['width'] * 0.4, b['y'] + 100); page.wait_for_timeout(250)
            R['tip_hover'] = page.evaluate(TIP)
            page.mouse.move(b['x'] + b['width'] * 0.4, b['y'] - 120); page.wait_for_timeout(250); R['tip_leave'] = page.evaluate(TIP)

    if want('migrate'):
        saved = {'v': 4, 'mode': 'advanced', 'lang': 'tr', 'layout': {'basic': None, 'adv': ['advNow', 'advClimate', 'advMap', 'advMeteo', 'advAstro', 'advMarine', 'advModels', 'advAQ', 'advEns', 'advTable', 'advSources'], 'tiles': None}}
        with session(p, 'migrate', storage=saved) as (page, errs, r):
            page.goto(URL); page.wait_for_selector('#advVerify', timeout=20000); page.wait_for_timeout(1500)
            R['migrate'] = page.evaluate("[...document.querySelectorAll('.adv-grid > section')].map(s => s.id + (s.classList.contains('solo') ? '*' : ''))")

server.terminate()
pathlib.Path(__file__).with_name('report4.json').write_text(json.dumps(R, indent=1, ensure_ascii=False))
print(json.dumps(R, indent=1, ensure_ascii=False))
