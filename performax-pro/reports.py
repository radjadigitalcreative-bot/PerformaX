"""Monthly internal estimates only. No payouts, no ledger writes."""
import io,json,datetime as dt
from fastapi import Request,HTTPException,Response
from pydantic import BaseModel,Field
from operations import valid

class Rates(BaseModel):
    grace:int=Field(ge=0,le=180)
    late:int=Field(ge=0,le=10**7)
    extra:int=Field(ge=0,le=10**8)
    point:int=Field(ge=0,le=10**8)
    daily:int=Field(ge=0,le=10**8)
    payment:int=Field(ge=0,le=10**10)

def period(month):
    try:
        d=dt.datetime.strptime(month,'%Y-%m').replace(tzinfo=dt.timezone(dt.timedelta(hours=7)))
        if d.strftime('%Y-%m')!=month or not 2000<=d.year<=2100:
            raise ValueError
        return int(d.timestamp()),int((d+dt.timedelta(days=32)).replace(day=1).timestamp())
    except ValueError:
        raise HTTPException(422)

columns={'name':'Karyawan','company':'Perusahaan','branch':'Cabang','scheduled':'Jumlah jadwal',
 'attended':'Jadwal hadir','leave':'Cuti disetujui','missing':'Tanpa catatan masuk','late':'Terlambat (menit)',
 'early':'Pulang awal (menit)','open':'Shift belum ditutup','minutes':'Kerja selesai (menit)',
 'overtime':'Lembur diajukan & disetujui (menit)','points':'Poin KPI','tasks':'Tugas selesai',
 'salary':'Gaji tercatat','daily':'Tambahan kehadiran','bonus':'Bonus tercatat','performance':'Bonus KPI',
 'extra':'Tambahan lembur','deduction':'Potongan tercatat','penalty':'Simulasi terlambat',
 'loan':'Pengajuan pinjaman disetujui periode ini','payment':'Simulasi cicilan','thr':'THR','bpjs':'BPJS karyawan','tax':'PPh 21','net':'Estimasi bersih'}

def calculate(c,month,u,now):
    begin,end=period(month)
    rows=[]
    for user in c.execute("""SELECT id,name,company,branch,active FROM staff LEFT JOIN units ON id=uid
      WHERE admin=0 AND (id=? OR ?=1) ORDER BY name""",(u['id'],u['admin'])):
        uid=user['id']
        saved_copy=c.execute('select snapshot from payroll10 where uid=? and month=?',(uid,month)).fetchone()
        if saved_copy and saved_copy[0]:
            snap=json.loads(saved_copy[0])
            if not u['admin']:snap['rates']={}
            snap['locked']=True
            rows.append(snap)
            continue
        args=(uid,begin,end)
        r=dict.fromkeys(columns,0)
        r.update(id=uid,name=user['name'],company=user['company'] or '—',branch=user['branch'] or '—')
        saved=c.execute('SELECT * FROM rates WHERE uid=? AND month=?',(uid,month)).fetchone()
        rates={k:(saved[k] if saved else 0) for k in Rates.model_fields}
        r['rates']=rates if u['admin'] else {}
        for shift in c.execute('SELECT * FROM shifts WHERE uid=? AND start>=? AND start<?',args):
            if shift['finish'] is None:
                r['open']+=1
            else:
                r['minutes']+=max(0,shift['finish']-shift['start'])//60
        for p in c.execute('SELECT * FROM plans WHERE uid=? AND begin>=? AND begin<?',args):
            r['scheduled']+=1
            if c.execute("SELECT 1 FROM leave_plan JOIN cases ON cid=cases.id WHERE pid=? AND state='approved'",(p['id'],)).fetchone():
                r['leave']+=1
                continue
            shifts=c.execute('''SELECT start,finish FROM shifts WHERE uid=? AND start<?
               AND (finish>? OR finish IS NULL) AND start>=? ORDER BY start''',
               (uid,p['end'],p['begin'],p['begin']-3600)).fetchall()
            if not shifts:
                r['missing']+=int(p['end']<=now)
                continue
            r['attended']+=1
            r['late']+=max(0,(shifts[0]['start']-p['begin'])//60-rates['grace'])
            if p['end']<=now and shifts[-1]['finish']:
                r['early']+=max(0,(p['end']-shifts[-1]['finish'])//60)
        for case in c.execute('SELECT * FROM cases WHERE uid=? AND created>=? AND created<?',args):
            k=case['kind']
            if case['state']=='posted' and k in ('salary','bonus','deduction','kpi'):
                r['points' if k=='kpi' else k]+=case['amount']
            if case['state']=='approved' and k=='loan':
                r['loan']+=case['amount']
            if case['state']=='approved' and k=='overtime':
                ot=c.execute('SELECT minutes FROM overtime_minutes WHERE cid=?',(case['id'],)).fetchone()
                if ot:
                    r['overtime']+=ot[0]
        target=c.execute("select salary,goal from targets where uid=? and month=?",(uid,month)).fetchone()
        if target and not c.execute("select 1 from cases where uid=? and created>=? and created<? and kind='salary' and state='posted'",args).fetchone():
            r["salary"]=target["salary"]
        r['tasks']=c.execute("SELECT count(*) FROM jobs WHERE uid=? AND created>=? AND created<? AND state='done'",args).fetchone()[0]
        r.update(daily=r['attended']*rates['daily'],penalty=r['late']*rates['late'],performance=r['points']*rates['point'],
                 extra=r['overtime']*rates['extra']//60,payment=rates['payment'])
        r['net']=sum(r[k] for k in ['salary','daily','bonus','performance','extra'])-r['deduction']-r['payment']-r['penalty']
        adj=c.execute('select thr,bpjs,tax from payroll10 where uid=? and month=?',(uid,month)).fetchone()
        if adj:r.update(dict(adj))
        r['net']+=r['thr']-r['bpjs']-r['tax']
        r['locked']=False
        rows.append(r)
    return sorted(rows,key=lambda x:-x['points'])

def install(app,db,auth,now):
    with db() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS rates(uid INTEGER,month TEXT,grace INTEGER,late INTEGER,extra INTEGER,
        point INTEGER,daily INTEGER,payment INTEGER,PRIMARY KEY(uid,month));
        CREATE TABLE IF NOT EXISTS overtime_minutes(cid INTEGER PRIMARY KEY,minutes INTEGER);''')

    @app.post('/api/rates/{month}/{uid}')
    async def set_rates(month:str,uid:int,data:Rates,request:Request):
        period(month)
        with db(True) as c:
            auth(c,request,True)
            valid(c,uid)
            import office
            office.unlocked(c,uid,month)
            import access
            access.log(c,auth(c,request,True)['id'],f'Tarif #{uid} {month}: {data.model_dump()}')
            c.execute('INSERT OR REPLACE INTO rates VALUES(?,?,?,?,?,?,?,?)',(uid,month,data.grace,data.late,data.extra,data.point,data.daily,data.payment))
        return True

    @app.get('/api/report/{month}')
    def report(month:str,request:Request,fmt:str='json',uid:int=0,company:str=''):
        with db() as c:
            u=auth(c,request)
            if uid and not u['admin'] and uid!=u['id']:
                raise HTTPException(403)
            c.execute('BEGIN')
            rows=calculate(c,month,u,now())
            if company:rows=[x for x in rows if x['company']==company]
        if uid:
            rows=[x for x in rows if x['id']==uid]
        if fmt=='json':
            return rows
        stream=io.BytesIO()
        if fmt=='xlsx':
            from openpyxl import Workbook
            book=Workbook()
            sheet=book.active
            sheet.title='Draf '+month
            sheet.append(list(columns.values()))
            for r in rows:
                sheet.append([r[k] for k in columns])
                for cell in sheet[sheet.max_row]:
                    if isinstance(cell.value,str):
                        cell.data_type='s'
                    else:
                        cell.number_format='#,##0'
            for cell in sheet[1]:
                sheet.column_dimensions[cell.column_letter].width=max(20,len(cell.value)+4)
            sheet.freeze_panes='B2'
            sheet.auto_filter.ref=sheet.dimensions
            book.save(stream)
            mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        elif fmt=='pdf' and len(rows)==1:
            from reportlab.pdfgen import canvas
            pdf=canvas.Canvas(stream,pagesize=(595,842))
            pdf.setFillColorRGB(0,.3,.26)
            pdf.rect(0,740,595,102,fill=1,stroke=0)
            pdf.setFillColorRGB(1,1,1)
            pdf.setFont('Helvetica-Bold',20)
            pdf.drawString(40,790,'Performax Pro   /   Draf slip gaji')
            pdf.setFont('Helvetica',12)
            pdf.drawString(40,762,month+'   WIB   |   '+('Terkunci' if rows[0].get('locked') else 'Belum disahkan'))
            pdf.setFillColorRGB(.05,.17,.19)
            for i,(key,title) in enumerate(columns.items()):
                y=706-21*i
                v=rows[0][key]
                pdf.setFont('Helvetica-Bold' if key=='net' else 'Helvetica',11)
                pdf.drawString(40,y,title)
                pdf.drawRightString(552,y,(str(v)[:43] if isinstance(v,str) else format(v,',').replace(',','.')))
            pdf.setFont('Helvetica',10)
            pdf.drawString(40,48,'Nilai uang dalam rupiah. Periksa kelengkapan absensi, tarif, dan cicilan bersama Owner.')
            pdf.save()
            mime='application/pdf'
        else:
            raise HTTPException(422)
        return Response(stream.getvalue(),media_type=mime,headers={'Content-Disposition':f'attachment; filename="performax-draf-{month}.{fmt}"'})
