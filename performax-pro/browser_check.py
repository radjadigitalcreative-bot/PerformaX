"""CI-only local two-context UI check with synthetic accounts and fake GPS."""
import shutil, socket, threading, time
from playwright.sync_api import sync_playwright, expect
import uvicorn
from test_pro import api
sock=socket.socket()
sock.bind(('127.0.0.1',0))
api.origin='http://127.0.0.1:'+str(sock.getsockname()[1])
api.cookie='local_browser_test'
with api.db(True) as c:
    uid=c.execute("INSERT INTO staff(name,email) VALUES('Demo','demo@example.invalid')").lastrowid
    for k,u in [('owner',1),('worker',uid)]:
        c.execute('INSERT INTO sessions VALUES(?,?,?)',(api.digest(k),u,api.now()+120))
server=uvicorn.Server(uvicorn.Config(api.app,log_level='error',ws='none'))
thread=threading.Thread(target=server.run,kwargs=dict(sockets=[sock]),daemon=True)
thread.start()
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=shutil.which('google-chrome'))
    def page(token,width):
        ctx=browser.new_context(viewport=dict(width=width,height=800),geolocation=dict(latitude=-6,longitude=106,accuracy=20),permissions=['geolocation'])
        ctx.add_cookies([dict(name=api.cookie,value=token,url=api.origin)])
        p=ctx.new_page()
        p.route('https://tile.openstreetmap.org/**',lambda route:route.abort())
        p.on('pageerror',lambda e: print('UI error:',e))
        p.set_default_timeout(8000)
        p.goto(api.origin,wait_until='domcontentloaded')
        return p
    admin=page('owner',1200)
    worker=page('worker',375)
    expect(worker.locator('#heading')).to_contain_text('Demo')
    for key in ['jobs','mail','performance','profile','home','plans','hr','pay','attendance']:
        worker.locator('[data-to="'+key+'"]').click()
        expect(worker.locator('#workspace')).to_have_attribute('data-page',key)
        assert worker.evaluate('document.documentElement.scrollWidth<=innerWidth'), key
        if key in ['plans','hr','pay']:
            worker.locator('[data-to="home"]').click()
    worker.get_by_text('Mulai shift',exact=True).click()
    expect(worker.locator('#clock')).to_have_text('Akhiri shift')
    worker.context.set_geolocation(dict(latitude=-6.1,longitude=106.1,accuracy=20))
    with worker.expect_response(lambda r:'/api/position/' in r.url) as response:
        worker.locator('#consent').check()
    assert response.value.status==200, response.value.status
    expect(worker.locator('#position')).to_contain_text('Terkirim')
    expect(admin.locator('#list')).to_contain_text('Terkini',timeout=12000)
    admin.locator('.leaflet-interactive').first.wait_for(state='attached')
    expect(worker.locator('#job')).to_be_hidden()
    admin.set_viewport_size(dict(width=360,height=780))
    for key in ['team','plans','rules','hr','profile','mail','performance','jobs']:
        admin.locator('[data-to="home"]').click()
        admin.locator('[data-to="'+key+'"]').click()
        expect(admin.locator('#workspace')).to_have_attribute('data-page',key)
        if key=='mail':
            admin.locator('#source').locator('xpath=ancestor::details/summary').click()
        assert admin.evaluate('document.documentElement.scrollWidth<=innerWidth'), key
    admin.set_viewport_size(dict(width=1200,height=800))
    admin.locator('#job input[name="title"]').fill('Konfirmasi jadwal')
    admin.locator('#job input[name="due"]').fill('2036-01-02T08:00')
    admin.locator('#job input[type=checkbox]').check()
    admin.locator('#job button').click()
    expect(worker.locator('#urgent')).to_be_visible(timeout=8000)
    worker.locator('#ack').click()
    worker.locator('[data-to="jobs"]').click()
    worker.locator('[data-filter="future"]').click()
    admin.locator('[data-filter="future"]').click()
    worker.get_by_text('Mulai kerjakan',exact=True).click()
    expect(admin.locator('#jobs')).to_contain_text('Dikerjakan')
    admin.locator('[data-to="home"]').click()
    admin.on('dialog',lambda d:d.accept())
    admin.get_by_text('Cabut akses',exact=True).click()
    worker.get_by_text('Masuk dengan Google',exact=True).wait_for()
    print('PASS mobile shift, SSE, marker, urgent job, task response, revocation')
    browser.close()
server.should_exit=True
thread.join(timeout=5)
