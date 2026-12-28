"""Workforce tools. Owner authority is always verified server-side."""
from datetime import date,datetime,timezone,timedelta
from fastapi import Request,HTTPException,Response
from pydantic import BaseModel,Field
from operations import valid,send,owner
from reports import period
import access,sqlite3
WIB=timezone(timedelta(hours=7))
class Profile(BaseModel):
    number:str=Field(max_length=48)
    job:str=Field(max_length=90)
    division:str=Field(max_length=80)
    phone:str=Field(max_length=30)
    joined:date
    expires:date|None=None
    salary:int=Field(ge=0,le=10**11)
    goal:int=Field(ge=0,le=1000000)
    month:str
class Series(BaseModel):
    uid:int
    begin:int=Field(gt=0,lt=4102444800)
    end:int=Field(gt=0,lt=4102444800)
    branch:str=Field(min_length=1,max_length=90)
    days:int=Field(ge=1,le=93)
    weekdays:list[int]=Field(min_length=1,max_length=7)
    skip:bool=True
class Correction(BaseModel):
    sid:int
    start:int=Field(gt=0)
    finish:int
    reason:str=Field(min_length=3,max_length=300)
class Holiday(BaseModel):
    day:date
    title:str=Field(max_length=80)
def install(app,db,auth,require_owner,now,notify):
    with db(True) as c:
        c.executescript("""
        create table if not exists personnel(uid integer primary key,number text unique collate nocase,job text,division text,phone text,joined text,expires text);
        create table if not exists targets(uid integer,month text,salary integer,goal integer,primary key(uid,month));
        create table if not exists corrections(id integer primary key,uid integer,sid integer,original integer,ended integer,start integer,finish integer,reason text,state text default 'pending',reviewer integer);
        create unique index if not exists pending_correction on corrections(sid) where state='pending';
        create table if not exists vault(id integer primary key,uid integer,title text,created integer,data blob);
        create table if not exists portraits(uid integer primary key,data blob);
        create table if not exists holidays(day text primary key,title text);
        create table if not exists charge(sid integer primary key,level integer);
        create trigger if not exists clear_charge after update of finish,lat on shifts when new.finish is not null or new.lat is null begin delete from charge where sid=new.id; end;
        """)
        # SKB 2026, holidays only. Entries with blank labels represent manual exclusions.
        for day in '01-01 01-16 02-17 03-19 03-21 03-22 04-03 04-05 05-01 05-14 05-27 05-31 06-01 06-16 08-17 08-25 12-25'.split():
            c.execute("insert or ignore into holidays values(?,'Libur nasional')",('2026-'+day,))
        for day in '01-01 01-05 02-06 03-08 03-10 03-11 03-26 03-28 05-01 05-06 05-17 05-20 06-01 06-06 08-15 08-17 12-25 12-26'.split():
            c.execute("insert or ignore into holidays values(?,'Libur nasional')",('2027-'+day,))
    def viewer(c,r):
        u=auth(c,r)
        if u['admin']:require_owner(r)
        return u
    @app.get('/api/workload')
    def trend(request:Request,company:str=''):
        import manager
        require_owner(request)
        with db() as c:
            auth(c,request,True)
            return manager.workload(c,now(),company)
    @app.get('/api/hub/{month}')
    def hub(month:str,request:Request):
        a,b=period(month)
        with db() as c:
            u=viewer(c,request)
            def rows(q,*args):return [dict(x) for x in c.execute(q,args)]
            scope=(u['admin'],u['id'])
            members=rows("""select s.id,s.name,s.email,p.number,p.job,p.division,p.phone,p.joined,p.expires,t.salary,t.goal,
            n.company,n.branch,r.title role,exists(select 1 from portraits where uid=s.id) photo,
            (select coalesce(sum(amount),0) from cases where uid=s.id and kind='kpi' and state='posted' and created>=? and created<?) points
            from staff s left join personnel p on p.uid=s.id left join units n on n.uid=s.id left join positions r on r.uid=s.id
            left join targets t on t.uid=s.id and t.month=? where s.active and not s.admin and (? or s.id=?) order by s.name""",a,b,month,*scope)
            return dict(members=members,holidays=rows("select * from holidays where day like ? and title!='' order by day",month+'-%'),
                docs=rows('select id,uid,title,created from vault where ? or uid=? order by id desc',*scope),
                shifts=rows('select id,uid,start,finish from shifts where (? or uid=?) and start>=? and start<? order by start desc',*scope,a,b),
                changes=rows("select * from corrections where (? or uid=?) and (state='pending' or (original>=? and original<?)) order by id desc",*scope,a,b),
                plans=rows("""select p.*,exists(select 1 from leave_plan l join cases c on c.id=l.cid where l.pid=p.id and c.state='approved') onleave from plans p where (? or uid=?) and begin>=? and begin<? order by begin""",*scope,a,b))
    @app.post('/api/personnel/{uid}')
    def save(uid:int,d:Profile,request:Request):
        require_owner(request)
        period(d.month)
        if d.expires and d.expires<d.joined:raise HTTPException(422,'Tanggal kontrak tidak sesuai.')
        with db(True) as c:
            actor=auth(c,request,True)
            valid(c,uid)
            import office
            office.unlocked(c,uid,d.month)
            try:c.execute('insert into personnel values(?,?,?,?,?,?,?) on conflict(uid) do update set number=excluded.number,job=excluded.job,division=excluded.division,phone=excluded.phone,joined=excluded.joined,expires=excluded.expires',(uid,d.number.strip() or None,d.job,d.division,d.phone,d.joined.isoformat(),d.expires.isoformat() if d.expires else None))
            except sqlite3.IntegrityError:raise HTTPException(409,'Nomor karyawan sudah digunakan.')
            orig=c.execute('select salary from targets where uid=? and month=?',(uid,d.month)).fetchone()
            access.log(c,actor['id'],f'Gaji #{uid} {d.month}: {orig[0] if orig else 0} → {d.salary}')
            c.execute('insert or replace into targets values(?,?,?,?)',(uid,d.month,d.salary,d.goal))
            access.log(c,actor['id'],f'Profil dan target #{uid} {d.month}')
        return True
    @app.post('/api/holiday')
    def holiday(d:Holiday,request:Request):
        require_owner(request)
        with db(True) as c:
            auth(c,request,True)
            c.execute('insert or replace into holidays values(?,?)',(d.day.isoformat(),d.title.strip()))
        return True
    @app.post('/api/series')
    async def series(d:Series,request:Request):
        require_owner(request)
        if not 0<d.end-d.begin<=86400 or not d.branch.strip():raise HTTPException(422)
        count=0
        with db(True) as c:
            auth(c,request,True)
            valid(c,d.uid)
            for i in range(d.days):
                a,b=d.begin+i*86400,d.end+i*86400
                day=datetime.fromtimestamp(a,WIB).date()
                if day.weekday() not in d.weekdays:continue
                if d.skip and c.execute("select 1 from holidays where day=? and title!=''",(day.isoformat(),)).fetchone():continue
                if c.execute('select 1 from plans where uid=? and begin<? and end>?',(d.uid,b,a)).fetchone():raise HTTPException(409,'Jadwal bentrok pada '+str(day)+'. Seluruh rangkaian dibatalkan.')
                c.execute('insert into plans(uid,begin,end,branch) values(?,?,?,?)',(d.uid,a,b,d.branch.strip()))
                count+=1
            if not count:raise HTTPException(422,'Tidak ada hari kerja yang cocok.')
            send(c,d.uid,'schedule',f'{count} jadwal baru • '+d.branch)
        notify(d.uid)
        return count
    @app.post('/api/correction')
    async def correct(d:Correction,request:Request):
        if not 0<d.finish-d.start<=86400 or d.finish>now():raise HTTPException(422,'Periksa waktu masuk dan pulang.')
        with db(True) as c:
            u=auth(c,request)
            s=c.execute('select * from shifts where id=? and uid=?',(d.sid,u['id'])).fetchone()
            if not s or abs(s['start']-d.start)>86400:raise HTTPException(403)
            try:c.execute('insert into corrections(uid,sid,original,ended,start,finish,reason) values(?,?,?,?,?,?,?)',(u['id'],d.sid,s['start'],s['finish'],d.start,d.finish,d.reason))
            except sqlite3.IntegrityError:raise HTTPException(409)
            send(c,owner(c),'correction','Koreksi absensi • '+u['name'])
        notify()
        return True
    @app.post('/api/correction/{cid}/{approve}')
    async def decide(cid:int,approve:bool,request:Request):
        require_owner(request)
        with db(True) as c:
            u=auth(c,request,True)
            x=c.execute("select * from corrections where id=? and state='pending'",(cid,)).fetchone()
            if not x:raise HTTPException(409)
            if approve:
                import office
                for t in (x['original'],x['start']):office.unlocked(c,x['uid'],office.monthof(t))
                if c.execute('select 1 from shifts where uid=? and id!=? and start<? and (finish is null or finish>?)',(x['uid'],x['sid'],x['finish'],x['start'])).fetchone():raise HTTPException(409,'Shift bertumpuk.')
                if not c.execute('update shifts set start=?,finish=? where id=? and uid=? and start=? and finish IS ?',(x['start'],x['finish'],x['sid'],x['uid'],x['original'],x['ended'])).rowcount:raise HTTPException(409)
                if x['ended'] is None:
                    import presence
                    presence.pending.pop(x['uid'],None)
                    c.execute("update shifts set lat=null,lon=null,observed=null,accuracy=null,status='ended' where id=?",(x['sid'],))
            state='Disetujui' if approve else 'Ditolak'
            c.execute('update corrections set reviewer=?,state=? where id=?',(u['id'],state,cid))
            send(c,x['uid'],'correction','Koreksi absensi • '+state)
        notify(x["uid"])
        return True
    @app.post('/api/files/{uid}')
    async def upload(uid:int,request:Request,photo:bool=False,title:str='Kontrak'):
        require_owner(request)
        limit=250000 if photo else 3000000
        buf=bytearray()
        async for block in request.stream():
            if len(buf)+len(block)>limit:raise HTTPException(413)
            buf.extend(block)
        if not (buf.startswith(b'\xff\xd8\xff') if photo else buf.startswith(b'%PDF-')):raise HTTPException(422)
        with db(True) as c:
            u=auth(c,request,True)
            valid(c,uid)
            if photo:c.execute('insert or replace into portraits values(?,?)',(uid,buf))
            else:
                if c.execute('select count(*) from vault where uid=?',(uid,)).fetchone()[0]>=30:raise HTTPException(409,'Batas 30 dokumen per orang.')
                c.execute('insert into vault(uid,title,created,data) values(?,?,?,?)',(uid,title[:80],now(),buf))
            access.log(c,u['id'],f'Unggah berkas #{uid}')
        return True
    @app.get('/api/vault/{fid}')
    def doc(fid:int,request:Request):
        with db() as c:
            u=viewer(c,request)
            r=c.execute('select data from vault where id=? and (? or uid=?)',(fid,u['admin'],u['id'])).fetchone()
            if not r:raise HTTPException(404)
            return Response(r[0],media_type='application/pdf',headers={'Content-Disposition':f'attachment; filename="Dokumen-{fid}.pdf"'})
    @app.get('/api/portrait/{uid}')
    def portrait(uid:int,request:Request):
        with db() as c:
            u=viewer(c,request)
            r=c.execute('select data from portraits where uid=? and (? or uid=?)',(uid,u['admin'],u['id'])).fetchone()
            if not r:raise HTTPException(404)
            return Response(r[0],media_type='image/jpeg')
