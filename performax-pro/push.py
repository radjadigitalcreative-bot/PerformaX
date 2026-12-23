"""Send a wakeup only. The device must fetch private content after authentication."""
import os,time,httpx

def dispatch(db):
    from google.oauth2 import service_account
    from google.auth.transport.requests import Request
    with db(True) as c:
        c.execute('CREATE TABLE IF NOT EXISTS sent(device TEXT PRIMARY KEY,last INTEGER)')
        rows=c.execute("""SELECT d.token,d.session,max(i.id) last FROM devices d
        JOIN sessions s ON s.token=d.session JOIN staff a ON a.id=d.uid JOIN inbox i ON i.uid=d.uid
        LEFT JOIN sent ON sent.device=d.session WHERE s.expires>? AND a.active=1 AND i.seen=0
        AND i.id>coalesce(sent.last,0) GROUP BY d.session LIMIT 100""",(int(time.time()),)).fetchall()
    if not rows:
        return
    cred=service_account.Credentials.from_service_account_file(os.environ['GOOGLE_APPLICATION_CREDENTIALS'],
        scopes=['https://www.googleapis.com/auth/firebase.messaging'])
    cred.refresh(Request())
    url='https://fcm.googleapis.com/v1/projects/'+os.environ['PRO_FCM_PROJECT']+'/messages:send'
    with httpx.Client(timeout=6) as client:
        for r in rows:
            response=client.post(url,headers={'Authorization':'Bearer '+cred.token},
                json={'message':{'token':r['token'],'android':{'priority':'HIGH','ttl':'300s'},
                                 'data':{'type':'inbox'}}})
            with db(True) as c:
                if response.status_code==200:
                    c.execute('INSERT OR REPLACE INTO sent VALUES(?,?)',(r['session'],r['last']))
                elif response.status_code==404:
                    c.execute('DELETE FROM devices WHERE session=?',(r['session'],))
