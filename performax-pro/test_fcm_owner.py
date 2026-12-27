import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile
from test_pro import api,browser,signin

class OwnerPush(unittest.TestCase):
 def test_owner_only(self):
    c=browser()
    assert c.post('/api/test-owner-push',json={}).status_code==401
    with api.db() as db:
        sub=db.execute("select sub from staff where email='admin@gmail.com'").fetchone()[0] or 'owner'
    signin(c,'admin@gmail.com',sub)
    assert c.post('/api/test-owner-push',json={}).status_code==409
    with tempfile.TemporaryDirectory() as folder,patch.object(api,'Path',lambda _:Path(folder)/'test.db'),patch('push.verify_sender',return_value={'test':True}):
        assert c.post('/setup-fcm',json={'browser':'AIza'+'a'*35}).status_code==200
        assert c.get('/api/browser-notifications').json()['ready']==False
        assert c.post('/setup-fcm',json={'sender':{}}).status_code==200
        assert c.post('/setup-fcm',json={'sender':{}}).status_code==409
        assert c.get('/api/browser-notifications').json()['ready']
        assert c.post('/api/push',json={'push':'synthetic-owner'}).status_code==200
        assert c.post('/api/test-owner-push',json={}).json()['queued']>=1
        assert c.post('/api/test-owner-push',json={}).status_code==429
        with api.db(True) as db:
            assert not db.execute("select 1 from inbox join staff on staff.id=inbox.uid where kind='owner_test' and admin=0").fetchone()
            db.execute("delete from inbox where kind='owner_test'")
            db.execute("delete from devices where token='synthetic-owner'")

 def test_google_sender(self):
    from urllib.parse import urlparse,parse_qs
    c=browser()
    assert c.post('/fcm-connect').status_code==401
    with api.db() as db:
        sub=db.execute("select sub from staff where email='admin@gmail.com'").fetchone()[0] or 'owner'
    signin(c,'admin@gmail.com',sub)
    with tempfile.TemporaryDirectory() as folder,patch.object(api,'Path',lambda _:Path(folder)/'test.db'):
        Path(folder,'web-firebase-client').write_text('test')
        assert c.post('/fcm-connect',headers={'Origin':'https://bad.invalid'}).status_code==403
        def start(suffix=''):
            q=parse_qs(urlparse(c.post('/fcm-connect'+suffix).headers['location']).query)
            assert q['access_type']==['offline'] and api.FCM_SCOPE in q['scope'][0]
            return {'code':'dummy','state':q['state'][0]}
        with patch('api.httpx.post') as post,patch('api.verified') as v,patch('push.validate_refresh',return_value=True):
            post.return_value.json.return_value=dict(id_token='test',scope=api.FCM_SCOPE,refresh_token='dummy')
            v.return_value='wrong@example.org',sub
            a=start()
            assert 'failed' in c.get('/callback',params=a).headers['location']
            v.return_value='admin@gmail.com',sub
            assert 'expired' in c.get('/callback',params=a).headers['location']
            assert c.get('/callback',params=start()).headers['location']=='/setup-fcm'
            assert c.post('/fcm-connect').status_code==409
            assert Path(folder,'pro-sender.json').stat().st_mode & 0o077==0
            target=Path(folder,'pro-sender.json')
            original=target.read_bytes()
            post.return_value.json.return_value.update(refresh_token='replacement')
            with patch('push.validate_refresh',return_value=False):
                assert 'failed' in c.get('/callback',params=start('?renew=1')).headers['location']
                assert target.read_bytes()==original
            stale=start('?renew=1')
            assert 'updated' in c.get('/callback',params=start('?renew=1')).headers['location']
            assert target.read_bytes()!=original and target.stat().st_mode & 0o077==0
            assert 'expired' in c.get('/callback',params=stale).headers['location']

 def test_browser_receipts(self):
    c=browser()
    assert c.post('/api/browser-test',json={}).status_code==401
    with api.db() as db:
        sub=db.execute("select sub from staff where email='admin@gmail.com'").fetchone()[0] or 'owner'
    signin(c,'admin@gmail.com',sub)
    assert c.post('/api/push',json={'push':'browser-fixture'}).status_code==200
    with patch('push.probe_browser',return_value=True) as send:
        for mode in ('web','pwa'):
            data=dict(mode=mode,push='browser-fixture')
            assert c.post('/api/browser-test',json=dict(data,push='wrong')).status_code==409
            assert c.post('/api/browser-test',json=data).status_code==200
            assert c.post('/api/browser-test',json=data).status_code==429
            assert c.post('/api/browser-shown',json=dict(proof='invalid')).status_code==409
            receipt=dict(proof=send.call_args.args[1])
            assert c.post('/api/browser-shown',json=receipt).status_code==200
            assert c.post('/api/browser-shown',json=receipt).status_code==409
    with api.db(True) as db:
        db.execute("delete from devices where token='browser-fixture'")
