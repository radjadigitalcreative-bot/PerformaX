"""Installation approval and company-scoped read permissions."""
import hashlib,os,time
from fastapi import Request,HTTPException
from operations import send,owner,valid

roles=('Karyawan','Supervisor','Manager','Direktur','HRD','Finance')
def strict():
    return os.getenv('PRO_DEVICE_LOCK','1')!='0'

def log(c,uid,event,alert=False):
    t=int(time.time())
    c.execute('insert into activity(uid,event,created) values(?,?,?)',(uid,event,t))
    if alert:
        send(c,owner(c),'security',f'Akses #{uid} • {event}',True,f'sec:{uid}:{event}:{t//300}')

def check(c,user,key,native):
    uid=user['id']
    if user['admin'] or not strict():
        return True
    if not key or not 32<=len(key)<=128:
        return False
    kind='Android' if native else 'Web/PWA'
    fingerprint=hashlib.sha256((kind+key).encode()).hexdigest()
    if c.execute('select 1 from trusted where uid=? and fp=?',(uid,fingerprint)).fetchone():
        return True
    t=int(time.time())
    c.execute('delete from applicants where expires<=?',(t,))
    if c.execute('insert or ignore into applicants(uid,fp,kind,expires) values(?,?,?,?)',(uid,fingerprint,kind,t+1800)).rowcount:
        log(c,uid,'Permintaan perangkat '+kind,True)
    return False

def view(c,u):
    if u['admin']:
        return dict(role='Owner',requests=[dict(x) for x in c.execute('select id,uid,kind,expires from applicants where expires>?',(int(time.time()),))],
                    logs=[dict(x) for x in c.execute('select uid,event,created from activity order by id desc limit 80')],
                    team=[dict(x) for x in c.execute("""select s.id,s.name,coalesce(r.title,'Karyawan') title,t.kind from staff s
                     left join positions r on r.uid=s.id left join trusted t on t.uid=s.id where s.active and not s.admin""")])
    row=c.execute('select title from positions where uid=?',(u['id'],)).fetchone()
    title=row[0] if row else 'Karyawan'
    result=dict(role=title,team=[])
    if title=='Karyawan':
        return result
    for x in c.execute("""select s.id,s.name,b.branch from units a join units b on a.company=b.company
           join staff s on s.id=b.uid where a.uid=? and s.active=1 and
           (? in ('Direktur','HRD','Finance') or (a.branch=b.branch and (?='Manager' or b.lead=a.uid)))""",(u['id'],title,title)):
        item=dict(x)
        if title in ('Direktur','Manager','Supervisor'):
            item['tasks']=c.execute("select count(*) from jobs where uid=? and state!='done'",(x['id'],)).fetchone()[0]
        if title in ('HRD','Direktur','Manager'):
            item['working']=bool(c.execute('select 1 from shifts where uid=? and finish is null',(x['id'],)).fetchone())
        if title=='Finance':
            item['loans']=c.execute('select coalesce(sum(p.amount),0) from payments p join cases a on a.id=p.cid where a.uid=?',(x['id'],)).fetchone()[0]
        result['team'].append(item)
    return result

def install(app,db,auth,notify,finish):
    with db(True) as c:
        c.executescript("""
        create table if not exists trusted(uid integer primary key,fp text,kind text);
        create table if not exists applicants(id integer primary key autoincrement,uid integer,fp text,kind text,expires integer,unique(uid,fp));
        create table if not exists positions(uid integer primary key,title text);
        create table if not exists activity(id integer primary key,uid integer,event text,created integer);
        create trigger if not exists change_unit after insert on units begin
        delete from positions where uid=new.uid;
        insert into activity(uid,event,created) values(new.uid,'Unit diperbarui, jabatan direset',unixepoch());
        end;
        create trigger if not exists revoked after update of active on staff when new.active=0 begin
        delete from trusted where uid=new.id;
        delete from applicants where uid=new.id;
        insert into activity(uid,event,created) values(new.id,'Akses dicabut',unixepoch());
        end;
        """)
    @app.post('/api/security/{uid}/{action}/{value}')
    async def change(uid:int,action:str,value:str,request:Request):
        with db(True) as c:
            auth(c,request,True)
            valid(c,uid)
            if action=='role' and value in roles:
                if value!='Karyawan' and not c.execute('select 1 from units where uid=?',(uid,)).fetchone():
                    raise HTTPException(409,'Atur perusahaan dan cabang terlebih dahulu')
                c.execute('insert or replace into positions values(?,?)',(uid,value))
                log(c,uid,'Jabatan '+value)
            elif action in ('allow','deny','release'):
                if action!='release':
                    a=c.execute('delete from applicants where uid=? and id=? and expires>? returning *',(uid,value,int(time.time()))).fetchone()
                    if not a:
                        raise HTTPException(409)
                if action!='deny':
                    c.execute('delete from trusted where uid=?',(uid,))
                    c.execute('delete from applicants where uid=?',(uid,))
                    c.execute('delete from sessions where uid=?',(uid,))
                    c.execute('delete from devices where uid=?',(uid,))
                    finish(c,uid)
                    if action=='allow':
                        c.execute('insert into trusted values(?,?,?)',(uid,a['fp'],a['kind']))
                log(c,uid,'Perangkat '+action)
            else:
                raise HTTPException(422)
        notify(uid)
        return True
