"""Private work evidence, direct messages, checklists and supervisor reminders."""
import time
from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, Field
from operations import owner, send, valid

DDL="""
CREATE TABLE IF NOT EXISTS steps(id INTEGER PRIMARY KEY,jid INTEGER,label TEXT,done INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS by_job ON steps(jid);
CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY,jid INTEGER,author INTEGER,recipient INTEGER,body TEXT,created INTEGER);
CREATE INDEX IF NOT EXISTS by_thread ON notes(jid,id);
CREATE TABLE IF NOT EXISTS evidence(id INTEGER PRIMARY KEY,jid INTEGER,author INTEGER,ext TEXT,created INTEGER,data BLOB);
CREATE INDEX IF NOT EXISTS by_evidence ON evidence(jid);
CREATE TABLE IF NOT EXISTS recurring_steps(rid INTEGER,label TEXT);
CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY,minutes INTEGER,late INTEGER);
INSERT OR IGNORE INTO settings VALUES(1,0,15);
CREATE TABLE IF NOT EXISTS units(uid INTEGER PRIMARY KEY,company TEXT,branch TEXT,lead INTEGER);
"""
class Note(BaseModel):
    body:str=Field(min_length=1,max_length=1600)

class Policy(BaseModel):
    minutes:int=Field(ge=0,le=1440)
    late:int=Field(ge=0,le=1440)

class Unit(BaseModel):
    company:str=Field(min_length=1,max_length=70)
    branch:str=Field(min_length=1,max_length=70)
    lead:int=0

def job(c,u,jid):
    j=c.execute('SELECT * FROM jobs WHERE id=?',(jid,)).fetchone()
    if not j or not (u['admin'] or j['uid']==u['id']):
        raise HTTPException(404)
    return j

def escalate(c,t):
    policy=c.execute('SELECT * FROM settings WHERE id=1').fetchone()
    repeat=policy['minutes']*60
    for j in c.execute("""SELECT j.*,s.name,u.lead FROM jobs j JOIN staff s ON j.uid=s.id
        LEFT JOIN units u ON u.uid=j.uid WHERE s.active=1 AND j.state IN ('open','doing')"""):
        if t>=j['due']+60*policy['late']:
            for recipient in {owner(c),j['lead']} - {None,0}:
                send(c,recipient,'overdue',j['name']+' melewati tenggat • '+j['title'],True,'late:'+str(j['id']))
        if t>=j['due']+60*policy['late']+86400:
            send(c,owner(c),'overdue','Belum selesai setelah 24 jam • '+j['title'],True,'follow24:'+str(j['id']))
        if repeat and j['urgent'] and j['state']=='open':
            rule=c.execute("SELECT * FROM rules WHERE kind='urgent'").fetchone()
            age=t-j['created']-rule['minutes']*60
            if rule['enabled'] and age>=repeat:
                send(c,j['uid'],'repeat',rule['body'].replace('{nama}',j['name']).replace('{judul}',j['title']),
                     True,'again:%s:%s'%(j['id'],age//repeat))

def install(app,db,auth,notify,now):
    with db() as c:
        c.executescript(DDL)

    @app.get('/api/directory')
    def directory(request:Request):
        with db() as c:
            u=auth(c,request)
            return {'self':u['id'],'people':[dict(r) for r in c.execute("""SELECT id,name,admin FROM staff WHERE active=1
                    AND id!=? AND (admin=1 OR ?=1 OR id IN
                    (SELECT uid FROM units WHERE (company,branch) IN
                     (SELECT company,branch FROM units WHERE uid=?))) ORDER BY name""",(u['id'],u['admin'],u['id']))],
                'units':[dict(r) for r in c.execute('SELECT * FROM units')] if u['admin'] else [],
                'policy':dict(c.execute('SELECT * FROM settings').fetchone()) if u['admin'] else None}

    @app.post('/api/unit/{uid}')
    async def unit(request:Request,uid:int,data:Unit):
        with db(True) as c:
            auth(c,request,True)
            valid(c,uid)
            if data.lead:
                valid(c,data.lead)
                if data.lead==uid or not c.execute('SELECT 1 FROM units WHERE uid=? AND company=? AND branch=?',
                   (data.lead,data.company,data.branch)).fetchone():
                    raise HTTPException(422,'Pilih atasan yang sudah terdaftar di cabang tersebut')
            c.execute('UPDATE units SET lead=0 WHERE lead=? AND (company!=? OR branch!=?)',(uid,data.company,data.branch))
            if not data.company.strip() or not data.branch.strip():raise HTTPException(422)
            old=c.execute('select company from units where uid=?',(uid,)).fetchone()
            if old and old[0]==data.company:
                c.execute('update units set branch=?,lead=? where uid=?',(data.branch,data.lead,uid))
                import access
                access.log(c,uid,'Penempatan dalam perusahaan diperbarui • jabatan tetap')
            else:
                c.execute('INSERT OR REPLACE INTO units VALUES(?,?,?,?)',(uid,data.company,data.branch,data.lead))
        notify(uid)
        return True

    @app.post('/api/policy')
    async def policy(request:Request,data:Policy):
        with db(True) as c:
            auth(c,request,True)
            if 0<data.minutes<5:
                raise HTTPException(422,'Jeda minimum 5 menit')
            c.execute('UPDATE settings SET minutes=?,late=?',(data.minutes,data.late))
        return True

    def peer(c,u,target):
        r=c.execute('SELECT * FROM staff WHERE id=? AND active=1',(target,)).fetchone()
        if not r or u['id']==target:
            raise HTTPException(404)
        if not (u['admin'] or r['admin'] or c.execute("""SELECT 1 FROM units a JOIN units b
            ON a.company=b.company AND a.branch=b.branch WHERE a.uid=? AND b.uid=?""",(u['id'],target)).fetchone()):
            raise HTTPException(403)

    @app.get('/api/thread/{jid}')
    def thread(request:Request,jid:int,target:int=0):
        with db() as c:
            u=auth(c,request)
            out={}
            if jid:
                job(c,u,jid)
                out['steps']=[dict(x) for x in c.execute('SELECT * FROM steps WHERE jid=?',(jid,))]
                out['files']=[dict(x) for x in c.execute('SELECT id,ext,created FROM evidence WHERE jid=?',(jid,))]
            else:
                peer(c,u,target)
            out['messages']=[dict(x) for x in c.execute("""SELECT n.id,s.name,n.body,n.created FROM notes n
                JOIN staff s ON s.id=n.author WHERE jid=? AND (?!=0 OR (author=? AND recipient=?) OR
                (author=? AND recipient=?)) ORDER BY n.id DESC LIMIT 100""",(jid,jid,u['id'],target,target,u['id']))][::-1]
            return out

    @app.post('/api/thread/{jid}')
    async def note(request:Request,jid:int,data:Note,target:int=0):
        with db(True) as c:
            u=auth(c,request)
            if not data.body.strip():
                raise HTTPException(422)
            if jid:
                j=job(c,u,jid)
                target=j['uid'] if u['admin'] else owner(c)
            else:
                peer(c,u,target)
            c.execute('INSERT INTO notes(jid,author,recipient,body,created) VALUES(?,?,?,?,?)',
                      (jid,u['id'],target,data.body,now()))
            send(c,target,'discussion',u['name']+(' mengomentari '+j['title'] if jid else ' mengirim pesan pribadi.'))
        notify(target)
        return True

    @app.post('/api/step/{key}/{done}')
    async def check(request:Request,key:int,done:bool):
        with db(True) as c:
            u=auth(c,request)
            if not c.execute("""UPDATE steps SET done=? WHERE id=? AND jid IN
                 (SELECT id FROM jobs WHERE uid=? AND state IN ('open','doing'))""",(done,key,u['id'])).rowcount:
                raise HTTPException(403)
        notify(u['id'])
        return True

    @app.post('/api/proof/{jid}')
    async def upload(request:Request,jid:int):
        with db() as c:
            u=auth(c,request)
            job(c,u,jid)
        data=bytearray()
        async for chunk in request.stream():
            if len(data)+len(chunk)>8*1024*1024:
                raise HTTPException(413)
            data.extend(chunk)
        ext=next((k for sig,k in [(b'%PDF-','pdf'),(b'\xff\xd8\xff','jpg'),(b'\x89PNG\r\n\x1a\n','png')]
                  if data.startswith(sig)),'mp4' if data[4:8]==b'ftyp' else None)
        if not ext:
            raise HTTPException(415)
        with db(True) as c:
            u=auth(c,request)
            j=job(c,u,jid)
            if j['state'] not in ('open','doing') or u['id']!=j['uid']:
                raise HTTPException(403)
            if c.execute('SELECT count(*) FROM evidence WHERE jid=?',(jid,)).fetchone()[0]>=5:
                raise HTTPException(409,'Maksimum lima lampiran')
            c.execute('INSERT INTO evidence(jid,author,ext,created,data) VALUES(?,?,?,?,?)',(jid,u['id'],ext,now(),data))
            send(c,owner(c),'proof','Bukti baru • '+j['title'])
        notify()
        return True

    @app.get('/api/proof/{key}')
    def download(key:int,request:Request):
        with db() as c:
            u=auth(c,request)
            r=c.execute('SELECT jid,ext FROM evidence WHERE id=?',(key,)).fetchone()
            if not r:
                raise HTTPException(404)
            job(c,u,r['jid'])
            return Response(c.execute('SELECT data FROM evidence WHERE id=?',(key,)).fetchone()[0],
               media_type='application/octet-stream',headers={'Content-Disposition':f'attachment; filename="bukti-{key}.{r["ext"]}"'})
