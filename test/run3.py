"""Moving cards and detail tiles by their titles: mouse drag, touch press-and-hold, saved order, reset."""
import sys, json, time, subprocess, pathlib, contextlib
from playwright.sync_api import sync_playwright
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from mocks import Router

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = ROOT / 'test' / 'shots3'; SHOTS.mkdir(parents=True, exist_ok=True)
URL = 'http://127.0.0.1:8766/index.html'
GEO = {'latitude': 40.4031, 'longitude': 27.3040}
only = set(sys.argv[1:])
server = subprocess.Popen([sys.executable, '-m', 'http.server', '8766', '--bind', '127.0.0.1'], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(0.8)
R = {}

@contextlib.contextmanager
def session(p, name, viewport=(390, 844), dpr=2, mobile=True):
    b = p.chromium.launch()
    ctx = b.new_context(viewport={'width': viewport[0], 'height': viewport[1]}, device_scale_factor=dpr, is_mobile=mobile, has_touch=mobile,
                        geolocation=GEO, permissions=['geolocation'], locale='en-GB', timezone_id='Europe/Istanbul')
    r = Router(); ctx.route('**/*', r.handle)
    page = ctx.new_page(); errs = []
    page.on('pageerror', lambda e: errs.append('PAGEERROR ' + str(e)))
    page.on('console', lambda m: errs.append(f'{m.type}: {m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    try: yield page, errs
    finally:
        R[name + '_errors'] = errs
        b.close()

def want(n): return not only or n in only
def center(page, sel):
    b = page.locator(sel).bounding_box(); return b['x'] + b['width'] / 2, b['y'] + b['height'] / 2
def box(page, sel): return page.locator(sel).bounding_box()

ORDER = """() => ({ cols: [...document.querySelectorAll('#basicView > .col')].map(c => [...c.children].filter(e => e.classList.contains('movable')).map(e => e.id)),
  tiles: [...document.querySelectorAll('#details .dc')].map(d => d.dataset.k), adv: [...document.querySelectorAll('.adv-grid > section')].map(s => s.id + (s.classList.contains('solo') ? '*' : '')),
  saved: JSON.parse(localStorage.getItem('isobar:settings') || '{}').layout || null })"""
WATCH = """() => { window.__ghost = 0; new MutationObserver(() => { if (document.querySelector('.drag-ghost')) window.__ghost++; }).observe(document.body, { childList: true }); }"""

def mouse_drag(page, x0, y0, x1, y1, shot=None, steps=14):
    page.mouse.move(x0, y0); page.mouse.down()
    page.mouse.move(x0 + 3, y0 + 3); page.mouse.move(x0 + 10, y0 + 8)
    page.mouse.move(x1, y1, steps=steps); page.wait_for_timeout(120)
    mid = page.evaluate("() => { const g = document.querySelector('.drag-ghost'), l = document.querySelector('.drop-line'); return { ghost: g ? g.textContent : null, line: l && !l.hidden ? (r => [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)])(l.getBoundingClientRect()) : null, src: document.querySelector('.drag-src')?.id || document.querySelector('.drag-src')?.dataset.k || null } }")
    if shot: page.screenshot(path=str(SHOTS / f'{shot}.png'))
    page.mouse.up(); page.wait_for_timeout(450)
    mid['after'] = page.evaluate("() => ({ ghost: !!document.querySelector('.drag-ghost'), line: !!document.querySelector('.drop-line'), dragging: document.documentElement.classList.contains('card-dragging') })")
    return mid

with sync_playwright() as p:
    if want('desk'):
        with session(p, 'desk', viewport=(1366, 900), dpr=1, mobile=False) as (page, errs):
            page.goto(URL); page.wait_for_selector('#details .dc', timeout=20000); page.wait_for_timeout(1200)
            R['desk_start'] = page.evaluate(ORDER)
            R['desk_cursor'] = page.evaluate("() => ({ head: getComputedStyle(document.querySelector('#hourly > .card-h')).cursor, seg: getComputedStyle(document.querySelector('#hourly [data-hstep]')).cursor, tile: getComputedStyle(document.querySelector('#details .dc > .h3')).cursor })")
            page.mouse.move(*center(page, '#daily > .card-h > .card-t')); page.wait_for_timeout(250)
            page.locator('#daily').screenshot(path=str(SHOTS / 'hover-grip.png'))
            page.evaluate(WATCH)
            # a plain click on a title does nothing
            page.click('#daily > .card-h > .card-t'); page.wait_for_timeout(200)
            # pressing a button in the title bar and moving does not drag
            x, y = center(page, '#hourly [data-hstep="3"]'); page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x + 60, y + 80, steps=6); page.mouse.up(); page.wait_for_timeout(200)
            R['desk_noDrag'] = {'ghosts': page.evaluate('window.__ghost'), 'order': page.evaluate(ORDER)['cols']}
            # Escape cancels a drag
            x, y = center(page, '#daily > .card-h > .card-t'); page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x + 30, y + 120, steps=6)
            page.keyboard.press('Escape'); page.wait_for_timeout(100); page.mouse.up(); page.wait_for_timeout(200)
            R['desk_escape'] = {'ghost': page.evaluate("!!document.querySelector('.drag-ghost')"), 'order': page.evaluate(ORDER)['cols']}
            # hourly → top of the right column (pointer kept clear of the auto-scroll zones)
            page.evaluate('window.scrollTo(0, 0)'); page.wait_for_timeout(200)
            first2 = page.evaluate("() => [...document.querySelectorAll('#basicView > .col')[1].children].find(e => e.classList.contains('movable') && e.offsetParent).id")
            b = box(page, '#' + first2); x0, y0 = center(page, '#hourly > .card-h > .card-t')
            R['desk_drag1'] = mouse_drag(page, x0, y0, b['x'] + b['width'] / 2, b['y'] + 20, shot='drag-mid')
            R['desk_after1'] = page.evaluate(ORDER)
            R['desk_bottoms'] = page.evaluate("() => ({ daily: Math.round(document.querySelector('#daily').getBoundingClientRect().bottom), act: Math.round(document.querySelector('#activities').getBoundingClientRect().bottom) })")
            page.screenshot(path=str(SHOTS / 'desk-moved.png'), full_page=True)
            # detail tiles: wind → after the last tile; air quality (a button) → first
            page.set_viewport_size({'width': 1366, 'height': 1500}); page.wait_for_timeout(300)
            page.evaluate("() => { document.querySelector('#details').scrollIntoView({ block: 'start' }); scrollBy(0, -140); }"); page.wait_for_timeout(300)
            last = page.evaluate("() => [...document.querySelectorAll('#details .dc')].pop().dataset.k")
            b = box(page, f'#details .dc[data-k="{last}"]'); x0, y0 = center(page, '#details .dc[data-k="wind"] .h3')
            R['desk_tile1'] = mouse_drag(page, x0, y0, b['x'] + b['width'] - 12, b['y'] + b['height'] / 2, shot='tile-mid')
            b = box(page, '#details .dc[data-k="feels"]'); x0, y0 = center(page, '#details .dc[data-k="aq"] .h3')
            R['desk_tile2'] = mouse_drag(page, x0, y0, b['x'] + 12, b['y'] + b['height'] / 2)
            R['desk_after_tiles'] = page.evaluate(ORDER)
            R['desk_mode_after_aq'] = page.evaluate('App.mode')
            page.set_viewport_size({'width': 1366, 'height': 900}); page.wait_for_timeout(300)
            # survives a reload
            page.reload(); page.wait_for_selector('#details .dc', timeout=20000); page.wait_for_timeout(800)
            R['desk_reload'] = page.evaluate(ORDER)
            # reset from Settings
            page.click('#settingsBtn'); page.wait_for_timeout(300)
            R['desk_reset_btn'] = page.evaluate("() => { const b = document.querySelector('[data-act=layoutreset]'); return b ? { disabled: b.disabled, text: b.textContent, sub: b.parentElement.querySelector('small').textContent } : null }")
            page.locator('#setSheet .set-row:has([data-act=layoutreset])').screenshot(path=str(SHOTS / 'settings-row.png'))
            page.click('[data-act=layoutreset]'); page.wait_for_timeout(500)
            R['desk_reset'] = {'toast': page.evaluate("document.querySelector('#toast').textContent"), 'btnDisabled': page.evaluate("document.querySelector('[data-act=layoutreset]').disabled"), **page.evaluate(ORDER)}
            page.click('[data-close]'); page.wait_for_timeout(300)
            R['desk_bottoms_reset'] = page.evaluate("() => ({ daily: Math.round(document.querySelector('#daily').getBoundingClientRect().bottom), act: Math.round(document.querySelector('#activities').getBoundingClientRect().bottom) })")

    if want('adv'):
        with session(p, 'adv', viewport=(1366, 2200), dpr=1, mobile=False) as (page, errs):
            page.goto(URL); page.wait_for_selector('#details .dc', timeout=20000)
            page.click('#modeSegTop [data-mode="advanced"]')
            page.wait_for_selector('#meteoHost canvas', timeout=10000)
            page.wait_for_function('typeof MapView !== "undefined" && !!MapView.map', timeout=20000); page.wait_for_timeout(1200)
            R['adv_start'] = page.evaluate(ORDER)['adv']
            # forecast confidence (half) → left of sun & moon
            page.evaluate("() => { document.querySelector('#advAstro').scrollIntoView({ block: 'start' }); scrollBy(0, -90); }"); page.wait_for_timeout(300)
            b = box(page, '#advAstro'); x0, y0 = center(page, '#advEns > .card-h > .card-t')
            R['adv_drag1'] = mouse_drag(page, x0, y0, b['x'] + 30, b['y'] + b['height'] / 2, shot='adv-mid-half')
            R['adv_after1'] = page.evaluate(ORDER)['adv']
            # compared with normal (half) → after sources: two half cards are left alone and take full rows
            page.evaluate("() => { document.querySelector('#advClimate').scrollIntoView({ block: 'start' }); scrollBy(0, -90); }"); page.wait_for_timeout(300)
            b = box(page, '#advSources'); x0, y0 = center(page, '#advClimate > .card-h > .card-t')
            R['adv_drag2'] = mouse_drag(page, x0, y0, b['x'] + b['width'] / 2, b['y'] + b['height'] - 15)
            R['adv_after2'] = page.evaluate(ORDER)['adv']
            R['adv_widths'] = page.evaluate("() => { const g = document.querySelector('.adv-grid').getBoundingClientRect().width; return Object.fromEntries([...document.querySelectorAll('.adv-grid > section')].map(s => [s.id, Math.round(s.getBoundingClientRect().width / g * 100)])) }")
            page.screenshot(path=str(SHOTS / 'adv-solo.png'), full_page=True)
            # wide card (data table) dragged near the top edge: the page scrolls up, then it goes above the map
            page.set_viewport_size({'width': 1366, 'height': 900}); page.wait_for_timeout(300)
            page.evaluate("() => { document.querySelector('#advTable').scrollIntoView({ block: 'center' }); }"); page.wait_for_timeout(300)
            x0, y0 = center(page, '#advTable > .card-h > .card-t'); y_before = page.evaluate('scrollY')
            page.mouse.move(x0, y0); page.mouse.down(); page.mouse.move(x0 + 12, y0 - 10); page.mouse.move(x0 + 20, 75, steps=8)
            for _ in range(60):
                page.wait_for_timeout(100)
                if page.evaluate("document.querySelector('#advMap').getBoundingClientRect().top > 150"): break
            page.mouse.move(x0 + 20, 450, steps=3); page.wait_for_timeout(300)           # out of the scroll zone: scrolling stops
            R['adv_autoscroll'] = {'from': y_before, 'to': page.evaluate('scrollY')}
            b = box(page, '#advMap'); page.mouse.move(b['x'] + b['width'] / 2, max(b['y'] + 40, 200), steps=6); page.wait_for_timeout(150)
            R['adv_line3'] = page.evaluate("() => { const l = document.querySelector('.drop-line'); return l && !l.hidden ? Math.round(l.getBoundingClientRect().width) : null }")
            page.mouse.up(); page.wait_for_timeout(500)
            R['adv_after3'] = page.evaluate(ORDER)['adv']
            page.reload(); page.wait_for_selector('#advMap', timeout=20000)
            page.wait_for_function('typeof MapView !== "undefined" && !!MapView.map', timeout=20000); page.wait_for_timeout(1500)
            R['adv_reload'] = page.evaluate(ORDER)['adv']
            R['adv_map'] = page.evaluate("() => ({ size: MapView.map.getSize(), box: Math.round(document.querySelector('#mapEl').getBoundingClientRect().width) })")
            page.evaluate("window.scrollTo(0, 0)"); page.wait_for_timeout(300)
            page.screenshot(path=str(SHOTS / 'adv-reload.png'))

    if want('phone'):
        with session(p, 'phone') as (page, errs):
            page.goto(URL); page.wait_for_selector('#details .dc', timeout=20000); page.wait_for_timeout(1200)
            cdp = page.context.new_cdp_session(page)
            def touch(kind, x=None, y=None):
                cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [] if kind == 'touchEnd' else [{'x': x, 'y': y}]})
            page.evaluate(WATCH)
            # a quick swipe on a title scrolls the page and does not pick the card up
            page.evaluate("() => { document.querySelector('#daily').scrollIntoView({ block: 'center' }); }"); page.wait_for_timeout(300)
            x, y = center(page, '#daily > .card-h > .card-t'); s0 = page.evaluate('scrollY')
            touch('touchStart', x, y)
            for i in range(1, 9): page.wait_for_timeout(16); touch('touchMove', x, y - i * 25)
            touch('touchEnd'); page.wait_for_timeout(600)
            R['phone_swipe'] = {'ghosts': page.evaluate('window.__ghost'), 'scrolled': page.evaluate('scrollY') - s0, 'order': page.evaluate(ORDER)['cols']}
            # press and hold the 15-day title, then drag it above the hourly card
            page.evaluate("() => { document.querySelector('#hourly').scrollIntoView({ block: 'start' }); scrollBy(0, -200); }"); page.wait_for_timeout(300)
            x, y = center(page, '#daily > .card-h > .card-t'); b = box(page, '#hourly'); s0 = page.evaluate('scrollY')
            touch('touchStart', x, y); page.wait_for_timeout(650)
            R['phone_held'] = page.evaluate("() => ({ ghost: !!document.querySelector('.drag-ghost'), src: document.querySelector('.drag-src')?.id })")
            ty = b['y'] + 30
            for i in range(1, 13): touch('touchMove', x, y + (ty - y) * i / 12); page.wait_for_timeout(16)
            page.wait_for_timeout(100)
            page.screenshot(path=str(SHOTS / 'phone-mid.png'))
            R['phone_mid'] = page.evaluate("() => { const l = document.querySelector('.drop-line'); return { line: l && !l.hidden, scrollY: scrollY } }")
            R['phone_mid']['scrollDelta'] = R['phone_mid'].pop('scrollY') - s0
            touch('touchEnd'); page.wait_for_timeout(500)
            R['phone_after'] = page.evaluate(ORDER)
            # tiles: press and hold "feels like", drop it after "wind"
            page.evaluate("() => { document.querySelector('#details').scrollIntoView({ block: 'start' }); scrollBy(0, -70); }"); page.wait_for_timeout(300)
            x, y = center(page, '#details .dc[data-k="feels"] .h3'); b = box(page, '#details .dc[data-k="wind"]')
            touch('touchStart', x, y); page.wait_for_timeout(650)
            tx, ty = b['x'] + b['width'] - 10, b['y'] + b['height'] / 2
            for i in range(1, 11): touch('touchMove', x + (tx - x) * i / 10, y + (ty - y) * i / 10); page.wait_for_timeout(16)
            touch('touchEnd'); page.wait_for_timeout(500)
            R['phone_tiles'] = page.evaluate(ORDER)['tiles']
            R['phone_overflow'] = page.evaluate('document.documentElement.scrollWidth - innerWidth')
            page.screenshot(path=str(SHOTS / 'phone-after.png'), full_page=True)

server.terminate()
pathlib.Path(__file__).with_name('report3.json').write_text(json.dumps(R, indent=1, ensure_ascii=False))
print(json.dumps(R, indent=1, ensure_ascii=False))
