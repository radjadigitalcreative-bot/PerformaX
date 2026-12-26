package id.rdc.performaxpro;
import android.app.*;
import com.google.android.gms.auth.api.identity.GetSignInIntentRequest;
import com.google.android.gms.auth.api.identity.Identity;
import android.graphics.*;
import static id.rdc.performaxpro.Emerald.*;
import android.os.*;
import android.view.*;
import android.widget.*;
import android.content.*;
import android.net.Uri;
import com.google.firebase.messaging.FirebaseMessaging;
import com.google.android.gms.tasks.Tasks;
import java.util.concurrent.TimeUnit;
import org.json.*;
public class Main extends Activity {
 void offlineNote(){
  String account=Pro.prefs.getString("account","");
  if(account.isEmpty()){say("Hubungkan akun terlebih dahulu.");return;}
  String[] names={"Masuk","Pulang","Laporan"},kinds={"start","stop","report"};
  new AlertDialog.Builder(this).setTitle("Catatan offline untuk ditinjau").setItems(names,(d,i)->{
   EditText input=new EditText(this);input.setHint("Keterangan tanpa data sensitif");
   new AlertDialog.Builder(this).setTitle(names[i]).setView(input).setMessage("Disimpan di perangkat pribadi sampai terkirim saat membuka aplikasi. Tidak mengubah absensi resmi.")
    .setPositiveButton("Simpan",(dlg,index)->{
     String msg=input.getText().toString().trim();
     if(msg.length()>350||(i==2&&msg.isEmpty())){say("Periksa catatan, maksimal 350 karakter.");return;}
     String ref=java.util.UUID.randomUUID().toString();
     try{
      JSONObject item=new JSONObject().put("account",account).put("kind",kinds[i]).put("observed",System.currentTimeMillis()/1000).put("body",msg).put("ref",ref);
      getSharedPreferences("outbox",0).edit().putString(ref,item.toString()).apply();say("Tersimpan di antrean. Muat ulang untuk mengirim.");
     }catch(Exception e){say("Gagal menyimpan.");}
    }).setNegativeButton("Batal",null).show();
  }).show();
 }
 void flushNotes(String account){
  Pro.prefs.edit().putString("account",account).apply();
  SharedPreferences queue=getSharedPreferences("outbox",0);
  for(String key:queue.getAll().keySet()){
   try{
    JSONObject note=new JSONObject(queue.getString(key,""));
    if(!account.equals(note.getString("account")))continue;
    Pro.call("/api/offline",note);
    queue.edit().remove(key).apply();
   }catch(Exception e){say("Ada catatan belum terkirim.");return;}
  }
 }
 String nonce;
 void login(){
  Pro.io.execute(()->{
   try{
    JSONObject data=new JSONObject(Pro.call("/api/android/challenge",new JSONObject()));
    nonce=data.getString("nonce");
    GetSignInIntentRequest req=GetSignInIntentRequest.builder().setServerClientId(data.getString("client")).setNonce(nonce).build();
    runOnUiThread(()->Identity.getSignInClient(this).getSignInIntent(req)
      .addOnSuccessListener(pi->{try{startIntentSenderForResult(pi.getIntentSender(),71,null,0,0,0);}
      catch(Exception e){say("Tidak bisa membuka pemilih akun.");}})
      .addOnFailureListener(e->say("Periksa layanan Google dan konfigurasi Android.")));
   }catch(Exception e){say("Login Google belum tersedia. Periksa jaringan atau hubungi Owner.");}
  });
 }
 protected void onActivityResult(int request,int result,Intent intent){
  super.onActivityResult(request,result,intent);
  if(request!=71||result!=RESULT_OK||nonce==null)return;
  try{
   String jwt=Identity.getSignInClient(this).getSignInCredentialFromIntent(intent).getGoogleIdToken();
   SharedPreferences installation=getSharedPreferences("installation",MODE_PRIVATE);
   String id=installation.getString("id",null);
   if(id==null){id=java.util.UUID.randomUUID().toString();installation.edit().putString("id",id).apply();}
   JSONObject data=new JSONObject().put("installation",id).put("nonce",nonce).put("token",jwt);
   nonce=null;
   Pro.io.execute(()->{try{
    String session=new JSONObject(Pro.call("/api/android/signin",data)).getString("token");
    Pro.prefs.edit().putString("token",session).apply();
    runOnUiThread(this::recreate);
    if(Pro.firebase)FirebaseMessaging.getInstance().getToken().addOnSuccessListener(t->Pro.io.execute(()->{
     try{if(session.equals(Pro.prefs.getString("token","")))Pro.call("/api/push",new JSONObject().put("push",t));}catch(Exception ignored){}
    }));
   }catch(Exception e){say("Gagal masuk. Pastikan akun terdaftar dan masih aktif.");}});
  }catch(Exception e){say("Ulangi pemilihan akun Google.");}
 }
 void post(String path,Object data){
  Pro.io.execute(()->{try{Pro.call("/api/"+path,data);runOnUiThread(this::recreate);}
    catch(Exception e){say("Belum tersimpan. Periksa jaringan, radius, izin atau status tugas.");}});
 }
 void startWork(){
  if(checkSelfPermission("android.permission.ACCESS_FINE_LOCATION")!=0){
   requestPermissions(new String[]{"android.permission.ACCESS_COARSE_LOCATION","android.permission.ACCESS_FINE_LOCATION"},2);return;
  }
  android.location.LocationManager lm=getSystemService(android.location.LocationManager.class);
  if(!lm.isProviderEnabled("gps")){say("Aktifkan GPS lalu ulangi.");return;}
  say("Mencari lokasi untuk absen…");
  android.location.LocationListener once=new android.location.LocationListener(){
   public void onLocationChanged(android.location.Location p){
    lm.removeUpdates(this);
    if(visible!=Main.this)return;
    if(p.isFromMockProvider()){say("Lokasi simulasi ditolak.");return;}
    try{post("shift/start",new JSONObject().put("lat",p.getLatitude()).put("lon",p.getLongitude())
     .put("accuracy",p.getAccuracy()).put("observed",p.getTime()/1000.0));}catch(Exception e){say("Lokasi tidak valid.");}
   }
   public void onStatusChanged(String a,int b,Bundle c){}
   public void onProviderEnabled(String p){}
   public void onProviderDisabled(String p){}
  };
  lm.requestSingleUpdate("gps",once,Looper.getMainLooper());
  page.postDelayed(()->{lm.removeUpdates(once);if(info.getText().toString().startsWith("Mencari"))say("GPS belum siap. Coba lagi.");},30000);
 }
 void note(String path){
  EditText field=new EditText(this);field.setHint("Tulis laporan");
  new AlertDialog.Builder(this).setTitle("Laporan kerja").setView(field).setNegativeButton("Batal",null)
  .setPositiveButton("Kirim",(d,i)->{try{
   String msg=field.getText().toString().trim();
   if(msg.length()<1||msg.length()>500){say("Isi 1–500 karakter.");return;}
   post(path,path.equals("case")?new JSONObject().put("kind","report").put("body",msg):
     new JSONObject().put("reply",msg).put("accept",true));
  }catch(Exception e){say("Periksa laporan.");}}).show();
 }
 void checklist(int id){
  Pro.io.execute(()->{try{
   JSONArray steps=new JSONObject(Pro.call("/api/thread/"+id,null)).getJSONArray("steps");
   runOnUiThread(()->{
    if(steps.length()==0){say("Tidak ada checklist.");return;}
    String[] names=new String[steps.length()];boolean[] done=new boolean[steps.length()];
    for(int i=0;i<names.length;i++){JSONObject s=steps.optJSONObject(i);done[i]=s.optInt("done")==1;names[i]=(done[i]?"✓ ":"○ ")+s.optString("label");}
    new AlertDialog.Builder(this).setTitle("Checklist").setItems(names,(d,i)->post("step/"+steps.optJSONObject(i).optInt("id")+"/"+!done[i],new JSONObject())).show();
   });
  }catch(Exception e){say("Checklist belum tersedia.");}});
 }
 LinearLayout nativePage;
 void renderWork(JSONObject u,JSONObject w){
  if(visible!=this)return;
  nativePage.removeAllViews();LinearLayout old=page;page=nativePage;
  boolean admin=u.optInt("admin")==1;
  if(!admin){
   if(u.isNull("shift")){
    button("Absen masuk dengan GPS",this::startWork);
    button("Masuk tanpa lokasi jika diizinkan",()->post("shift/start",JSONObject.NULL));
   }else button("Akhiri shift",()->{stopService(new Intent(this,Tracker.class));post("shift/stop",new JSONObject());});
   button("Laporan harian",()->note("case"));
  }
  JSONObject security=w.optJSONObject("security");
  if(admin&&security!=null){
   JSONArray pending=security.optJSONArray("requests"),team=security.optJSONArray("team");
   for(int i=0;i<pending.length();i++){
    JSONObject r=pending.optJSONObject(i);
    String name="#"+r.optInt("uid");
    for(int k=0;k<team.length();k++)if(team.optJSONObject(k).optInt("id")==r.optInt("uid"))name=team.optJSONObject(k).optString("name");
    String desc=name+" • "+r.optString("kind")+" #"+r.optInt("id");
    label(desc,18);
    button("Tinjau perangkat",()->new AlertDialog.Builder(this).setTitle(desc)
      .setMessage("Pastikan identitas karyawan. Persetujuan mengakhiri sesi dan shift lama.")
      .setPositiveButton("Setujui",(d,n)->post("security/"+r.optInt("uid")+"/allow/"+r.optInt("id"),new JSONObject()))
      .setNegativeButton("Tolak",(d,n)->post("security/"+r.optInt("uid")+"/deny/"+r.optInt("id"),new JSONObject()))
      .setNeutralButton("Batal",null).show());
   }
  }
  label("Tugas",20);
  JSONArray jobs=w.optJSONArray("jobs");
  for(int i=0;i<jobs.length();i++){
   JSONObject j=jobs.optJSONObject(i);int id=j.optInt("id");String state=j.optString("state");
   if(state.equals("done"))continue;
   label((j.optInt("urgent")==1?"Mendesak • ":"")+j.optString("title")+" • "+new java.util.Date(j.optLong("due")*1000),16);
   if(!admin&&state.equals("open"))button("Mulai",()->post("job/"+id+"/start",new JSONObject()));
   if(!admin&&state.equals("doing")){
    button("Checklist",()->checklist(id));
    button("Ajukan hasil",()->note("job/"+id+"/submit"));
   }
  }
  label("Pesan terbaru",20);
  JSONArray mail=w.optJSONArray("inbox");
  for(int i=0;i<Math.min(20,mail.length());i++){
   JSONObject m=mail.optJSONObject(i);label(m.optString("body"),15);
   if(m.optInt("seen")==0)button("Tandai dibaca",()->post("read/"+m.optInt("id"),new JSONObject()));
  }
  page=old;
 }
 static volatile Main visible;
 LinearLayout page;
 TextView info;
 Emerald.Card card;
 void open(String view){startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse(Pro.base+"#"+view)));}
 int d(int x){return dp(this,x);}
 Dialog dialog;
 TextView label(String s,int size){
  TextView v=new TextView(this);v.setText(s);v.setTextSize(size);v.setTextColor(INK);v.setLineSpacing(0,1.14f);v.setPadding(d(5),d(14),d(5),d(12));if(size>=20)v.setTypeface(Typeface.DEFAULT_BOLD);page.addView(v);return v;
 }
 void button(String label,Runnable job){
  Button b=new Button(this);b.setText(label);style(b,label.startsWith("Hentikan")||label.startsWith("Putuskan"));b.setOnClickListener(v->job.run());page.addView(b);
 }
 void say(String s){runOnUiThread(()->info.setText(s));}
 protected void onCreate(Bundle b){
  super.onCreate(b);ScrollView root=new ScrollView(this);page=new LinearLayout(this);page.setOrientation(LinearLayout.VERTICAL);
  root.setBackgroundColor(CREAM);root.setFillViewport(true);
  getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR|View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
  getWindow().setStatusBarColor(CREAM);getWindow().setNavigationBarColor(CREAM);
  root.setOnApplyWindowInsetsListener((view,insets)->{
   page.setPadding(d(18)+insets.getSystemWindowInsetLeft(),d(12)+insets.getSystemWindowInsetTop(),d(18)+insets.getSystemWindowInsetRight(),d(25)+insets.getSystemWindowInsetBottom());return insets;});
  root.addView(page);setContentView(root);
  TextView brand=label("Performax Pro",25);brand.setCompoundDrawablesWithIntrinsicBounds(R.drawable.performax,0,0,0);brand.setCompoundDrawablePadding(d(8));
  card=new Emerald.Card(this);page.addView(card);
  info=label("Ruang kerja Android",15);info.setTextColor(PINE);
  if(!Pro.base.startsWith("https://")){say("Build belum dikonfigurasi untuk server HTTPS.");return;}
  if(!Pro.prefs.contains("token"))button("Masuk dengan Google",this::login);
  if(!Pro.prefs.contains("token")){
   label("Perangkat baru perlu persetujuan Owner. Setelah disetujui, masuk kembali.",16);
   return;
  }
  if(Build.VERSION.SDK_INT>=33&&checkSelfPermission("android.permission.POST_NOTIFICATIONS")!=0)
   requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"},1);
  button("Catatan offline",this::offlineNote);
  button("Muat ulang",this::recreate);
  nativePage=new LinearLayout(this);nativePage.setOrientation(LinearLayout.VERTICAL);page.addView(nativePage);
  label("Portal lengkap",19);
  LinearLayout quick=new LinearLayout(this);page.addView(quick);
  String[] names={"Tugas","Pesan","Kinerja","Profil"},links={"jobs","mail","performance","profile"};
  for(int j=0;j<links.length;j++){
   String link=links[j];Button btn=new Button(this);style(btn,true);btn.setText(names[j]);btn.setTextSize(13);btn.setPadding(0,0,0,0);
   btn.setOnClickListener(v->open(link));LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,-2,1f);lp.setMargins(d(2),d(10),d(2),0);quick.addView(btn,lp);
  }
  label("Lokasi kerja",21);
  label("Mulai shift sebelum berbagi. Saat berbagi, pemilik melihat titik dan waktu terakhir. Jika lokasi dimatikan saat layanan berjalan, pemilik menerima peringatan. Jika riwayat disetujui di portal, titik offline ditampung di memori selama shift, maksimal satu jam. Hentikan berbagi kapan saja.",16);
  button("Bagikan lokasi shift",()->{
   if(checkSelfPermission("android.permission.ACCESS_COARSE_LOCATION")!=0){
    requestPermissions(new String[]{"android.permission.ACCESS_COARSE_LOCATION","android.permission.ACCESS_FINE_LOCATION"},2);return;
   }
   Pro.io.execute(()->{try{
    JSONObject current=new JSONObject(Pro.call("/api/me",null)).getJSONObject("shift");
    int id=current.getInt("id");
    runOnUiThread(()->{if(visible==this)startForegroundService(new Intent(this,Tracker.class).putExtra("sid",id).putExtra("history",current.optInt("trail")==1));});
   }catch(Exception ex){say("Cek sesi, jaringan dan shift aktif.");}});
  });
  button("Hentikan berbagi",()->stopService(new Intent(this,Tracker.class)));
  button("Putuskan perangkat",()->Pro.io.execute(()->{
   try{Pro.call("/api/unlink",new JSONObject());Pro.clear();runOnUiThread(this::recreate);}
   catch(Exception err){say("Periksa jaringan atau sesi.");}
  }));
 }
 protected void onResume(){
  super.onResume();visible=this;
  if(Pro.prefs.contains("token"))Pro.io.execute(()->{
   try{
    JSONObject profile=new JSONObject(Pro.call("/api/me",null));
    runOnUiThread(()->{
     card.state.setText("Halo, "+profile.optString("name"));
     card.detail.setText(profile.optInt("admin")==1?"WIB  •  Owner":profile.isNull("shift")?"WIB  •  Belum absen":"WIB  •  Sedang bekerja");
    });
    if(profile.optInt("admin")==0)flushNotes(profile.getString("account"));
    JSONObject work=new JSONObject(Pro.call("/api/work",null));runOnUiThread(()->renderWork(profile,work));JSONArray m=work.getJSONArray("inbox");
    say(Pro.firebase?"Perangkat terhubung":"Push belum dikonfigurasi");
    for(int i=0;i<m.length();i++){JSONObject x=m.getJSONObject(i);
     if(x.getInt("urgent")==1&&x.getInt("seen")==0){urgent(x);break;}}
   }catch(SecurityException e){runOnUiThread(this::recreate);}catch(Exception e){say("Koneksi terputus");}
  });
 }
 protected void onPause(){visible=null;super.onPause();}
 void urgent(JSONObject x){
  runOnUiThread(()->{
   if(visible!=this||dialog!=null&&dialog.isShowing())return;
   dialog=new Dialog(this,android.R.style.Theme_Material_Light_NoActionBar_Fullscreen);
   LinearLayout l=new LinearLayout(this);l.setOrientation(1);l.setGravity(Gravity.CENTER);l.setPadding(d(26),d(64),d(26),d(64));l.setBackgroundColor(CREAM);
   TextView title=new TextView(this);title.setText("MENDESAK\n\n"+x.optString("body"));title.setTextSize(24);title.setTextColor(INK);title.setTypeface(Typeface.DEFAULT_BOLD);title.setPadding(0,0,0,d(28));l.addView(title);
   Button ok=new Button(this);style(ok,false);ok.setText("Tandai dibaca");l.addView(ok);
   ok.setOnClickListener(v->{dialog.dismiss();Pro.io.execute(()->{try{Pro.call("/api/read/"+x.optInt("id"),new JSONObject());}catch(Exception e){say("Gagal menandai pesan.");}});});
   ScrollView scroll=new ScrollView(this);scroll.addView(l);dialog.setContentView(scroll);dialog.show();
  });
 }
}
