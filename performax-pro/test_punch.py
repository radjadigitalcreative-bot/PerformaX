import unittest,base64
from test_pro import api,browser
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import hashes,serialization

class PunchTest(unittest.TestCase):
    def test_proof_and_replay(self):
        c=browser()
        with api.db(True) as db:
            uid=db.execute("insert into staff(name,email,sub) values('Finger','finger@test.invalid','finger')").lastrowid
            db.execute("insert into sessions values(?,?,?)",(api.digest('finger'),uid,api.now()+300))
            db.execute("insert into trusted values(?, 'test-finger','Android')",(uid,))
        c.cookies.set(api.cookie,'finger')
        def sign(key,n):
            def b(x):return base64.b64encode(x).decode()
            return {'proof':{'key':b(key.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)),
                'signature':b(key.sign(base64.b64decode(n),ec.ECDSA(hashes.SHA256())))}}
        key=ec.generate_private_key(ec.SECP256R1())
        start='/api/shift/start'
        assert c.post(start).status_code==403
        n=c.post('/api/punch/start').json()['nonce']
        data=sign(key,n)
        assert c.post('/api/shift/stop',json=data).status_code==403
        assert c.post(start,json=data).status_code==200
        assert c.post(start,json=data).status_code==403
        assert c.get('/api/team').status_code==403
        assert c.get('/api/trail/'+str(uid)).status_code==403
        n=c.post('/api/punch/stop').json()['nonce']
        assert c.post('/api/shift/stop',json=sign(ec.generate_private_key(ec.SECP256R1()),n)).status_code==403
        assert c.post('/api/shift/stop',json=sign(key,n)).status_code==200
        with api.db(True) as db:
            db.execute('delete from trusted where uid=?',(uid,))
            assert not db.execute('select 1 from punch_keys where uid=?',(uid,)).fetchone()
            db.execute('update staff set active=0 where id=?',(uid,))
