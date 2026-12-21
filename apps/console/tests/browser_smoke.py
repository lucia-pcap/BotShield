"""UI test with mocked responses, without touching PostgreSQL.
Start npm run dev first. Needs playwright and Google Chrome.
"""
import json
import shutil
from playwright.sync_api import sync_playwright


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=shutil.which('google-chrome'), headless=True)
        page = browser.new_page(viewport={"width": 1512, "height": 1000})
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        requests = []
        def api(route):
            requests.append(route.request.url)
            assert route.request.headers.get('authorization') == 'Bearer browser-test-key'
            from urllib.parse import urlparse, parse_qs
            query = parse_qs(urlparse(route.request.url).query)
            if query.get('q') == ['empty']:
                items = []
                stats = dict(total=0, avg_score=None, allow=0, verify=0, block=0, abstain=0)
            else:
                items = [{"id":str(135-i),"evaluated_at":"2026-11-16T15:17:19Z",
                    "trust_score":s,"decision":d,"explanation":ex,
                    "telemetry":{"sid":f"session-test-{i}","keys":{"pass":[45,73]},"env":[]}}
                    for i,(s,d,ex) in enumerate([
                        (.92,'allow','Low risk, enough keystrokes and no inconsistencies.'),
                        (.28,'block','The risk reaches the block threshold. Bot probability: 0.72.'),
                        (.49,'verify','Verification required because of the score or inconsistencies.'),
                        (.1,'abstain','Not enough evidence to decide (too few keystrokes).')]*7)][:25]
                stats = dict(total=135, avg_score=.61, allow=90, verify=23, block=15, abstain=7)
            route.fulfill(status=200,content_type='application/json',body=json.dumps({"items":items,"stats":stats}))
        page.route('**/api/v1/console/decisions?*', api)
        page.goto('http://127.0.0.1:5173/console/')
        page.get_by_label('Access key',exact=True).fill('browser-test-key')
        page.get_by_role('button',name='Connect to BotShield').click()
        page.get_by_role('button',name='#135',exact=True).wait_for()
        page.screenshot(path='/tmp/botshield-console-desktop.png',full_page=True)
        page.get_by_role('button',name='#135',exact=True).click()
        assert page.get_by_role('dialog').is_visible()
        assert 'session-test-0' in page.get_by_role('dialog').inner_text()
        page.keyboard.press('Escape')
        assert page.get_by_role('dialog').count()==0
        page.get_by_role('button',name='Filters',exact=True).click()
        page.get_by_label('Minimum trust (%)').fill('25')
        page.wait_for_timeout(300)
        assert any('min_score=0.25' in url for url in requests)
        page.get_by_label('Search decisions').fill('empty')
        page.get_by_text('No evaluations to show').wait_for()
        page.get_by_role('button',name='Clear filters',exact=True).click()
        page.get_by_role('button',name='#135',exact=True).wait_for()
        page.set_viewport_size({"width":390,"height":844})
        page.screenshot(path='/tmp/botshield-console-mobile.png',full_page=True)
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
        page.get_by_role('button',name='Sign out',exact=True).click()
        assert page.get_by_label('Access key',exact=True).is_visible()
        assert page.evaluate('localStorage.length + sessionStorage.length')==0
        assert not errors, errors
        browser.close()
        print('PASS: login, render, detail, filters, empty state, responsive layout and logout')

if __name__=='__main__':
    main()
