package id.rdc.performaxpro;
import android.app.*;
import com.google.firebase.messaging.*;
import org.json.*;
public class Push extends FirebaseMessagingService {
 public void onNewToken(String token){
  if(Pro.prefs.contains("token"))Pro.io.execute(()->{
   try{Pro.call("/api/push",new JSONObject().put("push",token));}catch(Exception ignored){}
  });
 }
 public void onMessageReceived(RemoteMessage message){
  if("inbox".equals(message.getData().get("type")))pull();
 }
 static synchronized void pull(){
  try{
   if(!Pro.prefs.contains("token"))return;
   JSONArray messages=new JSONObject(Pro.call("/api/work",null)).getJSONArray("inbox");
   int high=Pro.prefs.getInt("last",0);
   for(int i=messages.length()-1;i>=0;i--){
    JSONObject x=messages.getJSONObject(i);int id=x.getInt("id");
    if(id<=high||x.getInt("seen")==1)continue;
    boolean urgent=x.getInt("urgent")==1;
    Main current=Main.visible; if(current!=null&&urgent){current.urgent(x);}
    else {
     Notification n=new Notification.Builder(Pro.app,urgent?"urgent":"regular")
      .setSmallIcon(android.R.drawable.ic_dialog_info).setContentTitle(urgent?"Performax Pro • Mendesak":"Performax Pro")
      .setContentText(x.getString("body")).setVisibility(Notification.VISIBILITY_PRIVATE)
      .setCategory(Notification.CATEGORY_MESSAGE).setAutoCancel(true).setContentIntent(Pro.open()).build();
     Pro.app.getSystemService(NotificationManager.class).notify("inbox",id,n);
    }
    Pro.prefs.edit().putInt("last",id).apply();
   }
  }catch(Exception ignored){}
 }
}
