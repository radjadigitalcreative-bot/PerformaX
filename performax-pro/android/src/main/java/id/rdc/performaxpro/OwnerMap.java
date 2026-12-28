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
    JSONArray data=new JSONArray(Pro.call("/api/team",null));
    handler.post(()->{if(active()){drawTeam(data);handler.postDelayed(this::poll,4000);}});
   }catch(Exception e){
    handler.post(()->{if(active()){
     google.clear();pins.clear();status.setText("Lokasi tidak tersedia");
     if(e instanceof SecurityException)host.recreate();else handler.postDelayed(this::poll,6000);
    }});
   }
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
   m.setPosition(point);m.setTitle(x.optString("name"));m.setSnippet((fresh?"Aktif":"Terakhir")+" · "+new java.text.SimpleDateFormat("HH:mm",java.util.Locale.getDefault()).format(new java.util.Date(x.optLong("observed")*1000))+(x.isNull("battery")?"":" · Baterai "+x.optInt("battery")+"%"));
   m.setSnippet((fresh?"Terkini":"Terakhir")+" · "+host.fmt("dd MMM HH:mm:ss",x.optLong("observed"))+" WIB");
   m.setIcon(BitmapDescriptorFactory.defaultMarker(fresh?145:25));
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
