import os,time,json,secrets,re,hmac,tempfile
from pathlib import Path
import jwt
from fastapi import FastAPI,Request
from fastapi.responses import HTMLResponse,PlainTextResponse
from starlette.concurrency import run_in_threadpool
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
root=Path(os.environ['STATE_DIRECTORY'])
dest=root/'pair.json'
origin='https://performaxpro.radjadigitalcreative.com'
prefix='/impor-pro'
project='radja-digital-creative'
number='1085595093828'
cookie='__Host-pro-upload'
keys=jwt.PyJWKClient('https://www.googleapis.com/oauth2/v3/certs',timeout=6)
until=int(os.environ['UNTIL'])
def valid(cid):
    return re.fullmatch(number+r'-[a-z0-9]+\.apps\.googleusercontent\.com',cid)
def verify(token,cid,nonce):
    key=keys.get_signing_key_from_jwt(token).key
    a=jwt.decode(token,key,algorithms=['RS256'],audience=cid,issuer=['accounts.google.com','https://accounts.google.com'],options={'require':['exp','iat','sub']})
    return a.get('nonce')==nonce and a.get('email_verified') is True and a.get('email')=='radjadigitalcreative@gmail.com' and a.get('azp',cid)==cid
def check(w,g):
    c=w['web']
    if not(valid(c['client_id']) and c['project_id']==project and origin+'/callback' in c['redirect_uris'] and isinstance(c['client_secret'],str) and len(c['client_secret'])>=12):return False
    p=g['project_info']
    return p['project_id']==project and str(p['project_number'])==number and any(i['client_info']['mobilesdk_app_id']=='1:1085595093828:android:a73faef77e576077316511' and i['client_info']['android_client_info']['package_name']=='id.rdc.performaxpro' and i.get('api_key',[{}])[0].get('current_key') for i in g['client'])
def save(w,g):
    with tempfile.NamedTemporaryFile(dir=root,mode='w',delete=False) as f:
        try:
            json.dump(dict(oauth=w,firebase=g),f)
            f.flush()
            os.fsync(f.fileno())
            os.link(f.name,dest)
        finally:os.unlink(f.name)
@app.api_route(prefix,methods=['GET','POST'])
async def gate(request:Request):
    if dest.exists() or time.time()>=until:return PlainTextResponse('Sesi sudah ditutup.',410)
    if request.method=='GET':
        n=secrets.token_urlsafe(32)
        r=HTMLResponse(page.replace('NONCE',n))
        r.set_cookie(cookie,n,secure=True,httponly=True,samesite='strict',max_age=1800)
        r.headers['Content-Security-Policy']=f"default-src 'none'; script-src 'nonce-{n}' https://accounts.google.com/gsi/client; frame-src https://accounts.google.com; connect-src 'self' https://accounts.google.com; style-src 'unsafe-inline' https://accounts.google.com; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
        r.headers['Cache-Control']='no-store'
        r.headers['Referrer-Policy']='strict-origin'
        return r
    n=request.cookies.get(cookie,'')
    if not n or request.headers.get('origin')!=origin or request.headers.get('content-type')!='application/json':return PlainTextResponse('Akses ditolak.',403)
    data=bytearray()
    async for chunk in request.stream():
        if len(data)+len(chunk)>131072:return PlainTextResponse('File terlalu besar.',413)
        data.extend(chunk)
    try:
        d=json.loads(data)
        w,g=d['w'],d['g']
        if not check(w,g):raise ValueError()
    except Exception:return PlainTextResponse('Periksa proyek RDC, callback dan paket Android Pro.',400)
    try:
        if not await run_in_threadpool(verify,d['t'],w['web']['client_id'],n):raise ValueError()
    except Exception:return PlainTextResponse('Verifikasi gagal. Muat ulang dan masuk dengan akun RDC.',403)
    try:save(w,g)
    except FileExistsError:return PlainTextResponse('Sudah diterima.',410)
    except OSError:return PlainTextResponse('Gagal menyimpan.',503)
    return PlainTextResponse('Kedua file diterima. Sesi sudah dikunci.')
page="""<!doctype html><html lang=id><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Performax Pro · Impor</title>
<style>body{background:#edf3fa;color:#112446;font:16px/1.55 system-ui;margin:6vh auto;padding:16px;max-width:440px}main{background:white;border-radius:24px;padding:24px;box-shadow:0 14px 48px #1232}b{color:#1458b5}input,button{display:block;margin:10px 0 22px;width:100%;font:inherit}button{padding:14px;background:#1458b5;border:0;border-radius:14px;color:white}button:disabled{opacity:.45}p{overflow-wrap:anywhere}</style>
<main><b>PERFORMAX PRO</b><h2>Impor sekali pakai</h2>
<label>1. OAuth Web · client_secret…json<input id=w type=file></label><p role=status id=statusw>Belum dipilih</p>
<label>2. Firebase · google-services.json<input id=g type=file></label><p role=status id=statusg>Belum dipilih</p>
<button id=retry>Periksa ulang kedua file</button><div id=login></div><button disabled id=send>Kirim kedua file</button><p role=status id=msg>Pilih kedua file, lalu masuk dengan akun pemilik RDC. Sesi berlaku 30 menit.</p></main>
<script nonce="NONCE">
const el=id=>document.getElementById(id),msg=el('msg'),btn=el('send')
let w,g,t
const parts={},seq={w:0,g:0}
function parseFile(s){
 let v=JSON.parse(s.trim())
 if(typeof v==='string')v=JSON.parse(v.trim())
 if(v?.installed)throw Error('Ini OAuth Android/Desktop. Pilih JSON dari Performax Pro Web (Web application).')
 if(v?.web){
  let c=v.web
  if(!c.client_id?.startsWith('1085595093828-')||c.project_id!=='radja-digital-creative')throw Error('Pilih OAuth Web proyek Radja Digital Creative.')
  if(!c.client_secret)throw Error('Client Secret tidak ada. Gunakan JSON Web asli.')
  if(!c.redirect_uris?.includes(location.origin+'/callback'))throw Error('Callback Pro belum tercantum. Unduh ulang JSON Performax Pro Web.')
  return v
 }
 if(v?.project_info){
  if(!v.client?.some(i=>i.client_info?.android_client_info?.package_name==='id.rdc.performaxpro'))throw Error('Unduh google-services.json untuk id.rdc.performaxpro.')
  return v
 }
 throw Error('Gunakan JSON OAuth Web atau google-services.json asli.')
}
async function ready(e){
 let id=e.target.id,version=++seq[id],f=e.target.files[0],label=id==='w'?'File 1':'File 2'
 let out=el('status'+id)
 out.style.color='#a22620'
 out.textContent=f?'Memeriksa…':'Belum dipilih'
 msg.textContent='Periksa status di bawah setiap file.'
 delete parts[id]
 if(!f)return
 if(!f.size||f.size>64000){out.textContent=label+' kosong atau melebihi 64 KB.';return}
 try{
  let raw=await f.text()
  if(raw.includes(String.fromCharCode(0)))raw=new TextDecoder(raw.charCodeAt(1)===0?'utf-16le':'utf-16be').decode(await f.arrayBuffer())
  let v=parseFile(raw)
  if(version!==seq[id])return
  parts[id]=v
  out.style.color='#08734e'
  out.textContent=v.web?'✓ OAuth Web terbaca':'✓ Firebase Android terbaca'
 }catch(err){if(version!==seq[id])return;out.textContent=label+' — '+(err instanceof SyntaxError?'JSON tidak valid. Unduh ulang file asli.':err instanceof DOMException?'Gagal membaca file. Simpan di Download HP dan buka lewat Chrome.':err.message);return}
 let all=Object.values(parts)
 w=all.find(v=>v.web);g=all.find(v=>v.project_info)
 if(!w||!g){
  if(all.length===2)msg.textContent=w?'Keduanya OAuth Web. Pilih google-services.json di kolom kedua.':'Keduanya Firebase. Pilih JSON OAuth Web di kolom pertama.'
  return
 }
 if(!window.google?.accounts?.id){msg.textContent='Login Google belum termuat. Buka di Chrome, muat ulang lalu pilih file lagi.';return}
 el('retry').hidden=true
 el('w').disabled=el('g').disabled=true
 msg.textContent='Masuk dengan akun pemilik RDC. Jika tombol tidak muncul, buka di Chrome dan muat ulang.'
 google.accounts.id.initialize({client_id:w.web.client_id,nonce:'NONCE',callback:r=>{t=r.credential;btn.disabled=false;msg.textContent='Tekan Kirim untuk melanjutkan.'}})
 google.accounts.id.renderButton(el('login'),{theme:'outline',size:'large'})
}
el('retry').onclick=()=>{
 delete parts.w;delete parts.g
 for(let id of ['w','g'])ready({target:el(id)})
}
el('w').onchange=el('g').onchange=ready
btn.onclick=async()=>{btn.disabled=true;msg.textContent='Mengirim…'
try{let r=await fetch('/impor-pro',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({w,g,t})})
msg.textContent=await r.text();if(r.ok){w=g=t=null;delete parts.w;delete parts.g;document.querySelectorAll('input').forEach(a=>a.value='');el('login').replaceChildren();btn.remove()}else btn.disabled=false}
catch{msg.textContent='Koneksi terputus. Muat ulang untuk cek status.'}}
</script><script src="https://accounts.google.com/gsi/client" async></script></html>"""
