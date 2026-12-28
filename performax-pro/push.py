"""Send a wakeup only. The device must fetch private content after authentication."""
import os,time,httpx,json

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
    with open(os.environ['GOOGLE_APPLICATION_CREDENTIALS']) as src:
        info=json.load(src)
    if info.get('type')=='owner_oauth':
        cred=owner_credentials(info['refresh_token'],os.environ['GOOGLE_CLIENT_ID'],os.environ['GOOGLE_CLIENT_SECRET'])
    else:
        cred=service_account.Credentials.from_service_account_info(info,
            scopes=['https://www.googleapis.com/auth/firebase.messaging'])
        cred.refresh(Request())
    url='https://fcm.googleapis.com/v1/projects/'+os.environ['PRO_FCM_PROJECT']+'/messages:send'
    with httpx.Client(timeout=6) as client:
        for r in rows:
            try:
                response=client.post(url,headers={'Authorization':'Bearer '+cred.token},
                json={'message':{'token':r['token'],'android':{'priority':'HIGH','ttl':'300s'},
                                 'data':{'type':'inbox'}}})
            except httpx.TransportError:
                import control
                control.health(db,'FCM',False)
                continue
            import control
            control.health(db,'FCM',response.status_code==200)
            with db(True) as c:
                if response.status_code==200:
                    c.execute('INSERT OR REPLACE INTO sent VALUES(?,?)',(r['session'],r['last']))
                elif response.status_code==404:
                    try:details=response.json()['error']['details']
                    except (ValueError,KeyError,TypeError):continue
                    if isinstance(details,list) and any(isinstance(d,dict) and d.get('errorCode')=='UNREGISTERED' for d in details):
                        c.execute('DELETE FROM devices WHERE session=? AND token=?',(r['session'],r['token']))

def verify_sender(info):
    from google.oauth2 import service_account
    from google.auth.transport.requests import Request
    project='radja-digital-creative'
    if (info.get('type')!='service_account' or info.get('project_id')!=project or
        info.get('client_email')!='performax-pro-fcm@'+project+'.iam.gserviceaccount.com' or
        info.get('token_uri')!='https://oauth2.googleapis.com/token'):
        raise ValueError()
    clean={k:info[k] for k in ('type','project_id','client_email','private_key','private_key_id','token_uri')}
    credential=service_account.Credentials.from_service_account_info(clean,scopes=['https://www.googleapis.com/auth/firebase.messaging'])
    credential.refresh(Request())
    response=httpx.post('https://fcm.googleapis.com/v1/projects/'+project+'/messages:send',
        headers={'Authorization':'Bearer '+credential.token},timeout=8,
        json={'validate_only':True,'message':{'topic':'performax-pro-validation','data':{'type':'inbox'}}})
    if response.status_code!=200:raise ValueError()
    return clean


def owner_credentials(refresh,client,secret):
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    cred=Credentials(None,refresh_token=refresh,client_id=client,client_secret=secret,
        token_uri='https://oauth2.googleapis.com/token',scopes=['https://www.googleapis.com/auth/firebase.messaging'])
    cred.refresh(Request())
    return cred

def validate_refresh(refresh,client,secret):
    cred=owner_credentials(refresh,client,secret)
    r=httpx.post('https://fcm.googleapis.com/v1/projects/radja-digital-creative/messages:send',
        headers={'Authorization':'Bearer '+cred.token},timeout=8,
        json={'validate_only':True,'message':{'topic':'performax-pro-validation','data':{'type':'inbox'}}})
    return r.status_code==200

def probe_browser(token,proof,mode):
    with open(os.environ['GOOGLE_APPLICATION_CREDENTIALS']) as src:
        info=json.load(src)
    if info.get('type')=='owner_oauth':
        cred=owner_credentials(info['refresh_token'],os.environ['GOOGLE_CLIENT_ID'],os.environ['GOOGLE_CLIENT_SECRET'])
    else:
        from google.oauth2 import service_account
        from google.auth.transport.requests import Request
        cred=service_account.Credentials.from_service_account_info(info,
            scopes=['https://www.googleapis.com/auth/firebase.messaging'])
        cred.refresh(Request())
    res=httpx.post('https://fcm.googleapis.com/v1/projects/radja-digital-creative/messages:send',
        headers={'Authorization':'Bearer '+cred.token},timeout=8,
        json={'message':{'token':token,'webpush':{'headers':{'TTL':'120','Urgency':'high'}},
              'data':{'type':'browser-probe','proof':proof,'mode':mode}}})
    return res.status_code==200
