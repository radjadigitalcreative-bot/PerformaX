import access
"""Performax Pro • single-site pilot, one ASGI worker."""
import asyncio, hashlib, os, secrets, sqlite3, time
from contextlib import contextmanager
from urllib.parse import urlencode
from pathlib import Path

import httpx, jwt
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse
from pydantic import BaseModel, Field

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
origin = os.environ['PRO_ORIGIN'].rstrip('/')
client = os.getenv('GOOGLE_CLIENT_ID','')
secret = os.getenv('GOOGLE_CLIENT_SECRET','')
path = os.environ['PRO_DB']
callback = origin + '/callback'
keys = jwt.PyJWKClient('https://www.googleapis.com/oauth2/v3/certs',timeout=6)
cookie = '__Host-pro'
listeners = {}

def now():
    return int(time.time())

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

@contextmanager
def db(write=False):
    c=sqlite3.connect(path, timeout=4)
    c.row_factory=sqlite3.Row
    try:
        if write:
            c.execute('BEGIN IMMEDIATE')
        yield c
        c.commit()
    finally:
        c.close()

with db() as c:
    c.executescript("""
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS staff(
      id INTEGER PRIMARY KEY, email TEXT UNIQUE, name TEXT, admin INTEGER DEFAULT 0,
      active INTEGER DEFAULT 1, sub TEXT UNIQUE);
    CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, uid INTEGER, expires INTEGER);
    CREATE TABLE IF NOT EXISTS challenges(state TEXT PRIMARY KEY, expires INTEGER);
    CREATE TABLE IF NOT EXISTS shifts(id INTEGER PRIMARY KEY, uid INTEGER, start INTEGER,
      finish INTEGER, lat REAL, lon REAL, accuracy REAL, observed REAL, status TEXT DEFAULT 'waiting');
    CREATE UNIQUE INDEX IF NOT EXISTS one_shift ON shifts(uid) WHERE finish IS NULL;
    """)
    if not c.execute('SELECT 1 FROM staff LIMIT 1').fetchone():
        c.execute('INSERT INTO staff(email,name,admin) VALUES(?,?,1)',
                  (os.environ['PRO_OWNER'].lower().strip(),'Pemilik'))

def notify(uid=None):
    for event, (employee, admin) in listeners.items():
        if admin or uid == employee:
            event.set()

@app.middleware('http')
async def guard(req, call_next):
    if req.method != 'GET' and not req.url.path.startswith('/hooks/') and req.url.path != '/pair' and req.headers.get('origin') != origin:
        from fastapi.responses import Response
        return Response(status_code=403)
    target=req.url.path.split('/')
    audit=req.method in ('POST','DELETE') and len(target)>2 and target[1]=='api' and target[2] in ('staff','job','case','rates','receipt','plan','shift','logout','unlink','policy','site','source','message')
    actor=None
    if audit:
        with db() as c:
            try:
                actor=auth(c,req)['id']
            except HTTPException:
                pass
    res=await call_next(req)
    if getattr(req.state,'renew',False) and res.status_code==200:
        res.set_cookie(cookie,req.cookies[cookie],max_age=86400,secure=True,httponly=True,samesite='lax')
    if actor and 200<=res.status_code<400:
        with db(True) as c:
            access.log(c,actor,req.method+' '+target[2])
    res.headers.update({'Cache-Control':'no-store','X-Frame-Options':'DENY',
                        'Referrer-Policy':'strict-origin','Permissions-Policy':'geolocation=(self)',
                        'X-Content-Type-Options':'nosniff'})
    return res

@app.get('/')
def index():
    return FileResponse(Path(__file__).with_name('index.html'))

@app.get('/login')
def login(request:Request):
    if not client or not secret:
        raise HTTPException(503,'Login Google belum diaktifkan')
    state=secrets.token_urlsafe(32)
    with db(True) as c:
        c.execute('DELETE FROM challenges WHERE expires<=?',(now(),))
        c.execute('INSERT INTO challenges VALUES(?,?)',(digest(state),now()+300))
    res=RedirectResponse('https://accounts.google.com/o/oauth2/v2/auth?'+urlencode(dict(
        response_type='code',scope='openid email',client_id=client,redirect_uri=callback,
        state=state,nonce=digest(state),prompt='select_account')))
    if not request.cookies.get('__Host-install'):
        res.set_cookie('__Host-install',secrets.token_urlsafe(36),secure=True,httponly=True,samesite='lax',max_age=31536000)
    res.set_cookie('__Host-state',state,secure=True,httponly=True,samesite='lax',max_age=300)
    return res

def identity(code,state):
    r=httpx.post('https://oauth2.googleapis.com/token',data=dict(code=code,client_id=client,
        client_secret=secret,redirect_uri=callback,grant_type='authorization_code'),timeout=8)
    r.raise_for_status()
    token=r.json()['id_token']
    return verified(token,digest(state))

def verified(token,nonce):
    claims=jwt.decode(token,keys.get_signing_key_from_jwt(token).key,algorithms=['RS256'],
        audience=client,issuer=['https://accounts.google.com','accounts.google.com'],
        options={'require':['exp','iat','sub','email','nonce']})
    if claims['nonce']!=nonce or claims.get('email_verified') is not True:
        raise ValueError()
    if not claims['email'].lower().endswith('@gmail.com') and not claims.get('hd'):
        raise ValueError()
    return claims['email'].lower(),claims['sub']

@app.get('/callback')
def complete(request:Request, state:str='',code:str=''):
    if not client or not secret:
        raise HTTPException(503)
    if state.startswith('fcm.'):
        return finish_sender(request,state,code)
    denied=RedirectResponse('/?denied')
    if not code or not state or state!=request.cookies.get('__Host-state'):
        return denied
    with db(True) as c:
        if not c.execute('DELETE FROM challenges WHERE state=? AND expires>?',(digest(state),now())).rowcount:
            return denied
    try:
        email,sub=identity(code,state)
    except (jwt.PyJWTError,ValueError,KeyError,httpx.HTTPError):
        return denied
    return establish(email,sub,denied,key=request.cookies.get('__Host-install'))

def establish(email,sub,denied,native=False,key=None):
    with db(True) as c:
        user=c.execute('SELECT * FROM staff WHERE email=? AND active=1',(email,)).fetchone()
        if not user or user['sub'] not in (None,sub):
            access.log(c,user['id'] if user else 0,'Identitas ditolak',True)
            return denied
        try:
            if not access.check(c,user,key,native):
                return RedirectResponse('/?pending') if not native else None
            access.log(c,user['id'],'Login Android' if native else 'Login web')
            c.execute('UPDATE staff SET sub=? WHERE id=?',(sub,user['id']))
        except sqlite3.IntegrityError:
            return denied
        token=secrets.token_urlsafe(32)
        c.execute('DELETE FROM sessions WHERE expires<=?',(now(),))
        c.execute('INSERT INTO sessions VALUES(?,?,?)',(digest(token),user['id'],now()+43200))
    if native:
        return {'token':token}
    res=RedirectResponse('/')
    res.delete_cookie('__Host-state',secure=True)
    res.set_cookie(cookie,token,max_age=43200,secure=True,httponly=True,samesite='lax')
    return res

def auth(c,req,admin=False):
    row=c.execute("""SELECT staff.* FROM staff JOIN sessions ON uid=id
      WHERE token=? AND expires>? AND active=1""",(digest(req.cookies.get(cookie,'')),now())).fetchone()
    if not row:
        raise HTTPException(401)
    if admin and not row['admin']:
        raise HTTPException(403)
    return row

def finish(c,uid):
    presence.pending.pop(uid,None)
    c.execute("""UPDATE shifts SET finish=?,lat=NULL,lon=NULL,accuracy=NULL,observed=NULL,
        status='ended' WHERE uid=? AND finish IS NULL""",(now(),uid))

@app.get('/api/me')
def me(request:Request):
    with db() as c:
        u=auth(c,request)
        s=c.execute('SELECT id,start,EXISTS(SELECT 1 FROM opted WHERE sid=shifts.id) AS trail FROM shifts WHERE uid=? AND finish IS NULL',(u['id'],)).fetchone()
        return dict(id=u['id'],photo=bool(c.execute('select 1 from portraits where uid=?',(u['id'],)).fetchone()),owner=bool(u['admin'] and u['email']==os.environ['PRO_OWNER'].strip().lower()),account=digest('offline:'+str(u['id'])+u['email']),name=u['name'],admin=u['admin'],email=u['email'],shift=dict(s) if s else None)

@app.post('/api/logout')
async def logout(request:Request):
    with db(True) as c:
        u=auth(c,request)
        finish(c,u['id'])
        c.execute('DELETE FROM sessions WHERE token=?',(digest(request.cookies[cookie]),))
    notify(u['id'])
    res=RedirectResponse('/',303)
    res.delete_cookie(cookie,secure=True)
    return res

class Employee(BaseModel):
    email:str=Field(pattern=r'^[^@\s]+@[^@\s]+\.[^@\s]+$',max_length=254)
    name:str=Field(min_length=1,max_length=80)

@app.post('/api/staff')
async def add(request:Request,data:Employee):
    with db(True) as c:
        auth(c,request,True)
        try:
            c.execute('INSERT INTO staff(name,email) VALUES(?,?)',(data.name.strip(),data.email.lower()))
        except sqlite3.IntegrityError:
            raise HTTPException(409)
    notify()
    return True

@app.delete('/api/staff/{uid}')
async def revoke(uid:int,request:Request):
    with db(True) as c:
        auth(c,request,True)
        if not c.execute('UPDATE staff SET active=0 WHERE id=? AND admin=0 AND active=1',(uid,)).rowcount:
            raise HTTPException(404)
        finish(c,uid)
        c.execute('DELETE FROM sessions WHERE uid=?',(uid,))
    notify(uid)
    return True

class Fix(BaseModel):
    battery:int|None=Field(default=None,ge=0,le=100)
    mock:bool=False
    lat:float=Field(ge=-90,le=90)
    lon:float=Field(ge=-180,le=180)
    accuracy:float=Field(gt=0,le=100000)
    observed:float=Field(gt=0,allow_inf_nan=False)

import attendance_auth


@app.post('/api/punch/{action}')
def punch(action:str,request:Request):
    with db(True) as c:
        return attendance_auth.begin(c,auth(c,request),digest(request.cookies[cookie]),action,origin,now())

def verify_punch(c,u,request,action,proof):
    attendance_auth.verify(c,u,digest(request.cookies[cookie]),action,origin,now(),proof)

@app.post('/api/shift/{action}')
async def shift(action:str,request:Request,payload:dict|None=None):
    payload=payload or {}
    proof=payload.pop('proof',None)
    try:fix=Fix(**payload) if payload else None
    except ValueError:raise HTTPException(422)
    with db(True) as c:
        u=auth(c,request)
        if u['admin']:
            raise HTTPException(403)
        verify_punch(c,u,request,action,proof)
        if action=='start':
            if fix and fix.mock:
                operations.send(c,operations.owner(c),'check11',u['name']+' • Perangkat melaporkan simulasi lokasi saat absen. Periksa bersama karyawan.',False,'mockstart:'+str(u['id'])+':'+str(now()//600))
                from fastapi.responses import JSONResponse
                return JSONResponse({'detail':'Lokasi simulasi tidak diterima'},status_code=422)
            checked=now()
            operations.attendance(c,u['id'],checked,fix)
            if not c.execute('INSERT OR IGNORE INTO shifts(uid,start) VALUES(?,?)',(u['id'],checked)).rowcount:
                raise HTTPException(409)
            prior=c.execute('select finish from shifts where uid=? and finish is not null order by finish desc limit 1',(u['id'],)).fetchone()
            if prior and checked-prior[0]<300:
                operations.send(c,operations.owner(c),'check11',u['name']+' • Absen kembali kurang dari 5 menit setelah pulang. Periksa pergantian shift.',False,'recheck:'+str(u['id'])+':'+str(checked//300))
            c.execute('update sessions set expires=max(expires,?) where token=? and uid=?',(checked+86400,digest(request.cookies[cookie]),u['id']))
            request.state.renew=True
        elif action=='stop':
            finish(c,u['id'])
        else:
            raise HTTPException(404)
    notify(u['id'])
    return True

@app.post('/api/position/{sid}')
async def position(sid:int, request:Request, fix:Fix|None=None):
    with db(True) as c:
        u=auth(c,request)
        args=(sid,u['id'])
        if request.query_params.get("stop")=="1":
            r=c.execute("""UPDATE shifts SET lat=NULL,lon=NULL,accuracy=NULL,observed=NULL,status='waiting'
                WHERE id=? AND uid=? AND finish IS NULL""",args)
        elif fix and fix.mock:
            active=c.execute("SELECT 1 FROM shifts WHERE id=? AND uid=? AND finish IS NULL",args).fetchone()
            if not active:
                raise HTTPException(409)
            operations.send(c,operations.owner(c),'mock',u['name']+' • Android menandai lokasi simulasi. Titik diabaikan.',False,'mock:'+str(sid))
            c.execute("UPDATE shifts SET status='unavailable' WHERE id=?",(sid,))
            notify()
            return False
        elif fix is None:
            r=c.execute("UPDATE shifts SET status='unavailable' WHERE id=? AND uid=? AND finish IS NULL",args)
        else:
            if not -5<=time.time()-fix.observed<=45:
                raise HTTPException(422)
            previous=c.execute("select * from shifts where id=? and uid=? and finish is null",args).fetchone()
            if previous and tracking.jump(previous,fix):
                operations.send(c,operations.owner(c),'gps_check',u['name']+' • Perpindahan GPS tidak wajar. Periksa kualitas sinyal.',False,'jump:'+str(sid)+':'+str(now()//600))
            r=c.execute("""UPDATE shifts SET lat=?,lon=?,accuracy=?,observed=?,status='live'
              WHERE id=? AND uid=? AND finish IS NULL AND start<=? AND coalesce(observed,0)<?""",
              (fix.lat,fix.lon,fix.accuracy,fix.observed,*args,fix.observed,fix.observed))
        if not r.rowcount:
            raise HTTPException(409)
        if fix and request.query_params.get("stop")!="1":
            tracking.record(c,u,sid,fix,now())
            c.execute("insert or replace into charge values(?,?)",(sid,fix.battery))
    notify()
    return True

@app.get('/api/team')
def team(request:Request,company:str=""):
    require_owner(request)
    with db() as c:
        auth(c,request,True)
        return [dict(r) for r in c.execute("""SELECT staff.id,name,email,start,lat,lon,accuracy,observed,(select level from charge where sid=shifts.id) battery,exists(select 1 from portraits where uid=staff.id) photo,(select company from units where uid=staff.id) company,exists(select 1 from plans p join leave_plan l on l.pid=p.id join cases a on a.id=l.cid where p.uid=staff.id and a.state='approved' and (p.begin+25200)/86400=(unixepoch()+25200)/86400 and not exists(select 1 from shifts h where h.uid=staff.id and (h.start+25200)/86400=(unixepoch()+25200)/86400)) onleave,
          CASE WHEN status='live' AND observed<? THEN 'stale' ELSE coalesce(status,'off') END status
          FROM staff LEFT JOIN shifts ON staff.id=uid AND finish IS NULL
          WHERE active=1 AND admin=0 AND (?='' or coalesce(company,'—')=?) ORDER BY name""",(now()-60,company,company))]

@app.get('/api/events')
async def events(request:Request):
    with db() as c:
        viewer=auth(c,request)
    async def stream():
        event=asyncio.Event()
        listeners[event]=(viewer['id'],viewer['admin'])
        try:
            while True:
                event.clear()
                with db() as c:
                    try:
                        auth(c,request)
                    except HTTPException:
                        yield 'data: revoked\n\n'
                        return
                yield 'data: refresh\n\n'
                try:
                    await asyncio.wait_for(event.wait(),15)
                except TimeoutError:
                    pass
        finally:
            listeners.pop(event,None)
    return StreamingResponse(stream(),media_type='text/event-stream',headers={'X-Accel-Buffering':'no'})

@app.get('/leaflet.js')
def leaflet():
    return FileResponse(Path(os.environ.get('PRO_LEAFLET','/usr/share/javascript/leaflet')) / 'leaflet.js')

@app.get('/leaflet.css')
def styles():
    return FileResponse(Path(os.environ.get('PRO_LEAFLET','/usr/share/javascript/leaflet')) / 'leaflet.css')

@app.get('/api/history')
def history(request:Request,company:str=""):
    with db() as c:
        u=auth(c,request)
        return [dict(r) for r in c.execute("""SELECT name,start,finish FROM shifts JOIN staff ON uid=staff.id
            WHERE uid=? OR (?=1 AND (?='' OR coalesce((select company from units where units.uid=staff.id),'—')=?)) ORDER BY shifts.id DESC LIMIT 100""",(u['id'],u['admin'],company,company))]

import operations
operations.install(app,db,auth,notify,now,digest,cookie)

import teamwork, tracking
teamwork.install(app,db,auth,notify,now)
tracking.install(app,db,auth,notify,now)

import reports
reports.install(app,db,auth,now)

import presence
presence.install(app,db,auth,notify,now)

@app.get('/sw.js')
@app.get('/manifest.webmanifest')
@app.get('/pro.svg')
def shell(request:Request):
    return FileResponse(Path(__file__).with_name(request.url.path[1:]))

class Credential(BaseModel):
    installation:str=Field(default='',max_length=128)
    nonce:str=Field(min_length=32,max_length=128)
    token:str=Field(min_length=20,max_length=8192)

@app.post('/api/android/challenge')
def android_challenge():
    if not client:
        raise HTTPException(503)
    nonce=secrets.token_urlsafe(32)
    with db(True) as c:
        c.execute('DELETE FROM challenges WHERE expires<=?',(now(),))
        c.execute('INSERT INTO challenges VALUES(?,?)',(digest('android:'+nonce),now()+180))
    return dict(nonce=nonce,client=client)

@app.post('/api/android/signin')
def android_login(data:Credential):
    if not client:
        raise HTTPException(503)
    with db(True) as c:
        if not c.execute('DELETE FROM challenges WHERE state=? AND expires>?',(digest('android:'+data.nonce),now())).rowcount:
            raise HTTPException(403)
    try:
        email,sub=verified(data.token,data.nonce)
    except (jwt.PyJWTError,ValueError,KeyError,TypeError,AttributeError):
        raise HTTPException(403)
    result=establish(email,sub,None,True,data.installation)
    if not result:
        raise HTTPException(403)
    return result
access.install(app,db,auth,notify,finish)
with db() as c:c.executescript(attendance_auth.SCHEMA)

# Owner-only distribution and one-time server enrollment. No client can read the key.
def require_owner(request):
    with db() as c:
        user=auth(c,request,True)
        if not user['sub'] or user['email']!=os.environ['PRO_OWNER'].strip().lower():
            raise HTTPException(403)

@app.get('/android-pro.apk')
def release_apk(request:Request):
    try:require_owner(request)
    except HTTPException as e:
        if e.status_code==401 and 'text/html' in request.headers.get('accept',''):
            from fastapi.responses import HTMLResponse
            return HTMLResponse('<meta name="viewport" content="width=device-width,initial-scale=1"><h2>Performax Pro</h2><p>Masuk sebagai Owner, lalu pilih Profil → Unduh APK Android.</p><a href="/login">Masuk dengan Google</a>')
        raise
    apk=Path(__file__).with_name('Performax-Pro.apk')
    if not apk.is_file():
        raise HTTPException(404)
    return FileResponse(apk,media_type='application/vnd.android.package-archive',filename=apk.name)

def sender_version(target):
    import json
    if not target.exists():return ''
    raw=target.read_text()
    return digest(raw) if json.loads(raw).get('type')=='owner_oauth' else None

@app.get('/setup-fcm')
def setup_fcm(request:Request):
    from fastapi.responses import HTMLResponse
    try:require_owner(request)
    except HTTPException as e:
        if e.status_code==401 and 'text/html' in request.headers.get('accept',''):
            return HTMLResponse('<meta name="viewport" content="width=device-width,initial-scale=1"><h2>Performax Pro</h2><p>Masuk sebagai Owner, lalu pilih Profil → Pengaturan FCM.</p><a href="/login">Masuk dengan Google</a>')
        raise
    if Path(path).with_name('pro-sender.json').exists():
        renew=sender_version(Path(path).with_name('pro-sender.json'))
        msg={'failed':'Validasi gagal. Pengirim sebelumnya tetap tersimpan.','expired':'Sesi berakhir atau izin sudah berubah.','updated':'Izin baru berhasil divalidasi dan disimpan.'}.get(request.query_params.get('result'),'')
        form="""<p>Setelah OAuth RDC berstatus In production, perbarui izin pengiriman dengan akun Owner yang sama.</p>
        <form method=post action="/fcm-connect?renew=1"><button>Perbarui izin Google FCM</button></form>""" if renew else ''
        return HTMLResponse('<meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><main style="max-width:32rem;margin:3rem auto;font:17px/1.6 system-ui;color:#162844"><h2>Performax Pro · FCM</h2>Pengirim sudah terpasang. Unggahan dikunci.<p>'+msg+'</p>'+form+'<p><a href="/#profile">Kembali ke Profil</a></p></main>')
    has_web=Path(path).with_name('web-firebase-client').is_file()
    if has_web:
        msg={'failed':'Google belum memberi izin atau uji FCM gagal. Cek izin pengiriman di proyek RDC.','expired':'Sesi sudah berakhir. Silakan ulangi.'}.get(request.query_params.get('result'),'')
        return HTMLResponse("""<!doctype html><html lang=id><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
        <title>Performax Pro · Notifikasi</title>
        <style>body{font:17px/1.55 system-ui;color:#12394a;max-width:490px;margin:7vh auto;padding:24px}button{font:inherit;background:#006452;border:0;border-radius:14px;color:white;padding:14px 20px}strong{color:#952d1a}</style>
        <b>PERFORMAX PRO · OWNER</b><h2>Hubungkan notifikasi</h2><strong>RESULT</strong>
        <p>Gunakan akun pemilik RDC. Login karyawan tetap sama. Tidak perlu membuat kunci JSON.</p>
        <p>Jika disetujui, VPS Jakarta menyimpan token pembaruan agar dapat mengirim notifikasi saat Anda keluar. Aplikasi hanya mengirim ke proyek Radja Digital Creative. Izin Google dapat mencakup proyek lain yang bisa Anda akses.</p>
        <p>Izin dapat dicabut di akun Google. Jika aplikasi OAuth masih dalam mode pengujian, izin mungkin perlu diperbarui setelah 7 hari.</p>
        <form method=post action="/fcm-connect"><button>Hubungkan Google untuk FCM</button></form>
        <p><a href="/#profile">Kembali ke Profil</a></p></html>""".replace('RESULT',msg),headers={'Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"})
    res=HTMLResponse("""<!doctype html><html lang=id><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
    <title>Performax Pro • FCM</title><style>body{font:17px/1.6 system-ui;color:#12394a;max-width:460px;margin:9vh auto;padding:22px}button{display:block;font:inherit;margin:24px 0;border:0;border-radius:12px;background:#006452;color:white;padding:12px 20px}input{max-width:100%}</style>
    <b>PERFORMAX PRO</b><h2>Aktifkan pengirim FCM</h2>
    <p><a href="https://console.cloud.google.com/iam-admin/serviceaccounts?project=radja-digital-creative" target="_blank" rel="noopener">Akun layanan Google Cloud</a> · <a href="https://console.firebase.google.com/project/radja-digital-creative/settings/general" target="_blank" rel="noopener">Firebase Web</a></p>
    <p>Pilih JSON akun layanan performax-pro-fcm dari proyek Radja Digital Creative. Gunakan hanya izin pengiriman FCM. Server menguji izin tanpa mengirim pesan, lalu mengunci unggahan.</p>
    <label>JSON akun layanan<input type=file id=file></label>
    <p id=web>Konfigurasi Firebase Web siap.</p>
    <button id=go>Validasi dan simpan</button><p id=status role=status></p>
    <script>
    const btn=document.getElementById('go'),out=document.getElementById('status'),input=document.getElementById('file')
    const hasWeb=WEB_READY
    if(!hasWeb){
      document.getElementById('web').innerHTML='<label>Firebase Web apiKey <input id=webkey type=password autocomplete=off></label>'
      input.parentElement.hidden=true
      btn.textContent='Simpan konfigurasi Web'
    }
    btn.onclick=async()=>{
      let f=input.files[0]
      if(hasWeb&&(!f||f.size>16384)){out.textContent='Pilih file JSON akun layanan hingga 16 KB.';return}
      btn.disabled=true;out.textContent='Memeriksa…'
      try{
        const payload=hasWeb?{sender:JSON.parse(await f.text())}:{browser:document.getElementById('webkey').value.trim()}
        if(hasWeb && payload.sender.type!=='service_account'){out.textContent='Gunakan JSON akun layanan, bukan OAuth atau google-services.json.';return}
        const r=await fetch('/setup-fcm',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})
        if(r.ok){
          input.value=''
          if(!hasWeb){location.reload();return}
          btn.remove();out.textContent='Izin pengirim terverifikasi. Buka Profil untuk uji notifikasi.'
          const a=document.createElement('a');a.href='/#profile';a.textContent='Buka Profil';out.after(a)
        }else out.textContent=r.status===409?'Muat ulang halaman.':r.status===401?'Masuk kembali ke portal.':'Periksa proyek RDC, jenis file dan izin pengiriman FCM.'
      }catch(e){out.textContent=e instanceof SyntaxError?'Format JSON tidak valid.':'Periksa koneksi lalu coba lagi.'}finally{btn.disabled=false}
    }</script></html>""".replace('WEB_READY','true' if has_web else 'false'))
    res.headers['Content-Security-Policy']="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"
    return res

@app.post('/setup-fcm')
async def enroll_sender(request:Request):
    import json,tempfile
    from starlette.concurrency import run_in_threadpool
    from push import verify_sender
    require_owner(request)
    target=Path(path).with_name('pro-sender.json')
    if target.exists():raise HTTPException(409)
    if request.headers.get('content-type')!='application/json':raise HTTPException(415)
    data=bytearray()
    async for chunk in request.stream():
        if len(data)+len(chunk)>16384:raise HTTPException(413)
        data.extend(chunk)
    try:
        import re
        config=json.loads(data)
        web=target.with_name('web-firebase-client')
        if not web.exists():
            if set(config)!={'browser'} or not re.fullmatch(r'AIza[0-9A-Za-z_-]{35}',config['browser']):
                raise ValueError()
            require_owner(request)
            with web.open('x') as f:
                f.write(config['browser'])
            return True
        sender=await run_in_threadpool(verify_sender,config['sender'])
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422) from None
    require_owner(request)
    with tempfile.NamedTemporaryFile(mode='w',dir=target.parent) as f:
        json.dump(sender,f)
        f.flush()
        os.fsync(f.fileno())
        try:os.link(f.name,target)
        except FileExistsError:raise HTTPException(409)
    return True

@app.get('/api/browser-notifications')
def browser_fcm(request:Request):
    with db() as c:
        auth(c,request)
    key=Path(path).with_name('web-firebase-client')
    if not key.is_file() or not Path(path).with_name('pro-sender.json').is_file():
        return {'ready':False}
    return dict(ready=True,apiKey=key.read_text().strip(),appId='1:1085595093828:web:8f91aabdd89bc0cb316511',
                projectId='radja-digital-creative',messagingSenderId='1085595093828')


@app.post('/api/test-owner-push')
async def test_owner_push(request:Request):
    require_owner(request)
    if not Path(path).with_name('pro-sender.json').is_file():
        raise HTTPException(409,'Pengirim FCM belum terpasang. Buka Pengaturan FCM.')
    with db(True) as c:
        uid=auth(c,request,True)['id']
        count=c.execute('SELECT count(*) FROM devices d JOIN sessions s ON s.token=d.session WHERE d.uid=? AND s.uid=? AND s.expires>?',(uid,uid,now())).fetchone()[0]
        if not count:raise HTTPException(409,'Belum ada perangkat aktif. Aktifkan notifikasi dahulu.')
        if c.execute("SELECT 1 FROM inbox WHERE uid=? AND kind='owner_test' AND created>?",(uid,now()-60)).fetchone():
            raise HTTPException(429,'Tunggu satu menit sebelum menguji lagi.')
        operations.send(c,uid,'owner_test','Uji notifikasi Performax Pro untuk Owner.',False,secrets.token_hex(16))
    notify()
    return {'queued':count}


FCM_SCOPE='https://www.googleapis.com/auth/firebase.messaging'

@app.post('/fcm-connect')
def start_sender(request:Request):
    require_owner(request)
    target=Path(path).with_name('pro-sender.json')
    version=sender_version(target)
    if version is None or bool(version)!=(request.query_params.get('renew')=='1') or not target.with_name('web-firebase-client').is_file():
        raise HTTPException(409)
    state='fcm.'+secrets.token_urlsafe(32)
    sid=request.cookies[cookie]
    with db(True) as c:
        c.execute('DELETE FROM challenges WHERE expires<=?',(now(),))
        c.execute('INSERT INTO challenges VALUES(?,?)',(digest(sid+state+version),now()+600))
    return RedirectResponse('https://accounts.google.com/o/oauth2/v2/auth?'+urlencode(dict(
        client_id=client,redirect_uri=callback,response_type='code',scope='openid email '+FCM_SCOPE,
        access_type='offline',prompt='consent',state=state,nonce=digest(state),
        login_hint=os.environ['PRO_OWNER'].strip())),status_code=303)

def finish_sender(request,state,code):
    import json,tempfile
    from push import validate_refresh
    require_owner(request)
    sid=request.cookies[cookie]
    target=Path(path).with_name('pro-sender.json')
    version=sender_version(target)
    if version is None:raise HTTPException(409)
    with db(True) as c:
        valid=c.execute('DELETE FROM challenges WHERE state=? AND expires>?',(digest(sid+state+version),now())).rowcount
        owner=auth(c,request,True)
    if not valid:
        return RedirectResponse('/setup-fcm?result=expired')
    fail=RedirectResponse('/setup-fcm?result=failed')
    if not code:return fail
    try:
        r=httpx.post('https://oauth2.googleapis.com/token',data=dict(code=code,client_id=client,
            client_secret=secret,redirect_uri=callback,grant_type='authorization_code'),timeout=8)
        r.raise_for_status()
        data=r.json()
        email,sub=verified(data['id_token'],digest(state))
        if email!=owner['email'] or sub!=owner['sub'] or FCM_SCOPE not in data['scope'].split():
            return fail
        refresh=data['refresh_token']
        if not refresh or not validate_refresh(refresh,client,secret):return fail
    except Exception:
        return fail
    require_owner(request)
    with tempfile.NamedTemporaryFile(mode='w',dir=target.parent) as f:
        json.dump({'type':'owner_oauth','refresh_token':refresh},f)
        f.flush()
        os.fsync(f.fileno())
        with db(True) as c:
            auth(c,request,True)
            if sender_version(target)!=version:return RedirectResponse('/setup-fcm?result=expired')
            if version:
                staged=f.name+'.ready'
                os.link(f.name,staged)
                try:os.replace(staged,target)
                finally:
                    if os.path.exists(staged):os.unlink(staged)
                return RedirectResponse('/setup-fcm?result=updated')
            try:os.link(f.name,target)
            except FileExistsError:return RedirectResponse('/setup-fcm?result=expired')
    return RedirectResponse('/setup-fcm')

@app.post('/api/browser-test')
def browser_test(request:Request,data:dict):
    import push
    require_owner(request)
    mode=data.get('mode')
    if mode not in ('web','pwa'):raise HTTPException(422)
    sid=digest(request.cookies[cookie])
    proof=secrets.token_urlsafe(32)
    with db(True) as c:
        uid=auth(c,request,True)['id']
        device=c.execute('SELECT token FROM devices WHERE session=? AND uid=? AND token=?',
                         (sid,uid,str(data.get('push','')))).fetchone()
        if not device:raise HTTPException(409,'Aktifkan notifikasi di perangkat ini dahulu.')
        c.execute("""CREATE TABLE IF NOT EXISTS browser_tests(
          session TEXT, mode TEXT, proof TEXT UNIQUE, created INTEGER, shown INTEGER,
          PRIMARY KEY(session,mode))""")
        c.execute('DELETE FROM browser_tests WHERE created<?',(now()-86400,))
        if c.execute('SELECT 1 FROM browser_tests WHERE session=? AND mode=? AND created>?',
                     (sid,mode,now()-30)).fetchone():
            raise HTTPException(429,'Tunggu 30 detik sebelum menguji ulang.')
        c.execute('INSERT OR REPLACE INTO browser_tests VALUES(?,?,?,?,0)',(sid,mode,digest(proof),now()))
    try:accepted=push.probe_browser(device['token'],proof,mode)
    except Exception:accepted=False
    if not accepted:raise HTTPException(502,'FCM gagal menerima pengujian. Coba aktifkan ulang.')
    return True

@app.post('/api/browser-shown')
def browser_shown(request:Request,data:dict):
    require_owner(request)
    with db(True) as c:
        if not c.execute("SELECT 1 FROM sqlite_master WHERE name='browser_tests'").fetchone():
            raise HTTPException(409)
        if not c.execute("""UPDATE browser_tests SET shown=? WHERE session=? AND proof=?
            AND shown=0 AND created>?""",(now(),digest(request.cookies[cookie]),
            digest(str(data.get('proof',''))),now()-180)).rowcount:raise HTTPException(409)
    return True

# One ticket per new dynamic map. Position updates, zoom and map type reuse it.
def map_ticket(c, stamp):
    day=time.strftime('%Y-%m-%d', time.gmtime(stamp))
    c.execute('CREATE TABLE IF NOT EXISTS pro_map_usage(day TEXT PRIMARY KEY, loads INTEGER NOT NULL)')
    daily,rolling=c.execute('''SELECT coalesce(sum(CASE WHEN day=? THEN loads ELSE 0 END),0),
        coalesce(sum(loads),0) FROM pro_map_usage WHERE day>=?''',
        (day,time.strftime('%Y-%m-%d',time.gmtime(stamp-31*86400)))).fetchone()
    if daily>=100 or rolling>=2500:
        return False
    c.execute('INSERT INTO pro_map_usage VALUES(?,1) ON CONFLICT(day) DO UPDATE SET loads=loads+1',(day,))
    return True

@app.post('/api/map-ticket')
def load_owner_map(request: Request):
    import re
    require_owner(request)
    key=maps_config().get('web','')
    if not re.fullmatch(r'AIza[0-9A-Za-z_-]{35}',key):
        return {'state':'disabled'}
    with db(True) as c:
        if not map_ticket(c,now()):
            return {'state':'limit'}
    return {'state':'ok','key':key}

def maps_config():
    import json
    try:
        doc=json.loads(Path(path).with_name('owner-maps.json').read_text())
        if isinstance(doc,dict) and doc.get('restricted') is True:
            return doc
    except (OSError,ValueError):
        pass
    return {}

@app.get('/setup-maps')
def setup_maps(request:Request):
    from fastapi.responses import HTMLResponse
    try:require_owner(request)
    except HTTPException as e:
        if e.status_code==401 and 'text/html' in request.headers.get('accept',''):
            return HTMLResponse('<meta name="viewport" content="width=device-width,initial-scale=1"><h2>Performax Pro</h2>Masuk sebagai Owner, buka Profil → Google Maps. <a href="/login">Masuk dengan Google</a>')
        raise
    cfg=maps_config()
    status=('Kunci web tersimpan' if cfg.get('web') else 'Peta standar')+' · '+('Kunci Android menunggu build' if cfg.get('android') else 'Android belum diatur')
    return HTMLResponse("""<!doctype html><html lang=id><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
    <title>Performax Pro · Google Maps</title>
    <style>body{font:16px/1.55 system-ui;color:#16372f;background:#f4faf8;margin:5vh auto;padding:20px;max-width:520px}input,button{font:inherit}input[type=password],button{box-sizing:border-box;width:100%;border:1px solid #b6cfc5;border-radius:12px;padding:13px;margin:8px 0 18px}button{background:#00694e;color:white}code{overflow-wrap:anywhere}a{color:#00694e}</style>
    <b>PERFORMAX PRO · OWNER</b><h1>Google Maps</h1><strong>STATUS</strong>
    <p>Gunakan dua kunci baru yang berbeda. Kosongkan kolom untuk mempertahankan kunci lama. Kunci web dipakai saat peta dibuka. Android native memerlukan APK baru.</p>
    <p>Pro membatasi peta web hingga 100 pemuatan per hari UTC dan 2.500 dalam 32 hari berjalan. Periksa pemakaian akun penagihan bersama dan batas proyek di Google sebelum mengaktifkan.</p>
    <form method=post autocomplete=off>
    <label>Maps JavaScript API · khusus situs<br><code>https://performaxpro.radjadigitalcreative.com/*</code><input type=password name=web autocomplete=new-password maxlength=39 placeholder="Kunci web dan PWA"></label>
    <label>Maps SDK for Android · <code>id.rdc.performaxpro</code><br>SHA-1 <code>F9:CA:C5:9E:96:E0:73:E6:7D:79:B6:F0:91:DA:8A:F4:F7:FA:57:11</code><input type=password name=android autocomplete=new-password maxlength=39 placeholder="Kunci Android"></label>
    <label><input type=checkbox name=checked required> Saya telah membatasi kunci, mengecek kuota gratis dan mengatur batas di Google Cloud.</label>
    <button>Simpan konfigurasi</button></form>
    <form method=post><button name=disable value=yes>Nonaktifkan konfigurasi peta Pro</button></form>
    <a href="/#profile">Kembali ke Profil</a></html>""".replace('STATUS',status),headers={'Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"})

@app.post('/setup-maps')
async def save_maps(request:Request):
    import re,json,tempfile
    from urllib.parse import parse_qs
    require_owner(request)
    if request.headers.get('content-type','').split(';')[0]!='application/x-www-form-urlencoded':
        raise HTTPException(415)
    body=b''
    async for chunk in request.stream():
        body+=chunk
        if len(body)>1024:raise HTTPException(413)
    form=parse_qs(body.decode('utf-8','replace'))
    target=Path(path).with_name('owner-maps.json')
    require_owner(request)
    if form.get('disable')==['yes']:
        target.unlink(missing_ok=True)
    else:
        if form.get('checked')!=['on'] or not ('web' in form or 'android' in form):raise HTTPException(400)
        cfg=maps_config()
        for field in ('web','android'):
            if field in form:
                value=form[field][0].strip()
                if not re.fullmatch(r'AIza[A-Za-z0-9_-]{35}',value):raise HTTPException(400,'Format kunci salah')
                cfg[field]=value
        if cfg.get('web')==cfg.get('android'):raise HTTPException(400,'Pisahkan kunci web dan Android')
        cfg['restricted']=True
        with tempfile.NamedTemporaryFile(dir=target.parent,mode='w',delete=False) as out:
            json.dump(cfg,out)
        os.replace(out.name,target)
    return RedirectResponse('/setup-maps',status_code=303)

import workforce
workforce.install(app,db,auth,require_owner,now,notify)

import office
office.install(app,db,auth,require_owner,now,notify,finish)

import control
control.install(app,db,auth,require_owner,now,notify,Employee)
