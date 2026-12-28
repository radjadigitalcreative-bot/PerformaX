package id.rdc.performaxpro;
import android.app.*;
import android.content.*;
import android.location.*;
import android.os.*;
import org.json.*;
import java.util.concurrent.atomic.AtomicBoolean;
public class Tracker extends Service implements LocationListener {
 LocationManager lm;
 Handler handler=new Handler(Looper.getMainLooper());
 int sid;
 volatile boolean closed;
 AtomicBoolean pending=new AtomicBoolean();
 long last;
 long lastSaved;
 boolean history;
 final java.util.ArrayDeque<JSONObject> cache=new java.util.ArrayDeque<>();
 final AtomicBoolean sending=new AtomicBoolean();
 void drain() throws Exception{
  if(!history||closed)return;
  JSONObject shift=new JSONObject(Pro.call("/api/me",null)).optJSONObject("shift");
  if(shift==null||shift.optInt("id")!=sid){stopSelf();return;}
  if(shift.optInt("trail")!=1){history=false;cache.clear();return;}
  long cutoff=System.currentTimeMillis()/1000-3600;
  while(!cache.isEmpty()&&cache.peek().optDouble("observed")<cutoff)cache.remove();
  if(!cache.isEmpty()&&!closed){
   Pro.call("/api/trail/"+sid+"/sync",new JSONArray(cache));
   cache.clear();
  }
 }
 public IBinder onBind(Intent i){return null;}
 public int onStartCommand(Intent intent,int flags,int id){
  if(intent==null||"stop".equals(intent.getAction())){stopSelf();return START_NOT_STICKY;}
  if(sid!=0)return START_NOT_STICKY;
  history=intent.getBooleanExtra("history",false);
  sid=intent.getIntExtra("sid",0);
  lm=getSystemService(LocationManager.class);
  PendingIntent stop=PendingIntent.getService(this,1,new Intent(this,Tracker.class).setAction("stop"),PendingIntent.FLAG_IMMUTABLE);
  try{
   startForeground(412,new Notification.Builder(this,"location").setContentTitle("Berbagi lokasi kerja")
    .setSmallIcon(android.R.drawable.ic_menu_mylocation).setContentIntent(Pro.open()).setOngoing(true)
    .addAction(new Notification.Action.Builder(android.R.drawable.ic_delete,"Hentikan",stop).build()).build());
   for(String p:new String[]{"gps","network"})if(lm.getAllProviders().contains(p))
    lm.requestLocationUpdates(p,5000,0,this);
   handler.post(check);
  }catch(SecurityException e){stopSelf();}
  return START_NOT_STICKY;
 }
 final Runnable check=new Runnable(){
  public void run(){
   if(closed)return;
   if(pending.compareAndSet(false,true)){
    String state=checkSelfPermission("android.permission.ACCESS_COARSE_LOCATION")!=0?"permission":
     lm.isLocationEnabled()?"enabled":"disabled";
    Pro.io.execute(()->{try{
     if(!closed)Pro.call("/api/location-state/"+sid+"/"+state,new JSONObject());
     if(history&&!closed)drain();
    }catch(SecurityException|IllegalStateException e){stopSelf();}
     catch(Exception e){}finally{pending.set(false);}});
   }
   handler.postDelayed(this,15000);
  }
 };
 public void onLocationChanged(Location p){
  long t=SystemClock.elapsedRealtime();
  if(closed||t-last<5000||t-p.getElapsedRealtimeNanos()/1000000>30000||!p.hasAccuracy())return;
  if(!sending.compareAndSet(false,true))return;
  last=t;
  Pro.io.execute(()->{
   try{
    if(closed)return;
    boolean mock=Build.VERSION.SDK_INT>=31?p.isMock():p.isFromMockProvider();
    JSONObject fix=new JSONObject().put("lat",p.getLatitude()).put("lon",p.getLongitude())
      .put("accuracy",p.getAccuracy()).put("observed",p.getTime()/1000.0).put("mock",mock);
    int level=getSystemService(android.os.BatteryManager.class).getIntProperty(android.os.BatteryManager.BATTERY_PROPERTY_CAPACITY);if(level>=0&&level<=100)fix.put("battery",level);
    try{Pro.call("/api/position/"+sid,fix);}
    catch(java.io.IOException e){
     if(history&&!mock&&!closed&&t-lastSaved>=30000){
      lastSaved=t;
      while(!cache.isEmpty()&&(cache.size()>=120||cache.peek().optDouble("observed")<System.currentTimeMillis()/1000-3600))cache.remove();
      cache.addLast(fix);
     }
    }
   }catch(SecurityException e){stopSelf();}
    catch(Exception ignored){}finally{sending.set(false);}
  });
 }
 public void onStatusChanged(String p,int s,Bundle b){}
 public void onProviderEnabled(String p){}
 public void onProviderDisabled(String p){}
 public void onDestroy(){
  closed=true;handler.removeCallbacks(check);
  if(lm!=null)lm.removeUpdates(this);
  Pro.io.execute(()->{cache.clear();try{Pro.call("/api/location-state/"+sid+"/stopped",new JSONObject());}catch(Exception e){}});
  super.onDestroy();
 }
}
