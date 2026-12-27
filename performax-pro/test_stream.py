"""Two clients on a temporary loopback ASGI listener, no Google or VPS calls."""
import asyncio,socket,unittest
import httpx,uvicorn
from test_pro import api

class Stream(unittest.IsolatedAsyncioTestCase):
    async def test_live(self):
        from unittest.mock import patch
        self.enterContext(patch.object(api,"verify_punch",return_value=None))
        with api.db(True) as c:
            uid=c.execute("INSERT INTO staff(name,email) VALUES('Demo','demo@example.invalid')").lastrowid
            owner=c.execute('SELECT id FROM staff WHERE admin=1').fetchone()[0]
            for key,user in [('viewer',owner),('sender',uid)]:
                c.execute('INSERT INTO sessions VALUES(?,?,?)',(api.digest(key),user,api.now()+120))
        sock=socket.socket()
        sock.bind(('127.0.0.1',0))
        url='http://127.0.0.1:'+str(sock.getsockname()[1])
        server=uvicorn.Server(uvicorn.Config(api.app,log_level='error',ws='none'))
        task=asyncio.create_task(server.serve(sockets=[sock]))
        try:
            async with asyncio.timeout(6):
                while not server.started:
                    await asyncio.sleep(.01)
                async with httpx.AsyncClient(base_url=url,trust_env=False,headers={'Origin':api.origin,'Cookie':api.cookie+'=viewer'}) as c:
                    staff={'Cookie':api.cookie+'=sender'}
                    await c.post('/api/shift/start',headers=staff)
                    sid=(await c.get('/api/me',headers=staff)).json()['shift']['id']
                    async with c.stream('GET','/api/events') as r:
                        lines=r.aiter_lines()
                        self.assertEqual(await anext(lines),'data: refresh')
                        await anext(lines)
                        resp=await c.post('/api/position/'+str(sid),headers=staff,json=dict(lat=1,lon=2,accuracy=9,observed=api.time.time()))
                        self.assertEqual(resp.status_code,200)
                        self.assertEqual(await anext(lines),'data: refresh')
                        self.assertEqual((await c.get('/api/team')).json()[0]['lat'],1)
                        await c.delete('/api/staff/'+str(uid))
        finally:
            server.should_exit=True
            await task
