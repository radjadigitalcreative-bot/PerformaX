"""Pro-only management summaries, heartbeat monitoring and offline submissions."""
import datetime as dt, json
from fastapi import Request,HTTPException
from pydantic import BaseModel,Field
from typing import Literal

schema="""
CREATE TABLE IF NOT EXISTS pulses(app TEXT PRIMARY KEY,last INTEGER,stale INTEGER);
CREATE TABLE IF NOT EXISTS receipts_offline(uid INTEGER,ref TEXT,PRIMARY KEY(uid,ref));
CREATE TABLE IF NOT EXISTS summaries(day INTEGER PRIMARY KEY,body TEXT);
"""
def dashboard(c,t):
    start=(t+25200)//86400*86400-25200
    rows=[dict(x) for x in c.execute("""SELECT coalesce(company,'Belum diatur') company,coalesce(branch,'–') branch,
    count(*) staff,sum(exists(select 1 from shifts where uid=s.id and finish is null)) working,
    sum(exists(select 1 from shifts where uid=s.id and start>=? and start<?)) present,
    sum((select count(*) from jobs where uid=s.id and state in ('open','doing') and due<?)) overdue,
    sum((select count(*) from jobs where uid=s.id and state='review')) review
    from staff s left join units u on s.id=u.uid where active=1 and admin=0 group by company,branch""",(start,start+86400,t))]
    leave=c.execute("""SELECT count(distinct p.uid) FROM plans p JOIN leave_plan l ON l.pid=p.id
      JOIN cases a ON a.id=l.cid JOIN staff s ON s.id=p.uid WHERE s.active=1 AND s.admin=0
      AND p.begin>=? AND p.begin<? AND a.state='approved'
      AND NOT EXISTS(SELECT 1 FROM shifts WHERE uid=p.uid AND start>=? AND start<?)""",
      (start,start+86400,start,start+86400)).fetchone()[0]
    present=sum(r['present'] for r in rows)
    import control
    counts=dict(present=present,leave=leave,**control.counts(c,t))
    return dict(attendance=counts,branches=rows,monitors=[dict(r) for r in c.execute("""select sources.app,p.last,p.stale,
      (select count(*) from incidents where app=sources.app and created>=?) incidents
      from sources left join pulses p on sources.app=p.app""",(start,))])

def pulse(c,app,t):
    from operations import send,owner
    old=c.execute('select stale from pulses where app=?',(app,)).fetchone()
    if old and old[0]:
        send(c,owner(c),'rdc',app+' kembali mengirim sinyal.')
    c.execute('insert or replace into pulses values(?,?,0)',(app,t))

def monitor(c,t):
    from operations import send,owner
    for r in c.execute('select app from pulses where stale=0 and last<?',(t-900,)).fetchall():
        c.execute('update pulses set stale=1 where app=?',(r[0],))
        send(c,owner(c),'rdc',r[0]+' tidak mengirim sinyal selama 15 menit. Periksa jaringan dan aplikasi.',True)

async def daily(db,t,ai,notify):
    from operations import send,owner
    day=(t+25200)//86400
    if (t+25200)%86400<17*3600:
        return
    with db() as c:
        if c.execute('select 1 from summaries where day=?',(day,)).fetchone():
            return
        rows=dashboard(c,t)['branches']
        if not rows:
            return
        body='Ringkasan WIB '+str(dt.date(1970,1,1)+dt.timedelta(days=day))+' • '+', '.join(
            label+' '+str(sum(r[k] for r in rows)) for k,label in [('staff','karyawan'),('present','sudah masuk'),('working','shift aktif'),('overdue','tugas terlambat'),('review','perlu ditinjau')])
        body+='\n'+workload(c,t)
        if any(r['review'] for r in rows):body+=' Tinjau hasil yang menunggu persetujuan.'
        if any(r['overdue'] for r in rows):body+=' Periksa hambatan dan sepakati tenggat baru.'
    try:
        body+='\nSaran AI • '+await ai('Saran singkat untuk tim tanpa penilaian individu. '+body)
    except HTTPException:
        pass
    with db(True) as c:
        if c.execute('insert or ignore into summaries values(?,?)',(day,body)).rowcount:
            send(c,owner(c),'daily',body)
    notify()

class Instruction(BaseModel):
    body:str=Field(min_length=3,max_length=500)
class Offline(BaseModel):
    account:str=Field(min_length=64,max_length=64)
    ref:str=Field(pattern='^[a-zA-Z0-9-]{16,64}$')
    kind:Literal['start','stop','report']
    observed:int
    body:str=Field(default='',max_length=350)

def install(app,db,auth,notify,now,ai):
    from operations import send,owner
    with db() as c:
        c.executescript(schema)
    @app.post('/api/offline')
    async def offline(request:Request,data:Offline):
        with db(True) as c:
            u=auth(c,request)
            if u['admin']:
                raise HTTPException(403)
            uid=u['id']
            import hashlib
            if data.account!=hashlib.sha256(("offline:"+str(uid)+u["email"]).encode()).hexdigest():
                raise HTTPException(403)
            if c.execute('select 1 from receipts_offline where uid=? and ref=?',(uid,data.ref)).fetchone():
                return True
            t=now()
            if not t-7*86400<=data.observed<=t+60:
                raise HTTPException(422,'Waktu di luar rentang tujuh hari')
            stamp=dt.datetime.fromtimestamp(data.observed,dt.timezone(dt.timedelta(hours=7))).strftime('%d/%m/%Y %H:%M')
            desc={'start':'Koreksi masuk','stop':'Koreksi pulang','report':'Laporan'}[data.kind]
            body=desc+(' • persetujuan mencatat absensi resmi • ' if data.kind!='report' else '')+' offline '+stamp+' WIB (waktu perangkat, belum diverifikasi) '+data.body
            c.execute('insert into receipts_offline values(?,?)',(uid,data.ref))
            c.execute("insert into cases(uid,kind,body,amount,created,state) values(?,?,?,0,?,'pending')",
                (uid,'report' if data.kind=='report' else 'appeal',body,t))
            if data.kind!='report':
                c.execute('insert into offline11 values(last_insert_rowid(),?,?)',(data.kind,data.observed))
            send(c,owner(c),'hr','Periksa pengajuan offline dari '+u['name'])
        notify()
        return True
    @app.post('/api/plan-job')
    async def plan(data:Instruction,request:Request):
        with db() as c:
            auth(c,request,True)
        raw=await ai('Buat hanya JSON {"title":"judul","steps":["langkah"],"hours":24,"urgent":false}. hours = durasi jam sampai tenggat. Instruksi: '+data.body)
        try:
            x=json.loads(raw[raw.index('{'):raw.rindex('}')+1])
            if not isinstance(x,dict) or not isinstance(x['title'],str) or not 0<len(x['title'])<=240 or type(x['hours'])!=int or not 1<=x['hours']<=720 or type(x['urgent'])!=bool or not isinstance(x['steps'],list) or not 1<=len(x['steps'])<=15 or not all(isinstance(s,str) and 0<len(s)<=180 for s in x['steps']):
                raise ValueError()
            return {k:x[k] for k in ('title','steps','hours','urgent')}
        except (ValueError,KeyError,TypeError):
            raise HTTPException(502,'Periksa draf secara manual')

def workload(c,t,company=''):
    """Local nearest-neighbour estimate for aggregate new tasks, never individual scoring."""
    day=(t+25200)//86400
    start=(day-84)*86400-25200
    counts={r[0]:r[1] for r in c.execute("""select (j.created+25200)/86400,count(*) from jobs j
        left join units u on j.uid=u.uid where j.created>=? and j.created<?
        and (?='' or coalesce(u.company,'—')=?) group by 1""",(start,day*86400-25200,company,company))}
    total=sum(counts.get(d,0) for d in range(day-7,day))
    previous=sum(counts.get(d,0) for d in range(day-14,day-7))
    note=f'Tugas baru dalam 7 hari penuh: {total}. Pekan sebelumnya: {previous}.'
    if len(counts)<14 or day-min(counts)<28:
        return note+' Data belum cukup untuk proyeksi.'
    # Seven-day blocks, matching preceding weekly totals and daily patterns.
    def distance(d):
        return sum((counts.get(day-i,0)-counts.get(d-i,0))**2 for i in range(1,8))
    samples=sorted(range(day-7,min(counts)+6,-7),key=distance)[:3]
    if len(samples)<3:return note
    estimate=round(sum(sum(counts.get(d+i,0) for i in range(7)) for d in samples)/len(samples))
    return note+f' Perkiraan 7 hari ke depan: {estimate} tugas baru berdasarkan 3 pekan serupa.'
