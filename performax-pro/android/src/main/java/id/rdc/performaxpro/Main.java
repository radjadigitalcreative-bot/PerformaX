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
 boolean updating;
 void checkRelease(boolean manual){
  if(updating)return;
  updating=true;
  new Thread(()->{
   try{
    JSONObject v=new JSONObject(Pro.call("/api/mobile-version",null));
    int code=v.getInt("code");
    String hash=v.getString("sha256");
    if(!hash.matches("[a-f0-9]{64}"))throw new Exception();
    Pro.prefs.edit().putLong("updateAt",System.currentTimeMillis()).apply();
    runOnUiThread(()->{
     if(visible!=this||isFinishing())return;
     if(code<=BuildConfig.VERSION_CODE){if(manual)say("Versi terbaru terpasang");return;}
     new AlertDialog.Builder(this).setTitle("Performax Pro "+v.optString("version"))
       .setMessage("Unduh pembaruan resmi? Buka berkas di Unduhan lalu konfirmasi pemasangan Android.")
       .setNegativeButton("Nanti",null).setPositiveButton("Unduh",(d,w)->downloadRelease(code,hash)).show();
    });
   }catch(Exception e){if(manual)runOnUiThread(()->say("Gagal memeriksa pembaruan"));}
   finally{runOnUiThread(()->updating=false);}
  },"version").start();
 }
 void downloadRelease(int code,String hash){
  if(updating)return;
  updating=true;
  say("Mengunduh pembaruan…");
  new Thread(()->{
   java.io.File tmp=null;
   java.net.HttpURLConnection h=null;
   Uri uri=null;
   try{
    h=(java.net.HttpURLConnection)new java.net.URL(Pro.base+"/api/mobile-build").openConnection();
    h.setInstanceFollowRedirects(false);h.setConnectTimeout(10000);h.setReadTimeout(30000);
    h.setRequestProperty("Cookie","__Host-pro="+Pro.prefs.getString("token",""));
    h.setRequestProperty("Origin",Pro.base);
    if(h.getResponseCode()!=200)throw new java.io.IOException();
    tmp=java.io.File.createTempFile("update",".apk",getCacheDir());
    var digest=java.security.MessageDigest.getInstance("SHA-256");
    try(var in=new java.security.DigestInputStream(h.getInputStream(),digest);var out=new java.io.FileOutputStream(tmp)){
     byte[] buf=new byte[32768];int total=0,n;
     while((n=in.read(buf))!=-1){if((total+=n)>100000000)throw new java.io.IOException();out.write(buf,0,n);}
    }
    if(!hash.equals(String.format("%064x",new java.math.BigInteger(1,digest.digest()))))throw new SecurityException();
    if(Build.VERSION.SDK_INT<29){
     runOnUiThread(()->startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse(Pro.base+"/api/mobile-build"))));return;
    }
    ContentValues cv=new ContentValues();
    cv.put("_display_name","Performax-Pro-"+code+".apk");cv.put("mime_type","application/vnd.android.package-archive");cv.put("is_pending",1);
    uri=getContentResolver().insert(android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI,cv);
    if(uri==null)throw new java.io.IOException();
    try(var out=getContentResolver().openOutputStream(uri)){java.nio.file.Files.copy(tmp.toPath(),out);}
    cv.clear();cv.put("is_pending",0);getContentResolver().update(uri,cv,null,null);uri=null;
    runOnUiThread(()->say("Pembaruan siap. Buka Performax-Pro-"+code+".apk di Unduhan."));
   }catch(Exception e){runOnUiThread(()->say("Pembaruan gagal. Coba lagi dari Profil."));}
   finally{if(h!=null)h.disconnect();if(tmp!=null)tmp.delete();if(uri!=null)try{getContentResolver().delete(uri,null,null);}catch(Exception ignored){}runOnUiThread(()->updating=false);}
  },"download").start();
 }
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
  Pro.io.execute(()->{try{Pro.call("/api/"+path,data);runOnUiThread(()->{getIntent().putExtra("resumeTab",tab);recreate();});}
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
    try{punch.run("start",new JSONObject().put("lat",p.getLatitude()).put("lon",p.getLongitude())
     .put("accuracy",p.getAccuracy()).put("observed",p.getTime()/1000.0),user.getString("account"));}catch(Exception e){say("Lokasi tidak valid.");}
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
  clearMap();nativePage.removeAllViews();LinearLayout old=page;page=nativePage;
  boolean admin=u.optInt("admin")==1;
  user=u;work=w;
  boolean owner=u.optBoolean("owner");
  String[] tabs=owner?new String[]{"Beranda","Tim","Peta","Kinerja","Profil"}:new String[]{"Beranda","Tugas","Absen","Pesan","Profil"};
  nav.removeAllViews();
  for(int i=0;i<tabs.length;i++){
   int k=i;
   tile(nav,tabs[i],!owner&&k==2,()->{if(!owner&&k==2)attend();else select(tabs[k]);});
  }
  if(!owner&&(tab.equals("Tim")||tab.equals("Peta")))tab="Beranda";
  boolean home=tab.equals("Beranda");
  card.setVisibility(home?View.VISIBLE:View.GONE);
  options.setVisibility(tab.equals("Profil")?View.VISIBLE:View.GONE);
  String first=u.optString("name").trim().split(" ")[0];
  int hour=Integer.parseInt(fmt("HH",System.currentTimeMillis()/1000));
  greeting.setText(home?"Selamat "+(hour<4?"malam":hour<11?"pagi":hour<15?"siang":hour<18?"sore":"malam")+", "+first:tab);
  date.setText(fmt("EEEE, d MMMM yyyy",System.currentTimeMillis()/1000)+"   •   "+(owner?"Owner":"Karyawan"));
  info.setVisibility(View.GONE);
  if(home&&!admin){
   card.clock.setVisibility(View.VISIBLE);
   boolean off=u.isNull("shift");
   card.state.setText(off?"●  Belum absen":"●  Sedang bekerja");
   card.detail.setText(planLabel()+"\n"+(off?"Sentuh sidik jari untuk absen masuk":"Masuk "+fmt("HH:mm",u.optJSONObject("shift").optLong("start"))+"   •   Sentuh sidik jari untuk pulang"));
   LinearLayout quick=new LinearLayout(this);page.addView(quick);
   for(String t:new String[]{"Jadwal","Izin","Riwayat","Lainnya"})tile(quick,t,false,()->select(t));
  }
  if(owner&&(home||tab.equals("Tim")||tab.equals("Peta")||tab.equals("Kinerja"))){
   JSONArray names=w.optJSONArray("companies");
   if(names!=null){
    String[] choices=new String[names.length()+1];choices[0]="Semua perusahaan";
    for(int i=0;i<names.length();i++)choices[i+1]=names.optString(i);
    String selection=Pro.prefs.getString("scope","");
    button((selection.isEmpty()?choices[0]:selection)+"   ▾",()->new AlertDialog.Builder(this).setTitle("Filter perusahaan").setItems(choices,(dlg,k)->{
     Pro.prefs.edit().putString("scope",k==0?"":choices[k]).apply();recreate();
    }).show());
   }
  }
  if(owner&&home){
   int total=0,here=0,active=0;
   JSONArray branches=w.optJSONObject("overview").optJSONArray("branches");
   for(int i=0;i<branches.length();i++){JSONObject b=branches.optJSONObject(i);total+=b.optInt("staff");here+=b.optInt("present");active+=b.optInt("working");}
   card.state.setText("Kehadiran tim");card.clock.setVisibility(View.GONE);
   JSONObject stats=w.optJSONObject("overview").optJSONObject("attendance");
   int leave=stats==null?0:stats.optInt("leave");
   card.detail.setTextSize(17);card.detail.setText(total+" karyawan\n"+here+" hadir    "+leave+" izin    "+(stats==null?0:stats.optInt("missing"))+" belum");
  }
  if(owner&&(home||tab.equals("Peta"))){

   if(home){
    menu("Pusat kendali dan laporan AI","office","controlPro");
    menu("Impor Excel dan kalender shift","office","rosterPro");
    menu("Dasbor eksekutif","office","overviewTen");
    LinearLayout quick=new LinearLayout(this);page.addView(quick);
    tile(quick,"Karyawan",false,()->open("hub","employees"));
    tile(quick,"Buat tugas",false,()->open("jobs","job"));
    tile(quick,"Jadwal",false,()->select("Jadwal"));
    tile(quick,"Lainnya",false,()->select("Tim"));

   }
   if(home)label("Perlu perhatian",20);
   JSONObject counts=w.optJSONObject("overview").optJSONObject("attendance");
   int pendingJobs=0;
   JSONArray list=w.optJSONArray("jobs");
   for(int i=0;i<list.length();i++){
    JSONObject x=list.optJSONObject(i);
    if(x.optInt("urgent")==1&&("open".equals(x.optString("state"))||"doing".equals(x.optString("state"))))pendingJobs++;
   }
   if(counts!=null)label(counts.optInt("missing")+" karyawan belum absen",15);
   label(pendingJobs+" tugas mendesak",15).setTextColor(pendingJobs>0?0xffbe352e:PINE);
   label("Peta tim",21);buildMap();
  }
  if(tab.equals("Profil")){
   button("Periksa pembaruan • "+BuildConfig.VERSION_NAME,()->checkRelease(true));
   button(Pro.prefs.getBoolean("night",false)?"Tema terang":"Tema gelap",()->{Pro.prefs.edit().putBoolean("night",!Pro.prefs.getBoolean("night",false)).apply();recreate();});
   menu("Kalender, KPI dan dokumen","hub","hub");
   label(u.optString("name"),21);label(u.optString("email"),15);
   button("Semua menu",()->select("Lainnya"));
   if(!owner){menu("Kinerja dan absensi","performance","period");menu("Slip gaji saya","pay","period");}
   menu("Hak akses dan keamanan","profile","securityPanel");
   if(owner)menu("Uji notifikasi Owner","profile","ownerFiles");
   if(!owner)button("Riwayat absensi",()->select("Riwayat"));
   button("Izin notifikasi Android",()->startActivity(new Intent(android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(android.provider.Settings.EXTRA_APP_PACKAGE,getPackageName())));
   workLocation.setVisibility(owner?View.GONE:View.VISIBLE);
   offline.setVisibility(owner?View.GONE:View.VISIBLE);
  }
  if(tab.equals("Jadwal")){
   menu(owner?"Tambah jadwal dan atur radius":"Detail jadwal kerja","plans",owner?"plan":"plans");
   if(owner)menu("Cabang dan radius GPS","plans","site");
   JSONArray plans=w.optJSONArray("plans");
   if(plans.length()==0)label("Belum ada jadwal.",16);
   for(int i=0;i<plans.length();i++){JSONObject p=plans.optJSONObject(i);label(p.optString("branch")+"  •  "+fmt("dd MMM  HH:mm",p.optLong("begin"))+" – "+fmt("HH:mm",p.optLong("end")),16);}
  }
  if(tab.equals("Izin")){
   menu("Ajukan izin atau cuti","hr","hr");
   menu("Pengajuan lembur","hr","overtime");
   menu("Pinjaman","hr","loan");
   menu("Banding","hr","appeal");
   menu("Pengunduran diri","hr","resign");
   button("Laporan harian",()->note("case"));
  }
  if(tab.equals("Riwayat"))history();
  if(tab.equals("Lainnya")||owner&&tab.equals("Tim"))directory(owner);
  if(tab.equals("Kinerja")){
   menu("Tren KPI dan rekap","office","trendTen");
   menu("Rekap bulanan dan ekspor Excel","performance","period");
   menu("Slip gaji dan PDF","pay","period");
   menu(owner?"Administrasi dan KPI":"Pengajuan dan laporan","hr","hr");
   if(owner)menu("Riwayat kehadiran","team","history");
  }
  JSONObject security=w.optJSONObject("security");
  if(owner&&security!=null&&(home||tab.equals("Tim"))){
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
  if(home&&!owner||tab.equals("Tugas")){
  if(!home){
   if(owner){menu("Buat tugas","jobs","job");menu("Susun tugas dengan AI","jobs","draftJob");}
   menu("Hari ini, mendatang dan riwayat","jobs","tabs");
  }
  label(home?"Tugas hari ini":"Semua tugas",20);
  JSONArray jobs=w.optJSONArray("jobs");
  int done=0,totalJobs=0;
  long today=(System.currentTimeMillis()/1000+25200)/86400;
  for(int i=0;i<jobs.length();i++){
   JSONObject item=jobs.optJSONObject(i);
   long day=(item.optLong("due")+25200)/86400;
   if(home&&(day>today||day<today&&"done".equals(item.optString("state"))))continue;
   totalJobs++;if("done".equals(item.optString("state")))done++;
  }
  if(totalJobs>0){
   label(done+" dari "+totalJobs+" selesai",15);
   ProgressBar bar=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);bar.setProgressTintList(android.content.res.ColorStateList.valueOf(PINE));bar.setProgress(done*100/totalJobs);page.addView(bar);
  }else label("Belum ada tugas.",16);
  for(int i=0;i<jobs.length();i++){
   if(home&&(jobs.optJSONObject(i).optLong("due")+25200)/86400>today)continue;
   JSONObject j=jobs.optJSONObject(i);int id=j.optInt("id");String state=j.optString("state");
   if(state.equals("done"))continue;
   boolean overdue=j.optLong("due")<System.currentTimeMillis()/1000;boolean hot=j.optInt("urgent")==1;
   TextView job=label((overdue?"Lewat tenggat  •  ":"")+(hot?"Mendesak  •  ":"")+j.optString("title")+"\n"+fmt("dd MMM  HH:mm",j.optLong("due"))+" WIB",16);
   if(j.optInt("steps")>0)job.append("\n"+j.optInt("completed")+" / "+j.optInt("steps")+" subtugas • "+(100*j.optInt("completed")/j.optInt("steps"))+"%");
   job.setBackground(shape(this,hot?0xffffefed:MINT,15));job.setTextColor(hot?0xffab3328:INK);job.setPadding(d(14),d(14),d(14),d(14));
   ((LinearLayout.LayoutParams)job.getLayoutParams()).topMargin=d(10);
   job.setOnClickListener(v->open("jobs","tabs"));
   if(!admin&&state.equals("open"))button("Mulai",()->post("job/"+id+"/start",new JSONObject()));
   if(!admin&&state.equals("doing")){
    button("Checklist",()->checklist(id));
    button("Ajukan hasil",()->note("job/"+id+"/submit"));
   }
  }
  button("Buka semua tugas",()->open("jobs"));
  }
  if(tab.equals("Pesan"))menu("Grup dan status pesan","office","groupsTen");
  if(tab.equals("Pesan")||owner&&home){
  if(tab.equals("Pesan")){
   menu("Percakapan tim","mail","people");
   if(owner){menu("Kirim pesan atau peringatan AI","mail","messageForm");menu("Pengingat karyawan","rules","policy");}
  }
  JSONArray inbox=w.optJSONArray("inbox");int unseen=0;
  for(int i=0;i<inbox.length();i++)if(inbox.optJSONObject(i).optInt("seen")==0)unseen++;
  label(unseen==0?"Pesan terbaru":"Pesan terbaru · "+unseen+" belum dibaca",20);
  JSONArray mail=w.optJSONArray("inbox");
  for(int i=0;i<Math.min(20,mail.length());i++){
   JSONObject m=mail.optJSONObject(i);
   TextView msg=label(m.optString("body"),15);msg.setBackground(shape(this,m.optInt("seen")==0?MINT:Emerald.SURFACE,16));
   msg.setPadding(d(16),d(14),d(16),d(14));((LinearLayout.LayoutParams)msg.getLayoutParams()).topMargin=d(9);
   if(m.optInt("seen")==0)button("Tandai dibaca",()->post("read/"+m.optInt("id"),new JSONObject()));
  }
  if(mail.length()==0)label("Belum ada pesan.",15);
  if(owner&&home)menu("Buka percakapan tim","mail","people");
  }
  page=old;
 }
 static volatile Main visible;
 LinearLayout page;
 TextView info;
 Emerald.Card card;
 void open(String view){open(view,"");}
 void open(String view,String focus){
  if(user==null||!Workspace.routes.containsKey(view))return;
  if((view.equals("team")||view.equals("rules"))&&!user.optBoolean("owner"))return;
  startActivity(new Intent(this,Workspace.class).putExtra("route",view).putExtra("focus",focus));
 }
 void menu(String title,String route,String focus){
  int icon=switch(route){
   case "jobs" -> R.drawable.ic_jobs;
   case "mail" -> R.drawable.ic_mail;
   case "plans" -> R.drawable.ic_plans;
   case "hr","pay" -> R.drawable.ic_pay;
   case "performance" -> R.drawable.ic_performance;
   case "rules" -> R.drawable.ic_rules;
   case "attendance" -> R.drawable.ic_clock;
   default -> focus.equals("map")||focus.equals("switchMap")?R.drawable.ic_pin:R.drawable.ic_profile;
  };
  Button b=new Button(this);b.setText(title);row(b,icon);
  b.setOnClickListener(v->open(route,focus));page.addView(b);
 }
 void directory(boolean owner){
  menu(owner?"Dasbor, persetujuan dan penggajian":"Grup, persetujuan dan saldo cuti","office","office");
  menu(owner?"Manajemen karyawan dan perusahaan":"Profil kerja, target dan dokumen","hub","hub");
  menu("Kalender dan jadwal berulang","hub","calendar");
  menu("Koreksi absensi","hub","corrections");
  label("Pekerjaan",20);
  menu(owner?"Buat dan kelola tugas":"Tugas, checklist dan bukti","jobs",owner?"job":"jobs");
  menu("Pesan dan diskusi","mail","people");
  menu(owner?"Jadwal dan radius cabang":"Jadwal kerja","plans",owner?"site":"plans");
  if(owner){
   label("Pengelolaan tim",20);
   menu("Daftarkan karyawan","hub","add");
   menu("Perusahaan, cabang dan atasan","hub","unit");
   menu("Perangkat dan hak akses","team","securityPanel");
   menu("Riwayat kehadiran","team","history");
   menu("Lokasi dan riwayat rute","team","map");
   menu("Pemeriksaan kehadiran","team","reviews");
   label("Pengingat dan AI",20);
   menu("Aturan pengingat otomatis","rules","policy");
   menu("Pesan khusus dan draf AI","mail","messageForm");
   menu("Peringatan aplikasi RDC","mail","source");
  }else{
   menu("Persetujuan rute dan verifikasi wajah","attendance","worker");
   button("Catatan offline",this::offlineNote);
  }
  label("Administrasi",20);
  menu(owner?"Pengajuan, gaji, bonus dan KPI":"Cuti, lembur, pinjaman dan laporan","hr","hr");
  menu(owner?"Rekap tim, Excel dan slip PDF":"Kinerja dan absensi","performance","period");
  if(!owner)menu("Slip gaji","pay","period");
  menu("Keamanan akun","profile","securityPanel");
 }
 int d(int x){return dp(this,x);}
 Dialog dialog;
 TextView label(String s,int size){
  TextView v=new TextView(this);v.setText(s);v.setTextSize(size);v.setTextColor(INK);v.setLineSpacing(0,1.14f);v.setPadding(d(5),d(14),d(5),d(12));if(size>=20)v.setTypeface(Typeface.DEFAULT_BOLD);page.addView(v);return v;
 }
 void button(String label,Runnable job){
  Button b=new Button(this);b.setText(label);style(b,label.startsWith("Hentikan")||label.startsWith("Putuskan"));b.setOnClickListener(v->job.run());page.addView(b);
 }
 void say(String s){runOnUiThread(()->{if(isDestroyed())return;info.setOnClickListener(null);info.setVisibility(View.VISIBLE);info.setText(s);if(root.getScrollY()>d(140))Toast.makeText(this,s,Toast.LENGTH_LONG).show();});}
 protected void onCreate(Bundle b){
  super.onCreate(b);boolean night=Pro.prefs.getBoolean("night",false);Emerald.theme(night);root=new ScrollView(this);root.setBackgroundColor(CREAM);root.setFillViewport(true);page=new LinearLayout(this);page.setOrientation(1);
  LinearLayout shell=new LinearLayout(this);shell.setOrientation(1);shell.setBackgroundColor(Emerald.SURFACE);
  shell.setOnApplyWindowInsetsListener((v,in)->{v.setPadding(in.getSystemWindowInsetLeft(),in.getSystemWindowInsetTop(),in.getSystemWindowInsetRight(),in.getSystemWindowInsetBottom());return in;});
  getWindow().getDecorView().setSystemUiVisibility(night?0:View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR|View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
  getWindow().setStatusBarColor(Emerald.SURFACE);getWindow().setNavigationBarColor(Emerald.SURFACE);
  page.setPadding(d(17),d(6),d(17),d(24));root.addView(page);shell.addView(root,new LinearLayout.LayoutParams(-1,0,1));
  nav=new LinearLayout(this);nav.setGravity(Gravity.CENTER_VERTICAL);nav.setElevation(d(8));nav.setBackgroundColor(Emerald.SURFACE);
  shell.addView(nav);setContentView(shell);
  TextView brand=label("Performax Pro",21);brand.setCompoundDrawablesWithIntrinsicBounds(R.drawable.performax,0,0,0);brand.setCompoundDrawablePadding(d(7));
  brand.setTextColor(PINE);
  brand.setCompoundDrawablesWithIntrinsicBounds(R.drawable.performax,0,Pro.prefs.contains("token")?R.drawable.ic_bell:0,0);
  if(Pro.prefs.contains("token"))brand.setContentDescription("Performax Pro, buka pesan");
  brand.setOnClickListener(v->{if(user!=null)select("Pesan");});
  greeting=label("",24);greeting.setPadding(0,d(5),0,0);
  date=label("",14);date.setTextColor(night?INK:0xff516457);date.setPadding(0,d(3),0,d(15));
  card=new Emerald.Card(this);page.addView(card);
  info=label("Memuat ruang kerja…",15);info.setTextColor(PINE);
  if(!Pro.base.startsWith("https://")){say("Build belum dikonfigurasi untuk server HTTPS.");return;}
  if(!Pro.prefs.contains("token")){
   nav.setVisibility(View.GONE);greeting.setText("Selamat datang");date.setText("Akses tim • Radja Digital Creative");
   card.state.setText("Waktu kerja");info.setText("Masuk dengan akun Google yang terdaftar.");
   button("Masuk dengan Google",this::login);
  }else if(getIntent().hasExtra("resumeTab")){tab=getIntent().getStringExtra("resumeTab");getIntent().removeExtra("resumeTab");}
  else if(b!=null)tab=b.getString("proTab","Beranda");
  if(!Pro.prefs.contains("token")){
   label("Perangkat baru perlu persetujuan Owner. Setelah disetujui, masuk kembali.",16);
   return;
  }
  if(Build.VERSION.SDK_INT>=33&&checkSelfPermission("android.permission.POST_NOTIFICATIONS")!=0)
   requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"},1);
  nativePage=new LinearLayout(this);nativePage.setOrientation(1);page.addView(nativePage);
  options=new LinearLayout(this);options.setOrientation(1);options.setVisibility(View.GONE);page.addView(options);
  LinearLayout mainPage=page;page=options;
  button("Catatan offline",this::offlineNote);offline=page.getChildAt(page.getChildCount()-1);
  button("Muat ulang",this::recreate);
  workLocation=new LinearLayout(this);workLocation.setOrientation(1);page.addView(workLocation);page=workLocation;
  
  label("Lokasi kerja",21);menu("Riwayat lokasi dan verifikasi wajah","attendance","worker");
  label("Mulai shift sebelum berbagi. Saat berbagi, pemilik melihat titik dan waktu terakhir. Jika lokasi dimatikan saat layanan berjalan, pemilik menerima peringatan. Jika riwayat disetujui di portal, titik offline ditampung di memori selama shift, maksimal satu jam. Hentikan berbagi kapan saja.",16);
  button("Bagikan lokasi dan baterai saat shift",()->{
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
  page=options;
  button("Putuskan perangkat",()->new AlertDialog.Builder(this).setTitle("Putuskan perangkat ini?")
    .setMessage("Sesi dan notifikasi di perangkat ini akan dihentikan. Jika masih bekerja, selesaikan shift terlebih dahulu.")
    .setNegativeButton("Batal",null).setPositiveButton("Putuskan",(dialog,which)->Pro.io.execute(()->{
   try{Pro.call("/api/unlink",new JSONObject());Pro.clear();runOnUiThread(this::recreate);}
   catch(Exception err){say("Periksa jaringan atau sesi.");}
  })).show());
  page=mainPage;
 }
 JSONArray receiptIds(JSONArray rows){
  JSONArray ids=new JSONArray();
  for(int k=0;k<rows.length();k++)ids.put(rows.optJSONObject(k).optInt("id"));
  return ids;
 }
 protected void onResume(){
  super.onResume();visible=this;
  if(Pro.prefs.contains("token")&&System.currentTimeMillis()-Pro.prefs.getLong("updateAt",0)>21600000)checkRelease(false);
  if(Pro.prefs.contains("token"))Pro.io.execute(()->{
   try{
    JSONObject profile=new JSONObject(Pro.call("/api/me",null));
    runOnUiThread(()->{
     card.state.setText("Memuat…");
     card.detail.setText(profile.optInt("admin")==1?"WIB  •  Owner":profile.isNull("shift")?"WIB  •  Belum absen":"WIB  •  Sedang bekerja");
    });
    if(profile.optInt("admin")==0)flushNotes(profile.getString("account"));
    JSONObject work=new JSONObject(Pro.call("/api/work?company="+Uri.encode(profile.optBoolean("owner")?Pro.prefs.getString("scope",""):""),null));runOnUiThread(()->renderWork(profile,work));JSONArray m=work.getJSONArray("inbox");
    if(m.length()>0)try{Pro.call("/api/received",new JSONObject().put("ids",receiptIds(m)));}catch(Exception ignored){}
    if(!Pro.firebase)say("Push belum dikonfigurasi");
    for(int i=0;i<m.length();i++){JSONObject x=m.getJSONObject(i);
     if(x.getInt("urgent")==1&&x.getInt("seen")==0){urgent(x);break;}}
   }catch(SecurityException e){runOnUiThread(this::recreate);}catch(Exception e){say("Koneksi terputus. Ketuk untuk mencoba lagi.");runOnUiThread(()->info.setOnClickListener(v->recreate()));}
  });
 }
 protected void onPause(){clearMap();punch.close();visible=null;super.onPause();}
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
 final Punch punch=new Punch(this);
 String tab="Beranda";
 JSONObject user,work;
 TextView greeting,date;
 LinearLayout nav,options,workLocation;View offline;
 ScrollView root;
 android.webkit.WebView map;
 String fmt(String format,long t){
  java.text.SimpleDateFormat f=new java.text.SimpleDateFormat(format,new java.util.Locale("id","ID"));
  f.setTimeZone(java.util.TimeZone.getTimeZone("Asia/Jakarta"));return f.format(new java.util.Date(t*1000));
 }
 JSONObject plan(){
  long now=System.currentTimeMillis()/1000;JSONArray plans=work.optJSONArray("plans");
  for(int i=0;i<plans.length();i++){JSONObject p=plans.optJSONObject(i);if(p.optLong("begin")<=now&&p.optLong("end")>now)return p;}
  return null;
 }
 String planLabel(){
  JSONObject p=plan();return p==null?"Waktu Indonesia Barat":"Jadwal  "+fmt("HH:mm",p.optLong("begin"))+" – "+fmt("HH:mm",p.optLong("end"));
 }
 void attend(){
  if(user==null||user.optInt("admin")!=0)return;
  String account=user.optString("account");
  if(!user.isNull("shift")){punch.run("stop",new JSONObject(),account);return;}
  Pro.io.execute(()->{
   try{
    JSONObject gate=new JSONObject(Pro.call("/api/window",null));
    runOnUiThread(()->{
     if(visible!=this||user==null||!account.equals(user.optString("account")))return;
     if(!gate.optBoolean("allowed")){say(gate.optString("message","Periksa jadwal kerja."));return;}
     if(gate.optBoolean("gps")){
      new AlertDialog.Builder(this).setTitle("Absen masuk").setMessage("Periksa lokasi satu kali untuk radius cabang?")
       .setPositiveButton("Periksa",(d,k)->startWork()).setNegativeButton("Batal",null).show();
     }else punch.run("start",new JSONObject(),account);
    });
   }catch(Exception ex){say("Jadwal belum dapat diperiksa. Coba lagi atau masuk kembali.");}
  });
 }
 protected void onSaveInstanceState(Bundle state){state.putString("proTab",tab);super.onSaveInstanceState(state);}
 public void onBackPressed(){if(user!=null&&!tab.equals("Beranda"))select("Beranda");else super.onBackPressed();}
 void select(String t){tab=t;renderWork(user,work);root.post(()->root.scrollTo(0,0));}
 void tile(LinearLayout row,String title,boolean finger,Runnable job){
  TextView v=new TextView(this);v.setText(title);v.setTextSize(11);v.setGravity(Gravity.CENTER);v.setTypeface(Typeface.DEFAULT_BOLD);
  v.setTextColor(tab.equals(title)?PINE:INK);v.setCompoundDrawablePadding(d(4));
  int res=switch(title){
   case "Beranda" -> R.drawable.ic_home;
   case "Pesan" -> R.drawable.ic_mail;
   case "Absen" -> R.drawable.ic_attendance;
   case "Tugas","Buat tugas" -> R.drawable.ic_jobs;
   case "Kinerja" -> R.drawable.ic_performance;
   case "Profil","Tim","Karyawan" -> R.drawable.ic_profile;
   case "Peta" -> R.drawable.ic_pin;
   case "Jadwal" -> R.drawable.ic_plans;
   case "Riwayat" -> R.drawable.ic_clock;
   case "Izin" -> R.drawable.ic_pay;
   default -> R.drawable.ic_rules;
  };
  android.graphics.drawable.Drawable pic=getDrawable(res).mutate();int size=d(finger?34:23);
  pic.setBounds(0,0,size,size);
  if(finger){
   pic.setTint(Color.WHITE);
   android.graphics.drawable.LayerDrawable circle=new android.graphics.drawable.LayerDrawable(new android.graphics.drawable.Drawable[]{shape(this,PINE,32),pic});
   circle.setLayerInset(1,d(10),d(10),d(10),d(10));circle.setBounds(0,0,d(54),d(54));pic=circle;
  }
  if(!finger)pic.setTint(row==nav&&!tab.equals(title)?INK:PINE);
  v.setCompoundDrawables(null,pic,null,null);
  v.setPadding(0,d(9),0,d(9));v.setSelected(row==nav&&tab.equals(title));v.setMinHeight(d(64));
  if(row!=nav||tab.equals(title))v.setBackground(shape(this,MINT,15));
  v.setOnClickListener(e->job.run());
  LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,-2,1);lp.setMargins(d(3),d(row==nav?1:14),d(3),d(4));row.addView(v,lp);
 }
 void history(){
  Pro.io.execute(()->{try{
   JSONArray rows=new JSONArray(Pro.call("/api/history",null));
   StringBuilder out=new StringBuilder();
   for(int i=0;i<rows.length();i++){JSONObject r=rows.optJSONObject(i);out.append(fmt("dd MMM  HH:mm",r.optLong("start"))+" – "+(r.isNull("finish")?"Aktif":fmt("HH:mm",r.optLong("finish")))+"\n");}
   runOnUiThread(()->{if(visible==this&&tab.equals("Riwayat")){TextView v=new TextView(this);v.setText(out.length()>0?out.toString():"Belum ada riwayat.");v.setTextSize(16);v.setTextColor(INK);v.setLineSpacing(d(10),1);nativePage.addView(v);}});
  }catch(Exception e){say("Riwayat belum tersedia.");}});
 }
 OwnerMap nativeMap;
 boolean backupMap;
 void useBackup(){backupMap=true;select(tab);}
 void clearMap(){
  if(nativeMap!=null){nativeMap.close();nativePage.removeView(nativeMap);nativeMap=null;}
  if(map!=null){nativePage.removeView(map);map.stopLoading();map.destroy();map=null;}
 }
 void buildMap(){
  if(!user.optBoolean("owner"))return;
  if(BuildConfig.HAS_NATIVE_MAP&&!backupMap&&com.google.android.gms.common.GoogleApiAvailability.getInstance().isGooglePlayServicesAvailable(this)==0){
   nativeMap=new OwnerMap(this);
   page.addView(nativeMap,new LinearLayout.LayoutParams(-1,d(tab.equals("Peta")?505:245)));
   nativeMap.start();
   button("Gunakan peta standar",this::useBackup);
   menu("Status GPS dan riwayat rute","team","map");
   return;
  }
  if(tab.equals("Peta"))menu("Google Maps dan status GPS","team","switchMap");
  android.webkit.WebView view=new android.webkit.WebView(this);map=view;
  view.getSettings().setAllowFileAccess(false);view.getSettings().setAllowContentAccess(false);
  view.getSettings().setJavaScriptEnabled(true);
  view.setWebViewClient(new android.webkit.WebViewClient(){
   public boolean shouldOverrideUrlLoading(android.webkit.WebView v,android.webkit.WebResourceRequest r){
    Uri link=r.getUrl();
    if(user.optBoolean("owner")&&r.isForMainFrame()&&r.hasGesture()&&"https".equals(link.getScheme())
        &&"www.google.com".equals(link.getEncodedAuthority())&&"/maps/search/".equals(link.getPath())){
     String coords=link.getQueryParameter("query");
     if(coords!=null&&coords.matches("-?[0-9]+([.][0-9]+)?,-?[0-9]+([.][0-9]+)?")){
      Uri address=Uri.parse("https://www.google.com/maps/search/?api=1&query="+Uri.encode(coords));
      new AlertDialog.Builder(Main.this).setTitle("Buka Google Maps?")
       .setMessage("Koordinat titik ini akan dibagikan ke Google Maps.").setNegativeButton("Batal",null)
       .setPositiveButton("Buka",(d,i)->{try{startActivity(new Intent(Intent.ACTION_VIEW,address));}
        catch(ActivityNotFoundException e){say("Google Maps atau browser belum tersedia.");}}).show();
     }
    }
    return true;
   }
  });
  page.addView(view,new LinearLayout.LayoutParams(-1,d(tab.equals("Peta")?465:310)));
  String token=Pro.prefs.getString("token","");
  if(token.isEmpty())return;
  try(java.io.InputStream file=getAssets().open("live.html");java.io.ByteArrayOutputStream out=new java.io.ByteArrayOutputStream()){
   byte[] buf=new byte[4096];int n;while((n=file.read(buf))!=-1)out.write(buf,0,n);
   String html=out.toString("UTF-8").replace("/api/team","/api/team?company="+Uri.encode(Pro.prefs.getString("scope","")).replace("'","%27"));
   android.webkit.CookieManager cookies=android.webkit.CookieManager.getInstance();
   cookies.setAcceptThirdPartyCookies(view,false);
   cookies.setCookie(Pro.base+"/","__Host-pro="+token+"; Path=/; HttpOnly; Secure; SameSite=Strict",ok->{
    if(map!=view||visible!=this)return;
    if(!ok){say("Sesi peta belum tersedia.");return;}
    view.loadDataWithBaseURL(Pro.base+"/",html,"text/html","UTF-8",null);
   });
  }catch(Exception e){say("Gagal membuka peta.");}
  if(tab.equals("Peta"))menu("Detail dan riwayat tim","team","map");
 }
 protected void onDestroy(){clearMap();super.onDestroy();}
}
