package id.rdc.performaxpro;
import android.app.*;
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
 Dialog dialog;
 TextView label(String s,int size){
  TextView v=new TextView(this);v.setText(s);v.setTextSize(size);v.setPadding(24,24,24,24);page.addView(v);return v;
 }
 void button(String label,Runnable job){
  Button b=new Button(this);b.setText(label);b.setOnClickListener(v->job.run());page.addView(b);
 }
 void say(String s){runOnUiThread(()->info.setText(s));}
 protected void onCreate(Bundle b){
  super.onCreate(b);ScrollView root=new ScrollView(this);page=new LinearLayout(this);page.setOrientation(LinearLayout.VERTICAL);
  page.setPadding(36,96,36,84);root.addView(page);setContentView(root);
  label("Performax Pro",28);info=label("Pendamping Android",16);
  if(!Pro.base.startsWith("https://")){say("Build belum dikonfigurasi untuk server HTTPS.");return;}
  button("Portal Google dan tugas",()->startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse(Pro.base))));
  if(!Pro.prefs.contains("token")){
   label("Masuk di portal. Pilih Sambungkan Android lalu tempel kode satu kali di sini.",16);
   EditText e=new EditText(this);e.setHint("Kode perangkat");page.addView(e);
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
  label("Mulai shift dari portal. Saat berbagi, pemilik melihat titik dan waktu terakhir. Jika lokasi dimatikan saat layanan berjalan, pemilik menerima peringatan. Hentikan berbagi kapan saja.",16);
  button("Bagikan lokasi shift",()->{
   if(checkSelfPermission("android.permission.ACCESS_COARSE_LOCATION")!=0){
    requestPermissions(new String[]{"android.permission.ACCESS_COARSE_LOCATION","android.permission.ACCESS_FINE_LOCATION"},2);return;
   }
   Pro.io.execute(()->{try{
    int id=new JSONObject(Pro.call("/api/me",null)).getJSONObject("shift").getInt("id");
    runOnUiThread(()->{if(visible==this)startForegroundService(new Intent(this,Tracker.class).putExtra("sid",id));});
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
   LinearLayout l=new LinearLayout(this);l.setOrientation(1);l.setGravity(Gravity.CENTER);l.setPadding(44,64,44,64);
   TextView title=new TextView(this);title.setText("MENDESAK\n\n"+x.optString("body"));title.setTextSize(23);l.addView(title);
   Button ok=new Button(this);ok.setText("Tandai dibaca");l.addView(ok);
   ok.setOnClickListener(v->{dialog.dismiss();Pro.io.execute(()->{try{Pro.call("/api/read/"+x.optInt("id"),new JSONObject());}catch(Exception e){say("Gagal menandai pesan.");}});});
   ScrollView scroll=new ScrollView(this);scroll.addView(l);dialog.setContentView(scroll);dialog.show();
  });
 }
}
