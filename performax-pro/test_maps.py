from test_pro import api, browser, signin, patch, os, unittest
import sqlite3

class OwnerMaps(unittest.TestCase):
    def test_access(self):
        owner=browser()
        signin(owner,'admin@gmail.com','owner')
        with patch.dict(os.environ, PRO_MAPS_RESTRICTED='0'):
            self.assertEqual(owner.post('/api/map-ticket').json(),{'state':'disabled'})
        with patch.dict(os.environ, PRO_MAPS_WEB='AIza'+'a'*35,PRO_MAPS_RESTRICTED='1'):
            self.assertEqual(browser().post('/api/map-ticket').status_code,401)
            response=owner.post('/api/map-ticket')
            self.assertEqual(response.json()['state'],'ok')
            self.assertEqual(response.headers['cache-control'],'no-store')
            with patch.object(api,'map_ticket',return_value=False):
                self.assertEqual(owner.post('/api/map-ticket').json(),{'state':'limit'})
    def test_cap(self):
        c=sqlite3.connect(':memory:')
        start=1780000000
        for d in range(25):
            for _ in range(100):
                self.assertTrue(api.map_ticket(c,start+d*86400))
            self.assertFalse(api.map_ticket(c,start+d*86400))
        self.assertFalse(api.map_ticket(c,start+25*86400))
        self.assertTrue(api.map_ticket(c,start+32*86400))
