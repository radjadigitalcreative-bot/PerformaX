package id.rdc.performaxpro;

import android.app.*;
import android.content.*;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.view.*;
import android.webkit.*;
import android.widget.*;
import java.io.*;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.*;
import static id.rdc.performaxpro.Emerald.*;

/** Same-origin, in-app forms. No native JavaScript interface or session in URLs. */
public final class Workspace extends Activity {
 private WebView view;
 private String session,download;
 private PermissionRequest camera;
 private ValueCallback<Uri[]> chooser;
 private static final String BASE=Pro.base;
 private static final String COOKIE="__Host-pro=";
 static final Map<String,String> routes=new HashMap<>();
 static {
  routes.put("hub","Pusat tim");
  routes.put("office","Operasional");
  routes.put("jobs","Tugas & bukti");
  routes.put("mail","Pesan tim");
  routes.put("performance","Kinerja");
  routes.put("profile","Keamanan akun");
  routes.put("plans","Jadwal");
  routes.put("hr","Administrasi");
  routes.put("rules","Pengingat");
  routes.put("team","Tim & lokasi");
  routes.put("pay","Slip gaji");
  routes.put("attendance","Lokasi & verifikasi");
 }
 static boolean own(Uri u){return "https".equals(u.getScheme())&&Uri.parse(BASE).getEncodedAuthority().equals(u.getEncodedAuthority());}
 void message(String t){Toast.makeText(this,t,Toast.LENGTH_LONG).show();}
 protected void onCreate(Bundle state){
  super.onCreate(state);
  session=Pro.prefs.getString("token","");
  String route=getIntent().getStringExtra("route");
  if(session.isEmpty()||route==null||!routes.containsKey(route)){finish();return;}
  LinearLayout root=new LinearLayout(this);root.setOrientation(1);root.setBackgroundColor(Color.WHITE);
  root.setOnApplyWindowInsetsListener((v,i)->{v.setPadding(i.getSystemWindowInsetLeft(),i.getSystemWindowInsetTop(),i.getSystemWindowInsetRight(),i.getSystemWindowInsetBottom());return i;});
  getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR|View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
  Button back=new Button(this);style(back,true);back.setGravity(Gravity.START|Gravity.CENTER_VERTICAL);back.setText("‹   Kembali     /     "+routes.get(route));back.setOnClickListener(v->finish());root.addView(back);
  ProgressBar busy=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);root.addView(busy);
  view=new WebView(this);root.addView(view,new LinearLayout.LayoutParams(-1,0,1));setContentView(root);
  WebSettings settings=view.getSettings();settings.setAllowFileAccess(false);settings.setAllowContentAccess(false);
  settings.setJavaScriptEnabled(true);settings.setDomStorageEnabled(true);
  settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
  CookieManager cm=CookieManager.getInstance();cm.setAcceptThirdPartyCookies(view,false);
  view.setWebChromeClient(new WebChromeClient(){
   public void onProgressChanged(WebView v,int p){busy.setProgress(p);busy.setVisibility(p==100?View.GONE:View.VISIBLE);}
   public boolean onShowFileChooser(WebView v,ValueCallback<Uri[]> cb,FileChooserParams params){
    if(chooser!=null)chooser.onReceiveValue(null);
    chooser=cb;
    Intent pick=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
    pick.putExtra(Intent.EXTRA_MIME_TYPES,new String[]{"image/jpeg","image/png","video/mp4","application/pdf","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"});
    try{startActivityForResult(pick,31);}catch(ActivityNotFoundException e){chooser=null;cb.onReceiveValue(null);}
    return true;
   }
   public void onPermissionRequest(PermissionRequest r){
    if(!route.equals("attendance")||!own(r.getOrigin())||!Arrays.asList(r.getResources()).contains(PermissionRequest.RESOURCE_VIDEO_CAPTURE)){r.deny();return;}
    if(checkSelfPermission("android.permission.CAMERA")==0){r.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE});return;}
    camera=r;requestPermissions(new String[]{"android.permission.CAMERA"},41);
   }
   public void onPermissionRequestCanceled(PermissionRequest r){if(camera==r)camera=null;}
  });
  view.setWebViewClient(new WebViewClient(){
   public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){
    Uri u=r.getUrl();
    if(!own(u))return true;
    if("/login".equals(u.getPath())){message("Sesi habis. Masuk kembali melalui aplikasi.");finish();return true;}
    if("/".equals(u.getPath()))return false;
    if("/setup-maps".equals(u.getPath())||"/setup-fcm".equals(u.getPath())||"/android-pro.apk".equals(u.getPath())){
     try{startActivity(new Intent(Intent.ACTION_VIEW,u));}catch(Exception e){message("Browser tidak tersedia.");}
    }else save(u);
    return true;
   }
   public void onPageFinished(WebView v,String url){
    if(!own(Uri.parse(url)))return;
    String jump=getIntent().getStringExtra("focus");
    if(jump==null||!jump.matches("[A-Za-z]{1,24}"))jump="";
    String js="(()=>{const css=document.createElement('style');css.textContent='header,#bottom,#webPush,#logout,#consent,#clock,#outbox,#deskNav,#menuToggle,.greet,#today,#status{display:none!important}main{padding:12px 14px 28px!important;margin:auto!important}';document.head.append(css);"+
      "const consent=document.querySelector('#consent');if(consent)consent.closest('label').hidden=true;"+
      "let n=0;const timer=setInterval(()=>{let w=document.querySelector('#workspace');if(++n>100||!w){clearInterval(timer);return}if(!w.dataset.page)return;clearInterval(timer);"+
      "const key='"+jump+"';const kind=document.getElementById('kind');if(kind&&['overtime','loan','appeal','resign'].includes(key)){kind.value=key;kind.dispatchEvent(new Event('change'));kind.scrollIntoView();return}const el=document.getElementById(key);if(el){let parent=el;while(parent){if(parent.tagName==='DETAILS')parent.open=true;parent=parent.parentElement}el.scrollIntoView({block:'start'})}"+
      "},100)})()";
    v.evaluateJavascript(js,null);
   }
   public void onReceivedError(WebView v,WebResourceRequest r,WebResourceError e){if(r.isForMainFrame())message("Koneksi terputus. Buka kembali menu ini.");}
  });
  view.setDownloadListener((u,a,b,m,l)->save(Uri.parse(u)));
  cm.setCookie(BASE+"/",COOKIE+session+"; Path=/; Secure; HttpOnly; SameSite=Strict",ok->{
   if(isFinishing()||isDestroyed())return;
   if(ok)view.loadUrl(BASE+"/?pxScope="+Uri.encode(Pro.prefs.getString("scope",""))+"&night="+Pro.prefs.getBoolean("night",false)+"#"+route);else{message("Sesi tidak tersedia.");finish();}
  });
 }
 public void onRequestPermissionsResult(int code,String[] p,int[] g){
  super.onRequestPermissionsResult(code,p,g);
  if(code==41&&camera!=null){if(g.length>0&&g[0]==0)camera.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE});else camera.deny();camera=null;}
 }
 void save(Uri u){
  if(!own(u)||u.getPath()==null||!u.getPath().matches("/api/(roster-template|report/[0-9]{4}-[0-9]{2}|vault/[0-9]+|proof/[0-9]+)"))return;
  String fmt=u.getQueryParameter("fmt");
  String ext=u.getPath().startsWith("/api/vault/")?"pdf":"pdf".equals(fmt)?"pdf":"xlsx".equals(fmt)?"xlsx":"bin";
  String mime=ext.equals("pdf")?"application/pdf":ext.equals("xlsx")?"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet":"application/octet-stream";
  download=u.toString();
  try{startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType(mime).putExtra(Intent.EXTRA_TITLE,"Performax-"+u.getLastPathSegment()+"."+ext),32);}
  catch(Exception e){message("Penyimpanan tidak tersedia.");}
 }
 protected void onActivityResult(int code,int result,Intent data){
  super.onActivityResult(code,result,data);
  Uri target=result==RESULT_OK&&data!=null?data.getData():null;
  if(target!=null&&!"content".equals(target.getScheme()))target=null;
  if(code==31&&chooser!=null){chooser.onReceiveValue(target==null?null:new Uri[]{target});chooser=null;}
  if(code!=32||target==null||download==null)return;
  final Uri dest=target;final String source=download;download=null;
  new Thread(()->{
   HttpURLConnection c=null;
   try{
    if(!session.equals(Pro.prefs.getString("token","")))throw new IOException();
    c=(HttpURLConnection)new URL(source).openConnection();c.setInstanceFollowRedirects(false);c.setConnectTimeout(7000);c.setReadTimeout(18000);
    c.setRequestProperty("Cookie",COOKIE+session);
    if(c.getResponseCode()!=200||c.getHeaderField("Content-Disposition")==null)throw new IOException();
    try(InputStream in=c.getInputStream();OutputStream out=getContentResolver().openOutputStream(dest)){
     byte[] buf=new byte[16384];int n;while((n=in.read(buf))!=-1)out.write(buf,0,n);
    }
    runOnUiThread(()->message("File tersimpan."));
   }catch(Exception e){runOnUiThread(()->message("Unduhan gagal. Periksa sesi dan koneksi."));}
   finally{if(c!=null)c.disconnect();}
  },"pro-download").start();
 }
 protected void onDestroy(){
  if(chooser!=null)chooser.onReceiveValue(null);
  if(view!=null){view.stopLoading();view.destroy();}
  super.onDestroy();
 }
}
