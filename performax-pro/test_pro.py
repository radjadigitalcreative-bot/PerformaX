import os,tempfile,time,unittest
from unittest.mock import patch
from urllib.parse import parse_qs,urlparse
from fastapi.testclient import TestClient
tmp=tempfile.TemporaryDirectory()
os.environ.update(PRO_DB=tmp.name+'/test.db',PRO_ORIGIN='https://testserver',GOOGLE_CLIENT_ID='test',
 GOOGLE_CLIENT_SECRET='unused',PRO_OWNER='admin@gmail.com')
for key in ("PRO_AI_URL","PRO_AI_KEY","PRO_AI_MODEL","PRO_FCM_PROJECT"):
    os.environ.pop(key,None)
os.environ["PRO_DEVICE_LOCK"]="0"
import api
def browser():
    return TestClient(api.app,base_url=api.origin,headers={'Origin':api.origin},follow_redirects=False)

def signin(c,email,sub):
    url=c.get('/login').headers['location']
    state=parse_qs(urlparse(url).query)['state'][0]
    with patch.object(api,'identity',return_value=(email,sub)):
        return c.get('/callback',params=dict(code='test',state=state)).headers['location']

class Permissions(unittest.TestCase):
    def test_google(self):
        with patch.object(api.httpx,'post') as post,patch.object(api.keys,'get_signing_key_from_jwt'),patch.object(api.jwt,'decode') as decode:
            post.return_value.json.return_value={'id_token':'fake'}
            claims=dict(email='staff@gmail.com',sub='sub',email_verified=True,nonce=api.digest('abc'))
            decode.return_value=claims
            self.assertEqual(api.identity('code','abc'),('staff@gmail.com','sub'))
            self.assertRaises(ValueError,api.identity,'code','wrong')
            claims['email_verified']=False
            self.assertRaises(ValueError,api.identity,'code','abc')
    def test_workday(self):
        self.enterContext(patch.object(api,"verify_punch",return_value=None))
        admin,a,b=browser(),browser(),browser()
        email='staff@gmail.com'
        self.assertEqual(signin(a,email,'s'),'/?denied')
        self.assertEqual(signin(admin,'admin@gmail.com','owner'),'/')
        self.assertEqual(admin.post('/api/staff',json=dict(name='Test',email=email)).status_code,200)
        self.assertEqual(signin(a,email,'s'),'/')
        self.assertEqual(signin(b,email,'other'),'/?denied')
        self.assertEqual(signin(b,email,'s'),'/')
        self.assertEqual(a.get('/api/team').status_code,403)
        self.assertEqual(a.post('/api/shift/start',headers={'Origin':'https://other.invalid'}).status_code,403)
        self.assertEqual(a.post('/api/shift/start').status_code,200)
        sid=a.get('/api/me').json()['shift']['id']
        url='/api/position/'+str(sid)
        fix=dict(lat=-6,lon=106,accuracy=9,observed=time.time())
        self.assertEqual(a.post(url,json=dict(fix,lat=91)).status_code,422)
        self.assertEqual(a.post(url,json=dict(fix,observed=time.time()-90)).status_code,422)
        self.assertEqual(a.post(url,json=fix).status_code,200)
        self.assertEqual(a.post(url,json=fix).status_code,409)
        team=lambda:admin.get('/api/team').json()[0]
        self.assertEqual(team()['status'],'live')
        with patch.object(api,'now',return_value=int(time.time())+65):
            self.assertEqual(team()['status'],'stale')
        a.post(url)
        self.assertEqual(team()['status'],'unavailable')
        a.post('/api/shift/stop')
        self.assertIsNone(team()['lat'])
        self.assertEqual(a.post(url,json=fix).status_code,409)
        a.post('/api/shift/start')
        self.assertEqual(admin.delete('/api/staff/'+str(team()['id'])).status_code,200)
        for session in [a,b]:
            self.assertEqual(session.get('/api/me').status_code,401)
            self.assertEqual(signin(session,email,'s'),'/?denied')
        self.assertEqual(admin.get('/api/team').json(),[])
        self.assertEqual(admin.post('/api/staff',json=dict(name='Test',email=email)).status_code,409)
        self.assertEqual(admin.get('/api/history').status_code,200)
