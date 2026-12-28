"""Owner operations and scope checks. All calendar boundaries use WIB."""
import json,datetime as dt
from fastapi import Request,HTTPException
from pydantic import BaseModel,Field
from typing import Literal

WIB=dt.timezone(dt.timedelta(hours=7))
def company(c,uid):
    r=c.execute('select company from units where uid=?',(uid,)).fetchone()
    return r[0] if r else ''

def window(c,uid,t):
    return c.execute("""select * from plans where uid=? and begin<=? and end>?
      order by begin limit 1""",(uid,t+3600,t)).fetchone()

def sites(c,co):
    return [dict(x) for x in c.execute("select * from geo10 where ?='' or company=? order by company,name",(co,co))]

def site_for(c,uid,name):
    return c.execute("select * from geo10 where company=? and name=?",(company(c,uid),name.strip())).fetchone()

def require_placement():
    return ai_path().with_name("require-placement").exists()

def gate(c,uid,t):
    p=window(c,uid,t)
    if p:
        if c.execute("select 1 from leave_plan join cases on cid=cases.id where pid=? and state='approved'",(p['id'],)).fetchone():
            raise HTTPException(409,'Cuti disetujui untuk jadwal ini')
        branch=p['branch']
    else:
        if c.execute("select 1 from plans where uid=? and end>?",(uid,t)).fetchone():
            raise HTTPException(409,'Absen dibuka 60 menit sebelum jadwal.')
        unit=c.execute('select branch from units where uid=?',(uid,)).fetchone()
        if not unit:
            if require_placement():raise HTTPException(409,"Owner perlu mengatur penempatan dan titik GPS sebelum absen.")
            if c.execute('select 1 from plans where uid=?',(uid,)).fetchone():raise HTTPException(409,'Hubungi Owner untuk jadwal berikutnya.')
            return None
        branch=unit[0]
    site=site_for(c,uid,branch)
    if not site:
        raise HTTPException(409,'Titik cabang belum diatur untuk perusahaan ini. Hubungi Owner.')
    return site

def set_site(c,data):
    co=data.company.strip()
    if co and not c.execute('select 1 from units where company=?',(co,)).fetchone():raise HTTPException(422,'Perusahaan belum terdaftar.')

    if not data.name.strip():raise HTTPException(422)
    c.execute('insert or replace into geo10 values(?,?,?,?,?)',(co,data.name.strip(),data.lat,data.lon,data.radius))

def unlocked(c,uid,month):
    if c.execute('select 1 from payroll10 where uid=? and month=? and snapshot is not null',(uid,month)).fetchone():
        raise HTTPException(409,'Periode gaji terkunci. Buka kunci terlebih dahulu.')

def leave(c,uid,year):
    limit=c.execute('select quota from quotas10 where uid=? and year=?',(uid,year)).fetchone()
    used=c.execute("""select count(distinct p.id) from plans p join leave_plan l on l.pid=p.id join cases a on a.id=l.cid
        where p.uid=? and a.state='approved' and strftime('%Y',p.begin,'unixepoch','+7 hours')=?""",(uid,str(year))).fetchone()[0]
    return dict(used=used,quota=limit[0] if limit else None)

def check_leave(c,cid):
    p=c.execute('select p.* from plans p join leave_plan l on p.id=l.pid where l.cid=?',(cid,)).fetchone()
    if p:
        x=leave(c,p['uid'],dt.datetime.fromtimestamp(p['begin'],WIB).year)
        if x['quota']!=None and x['used']>=x['quota']:raise HTTPException(409,'Saldo cuti habis.')

def reminders(c,t,remind,send,recipient):
    for x in c.execute("""select s.id,s.uid,a.name,s.start from shifts s join staff a on s.uid=a.id where a.active and s.finish is null"""):
        p=window(c,x['uid'],x['start'])
        end=p['end'] if p else x['start']+43200
        if t>=end:remind(c,'checkout',x,x['id'],t-end)
    today=dt.datetime.fromtimestamp(t,WIB).date()
    for x in c.execute("""select name,uid,expires,trial from staff s join personnel p on s.id=p.uid
          left join trials10 using(uid) where s.active"""):
        for k,title in [('expires','Kontrak'),('trial','Masa percobaan')]:
            if not x[k]:continue
            days=(dt.date.fromisoformat(x[k])-today).days
            if 0<=days<=30:
                bucket=next(b for b in (0,1,7,30) if days<=b)
                send(c,recipient,'contract',f"{title} • {x['name']} berakhir {x[k]}",False,f"{k}:{x['uid']}:{x[k]}:{bucket}")

def review(c,j,action,send):
    r=c.execute('select * from review10 where jid=?',(j['id'],)).fetchone()
    if not r:return
    if not c.execute('''select 1 from units n join units l on n.company=l.company and n.lead=l.uid
            join staff s on s.id=l.uid where n.uid=? and l.uid=? and s.active''',(j['uid'],r['lead'])).fetchone():
        c.execute('delete from review10 where jid=?',(j['id'],))
        return
    if action in ('return','submit'):
        c.execute('update review10 set approved=0 where jid=?',(j['id'],))
    if action=='submit':send(c,r['lead'],'task','Tinjau tugas • '+j['title'])
    if action=='approve' and not r['approved']:raise HTTPException(409,'Menunggu persetujuan atasan.')

class Pay(BaseModel):
    thr:int=Field(ge=0,le=10**11)
    bpjs:int=Field(ge=0,le=10**11)
    tax:int=Field(ge=0,le=10**11)
    action:Literal['save','lock','unlock']
class Policy(BaseModel):
    year:int=Field(ge=2000,le=2100)
    quota:int|None=Field(default=None,ge=0,le=366)
    trial:dt.date|None=None
class Group(BaseModel):
    company:str=Field(max_length=70)
    division:str=Field(default='',max_length=80)
    body:str=Field(min_length=1,max_length=700)
class Ack(BaseModel):
    ids:list[int]=Field(max_length=100)

def install(app,db,auth,require_owner,now,notify,finish):
    import operations as op, reports, access, manager
    with db(True) as c:
        c.executescript("""
        create table if not exists geo10(company text,name text,lat real,lon real,radius integer,primary key(company,name));
        create table if not exists payroll10(uid integer,month text,thr integer,bpjs integer,tax integer,snapshot text,primary key(uid,month));
        create table if not exists quotas10(uid integer,year integer,quota integer,primary key(uid,year));
        create table if not exists trials10(uid integer primary key,trial text);
        create table if not exists review10(jid integer primary key,lead integer,approved integer default 0);
        create table if not exists received10(mid integer primary key,t integer);
        create table if not exists rooms10(id integer primary key,company text,division text,author integer,body text,t integer);
        create table if not exists once10(id integer primary key);
        create index if not exists rooms10scope on rooms10(company,division,id);
        """)
        if c.execute('insert or ignore into once10 values(1)').rowcount:
            for x in c.execute('select * from sites'):
                cos={r[0] for r in c.execute("""select company from units where branch=? or uid in
                    (select uid from plans where branch=?)""",(x['name'],x['name']))}
                for co in (['']+list(cos) if len(cos)<=1 else ['']):
                    c.execute('insert or ignore into geo10 values(?,?,?,?,?)',(co,*x))

    @app.get('/api/window')
    def current(request:Request):
        with db() as c:
            u=auth(c,request)
            try:return dict(allowed=True,gps=bool(gate(c,u['id'],now())))
            except HTTPException as e:return dict(allowed=False,message=e.detail)

    @app.post('/api/received')
    def received(request:Request,d:Ack):
        with db(True) as c:
            uid=auth(c,request)['id']
            c.executemany('insert or ignore into received10 select id,? from inbox where uid=? and id=?',[(now(),uid,i) for i in d.ids])
        return True

    @app.post('/api/pay10/{month}/{uid}')
    def pay(month:str,uid:int,d:Pay,request:Request):
        require_owner(request)
        reports.period(month)
        with db(True) as c:
            u=auth(c,request,True)
            op.valid(c,uid)
            if d.action=='unlock':
                if not c.execute('update payroll10 set snapshot=null where uid=? and month=? and snapshot is not null',(uid,month)).rowcount:raise HTTPException(409)
            else:
                unlocked(c,uid,month)
                c.execute('insert or replace into payroll10 values(?,?,?,?,?,null)',(uid,month,d.thr,d.bpjs,d.tax))
                if d.action=='lock':
                    row=next(x for x in reports.calculate(c,month,u,now()) if x['id']==uid)
                    c.execute('update payroll10 set snapshot=? where uid=? and month=?',(json.dumps(row),uid,month))
            access.log(c,u['id'],f'Gaji {d.action} #{uid} {month} THR {d.thr} BPJS {d.bpjs} PPh {d.tax}')
        return True

    @app.post('/api/policy10/{uid}')
    def personnel(uid:int,d:Policy,request:Request):
        require_owner(request)
        with db(True) as c:
            u=auth(c,request,True)
            op.valid(c,uid)
            if d.quota!=None and d.quota<leave(c,uid,d.year)['used']:raise HTTPException(409,'Kuota di bawah jumlah disetujui.')
            c.execute('insert or replace into quotas10 values(?,?,?)',(uid,d.year,d.quota))
            c.execute('insert or replace into trials10 values(?,?)',(uid,d.trial.isoformat() if d.trial else None))
            access.log(c,u['id'],f'Kebijakan cuti dan percobaan #{uid} {d.year}')
        return True

    @app.post('/api/flow/{jid}/{act}/{target}')
    async def flow(jid:int,act:Literal['delegate','route','approve','return','cancel'],target:int,request:Request):
        if act in ('delegate','route','cancel'):require_owner(request)
        with db(True) as c:
            u=auth(c,request)
            j=c.execute('select * from jobs where id=?',(jid,)).fetchone()
            if not j:raise HTTPException(404)
            uid=j['uid']
            if act=='delegate':
                if j['state']!='open' or uid==target or not company(c,uid) or company(c,uid)!=company(c,target):raise HTTPException(409,'Delegasi hanya untuk tugas baru di perusahaan yang sama.')
                op.valid(c,target)
                if c.execute('select 1 from notes where jid=? union all select 1 from evidence where jid=?',(jid,jid)).fetchone():raise HTTPException(409,'Sudah ada diskusi atau bukti.')
                c.execute('update jobs set uid=? where id=?',(target,jid))
                c.execute('delete from review10 where jid=?',(jid,))
                op.send(c,target,'task','Delegasi • '+j['title'],j['urgent'])
                op.send(c,uid,'task','Tugas dialihkan • '+j['title'])
            elif act in ('route','cancel'):
                if j['state']=='done':raise HTTPException(409)
                if act=='cancel':c.execute('delete from review10 where jid=?',(jid,))
                else:
                    r=c.execute('select lead from units where uid=?',(uid,)).fetchone()
                    if not r or not r[0] or company(c,r[0])!=company(c,uid):raise HTTPException(409,'Atur atasan dalam perusahaan yang sama.')
                    op.valid(c,r[0])
                    c.execute('insert or replace into review10 values(?,?,0)',(jid,r[0]))
                    if j['state']=='review':op.send(c,r[0],'task','Tinjau • '+j['title'])
            else:
                if not c.execute("""select 1 from review10 r join units n on n.lead=r.lead where r.jid=? and n.uid=? and r.lead=? and not r.approved""",(jid,uid,u['id'])).fetchone() or company(c,u['id'])!=company(c,uid):raise HTTPException(403)
                if j['state']!='review':raise HTTPException(409)
                if act=='approve':c.execute('update review10 set approved=1 where jid=?',(jid,))
                else:c.execute("update jobs set state='doing' where id=?",(jid,))
                op.send(c,uid,'task',('Atasan menyetujui • ' if act=='approve' else 'Perbaiki pekerjaan • ')+j['title'])
                op.send(c,op.owner(c),'task','Tinjauan atasan • '+j['title'])
            access.log(c,u['id'],f'Tugas #{jid} {act} #{target}')
        notify(uid)
        if act=='delegate':notify(target)
        return True

    def rooms(c,u):
        result=set()
        for r in c.execute("""select n.company,coalesce(p.division,'') division from units n join staff s on n.uid=s.id
             left join personnel p on p.uid=n.uid where s.active and (? or n.uid=?)""",(u['admin'],u['id'])):
            result.add((r[0],''));result.add(tuple(r))
        return sorted(result)

    @app.post('/api/room')
    async def room(d:Group,request:Request):
        with db(True) as c:
            u=auth(c,request)
            if (d.company,d.division) not in rooms(c,u):raise HTTPException(403)
            c.execute('insert into rooms10(company,division,author,body,t) values(?,?,?,?,?)',(d.company,d.division,u['id'],d.body,now()))
            ids=[r[0] for r in c.execute("""select s.id from staff s left join units n on n.uid=s.id left join personnel p on s.id=p.uid
                where s.active and s.id!=? and (s.admin or (n.company=? and (?='' or p.division=?)))""",(u['id'],d.company,d.division,d.division))]
            for uid in ids:op.send(c,uid,'group','Pesan baru di grup • '+d.company+' '+d.division)
        for i in ids:notify(i)
        return True

    @app.get('/api/room')
    def messages(request:Request,company:str,division:str='',before:int=0):
        with db() as c:
            u=auth(c,request)
            if (company,division) not in rooms(c,u):raise HTTPException(403)
            return [dict(r) for r in c.execute("""select g.id,s.name,g.body,g.t from rooms10 g join staff s on g.author=s.id
               where g.company=? and g.division=? and (?=0 or g.id<?) order by g.id desc limit 30""",(company,division,before,before))]

    @app.get('/api/archive/{kind}')
    def archive(kind:Literal['jobs','plans','cases','inbox','shifts','status'],request:Request,before:int=0,co:str=''):
        with db() as c:
            u=auth(c,request)
            if kind=='status':
                if not u['admin']:raise HTTPException(403)
                return [dict(x) for x in c.execute("""select i.id,i.created,s.name,i.body,i.seen,r.t from inbox i join staff s on s.id=i.uid left join received10 r on r.mid=i.id
                where i.kind in ('owner','group','task') and (?=0 or i.id<?) and (?='' or i.uid in (select uid from units where company=?)) order by i.id desc limit 40""",(before,before,co,co))]
            keys={'jobs':'title,due,state','plans':'branch,begin,end','cases':'kind,body,state,created','inbox':'body,kind,seen,created','shifts':'start,finish'}
            return [dict(x) for x in c.execute(f"""select a.id,s.name,{keys[kind]} from {kind} a join staff s on s.id=a.uid where (? or a.uid=?)
                and (?=0 or a.id<?) and (?='' or a.uid in (select uid from units where company=?)) order by a.id desc limit 40""",
                (u['admin'] and kind!='inbox',u['id'],before,before,co,co))]

    @app.get('/api/office/{month}')
    def dashboard(month:str,request:Request,co:str=''):
        begin,end=reports.period(month)
        year=int(month[:4])
        t=now()
        with db() as c:
            u=auth(c,request)
            if u['admin']:require_owner(request)
            else:co=''
            c.execute('begin')
            people=[dict(r) for r in c.execute("""select s.id,s.name,coalesce(n.company,'—') company,p.expires,q.trial from staff s left join units n on n.uid=s.id
                left join personnel p on p.uid=s.id left join trials10 q on q.uid=s.id where not s.admin and s.active and (? or s.id=?)
                and (?='' or coalesce(n.company,'—')=?) order by s.name""",(u['admin'],u['id'],co,co))]
            trend={}
            for r in people:
                r.update(leave(c,r['id'],year))
                trend[r['id']]=[0]*12
            for uid,m,v in c.execute("""select uid,strftime('%m',created,'unixepoch','+7 hours'),sum(amount) from cases where kind='kpi'
                and state='posted' and strftime('%Y',created,'unixepoch','+7 hours')=? and (? or uid=?) group by 1,2""",(str(year),u['admin'],u['id'])):
                if uid in trend:trend[uid][int(m)-1]=v
            rows=[r for r in reports.calculate(c,month,u,t) if not co or r['company']==co]
            result=dict(people=people,trend=trend,rooms=[p for p in rooms(c,u) if not co or p[0]==co],pay=rows)
            result['queue']=[dict(r) for r in c.execute("""select j.id,j.title,j.proof,s.name from review10 r join jobs j on j.id=r.jid join units n on n.uid=j.uid
                join staff s on s.id=j.uid where r.lead=? and n.lead=r.lead and j.state='review' and not r.approved and n.company=?""",(u['id'],company(c,u['id'])))]
            if u['admin']:
                result['jobs']=[dict(r) for r in c.execute("""select j.id,j.uid,j.title,j.state,r.lead,r.approved,j.due from jobs j left join review10 r on j.id=r.jid
                    left join units n on n.uid=j.uid where j.state!='done' and (?='' or coalesce(n.company,'—')=?) order by j.due""",(co,co))]
                result['branches']=[r for r in manager.dashboard(c,t)['branches'] if not co or r['company']==co]
                result['audit']=[dict(x) for x in c.execute('select uid,event,created from activity order by id desc limit 80')]
                url,key,model=ai_config()
                result['ai']=bool(key)
                result['aiModel']=model if key else ''
                result['trendNote']=manager.workload(c,t,co)
                result['pending']=sum(c.execute(f"select count(*) from {tab} a left join units n on n.uid=a.uid where a.state='pending' and (?='' or coalesce(n.company,'—')=?)",(co,co)).fetchone()[0] for tab in ['cases','corrections'])
                result['late']=c.execute("""select count(distinct p.uid) from plans p left join units n on n.uid=p.uid where
                    (p.begin+25200)/86400=(?+25200)/86400 and (select min(start) from shifts s where s.uid=p.uid and start>=p.begin-3600 and start<p.end)>p.begin+59
                    and (?='' or coalesce(n.company,'—')=?)""",(t,co,co)).fetchone()[0]
            return result

    @app.post('/api/supervisor-config')
    async def config(request:Request):
        import os,tempfile,re,httpx
        require_owner(request)
        d=await request.json()
        target=ai_path()
        if d.get('remove') is True:
            target.unlink(missing_ok=True)
            return True
        key=d.get('key','').strip()
        model=d.get('model','').strip()
        provider=d.get('provider','gemini')
        if provider not in ('zai','gemini') or not re.fullmatch('[a-zA-Z0-9._-]{12,250}',key) or not re.fullmatch(('glm-' if provider=='zai' else 'gemini-')+'[a-zA-Z0-9._-]{1,80}',model):
            raise HTTPException(422,'Periksa kunci dan nama model sesuai penyedia.')
        try:
            async with httpx.AsyncClient(timeout=20) as h:
                if provider=='zai':
                    r=await h.post(ZAI,headers={'Authorization':'Bearer '+key},json={'model':model,'thinking':{'type':'disabled'},'max_tokens':128,'messages':[{'role':'user','content':'Balas singkat: siap.'}]})
                    if r.status_code!=200:
                        try:code=str(r.json()['error']['code'])
                        except (ValueError,KeyError,TypeError):code=''
                        msg={'1113':'Saldo atau paket API tidak tersedia.','1211':'Nama model tidak dikenali. Coba glm-4.5-flash.','1212':'Model ini tidak mendukung chat.','1210':'Parameter API tidak sesuai.','1214':'Nilai parameter API ditolak.'}.get(code)
                        if not msg:
                            if r.status_code in (401,403):msg='Periksa izin Standard API Key dan akses model.'
                            elif r.status_code==429:msg='Batas permintaan tercapai. Coba lagi nanti.'
                            elif r.status_code>=500:msg='Layanan sedang bermasalah. Coba lagi nanti.'
                            else:msg='Periksa akses model dan jenis kunci API.'
                        label=str(r.status_code)+('/'+code if re.fullmatch('[0-9]{3,5}',code) else '')
                        raise HTTPException(422,'Z.ai '+label+' • '+msg)
                    try:answer(r)
                    except (ValueError,KeyError,TypeError,IndexError):raise HTTPException(422,'Z.ai tidak mengembalikan teks. Periksa model.')
                else:
                    r=await h.get('https://generativelanguage.googleapis.com/v1beta/models/'+model,headers={'x-goog-api-key':key})
                    if r.status_code!=200 or 'generateContent' not in r.json().get('supportedGenerationMethods',[]):raise HTTPException(422,'Akses ke model tidak dapat diverifikasi.')
        except (httpx.HTTPError,ValueError,KeyError,TypeError,IndexError):raise HTTPException(503,'Layanan AI belum terhubung.')
        require_owner(request)
        with tempfile.NamedTemporaryFile(dir=target.parent,mode='w',delete=False) as f:
            json.dump(dict(key=key,model=model,provider=provider),f)
        os.replace(f.name,target)
        return True

def monthof(t):
    return dt.datetime.fromtimestamp(t,WIB).strftime('%Y-%m')

def ai_path():
    import os,pathlib
    return pathlib.Path(os.environ['PRO_DB']).with_name('pro-supervisor.json')

ZAI='https://api.z.ai/api/paas/v4/chat/completions'
def answer(r):
    value=r.json()['choices'][0]['message']['content']
    if not isinstance(value,str) or not value.strip():raise ValueError('Empty answer')
    return value.strip()[:900]

def ai_config():
    import os
    try:
        data=json.loads(ai_path().read_text())
        if data.get('provider')=='zai':return ZAI,data['key'],data['model']
        return 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions',data['key'],data['model']
    except (OSError,ValueError,KeyError):
        return tuple(os.getenv('PRO_AI_'+k,'') for k in ('URL','KEY','MODEL'))
