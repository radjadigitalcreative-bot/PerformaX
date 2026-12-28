import unittest,office,operations
from unittest.mock import patch
from test_pro import api,browser
import test_workforce

class Rollout(unittest.TestCase):
    def setUp(self):
        import tempfile,sqlite3
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        target=temp.name+"/office.db"
        with api.db() as src:
            dest=sqlite3.connect(target)
            src.backup(dest)
            dest.close()
        self.enterContext(patch.object(api,"path",target))
        test_workforce.Workforce.setUp(self)
    def units(self,same=False):
        with api.db(True) as c:
            for uid,co in zip(self.ids[1:],['Ten-A','Ten-A' if same else 'Ten-B']):
                c.execute("insert into units values(?,?,'Pusat',0)",(uid,co))
    def test_early_radius_and_companies(self):
        self.units()
        t=api.now()
        for uid,co,lat in zip(self.ids[1:],['Ten-A','Ten-B'],[-6,-7]):
            self.assertEqual(self.o.post('/api/site',json=dict(name='Pusat',company=co,lat=lat,lon=109,radius=100)).status_code,200)
            self.assertEqual(self.o.post('/api/plan',json=dict(uid=uid,branch='Pusat',begin=t+60,end=t+28800)).status_code,200)
        self.assertTrue(self.a.get('/api/window').json()['gps'])
        with patch.object(api,'verify_punch'):
            self.assertEqual(self.a.post('/api/shift/start').status_code,422)
            fix=dict(lat=-6,lon=109,observed=t,accuracy=10)
            self.assertEqual(self.b.post('/api/shift/start',json=fix).status_code,422)
            self.assertEqual(self.a.post('/api/shift/start',json=fix).status_code,200)
        with api.db() as c:
            self.assertGreater(c.execute('select expires from sessions where uid=?',(self.uid,)).fetchone()[0],t+80000)
            with self.assertRaises(api.HTTPException):office.gate(c,self.uid,t-3601)
    def test_require_placement(self):
        with patch.object(office,'require_placement',return_value=True),api.db() as c:
            with self.assertRaises(api.HTTPException):office.gate(c,self.uid,api.now())
    def test_open_shift(self):
        t=api.now()
        with api.db(True) as c:
            sid=c.execute('insert into shifts(uid,start) values(?,?)',(self.uid,t-50000)).lastrowid
            for i in range(2):office.reminders(c,t,operations.remind,operations.send,1)
            self.assertEqual(c.execute("select count(*) from inbox where uid=? and kind='checkout'",(self.uid,)).fetchone()[0],1)
        self.assertEqual(self.a.post('/api/correction',json=dict(sid=sid,start=t-50000,finish=t-200,reason='Lupa pulang')).status_code,200)
        with api.db() as c:cid=c.execute('select id from corrections where sid=?',(sid,)).fetchone()[0]
        self.assertEqual(self.o.post(f'/api/correction/{cid}/true').status_code,200)
        self.assertIsNone(self.a.get('/api/me').json()['shift'])
    def test_pay_lock(self):
        m=office.monthof(api.now())
        url=f'/api/pay10/{m}/{self.uid}'
        d=dict(thr=1000,bpjs=200,tax=150,action='lock')
        self.assertEqual(self.b.post(url,json=d).status_code,403)
        self.assertEqual(self.o.post(url,json=d).status_code,200)
        self.assertEqual(self.o.post(url,json=d).status_code,409)
        self.assertEqual(self.o.post('/api/case',json=dict(kind='salary',body='Gaji',uid=self.uid,amount=1)).status_code,409)
        r=self.a.get('/api/report/'+m).json()[0]
        self.assertEqual((r['net'],r['rates'],r['locked']),(650,{},True))
        self.assertEqual(self.o.post(url,json=dict(d,action='unlock')).status_code,200)
    def test_room_and_receipts(self):
        self.units()
        r=dict(company='Ten-A',body='Tes')
        self.assertEqual(self.a.post('/api/room',json=r).status_code,200)
        self.assertEqual(self.b.get('/api/room?company=Ten-A').status_code,403)
        self.assertEqual(self.b.post('/api/room',json=r).status_code,403)
        self.assertEqual(self.b.get('/api/archive/status').status_code,403)
        self.o.post('/api/message',json=dict(targets=[self.uid],body='Tes'))
        mid=self.a.get('/api/archive/inbox').json()[0]['id']
        self.b.post('/api/received',json={'ids':[mid]})
        self.assertIsNone(self.o.get('/api/archive/status').json()[0]['t'])
        self.a.post('/api/received',json={'ids':[mid]})
        self.assertTrue(self.o.get('/api/archive/status').json()[0]['t'])
    def test_flow(self):
        self.units(True)
        with api.db(True) as c:
            c.execute('update units set lead=? where uid=?',(self.ids[2],self.uid))
            j=c.execute("insert into jobs(uid,title,urgent,due,created) values(?,'Job',0,?,?)",(self.ids[2],api.now()+300,api.now())).lastrowid
        path=f'/api/flow/{j}/'
        self.assertEqual(self.o.post(path+'delegate/'+str(self.uid)).status_code,200)
        self.assertEqual(self.o.post(path+'route/0').status_code,200)
        task=f'/api/job/{j}/'
        self.a.post(task+'start')
        self.a.post(task+'submit',json=dict(reply='selesai',accept=True))
        self.assertEqual(self.o.post(task+'approve').status_code,409)
        self.assertEqual(self.a.post(path+'approve/0').status_code,403)
        self.assertEqual(self.b.post(path+'approve/0').status_code,200)
        self.assertEqual(self.o.post(task+'approve').status_code,200)
    def test_leave_quota(self):
        t=api.now()+3600
        self.o.post('/api/policy10/'+str(self.uid),json=dict(year=int(office.monthof(t)[:4]),quota=0))
        with api.db(True) as c:
            pid=c.execute("insert into plans(uid,begin,end,branch) values(?,?,?,'X')",(self.uid,t,t+3600)).lastrowid
        self.a.post('/api/case',json=dict(kind='leave',pid=pid,body='Cuti'))
        cid=self.a.get('/api/archive/cases').json()[0]['id']
        self.assertEqual(self.o.post('/api/case/'+str(cid),json=dict(accept=True,reply='Ya')).status_code,409)
    def test_archive(self):
        with api.db(True) as c:
            for i in range(103):operations.send(c,self.uid,'sample',str(i))
        last=0;items=[]
        for _ in range(3):
            r=self.a.get('/api/archive/inbox?before='+str(last)).json()
            last=r[-1]['id'];items.extend(x['id'] for x in r)
        self.assertEqual(len(set(items)),103)
        for k in ('jobs','plans','cases','shifts'):
            self.assertEqual(self.a.get('/api/archive/'+k).status_code,200)
    def test_dashboard(self):
        url='/api/office/'+office.monthof(api.now())
        self.assertIn('audit',self.o.get(url).json())
        data=self.a.get(url).json()
        self.assertNotIn('audit',data)
        self.assertEqual([x['id'] for x in data['pay']],[self.uid])
        self.assertEqual(self.a.post('/api/supervisor-config',json={}).status_code,403)
    def test_zai(self):
        import httpx,pathlib
        path=pathlib.Path(api.path).with_suffix('.json')
        payload=dict(provider='zai',model='glm-5.3-flash',key='demo.test.sample')
        with patch.dict('os.environ',{'PRO_OWNER':'admin@gmail.com'},clear=True),patch.object(office,'ai_path',return_value=path),patch('httpx.AsyncClient.post') as send:
            send.return_value=httpx.Response(401)
            self.assertEqual(self.o.post('/api/supervisor-config',json=payload).status_code,422)
            self.assertFalse(path.exists())
            send.return_value=httpx.Response(200,json={'choices':[{'message':{'content':'Siap'}}]},request=httpx.Request('POST',office.ZAI))
            self.assertEqual(self.o.post('/api/supervisor-config',json=payload).status_code,200)
            self.assertEqual(path.stat().st_mode&0o777,0o600)
            self.assertEqual(office.ai_config()[0],office.ZAI)
            self.assertEqual(self.o.post('/api/draft',json={'targets':[self.uid],'body':'Satu tugas tersisa'}).json(),'Siap')
            self.assertEqual(send.call_args.args[0],office.ZAI)
            self.assertNotIn(payload['key'],self.o.get('/api/office/2026-12').text)
            send.return_value=httpx.Response(200,json={'choices':[{'message':{'content':''}}]})
            self.assertNotEqual(self.o.post('/api/supervisor-config',json=dict(payload,key='other.test.sample')).status_code,200)
            self.assertEqual(office.ai_config()[1],payload['key'])
            for status,code in [(400,1211),(400,1214),(429,1113),(503,500)]:
                send.return_value=httpx.Response(status,json={'error':{'code':code,'message':'private-example'}})
                resp=self.o.post('/api/supervisor-config',json=dict(payload,model='glm-4.5-flash'))
                self.assertIn(str(code),resp.text)
                self.assertNotIn('private-example',resp.text)
                self.assertEqual(office.ai_config()[2],payload['model'])
