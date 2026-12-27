from test_pro import api, browser, signin, patch, os, unittest
import sqlite3

class OwnerMaps(unittest.TestCase):
    def test_access(self):
        owner=browser()
        signin(owner,'admin@gmail.com','owner')
        with patch.object(api,'maps_config',return_value={}):
            self.assertEqual(owner.post('/api/map-ticket').json(),{'state':'disabled'})
        with patch.object(api,'maps_config',return_value={'web':'AIza'+'a'*35}):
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
    def test_setup(self):
        c=browser()
        self.assertEqual(c.get('/setup-maps').status_code,401)
        self.assertEqual(c.post('/setup-maps',data={'disable':'yes'}).status_code,401)
        signin(c,'admin@gmail.com','owner')
        fake='AIza'+'x'*35
        self.assertEqual(c.post('/setup-maps',data={'web':fake}).status_code,400)
        self.assertEqual(c.post('/setup-maps',data={'web':fake,'android':fake,'checked':'on'}).status_code,400)
        self.assertEqual(c.post('/setup-maps',data={'web':fake,'checked':'on'}).status_code,303)
        self.assertNotIn(fake,c.get('/setup-maps').text)
        self.assertEqual(c.post('/api/map-ticket').json()['key'],fake)
        self.assertEqual(c.post('/setup-maps',data={'disable':'yes'}).status_code,303)
        self.assertEqual(c.post('/api/map-ticket').json()['state'],'disabled')
