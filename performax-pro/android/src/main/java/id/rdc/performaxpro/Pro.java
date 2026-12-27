package id.rdc.performaxpro;
import android.app.*;
import android.content.*;
import com.google.firebase.*;
import org.json.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.*;
public class Pro extends Application {
 static Pro app;
 static SharedPreferences prefs;
 static final ExecutorService io=Executors.newSingleThreadExecutor();
 static boolean firebase;
 static final String base=BuildConfig.PRO_ORIGIN;
 public void onCreate(){
  super.onCreate(); app=this; prefs=getSharedPreferences("pro",MODE_PRIVATE);
  NotificationManager nm=getSystemService(NotificationManager.class);
  nm.createNotificationChannel(new NotificationChannel("urgent","Tugas mendesak",4));
  nm.createNotificationChannel(new NotificationChannel("regular","Pesan dan pengingat",4));
  nm.createNotificationChannel(new NotificationChannel("location","Berbagi lokasi",2));
  if(!BuildConfig.APP_ID.isEmpty()&&!BuildConfig.API_KEY.isEmpty()&&!BuildConfig.SENDER_ID.isEmpty()&&!BuildConfig.PROJECT_ID.isEmpty()){
   FirebaseApp.initializeApp(this,new FirebaseOptions.Builder().setApplicationId(BuildConfig.APP_ID)
    .setApiKey(BuildConfig.API_KEY).setGcmSenderId(BuildConfig.SENDER_ID).setProjectId(BuildConfig.PROJECT_ID).build());
   firebase=true;
  }
 }
 static String call(String path,Object body)throws Exception{
  if(!base.startsWith("https://"))throw new IllegalStateException();
  HttpURLConnection h=(HttpURLConnection)new URL(base+path).openConnection();
  try{
   h.setConnectTimeout(5000);h.setReadTimeout(6000);h.setInstanceFollowRedirects(false);
   h.setRequestProperty("Origin",base);
   if(!path.equals("/pair"))h.setRequestProperty("Cookie","__Host-pro="+prefs.getString("token",""));
   if(body!=null){
    h.setDoOutput(true);h.setRequestProperty("Content-Type","application/json");
    try(var stream=h.getOutputStream()){stream.write(body.toString().getBytes(StandardCharsets.UTF_8));}
   }
   int status=h.getResponseCode();
   if(status==401){clear();throw new SecurityException();}
   if(status==409)throw new IllegalStateException();
   if(status!=200)throw new java.io.IOException();
   try(var stream=new java.io.BufferedReader(new java.io.InputStreamReader(h.getInputStream(),StandardCharsets.UTF_8))){
    StringBuilder b=new StringBuilder();String line;
    while((line=stream.readLine())!=null)b.append(line);
    return b.toString();
   }
  }finally{h.disconnect();}
 }
 static void clear(){
  new android.os.Handler(android.os.Looper.getMainLooper()).post(()->{
   try{android.webkit.CookieManager.getInstance().setCookie(base+"/","__Host-pro=; Path=/; Max-Age=0; Secure; HttpOnly");}catch(Exception ignored){}
  });
  prefs.edit().clear().apply();app.stopService(new Intent(app,Tracker.class));
  app.getSystemService(NotificationManager.class).cancelAll();
 }
 static PendingIntent open(){
  return PendingIntent.getActivity(app,0,new Intent(app,Main.class),PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
 }
}
