from test_pro import browser, signin, api
import unittest

class SenderTest(unittest.TestCase):
    def test_private_endpoints(self):
        c=browser()
        for p in ['/android-pro.apk','/setup-fcm']:
            self.assertEqual(c.get(p).status_code,401)
        self.assertEqual(c.post('/setup-fcm',json={}).status_code,401)
        signin(c,'admin@gmail.com','123')
        if c.get('/setup-fcm').status_code!=200:
            with api.db(True) as db:
                sub=db.execute("SELECT sub FROM staff WHERE email='admin@gmail.com'").fetchone()[0]
            signin(c,'admin@gmail.com',sub)
        self.assertEqual(c.get('/setup-fcm').status_code,200)
        self.assertEqual(c.post('/setup-fcm',json={},headers={'Origin':'https://bad.invalid'}).status_code,403)
        self.assertEqual(c.post('/setup-fcm',json={'type':'installed'}).status_code,422)
        self.assertEqual(c.post('/setup-fcm',json={'data':'x'*18000}).status_code,413)
