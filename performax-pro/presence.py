"""Voluntary manual review for a single worker. No biometric templates."""
import secrets
from fastapi import HTTPException,Request,Response

pending={}
def expire(t):
    for uid,item in list(pending.items()):
        if item['until']<=t:
            pending.pop(uid,None)

def install(app,db,auth,notify,now):
    def worker(c,req):
        u=auth(c,req)
        s=c.execute('SELECT id FROM shifts WHERE uid=? AND finish IS NULL',(u['id'],)).fetchone()
        if not s:
            raise HTTPException(409,'Mulai shift terlebih dahulu')
        return u['id'],s[0]

    @app.post('/api/presence')
    async def challenge(request:Request):
        with db() as c:
            uid,sid=worker(c,request)
        expire(now())
        if uid in pending and 'clip' in pending[uid]:
            raise HTTPException(409,'Video sedang menunggu peninjauan')
        key=secrets.token_hex(16)
        gesture=secrets.choice(['Tengok kiri','Tengok kanan','Anggukkan kepala'])+' lalu tunjukkan '+str(secrets.randbelow(5)+1)+' jari'
        pending[uid]=dict(sid=sid,until=now()+60,key=key,gesture=gesture)
        return dict(key=key,gesture=gesture)

    @app.delete('/api/presence')
    async def cancel(request:Request):
        with db() as c:
            uid=auth(c,request)['id']
        pending.pop(uid,None)
        notify(uid)
        return True

    @app.post('/api/presence/{key}')
    async def upload(key:str,request:Request):
        with db() as c:
            uid,sid=worker(c,request)
        item=pending.get(uid)
        if not item or item['key']!=key or 'clip' in item or item['sid']!=sid:
            raise HTTPException(409)
        clip=bytearray()
        async for chunk in request.stream():
            if len(clip)+len(chunk)>2000000:
                raise HTTPException(413)
            clip.extend(chunk)
        if not clip.startswith(bytes.fromhex('1a45dfa3')):
            raise HTTPException(415)
        with db() as c:
            if worker(c,request)!=(uid,sid):
                raise HTTPException(409)
        expire(now())
        if pending.get(uid) is not item or 'clip' in item:
            raise HTTPException(409)
        if sum('clip' in x for x in pending.values())>=32:
            raise HTTPException(503,'Antrean penuh')
        item.update(clip=bytes(clip),until=now()+900)
        notify(uid)
        return True

    def review(c,request,uid,key):
        auth(c,request,True)
        expire(now())
        item=pending.get(uid)
        if not item or item['key']!=key or 'clip' not in item:
            raise HTTPException(404)
        return item

    @app.get('/api/presence/{uid}/{key}')
    async def video(uid:int,key:str,request:Request):
        with db() as c:
            item=review(c,request,uid,key)
            return Response(item['clip'],media_type='video/webm',headers={'Content-Security-Policy':"default-src 'none'; sandbox"})

    @app.post('/api/presence/{uid}/{key}/{ok}')
    async def decide(uid:int,key:str,ok:bool,request:Request):
        from operations import send
        with db(True) as c:
            item=review(c,request,uid,key)
            send(c,uid,'hr','Pemeriksaan manual shift #'+str(item['sid'])+(' dikonfirmasi Owner.' if ok else ' perlu diulang.'))
        pending.pop(uid,None)
        notify(uid)
        return True
