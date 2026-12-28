import os
"""Opt-in shift trails. Older fixes never update the live map."""
import math
from fastapi import HTTPException,Request
from pydantic import BaseModel,Field
from operations import owner,send

DDL="""
CREATE TABLE IF NOT EXISTS opted(sid INTEGER PRIMARY KEY,since REAL);
CREATE TABLE IF NOT EXISTS trail(sid INTEGER,observed REAL,lat REAL,lon REAL,accuracy REAL,PRIMARY KEY(sid,observed));
CREATE INDEX IF NOT EXISTS trail_age ON trail(observed);
CREATE TABLE IF NOT EXISTS boundary(sid INTEGER PRIMARY KEY,outside INTEGER);
"""
class Sample(BaseModel):
    lat:float=Field(ge=-90,le=90)
    lon:float=Field(ge=-180,le=180)
    observed:float=Field(gt=0,allow_inf_nan=False)
    accuracy:float=Field(gt=0,le=100000)

def cleanup(c,t):
    c.execute('DELETE FROM trail WHERE observed<?',(t-7*86400,))
    c.execute('DELETE FROM opted WHERE sid IN (SELECT id FROM shifts WHERE finish IS NOT NULL)')
    c.execute('DELETE FROM boundary WHERE sid IN (SELECT id FROM shifts WHERE finish IS NOT NULL)')

def record(c,u,sid,fix,t,live=True):
    consent=c.execute('SELECT since FROM opted WHERE sid=?',(sid,)).fetchone()
    if consent and consent[0]<=fix.observed<=t+5:
        c.execute('''INSERT OR IGNORE INTO trail SELECT ?,?,?,?,? WHERE NOT EXISTS
          (SELECT 1 FROM trail WHERE sid=? AND observed BETWEEN ? AND ?)''',
          (sid,fix.observed,fix.lat,fix.lon,fix.accuracy,sid,fix.observed-29,fix.observed+29))
    if not live:
        return
    import office
    start=c.execute('select start from shifts where id=? and uid=?',(sid,u['id'])).fetchone()
    p=office.window(c,u['id'],start[0]) if start else None
    site=office.site_for(c,u['id'],p['branch']) if p else None
    if not site:
        return
    a,b,x,y=map(math.radians,(site['lat'],site['lon'],fix.lat,fix.lon))
    d=12742000*math.asin(math.sqrt(min(1,math.sin((a-x)/2)**2+math.cos(a)*math.cos(x)*math.sin((b-y)/2)**2)))
    if abs(d-site['radius'])<=fix.accuracy:
        return
    outside=int(d>site['radius'])
    prev=c.execute('SELECT outside FROM boundary WHERE sid=?',(sid,)).fetchone()
    if prev and prev[0] and not outside:
        send(c,owner(c),"boundary",u["name"]+" kembali ke radius "+site["name"],False,"return:%s:%s"%(sid,t//300))
    if outside and not (prev and prev[0]):
        send(c,owner(c),'boundary',u['name']+' terdeteksi di luar radius '+site['name']+'. Verifikasi dengan karyawan.',False,'radius:%s:%s'%(sid,t//300))
    c.execute('INSERT OR REPLACE INTO boundary VALUES(?,?)',(sid,outside))

def install(app,db,auth,notify,now):
    with db() as c:
        c.executescript(DDL)

    def active(c,u,sid):
        if not c.execute('SELECT 1 FROM shifts WHERE id=? AND uid=? AND finish IS NULL',(sid,u['id'])).fetchone():
            raise HTTPException(409)

    @app.post('/api/trail/{sid}/consent/{enabled}')
    async def consent(request:Request,sid:int,enabled:bool):
        with db(True) as c:
            u=auth(c,request)
            active(c,u,sid)
            if enabled:
                c.execute('INSERT OR IGNORE INTO opted VALUES(?,?)',(sid,now()))
            else:
                c.execute('DELETE FROM opted WHERE sid=?',(sid,))
                c.execute('DELETE FROM trail WHERE sid=?',(sid,))
        notify(u['id'])
        return True

    @app.post('/api/trail/{sid}/sync')
    async def sync(request:Request,sid:int,batch:list[Sample]):
        if len(batch)>120:
            raise HTTPException(413)
        with db(True) as c:
            u=auth(c,request)
            active(c,u,sid)
            if not c.execute('SELECT 1 FROM opted WHERE sid=?',(sid,)).fetchone():
                raise HTTPException(403)
            t=now()
            for fix in batch:
                if t-3600<=fix.observed<t+1:
                    record(c,u,sid,fix,t,False)
        return True

    @app.get('/api/trail/{uid}')
    def trail(request:Request,uid:int):
        with db() as c:
            u=auth(c,request)
            if not u['sub'] or not u['admin'] or u['email']!=os.environ['PRO_OWNER'].strip().lower():
                raise HTTPException(403)
            return [dict(r) for r in c.execute('''SELECT sid,observed,lat,lon,accuracy FROM trail
                JOIN (SELECT id,uid FROM shifts) s ON s.id=sid WHERE s.uid=? AND observed>=?
                ORDER BY observed DESC LIMIT 20000''',(uid,now()-7*86400,))]

def jump(old,fix):
    if old['observed'] is None or old['lat'] is None:
        return False
    elapsed=fix.observed-old['observed']
    if not 0<elapsed<180:
        return False
    a,b,x,y=map(math.radians,(old['lat'],old['lon'],fix.lat,fix.lon))
    d=12742000*math.asin(math.sqrt(min(1,math.sin((a-x)/2)**2+math.cos(a)*math.cos(x)*math.sin((b-y)/2)**2)))
    return d-old['accuracy']-fix.accuracy>max(500,elapsed*90)
