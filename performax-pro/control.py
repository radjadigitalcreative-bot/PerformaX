"""Performax Pro owner tools. Calendar and reporting boundaries use WIB."""
import datetime as dt, time, io, hashlib, zipfile
from pathlib import Path
from fastapi import HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
import office, reports, operations as op, access
WIB=office.WIB
schema="""
create table if not exists status11(service text primary key,checked integer,ok integer,failures integer);
create table if not exists briefs11(period text primary key,created integer,body text,ai integer);
create table if not exists offline11(cid integer primary key,kind text,observed integer);
create index if not exists punch11 on shifts(uid,start,finish);
create index if not exists schedule11 on plans(begin,end);
"""
def counts(c,t,co=''):
    start=(t+25200)//86400*86400-25200
    rows=c.execute("""select p.uid,p.begin,p.end,coalesce(r.grace,0),
       (select min(start) from shifts h where h.uid=p.uid and h.start>=p.begin-3600 and h.start<p.end
       and (h.finish is null or h.finish>p.begin))
       from plans p join staff s on s.id=p.uid left join units n on n.uid=p.uid
       left join rates r on r.uid=p.uid and r.month=strftime('%Y-%m',p.begin,'unixepoch','+7 hours')
       where s.active and not s.admin and p.begin<=? and (p.begin>=? or p.end>?)
       and (?='' or coalesce(n.company,'—')=?)
       and not exists(select 1 from leave_plan l join cases a on l.cid=a.id where l.pid=p.id and a.state='approved')""",(t,start,t,co,co))
    missing=set(); late=set()
    for uid,b,e,g,x in rows:
        if x is None:missing.add(uid)
        elif (x-b)//60>g:late.add(uid)
    return dict(missing=len(missing),late=len(late))

def health(db,name,ok):
    with db(True) as c:
        c.execute("""insert into status11 values(?,?,?,?) on conflict(service) do update set
        checked=excluded.checked,ok=excluded.ok,failures=case when excluded.ok then 0 else failures+1 end""",(name,int(time.time()),int(ok),int(not ok)))

def approve_offline(c,cid,t):
    row=c.execute("""select uid,o.kind,o.observed from offline11 o join cases a on a.id=o.cid
       where o.cid=? and a.state='pending'""",(cid,)).fetchone()
    if not row:return
    uid,kind,x=row
    op.valid(c,uid)
    if x>t:raise HTTPException(409,'Waktu pengajuan masih di masa depan.')
    office.unlocked(c,uid,office.monthof(x))
    if kind=='start':
        if not office.window(c,uid,x):raise HTTPException(409,'Tidak ada jadwal yang cocok untuk koreksi masuk.')
        office.gate(c,uid,x)
        if c.execute('select 1 from shifts where uid=? and (finish is null or finish>?)',(uid,x)).fetchone():
            raise HTTPException(409,'Ada shift berikutnya atau bentrok. Periksa riwayat.')
        c.execute('insert into shifts(uid,start) values(?,?)',(uid,x))
    else:
        s=c.execute('select id,start from shifts where uid=? and finish is null',(uid,)).fetchone()
        if not s or not 0<x-s[1]<=86400:raise HTTPException(409,'Setujui masuk terlebih dahulu atau periksa waktu pulang.')
        office.unlocked(c,uid,office.monthof(s[1]))
        c.execute("update shifts set finish=?,lat=null,lon=null,accuracy=null,observed=null,status='ended' where id=?",(x,s[0]))
        c.execute('delete from opted where sid=?',(s[0],))
    access.log(c,uid,'Koreksi offline disetujui Owner #'+str(cid))

async def periodic(db,t,ai,notify):
    today=dt.datetime.fromtimestamp(t,WIB).date()
    if (t+25200)%86400<7*3600:return
    end=today-dt.timedelta(days=today.weekday())
    first=today.replace(day=1)
    for label,a,b in [('Mingguan',end-dt.timedelta(days=7),end),('Bulanan',(first-dt.timedelta(days=1)).replace(day=1),first)]:
        tag=f'{label} • {a} – {b-dt.timedelta(days=1)}'
        lo,hi=[int(dt.datetime.combine(x,dt.time(),WIB).timestamp()) for x in (a,b)]
        with db() as c:
            if c.execute('select 1 from briefs11 where period=?',(tag,)).fetchone():continue
            jobs,done=c.execute("select count(*),coalesce(sum(state='done'),0) from jobs where created>=? and created<?",(lo,hi)).fetchone()
            shifts=c.execute('select count(*) from shifts where start>=? and start<?',(lo,hi)).fetchone()[0]
            plans=c.execute('select count(*) from plans where begin>=? and begin<?',(lo,hi)).fetchone()[0]
            if not (jobs or shifts or plans):continue
        msg=f'{plans} jadwal • {shifts} catatan masuk • {done}/{jobs} tugas yang dibuat sudah selesai.'
        ok=False
        if office.ai_config()[1]:
            try:
                advice=await ai('Beri satu saran operasional tim, tanpa penilaian individu. '+tag+' '+msg)
                msg+=' Saran AI • '+advice
                ok=True
            except HTTPException:pass
        with db(True) as c:
            if c.execute('insert or ignore into briefs11 values(?,?,?,?)',(tag,t,msg,ok)).rowcount:
                op.send(c,op.owner(c),'summary',tag+' • '+msg)
        notify()

headers=['Nama','Email Google','Perusahaan','Cabang']
def parse(data,employee):
    from openpyxl import load_workbook
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if len(z.infolist())>80 or sum(i.file_size for i in z.infolist())>4000000:raise ValueError()
            if any(b'<!DOCTYPE' in z.read(i).upper() or b'<!ENTITY' in z.read(i).upper() for i in z.infolist() if i.filename.endswith(('.xml','.rels'))):raise ValueError()
        wb=load_workbook(io.BytesIO(data),read_only=True,keep_links=False)
        ws=wb.active
        if not ws.max_row or ws.max_row>201 or ws.max_column!=4:raise ValueError()
        rows=ws.iter_rows()
        if [x.value for x in next(rows)]!=headers:raise ValueError()
        result=[];seen=set()
        for i,cells in enumerate(rows,2):
            if not any(x.value for x in cells):continue
            if any(x.data_type=='f' or not isinstance(x.value,str) or not x.value.strip() or x.value.strip()[0] in '=+-@' for x in cells):
                raise HTTPException(422,f'Baris {i}: isi empat kolom dengan teks biasa.')
            name,email,co,branch=[x.value.strip() for x in cells]
            try:
                employee(name=name,email=email)
                if max(len(co),len(branch))>70 or email.lower() in seen:raise ValueError()
            except ValueError:raise HTTPException(422,f'Baris {i}: periksa nama, email ganda, atau panjang kolom.')
            seen.add(email.lower())
            result.append((name,email.lower(),co,branch))
        wb.close()
        if not result:raise ValueError()
        return result
    except HTTPException:raise
    except Exception:raise HTTPException(422,'Gunakan templat XLSX, 1–200 karyawan.')

class Batch(BaseModel):
    ids:list[int]=Field(min_length=1,max_length=200)
    days:list[dt.date]=Field(min_length=1,max_length=31)
    begin:dt.time
    end:dt.time
    skip:bool=True

def install(app,db,auth,owner,now,notify,employee):
    with db(True) as c:c.executescript(schema)
    apk=Path(__file__).with_name('Performax-Pro.apk')
    @app.get('/api/mobile-version')
    def version(request:Request):
        with db() as c:auth(c,request)
        if not apk.exists():raise HTTPException(404)
        with apk.open('rb') as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
        return dict(code=11,version='0.11.0',sha256=sha)
    @app.get('/api/mobile-build')
    def download(request:Request):
        with db() as c:auth(c,request)
        if not apk.exists():raise HTTPException(404)
        return FileResponse(apk,filename=apk.name,media_type='application/vnd.android.package-archive')
    @app.get('/api/roster-template')
    def template(request:Request):
        owner(request)
        from openpyxl import Workbook
        w=Workbook();s=w.active;s.append(headers)
        for k in 'ABCD':s.column_dimensions[k].width=32
        buf=io.BytesIO();w.save(buf)
        return Response(buf.getvalue(),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename="Karyawan.xlsx"'})
    @app.post('/api/roster')
    async def roster(request:Request,save:bool=False):
        owner(request)
        raw=bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw)>524288:raise HTTPException(413,'Maksimum 512 KB')
        import asyncio
        rows=await asyncio.to_thread(parse,raw,employee)
        owner(request)
        with db(True) as c:
            actor=auth(c,request,True)
            for name,email,co,branch in rows:
                if c.execute('select 1 from staff where lower(email)=?',(email,)).fetchone():raise HTTPException(409,email+' sudah terdaftar. Tidak ada perubahan.')
                if save:
                    uid=c.execute('insert into staff(name,email) values(?,?)',(name,email)).lastrowid
                    c.execute('insert into units values(?,?,?,0)',(uid,co,branch))
            if save:access.log(c,actor['id'],f'Impor {len(rows)} karyawan')
        if save:notify()
        return rows
    @app.post('/api/batch-shift')
    def batch(d:Batch,request:Request):
        owner(request)
        if d.begin==d.end or d.begin.tzinfo or d.end.tzinfo or len(set(d.ids))*len(set(d.days))>1500:raise HTTPException(422,'Periksa jam atau kurangi jumlah jadwal.')
        total=0
        with db(True) as c:
            actor=auth(c,request,True)
            for uid in set(d.ids):
                op.valid(c,uid)
                r=c.execute('select company,branch from units where uid=?',(uid,)).fetchone()
                if not r or not office.site_for(c,uid,r[1]):raise HTTPException(409,f'Atur cabang dan GPS karyawan #{uid}.')
                count=0
                for day in sorted(set(d.days)):
                    if d.skip and c.execute("select 1 from holidays where day=? and title!=''",(day.isoformat(),)).fetchone():continue
                    a,b=[int(dt.datetime.combine(day,x,WIB).timestamp()) for x in (d.begin,d.end)]
                    if b<a:b+=86400
                    if not 0<a<b<4102444800 or b<=now():raise HTTPException(422,'Pilih jadwal yang belum berakhir.')
                    office.unlocked(c,uid,office.monthof(a))
                    if c.execute('select 1 from plans where uid=? and begin<? and end>?',(uid,b,a)).fetchone():raise HTTPException(409,f'Bentrok #{uid} pada {day}. Seluruh batch dibatalkan.')
                    c.execute('insert into plans(uid,begin,end,branch) values(?,?,?,?)',(uid,a,b,r[1]))
                    count+=1
                if not count:raise HTTPException(422,'Semua tanggal merupakan hari libur.')
                total+=count
                op.send(c,uid,'schedule',f'{count} jadwal baru • {r[1]}')
            access.log(c,actor['id'],f'Jadwal massal • {total} shift')
        notify()
        return total
    @app.get('/api/control/{month}')
    def control(month:str,request:Request,co:str=''):
        owner(request)
        a,b=reports.period(month)
        t=now()
        with db() as c:
            def rows(sql,*params):return [dict(x) for x in c.execute(sql,params)]
            return dict(
              alerts=rows("""select id,body,created,seen from inbox where uid=? and kind in
              ('mock','gps_check','boundary','disabled','offline','permission','overdue','check11') order by id desc limit 50""",op.owner(c)),
              health=rows('select * from status11 order by service'),
              stale=c.execute("""select count(*) from shifts where finish is null and start<? and
               (status!='live' or coalesce(observed,0)<?)""",(t-300,t-300)).fetchone()[0],
              unreceived=c.execute("""select count(*) from inbox i left join received10 d on d.mid=i.id
                where not i.seen and d.mid is null and i.created between ? and ? and uid!=?""",(t-86400,t-300,op.owner(c))).fetchone()[0],
              briefs=rows('select * from briefs11 order by created desc limit 16'),
              calendar=rows("""select p.begin,p.end,p.uid,p.branch,s.name from plans p join staff s on p.uid=s.id left join units n on n.uid=s.id
                where s.active and p.begin>=? and p.begin<? and (?='' or coalesce(n.company,'—')=?) order by p.begin""",a,b,co,co))
