package id.rdc.performaxpro;
import android.app.*;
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
  info=label("Pendamping Android",15);info.setTextColor(PINE);
  if(!Pro.base.startsWith("https://")){say("Build belum dikonfigurasi untuk server HTTPS.");return;}
  button(Pro.prefs.contains("token")?"Buka beranda":"Masuk dengan Google di portal",()->open("home"));
  if(!Pro.prefs.contains("token")){
   label("Masuk di portal. Pilih Profil lalu Sambungkan Android lalu tempel kode satu kali di sini.",16);
   EditText e=new EditText(this);e.setHint("Kode perangkat");e.setSingleLine();e.setTextColor(INK);e.setBackground(shape(this,Color.WHITE,14));e.setPadding(d(16),d(14),d(16),d(14));page.addView(e);
   button("Sambungkan",()->{
    String code=e.getText().toString().trim();e.setText("");
    Pro.io.execute(()->{try{
     String push=Pro.firebase?Tasks.await(FirebaseMessaging.getInstance().getToken(),10,TimeUnit.SECONDS):"";
     JSONObject r=new JSONObject(Pro.call("/pair",new JSONObject().put("code",code).put("push",push)));
     Pro.prefs.edit().putString("token",r.getString("token")).apply();runOnUiThread(this::recreate);
    }catch(Exception ex){say("Gagal tersambung. Cek kode dan jaringan.");}});
   });return;
  }
  if(Build.VERSION.SDK_INT>=33&&checkSelfPermission("android.permission.POST_NOTIFICATIONS")!=0)
   requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"},1);
  LinearLayout quick=new LinearLayout(this);page.addView(quick);
  String[] names={"Tugas","Pesan","Kinerja","Profil"},links={"jobs","mail","performance","profile"};
  for(int j=0;j<links.length;j++){
   String link=links[j];Button btn=new Button(this);style(btn,true);btn.setText(names[j]);btn.setTextSize(13);btn.setPadding(0,0,0,0);
   btn.setOnClickListener(v->open(link));LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,-2,1f);lp.setMargins(d(2),d(10),d(2),0);quick.addView(btn,lp);
  }
  label("Lokasi kerja",21);
  label("Mulai shift dari portal. Saat berbagi, pemilik melihat titik dan waktu terakhir. Jika lokasi dimatikan saat layanan berjalan, pemilik menerima peringatan. Jika riwayat disetujui di portal, titik offline ditampung di memori selama shift, maksimal satu jam. Hentikan berbagi kapan saja.",16);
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
    JSONArray m=new JSONObject(Pro.call("/api/work",null)).getJSONArray("inbox");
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
