from test_pro import api,browser,unittest
from datetime import datetime
from workforce import WIB

class Workforce(unittest.TestCase):
    def setUp(self):
        self.o,self.a,self.b=browser(),browser(),browser()
        with api.db(True) as c:
            c.execute("update staff set sub='owner' where id=1")
            self.ids=[]
            for index,client in enumerate((self.o,self.a,self.b)):
                key='hub'+str(index)
                uid=1 if not index else c.execute('insert into staff(name,email) values(?,?)',(key,key+str(api.time.time())+'@example.invalid')).lastrowid
                self.ids.append(uid)
                c.execute('insert or replace into sessions values(?,?,?)',(api.digest(key),uid,api.now()+180))
                client.cookies.set(api.cookie,key)
        self.uid=self.ids[1]
    def test_scope(self):
        d=dict(number='RDC-77',job='Teknisi',division='Lab',phone='',joined='2026-01-01',salary=4100000,goal=8,month='2026-12')
        url='/api/personnel/'+str(self.uid)
        self.assertEqual(self.b.post(url,json=d).status_code,403)
        self.assertEqual(self.o.post(url,json=d).status_code,200)
        self.assertEqual(self.o.post('/api/personnel/'+str(self.ids[2]),json=d).status_code,409)
        self.assertEqual(self.a.get('/api/report/2026-12').json()[0]['net'],4100000)
        self.assertEqual(self.b.get('/api/hub/2026-12').json()['members'][0]['number'],None)
        with api.db(True) as c:
            c.execute("insert into cases(uid,kind,body,amount,created,state) values(?,'salary','manual',25,?,'posted')",(self.uid,int(datetime(2026,12,2,tzinfo=WIB).timestamp())))
        self.assertEqual(self.a.get('/api/report/2026-12').json()[0]['net'],25)
    def test_documents(self):
        url='/api/files/'+str(self.uid)
        self.assertEqual(self.a.post(url,content=b'%PDF-test').status_code,403)
        self.assertEqual(self.o.post(url,content=b'bad').status_code,422)
        self.assertEqual(self.o.post(url,content=b'%PDF-test').status_code,200)
        doc='/api/vault/'+str(self.a.get('/api/hub/2026-12').json()['docs'][0]['id'])
        self.assertEqual(self.b.get(doc).status_code,404)
        self.assertEqual(self.a.get(doc).content,b'%PDF-test')
        self.assertEqual(browser().get(doc).status_code,401)
    def test_series(self):
        start=int(datetime(2026,12,24,8,tzinfo=WIB).timestamp())
        d=dict(uid=self.uid,branch='A',begin=start,end=start+28800,days=3,weekdays=list(range(7)))
        self.assertEqual(self.o.post('/api/series',json=d).json(),2)
        self.assertEqual(self.o.post('/api/series',json=dict(d,begin=start-86400,end=start-57600)).status_code,409)
        self.assertEqual(len(self.a.get('/api/hub/2026-12').json()['plans']),2)
    def test_correction(self):
        t=api.now()-20000
        with api.db(True) as c:
            sid=c.execute("insert into shifts(uid,start,finish) values(?,?,?)",(self.uid,t,t+50)).lastrowid
            c.execute("insert into shifts(uid,start,finish) values(?,?,?)",(self.uid,t+120,t+200))
        d=dict(sid=sid,start=t,finish=t+150,reason='Jam salah')
        self.assertEqual(self.b.post('/api/correction',json=d).status_code,403)
        self.assertEqual(self.a.post('/api/correction',json=d).status_code,200)
        def link():
            with api.db() as c:return '/api/correction/'+str(c.execute("select max(id) from corrections").fetchone()[0])
        self.assertEqual(self.o.post(link()+'/true').status_code,409)
        self.assertEqual(self.o.post(link()+'/false').status_code,200)
        self.a.post('/api/correction',json=dict(d,finish=t+80))
        self.assertEqual(self.o.post(link()+'/true').status_code,200)
        self.assertEqual(self.o.post(link()+'/true').status_code,409)
    def test_company(self):
        with api.db(True) as c:
            for uid,co in zip(self.ids[1:],('Unit-A','Unit-B')):
                c.execute('insert into units values(?,?,?,0)',(uid,co,'Pusat'))
                c.execute("insert into jobs(uid,title,due,created) values(?,'Demo',?,?)",(uid,api.now(),api.now()))
        work=self.o.get('/api/work?company=Unit-A').json()
        self.assertEqual(work['overview']['branches'][0]['staff'],1)
        self.assertEqual([r['uid'] for r in work['jobs']],[self.uid])
        self.assertEqual([r['id'] for r in self.o.get('/api/team?company=Unit-A').json()],[self.uid])
        self.assertEqual(self.b.get('/api/team?company=Unit-A').status_code,403)
        self.assertEqual([r['uid'] for r in self.b.get('/api/work?company=Unit-A').json()['jobs']],[self.ids[2]])
    def test_forecast(self):
        import manager
        with api.db(True) as c:
            c.execute("insert into units values(?,'Forecast','Pusat',0)",(self.uid,))
            for i in range(1,50):
                c.execute("insert into jobs(uid,title,created) values(?,'Cek',?)",(self.uid,api.now()-86400*i))
            self.assertIn('7 tugas baru',manager.workload(c,api.now(),'Forecast'))
        self.assertEqual(self.b.get('/api/workload').status_code,403)
