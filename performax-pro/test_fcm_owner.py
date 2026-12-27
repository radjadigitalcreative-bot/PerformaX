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
