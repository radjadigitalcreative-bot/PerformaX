"""Device-bound attendance. Only public keys, never biometric templates."""
import base64, json, secrets
from urllib.parse import urlsplit
from fastapi import HTTPException
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from webauthn import generate_registration_options, generate_authentication_options, options_to_json, verify_registration_response, verify_authentication_response
from webauthn.helpers.structs import AuthenticatorSelectionCriteria, AuthenticatorAttachment, UserVerificationRequirement, PublicKeyCredentialDescriptor

SCHEMA="""
CREATE TABLE IF NOT EXISTS punches(session TEXT PRIMARY KEY, action TEXT, nonce BLOB, expires INTEGER);
CREATE TABLE IF NOT EXISTS punch_keys(uid INTEGER PRIMARY KEY, kind TEXT, pub BLOB, cid BLOB, counter INTEGER);
CREATE TRIGGER IF NOT EXISTS forget_punch AFTER DELETE ON trusted BEGIN DELETE FROM punch_keys WHERE uid=OLD.uid; END;
CREATE TRIGGER IF NOT EXISTS forget_challenge AFTER DELETE ON sessions BEGIN DELETE FROM punches WHERE session=OLD.token; END;
"""
def device(c,u):
    r=c.execute('select kind from trusted where uid=?',(u['id'],)).fetchone()
    if not r or u['admin']:raise HTTPException(403,'Perangkat perlu persetujuan Owner.')
    return r[0],c.execute('select * from punch_keys where uid=?',(u['id'],)).fetchone()

def begin(c,u,sid,action,origin,t):
    kind,key=device(c,u)
    if action not in ('start','stop'):raise HTTPException(400)
    nonce=secrets.token_bytes(32)
    c.execute('insert or replace into punches values(?,?,?,?)',(sid,action,nonce,t+120))
    if kind=='Android':return dict(nonce=base64.b64encode(nonce).decode())
    args=dict(rp_id=urlsplit(origin).hostname,challenge=nonce,timeout=90000)
    uv=UserVerificationRequirement.REQUIRED
    if key:
        opts=generate_authentication_options(**args,user_verification=uv,allow_credentials=[PublicKeyCredentialDescriptor(id=key['cid'])])
    else:
        opts=generate_registration_options(**args,rp_name='Performax Pro',user_id=str(u['id']).encode(),user_name=u['email'],
          authenticator_selection=AuthenticatorSelectionCriteria(authenticator_attachment=AuthenticatorAttachment.PLATFORM,user_verification=uv))
    return dict(create=not key,options=json.loads(options_to_json(opts)))

def verify(c,u,sid,action,origin,t,proof):
    kind,key=device(c,u)
    row=c.execute('select * from punches where session=? and action=? and expires>?',(sid,action,t)).fetchone()
    if not row or not proof or (key and key['kind']!=kind):raise HTTPException(403,'Verifikasi absen diperlukan.')
    nonce=row['nonce']
    try:
        if kind=='Android':
            pub=base64.b64decode(proof['key'],validate=True)
            if key and pub!=key['pub']:raise ValueError()
            pk=serialization.load_der_public_key(pub)
            if not isinstance(pk,ec.EllipticCurvePublicKey) or not isinstance(pk.curve,ec.SECP256R1):raise ValueError()
            pk.verify(base64.b64decode(proof['signature'],validate=True),nonce,ec.ECDSA(hashes.SHA256()))
            cid,count=None,0
        else:
            args=dict(credential=proof,expected_challenge=nonce,expected_rp_id=urlsplit(origin).hostname,
                      expected_origin=origin,require_user_verification=True)
            if key:
                pub,cid=key['pub'],key['cid']
                result=verify_authentication_response(**args,credential_public_key=pub,credential_current_sign_count=key['counter'])
                if result.credential_id!=cid:raise ValueError()
                count=result.new_sign_count
            else:
                result=verify_registration_response(**args)
                pub,cid,count=result.credential_public_key,result.credential_id,result.sign_count
    except Exception:
        raise HTTPException(403,'Verifikasi gagal. Gunakan perangkat terdaftar atau hubungi Owner.')
    c.execute('delete from punches where session=?',(sid,))
    c.execute('insert or replace into punch_keys values(?,?,?,?,?)',(u['id'],kind,pub,cid,count))
