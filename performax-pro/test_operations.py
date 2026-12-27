import unittest
from test_pro import api,browser,signin
from operations import tick

class Work(unittest.TestCase):
    def setUp(self):
        self.enterContext(unittest.mock.patch.object(api,"verify_punch",return_value=None))
        self.owner=browser()
        self.a=browser()
        self.b=browser()
        self.phone=browser()
        signin(self.owner,'admin@gmail.com','owner')
        self.ids=[]
        for client,name in [(self.a,'A'),(self.b,'B')]:
            email=name.lower()+str(api.secrets.token_hex(6))+'@gmail.com'
            self.assertEqual(self.owner.post('/api/staff',json=dict(name=name,email=email)).status_code,200)
            signin(client,email,email)
            self.ids.append(next(x['id'] for x in self.owner.get('/api/team').json() if x['email']==email))
        self.uid=self.ids[0]
        self.t=api.now()
    def tearDown(self):
        for uid in self.ids:
            self.owner.delete('/api/staff/'+str(uid))
    def work(self,c):
        return c.get('/api/work').json()
    def mail(self,c,k):
        return [x for x in self.work(c)['inbox'] if x['kind']==k]
    def timer(self,t):
        with api.db(True) as db:
            tick(db,t)
            tick(db,t)
    def test_shift(self):
        self.a.post('/api/shift/start')
        sid=self.a.get('/api/me').json()['shift']['id']
        url='/api/location-state/'+str(sid)+'/disabled'
        count=len(self.mail(self.owner,'disabled'))
        self.assertEqual(self.b.post(url).status_code,409)
        for _ in range(2):
            self.assertEqual(self.a.post(url).status_code,200)
        self.assertEqual(len(self.mail(self.owner,'disabled')),count+1)
        self.a.post('/api/shift/stop')
        self.assertEqual(self.a.post(url).status_code,409)
        self.b.post('/api/shift/start')
        self.timer(self.t+400)
        self.assertTrue(self.mail(self.owner,'offline'))
        self.assertEqual(len(self.mail(self.owner,'disabled')),count+1)
    def test_schedule(self):
        p=dict(uid=self.uid,begin=self.t,end=self.t+3600,branch='Kantor')
        self.assertEqual(self.a.post('/api/plan',json=p).status_code,403)
        self.assertEqual(self.owner.post('/api/plan',json=p).status_code,200)
        self.assertEqual(self.owner.post('/api/plan',json=p).status_code,409)
        self.timer(self.t+590)
        self.assertFalse(self.mail(self.a,'absent'))
        self.timer(self.t+600)
        self.assertEqual(len(self.mail(self.a,'absent')),1)
        self.assertFalse(self.mail(self.b,'absent'))
    def test_tasks(self):
        job=dict(uid=self.uid,title='Cek alat',urgent=True,due=self.t+7200)
        self.assertEqual(self.owner.post('/api/job',json=job).status_code,200)
        jid=self.work(self.a)['jobs'][0]['id']
        path='/api/job/'+str(jid)+'/'
        self.assertEqual(self.b.post(path+'start').status_code,404)
        self.assertEqual(self.a.post(path+'approve').status_code,409)
        self.assertEqual(self.a.post(path+'start').status_code,200)
        self.timer(self.t+1000)
        self.assertEqual(len(self.mail(self.a,'urgent')),1)
        self.assertEqual(self.a.post(path+'submit',json=dict(reply='Berhasil',accept=True)).status_code,200)
        self.assertEqual(self.owner.post(path+'approve').status_code,200)
        self.assertEqual(self.work(self.a)['jobs'][0]['state'],'done')
    def test_device(self):
        code=self.a.post('/api/link').json()['code']
        pair=self.phone.post('/pair',json=dict(code=code))
        self.assertEqual(pair.status_code,200)
        self.assertEqual(self.phone.post('/pair',json=dict(code=code)).status_code,403)
        self.phone.cookies.set(api.cookie,pair.json()['token'])
        self.assertEqual(self.phone.get('/api/me').status_code,200)
        self.owner.delete('/api/staff/'+str(self.uid))
        self.assertEqual(self.phone.get('/api/me').status_code,401)
    def test_hr(self):
        self.assertEqual(self.a.post('/api/case',json=dict(kind='salary',body='test')).status_code,403)
        self.owner.post('/api/plan',json=dict(uid=self.uid,begin=self.t,end=self.t+3600,branch='Pusat'))
        pid=self.work(self.a)['plans'][0]['id']
        self.a.post('/api/case',json=dict(uid=self.ids[1],kind='leave',body='Cuti',pid=pid))
        entry=self.work(self.a)['cases'][0]
        self.assertEqual(entry['uid'],self.uid)
        self.assertFalse(self.work(self.b)['cases'])
        url='/api/case/'+str(entry['id'])
        for c,status in [(self.a,403),(self.owner,200),(self.owner,409)]:
            self.assertEqual(c.post(url,json=dict(accept=True,reply='OK')).status_code,status)
        self.timer(self.t+620)
        self.assertFalse(self.mail(self.a,'absent'))
        self.assertEqual(self.a.post('/api/shift/start').status_code,409)
    def test_alert(self):
        payload=dict(body='Lapor',targets=[self.uid])
        self.assertEqual(self.a.post('/api/message',json=payload).status_code,403)
        self.assertEqual(self.owner.post('/api/message',json=payload).status_code,200)
        self.assertFalse(self.mail(self.b,'owner'))
        self.assertEqual(self.owner.post('/api/draft',json=payload).status_code,503)
        token=self.owner.post('/api/source',json=dict(app='demo',targets=[self.uid],template='{pesan}')).json()['token']
        url='/hooks/demo'
        event=dict(event='incident-42',body='Gangguan')
        self.assertEqual(self.a.post(url,json=event).status_code,403)
        for duplicate in [False,True]:
            r=self.owner.post(url,json=event,headers={'Authorization':'Bearer '+token})
            self.assertEqual(r.json()['duplicate'],duplicate)
        self.assertEqual(len(self.mail(self.a,'rdc')),1)
        self.assertFalse(self.mail(self.b,'rdc'))
    def test_zone(self):
        self.owner.post('/api/site',json=dict(name='GPS',lat=1,lon=2,radius=100))
        self.owner.post('/api/plan',json=dict(uid=self.uid,begin=self.t,end=self.t+3600,branch='GPS'))
        for lat,status in [(2,422),(1,200)]:
            self.assertEqual(self.a.post('/api/shift/start',json=dict(lat=lat,lon=2,accuracy=10,observed=api.time.time())).status_code,status)
    def test_repeat(self):
        job=dict(uid=self.uid,title='Stock',urgent=False,due=self.t+7200,days=1)
        self.assertEqual(self.owner.post('/api/job',json=job).status_code,200)
        self.timer(self.t+7300)
        self.assertEqual(len(self.work(self.a)['jobs']),2)
    def test_summary(self):
        for kind,value in [('salary',100),('bonus',15),('deduction',6)]:
            self.owner.post('/api/case',json=dict(kind=kind,uid=self.uid,body='Test',amount=value))
        url='/api/summary?begin='+str(self.t-1)+'&end='+str(self.t+100)
        data=self.a.get(url).json()
        self.assertEqual(len(data),1)
        self.assertEqual(data[0]['bonus'],15)
        self.assertEqual(self.b.get(url).json()[0]['salary'],0)
    def test_auto_ai(self):
        from unittest.mock import AsyncMock,patch
        body=dict(app='demo2',targets=[self.uid],template='Cek {pesan}',automatic=True)
        token=self.owner.post('/api/source',json=body).json()['token']
        headers={'Authorization':'Bearer '+token}
        data=dict(event='notification42',body='Tes')
        with patch.dict('os.environ',{'PRO_AI_URL':'https://unit.invalid','PRO_AI_MODEL':'fake','PRO_AI_KEY':'fake'},clear=True),patch('operations.httpx.AsyncClient.post',new_callable=AsyncMock) as post:
            import httpx
            post.return_value=httpx.Response(200,json={'choices':[{'message':{'content':'Aksi'}}]},request=httpx.Request('POST','https://unit.invalid'))
            self.assertEqual(self.owner.post('/hooks/demo2',headers=headers,json=data).json()['ai'],'sent')
            self.owner.post('/hooks/demo2',headers=headers,json=data)
            self.assertEqual(post.await_count,1)
        self.assertEqual(len(self.mail(self.a,'ai')),1)
        self.assertFalse(self.mail(self.b,'ai'))
        self.owner.delete('/api/source/demo2')
        self.assertEqual(self.owner.post('/hooks/demo2',headers=headers,json=data).status_code,403)
    def test_rule_switch_and_delivery_failure(self):
        original=next(x for x in self.work(self.owner)['rules'] if x['kind']=='urgent')
        try:
            rule=dict(kind='urgent',body='Hai {nama}, cek {judul}',minutes=0,enabled=False)
            self.assertEqual(self.a.post('/api/rule',json=rule).status_code,403)
            self.owner.post('/api/rule',json=rule)
            self.owner.post('/api/job',json=dict(uid=self.uid,title='Sampel',urgent=True,due=self.t+3600))
            self.timer(self.t+30)
            self.assertFalse(self.mail(self.a,'urgent'))
            rule['enabled']=True
            self.owner.post('/api/rule',json=rule)
            self.timer(self.t+45)
            self.assertEqual(self.mail(self.a,'urgent')[0]['body'],'Hai A, cek Sampel')
        finally:
            self.owner.post('/api/rule',json=original)
        source=dict(app='offline-ai',targets=[self.uid],template='{pesan}',automatic=True)
        token=self.owner.post('/api/source',json=source).json()['token']
        r=self.owner.post('/hooks/offline-ai',headers={'Authorization':'Bearer '+token},json=dict(event='a',body='Tes'))
        self.assertEqual(r.json()['ai'],'unavailable')
        self.assertEqual(len(self.mail(self.a,'rdc')),1)

    def test_assignment_evidence(self):
        self.assertEqual(self.owner.post('/api/job',json=dict(uid=self.uid,others=[self.ids[1]],title='Uji',urgent=True,due=self.t+5000,steps=['Baca'])).status_code,200)
        j=str(self.work(self.a)['jobs'][0]['id'])
        self.assertNotEqual(str(self.work(self.b)['jobs'][0]['id']),j)
        p='/api/thread/'+j
        self.assertEqual(self.a.post(p,json={'body':'Diskusi'}).status_code,200)
        self.assertEqual(self.owner.get(p).json()['messages'][0]['body'],'Diskusi')
        self.assertGreaterEqual(self.b.get(p).status_code,400)
        self.a.post('/api/job/'+j+'/start')
        submit=lambda:self.a.post('/api/job/'+j+'/submit',json={'reply':'Cek','accept':True}).status_code
        self.assertEqual(submit(),409)
        key=self.a.get(p).json()['steps'][0]['id']
        self.assertEqual(self.a.post(f'/api/step/{key}/1').status_code,200)
        self.assertEqual(self.a.post('/api/proof/'+j,content=b'bad').status_code,415)
        self.assertEqual(self.a.post('/api/proof/'+j,content=b'%PDF-1.4').status_code,200)
        url='/api/proof/'+str(self.a.get(p).json()['files'][0]['id'])
        self.assertGreaterEqual(self.b.get(url).status_code,400)
        self.assertEqual(self.owner.get(url).content,b'%PDF-1.4')
        self.assertEqual(submit(),200)

    def test_consent(self):
        import time
        self.a.post('/api/shift/start')
        sid=str(self.a.get('/api/me').json()['shift']['id'])
        p='/api/trail/'+sid
        route='/api/trail/'+str(self.uid)
        self.assertEqual(self.a.post(p+'/sync',json=[]).status_code,403)
        self.assertEqual(self.a.post(p+'/consent/1').status_code,200)
        fix=dict(lat=-6,lon=106,accuracy=9,observed=time.time())
        self.a.post('/api/position/'+sid,json=dict(fix,mock=True))
        self.assertTrue(self.mail(self.owner,'mock'))
        self.assertFalse(self.owner.get(route).json())
        self.assertEqual(self.a.post(p+'/sync',json=[fix,fix]).status_code,200)
        self.assertEqual(len(self.owner.get(route).json()),1)
        self.assertEqual(self.a.get(route).status_code,403)
        self.assertEqual(self.b.get(route).status_code,403)
        self.a.post(p+'/consent/0')
        self.assertFalse(self.owner.get(route).json())

    def test_estimate(self):
        q='/api/report/2026-12'
        url='/api/rates/2026-12/'+str(self.uid)
        d=dict(grace=0,late=100,extra=50000,point=10,daily=100,payment=7000)
        self.assertEqual(self.a.post(url,json=d).status_code,403)
        self.assertEqual(self.owner.post(url,json=d).status_code,200)
        self.assertEqual(self.a.get(q).json()[0]['net'],-7000)
        self.assertEqual(self.b.get(q+'?uid='+str(self.uid)).status_code,403)
        for fmt,magic in [('xlsx',b'PK'),('pdf',b'%PDF')]:
            self.assertTrue(self.a.get(q+'?fmt='+fmt+'&uid='+str(self.uid)).content.startswith(magic))

    def test_receipts(self):
        self.a.post('/api/case',json=dict(kind='loan',body='Uji',amount=50000))
        cid=self.work(self.a)['cases'][0]['id']
        pay=lambda c,amt,ref,out=False:c.post('/api/receipt/'+str(cid),json=dict(ref=ref,amount=amt,payout=out)).status_code
        self.assertEqual(pay(self.owner,50000,'OUT',True),404)
        self.owner.post('/api/case/'+str(cid),json=dict(accept=True,reply='OK'))
        self.assertEqual(pay(self.a,50000,'OUT',True),403)
        self.assertEqual(pay(self.owner,50000,'OUT',True),200)
        self.assertEqual(pay(self.owner,50000,'OUT2',True),409)
        self.assertEqual(pay(self.owner,20000,'IN1'),200)
        self.assertEqual(pay(self.owner,20000,'in1'),409)
        self.assertEqual(pay(self.owner,31000,'IN2'),409)
        self.assertEqual(self.work(self.a)['loans'][0]['balance'],30000)
        self.assertFalse(self.work(self.b)['loans'])

    def test_manual_review(self):
        self.assertEqual(self.a.post('/api/presence').status_code,409)
        self.a.post('/api/shift/start')
        for finish in [False,True]:
            key=self.a.post('/api/presence').json()['key']
            p='/api/presence/'+key
            clip=bytes.fromhex('1a45dfa3')
            self.assertEqual(self.a.post(p,content=b'bad').status_code,415)
            self.assertEqual(self.a.post(p,content=clip).status_code,200)
            self.assertEqual(self.a.post(p,content=clip).status_code,409)
            self.assertFalse(self.work(self.b)['reviews'])
            url=f'/api/presence/{self.uid}/{key}'
            self.assertEqual(self.b.get(url).status_code,403)
            self.assertEqual(self.owner.get(url).content,clip)
            if finish:
                self.a.post('/api/shift/stop')
            else:
                self.assertEqual(self.owner.post(url+'/true').status_code,200)
            self.assertEqual(self.owner.get(url).status_code,404)

    def test_rotation(self):
        import backup,tempfile,sqlite3
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'tmp.db'
            with sqlite3.connect(db) as c:
                c.execute('create table probe(id integer)')
            for _ in range(3):
                backup.backup(db)
            saved=list((db.parent/'backups').glob('*.db'))
            self.assertEqual(len(saved),2)
            for file in saved:
                with sqlite3.connect(file) as c:
                    self.assertEqual(c.execute('select count(*) from probe').fetchone()[0],0)

    def test_android_signin(self):
        from unittest.mock import patch
        user=next(x for x in self.owner.get('/api/team').json() if x['id']==self.uid)
        nonce=self.phone.post('/api/android/challenge').json()['nonce']
        data=dict(nonce=nonce,token='x'*40)
        with api.db() as c:
            sub=c.execute('select sub from staff where id=?',(self.uid,)).fetchone()[0]
        with patch.object(api,'verified',return_value=(user['email'],sub)):
            result=self.phone.post('/api/android/signin',json=data)
            self.assertEqual(result.status_code,200)
            self.assertEqual(self.phone.post('/api/android/signin',json=data).status_code,403)
            self.phone.cookies.set(api.cookie,result.json()['token'])
            self.assertEqual(self.phone.get('/api/me').status_code,200)
            self.owner.delete('/api/staff/'+str(self.uid))
            self.assertEqual(self.phone.get('/api/me').status_code,401)
            data['nonce']=self.phone.post('/api/android/challenge').json()['nonce']
            self.assertEqual(self.phone.post('/api/android/signin',json=data).status_code,403)

    def test_offline(self):
        payload=dict(kind='start',ref='abcd'*6,account=self.a.get('/api/me').json()['account'],observed=self.t)
        self.assertEqual(self.b.post('/api/offline',json=payload).status_code,403)
        for _ in range(2):
            self.assertEqual(self.a.post('/api/offline',json=payload).status_code,200)
        self.assertEqual(len(self.work(self.a)['cases']),1)
        self.assertIsNone(self.a.get('/api/me').json()['shift'])
        self.assertNotIn('overview',self.work(self.a))
        self.assertTrue(self.work(self.owner)['overview']['branches'])
        self.assertEqual(self.owner.post('/api/plan-job',json=dict(body='cek toko')).status_code,503)
        for path in ('/sw.js','/manifest.webmanifest','/pro.svg'):
            self.assertEqual(self.a.get(path).status_code,200)

    def test_monitor(self):
        import manager,asyncio
        from unittest.mock import AsyncMock
        app='test-heartbeat'
        token=self.owner.post('/api/source',json=dict(app=app,targets=[self.uid],template='{pesan}')).json()['token']
        beat=lambda:self.owner.post('/hooks/'+app,headers={'Authorization':'Bearer '+token},json=dict(event='heartbeat',body='ok'))
        self.assertEqual(beat().status_code,200)
        self.timer(self.t+950)
        self.assertEqual(next(m['stale'] for m in self.work(self.owner)['overview']['monitors'] if m['app']==app),1)
        self.assertEqual(beat().status_code,200)
        ai=AsyncMock(return_value='Lihat laporan')
        t=self.t//86400*86400+40000
        for _ in range(2):
            asyncio.run(manager.daily(api.db,t,ai,api.notify))
        self.assertEqual(ai.await_count,1)

    def test_position_jump(self):
        import tracking
        old=dict(observed=100,lat=-6,lon=106,accuracy=10)
        self.assertTrue(tracking.jump(old,tracking.Sample(observed=110,lat=-7,lon=106,accuracy=10)))
        self.assertFalse(tracking.jump(old,tracking.Sample(observed=110,lat=-6.001,lon=106,accuracy=10)))

    def test_access_lock(self):
        from unittest.mock import patch
        u=self.uid
        email=next(x for x in self.owner.get('/api/team').json() if x['id']==u)['email']
        with patch.dict('os.environ',PRO_DEVICE_LOCK='1'):
            for device in [self.a,self.phone]:
                self.assertEqual(signin(device,email,email),'/?pending')
                req=next(x for x in self.work(self.owner)['security']['requests'] if x['uid']==u)
                url=f"/api/security/{u}/allow/{req['id']}"
                self.assertEqual(self.b.post(url).status_code,403)
                self.assertEqual(self.owner.post(url).status_code,200)
                self.assertEqual(signin(device,email,email),'/')
                self.assertEqual(device.get('/api/me').status_code,200)
            self.assertEqual(self.a.get('/api/me').status_code,401)
            self.assertEqual(self.phone.post('/pair',json=dict(code='z'*32)).status_code,403)
            self.assertTrue(self.mail(self.owner,'security'))

    def test_scope(self):
        for uid,company in zip(self.ids,['A','B']):
            self.owner.post('/api/unit/'+str(uid),json=dict(company=company,branch='One'))
        for title in ('Direktur','Manager','HRD','Finance','Supervisor'):
            url=f'/api/security/{self.uid}/role/'+title
            self.assertEqual(self.owner.post(url).status_code,200)
            self.assertNotIn(self.ids[1],[x['id'] for x in self.work(self.a)['security']['team']])
            self.assertEqual(self.a.post(url).status_code,403)
        self.owner.post('/api/unit/'+str(self.uid),json=dict(company='B',branch='One'))
        self.assertEqual(self.work(self.a)['security']['role'],'Karyawan')
