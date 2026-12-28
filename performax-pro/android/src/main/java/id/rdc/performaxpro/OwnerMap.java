package id.rdc.performaxpro;

import android.widget.*;
import android.os.*;
import com.google.android.gms.maps.*;
import com.google.android.gms.maps.model.*;
import java.util.*;
import org.json.*;

final class OwnerMap extends LinearLayout {
 final Main host;
 final MapView view;
 final TextView status;
 final Handler handler=new Handler(Looper.getMainLooper());
 final Map<Integer,Marker> pins=new HashMap<>();
 GoogleMap google;
 boolean closed,framed,loaded;
 OwnerMap(Main a){
  super(a);host=a;setOrientation(VERTICAL);
  view=new MapView(a);addView(view,new LinearLayout.LayoutParams(-1,0,1));
  status=new TextView(a);status.setText("Memuat lokasi…");addView(status);
  Button toggle=new Button(a);toggle.setText("Satelit");addView(toggle);
  toggle.setOnClickListener(v->{
   if(!active()||google==null)return;
   boolean sat=google.getMapType()!=GoogleMap.MAP_TYPE_HYBRID;
   google.setMapType(sat?GoogleMap.MAP_TYPE_HYBRID:GoogleMap.MAP_TYPE_NORMAL);
   toggle.setText(sat?"Jalan":"Satelit");
  });
 }
 boolean active(){return !closed&&Main.visible==host&&host.user!=null&&host.user.optBoolean("owner")&&host.nativeMap==this;}
 void start(){
  view.onCreate(null);view.onStart();view.onResume();
  view.getMapAsync(g->{
   if(!active())return;
   google=g;g.getUiSettings().setMapToolbarEnabled(false);
   g.moveCamera(CameraUpdateFactory.newLatLngZoom(new LatLng(-2,118),4));
   g.setOnMapLoadedCallback(()->loaded=true);
   poll();
  });
  handler.postDelayed(()->{if(active()&&!loaded)host.useBackup();},22000);
 }
 void poll(){
  if(!active())return;
  Pro.io.execute(()->{
   try{
    JSONArray data=new JSONArray(Pro.call("/api/team?company="+android.net.Uri.encode(Pro.prefs.getString("scope","")),null));
    handler.post(()->{if(active()){drawTeam(data);handler.postDelayed(this::poll,4000);}});
   }catch(Exception e){
    handler.post(()->{if(active()){
     google.clear();pins.clear();status.setText("Lokasi tidak tersedia");
     if(e instanceof SecurityException)host.recreate();else handler.postDelayed(this::poll,6000);
    }});
   }
  });
 }
 final Map<Integer,BitmapDescriptor> faces=new HashMap<>();
 final Set<Integer> requested=new HashSet<>();
 void portrait(int id){
  if(!requested.add(id))return;
  final String session=Pro.prefs.getString("token","");
  Pro.io.execute(()->{
   java.net.HttpURLConnection h=null;
   try{
    if(session.isEmpty()||!session.equals(Pro.prefs.getString("token","")))return;
    h=(java.net.HttpURLConnection)new java.net.URL(Pro.base+"/api/portrait/"+id).openConnection();
    h.setInstanceFollowRedirects(false);h.setConnectTimeout(2500);h.setReadTimeout(2500);
    h.setRequestProperty("Cookie","__Host-pro="+session);
    if(h.getResponseCode()!=200)return;
    android.graphics.BitmapFactory.Options o=new android.graphics.BitmapFactory.Options();o.inSampleSize=4;
    try(java.io.InputStream in=h.getInputStream()){
     android.graphics.Bitmap image=android.graphics.BitmapFactory.decodeStream(in,null,o);
     if(image!=null)handler.post(()->{if(active()&&google!=null){
      BitmapDescriptor face=BitmapDescriptorFactory.fromBitmap(image);faces.put(id,face);
      Marker pin=pins.get(id);if(pin!=null)pin.setIcon(face);
     }});
    }
   }catch(Exception ignored){}finally{if(h!=null)h.disconnect();}
  });
 }
 void drawTeam(JSONArray data){
  HashSet<Integer> old=new HashSet<>(pins.keySet());
  LatLngBounds.Builder bounds=new LatLngBounds.Builder();int live=0;
  for(int i=0;i<data.length();i++){
   JSONObject x=data.optJSONObject(i);
   if(x==null||x.isNull("lat")||x.isNull("lon"))continue;
   int id=x.optInt("id");old.remove(id);
   LatLng point=new LatLng(x.optDouble("lat"),x.optDouble("lon"));bounds.include(point);
   boolean fresh="live".equals(x.optString("status"));if(fresh)live++;
   Marker m=pins.get(id);
   if(m==null){m=google.addMarker(new MarkerOptions().position(point));if(m==null)continue;pins.put(id,m);}
   m.setPosition(point);m.setTitle(x.optString("name"));
   m.setSnippet((fresh?"Terkini":"Terakhir")+" · "+host.fmt("dd MMM HH:mm:ss",x.optLong("observed"))+" WIB"+(x.isNull("battery")?"":" · Baterai "+x.optInt("battery")+"%"));
   if(x.optInt("photo")==1)portrait(id);
   m.setIcon(faces.containsKey(id)?faces.get(id):BitmapDescriptorFactory.defaultMarker(fresh?145:25));
   m.setAlpha(fresh?1f:.64f);
  }
  for(Integer id:old)pins.remove(id).remove();
  if(!framed&&!pins.isEmpty()&&view.getWidth()>120&&view.getHeight()>120){
   LatLngBounds b=bounds.build();
   google.moveCamera(pins.size()==1?CameraUpdateFactory.newLatLngZoom(b.getCenter(),16):CameraUpdateFactory.newLatLngBounds(b,48));framed=true;
  }
  status.setText(live+" terkini · "+pins.size()+" titik · Ketuk penanda untuk nama");
 }
 void close(){
  closed=true;handler.removeCallbacksAndMessages(null);pins.clear();view.onPause();view.onStop();view.onDestroy();
 }
}
