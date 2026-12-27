package id.rdc.performaxpro;
import android.hardware.fingerprint.FingerprintManager;
import android.app.AlertDialog;
import android.os.CancellationSignal;
import android.security.keystore.*;
import android.util.Base64;
import java.security.*;
import java.security.spec.ECGenParameterSpec;
import org.json.JSONObject;

/** Fingerprint-only, with a per-use Android Keystore signature. */
@SuppressWarnings("deprecation")
final class Punch {
 private final Main ui;
 private CancellationSignal cancel;
 private AlertDialog prompt;
 private boolean busy;
 Punch(Main ui){this.ui=ui;}
 void close(){
  if(cancel!=null)cancel.cancel();
  if(prompt!=null)prompt.dismiss();
  busy=false;
 }
 void run(String action,JSONObject data,String account){
  if(busy||Main.visible!=ui)return;
  FingerprintManager fp=ui.getSystemService(FingerprintManager.class);
  if(fp==null||!fp.isHardwareDetected()||!fp.hasEnrolledFingerprints()){
   ui.say("Sensor tidak tersedia atau sidik jari belum terdaftar di HP. Hubungi Owner.");return;
  }
  busy=true;ui.say("Menyiapkan verifikasi…");
  Pro.io.execute(()->{
   try{
    String alias="performax.punch."+account;
    KeyStore store=KeyStore.getInstance("AndroidKeyStore");store.load(null);
    if(!store.containsAlias(alias)){
     KeyPairGenerator gen=KeyPairGenerator.getInstance("EC","AndroidKeyStore");
     KeyGenParameterSpec.Builder spec=new KeyGenParameterSpec.Builder(alias,KeyProperties.PURPOSE_SIGN)
      .setAlgorithmParameterSpec(new ECGenParameterSpec("secp256r1")).setDigests(KeyProperties.DIGEST_SHA256)
      .setUserAuthenticationRequired(true).setInvalidatedByBiometricEnrollment(true);
     gen.initialize(spec.build());gen.generateKeyPair();
    }
    Signature signer=Signature.getInstance("SHA256withECDSA");
    signer.initSign((PrivateKey)store.getKey(alias,null));
    String key=Base64.encodeToString(store.getCertificate(alias).getPublicKey().getEncoded(),Base64.NO_WRAP);
    byte[] nonce=Base64.decode(new JSONObject(Pro.call("/api/punch/"+action,new JSONObject())).getString("nonce"),Base64.DEFAULT);
    ui.runOnUiThread(()->{
     if(!busy||Main.visible!=ui){close();return;}
     cancel=new CancellationSignal();
     final CancellationSignal current=cancel;
     prompt=new AlertDialog.Builder(ui).setTitle(action.equals("start")?"Absen masuk":"Absen pulang")
      .setMessage("Tempelkan jari pada sensor sidik jari HP.").setNegativeButton("Batal",(d,n)->close())
      .setOnCancelListener(d->close()).show();
     ui.say("Menunggu sidik jari");
     try{
      fp.authenticate(new FingerprintManager.CryptoObject(signer),current,0,new FingerprintManager.AuthenticationCallback(){
       public void onAuthenticationError(int code,CharSequence msg){
        if(cancel!=current)return;
        close();ui.say(msg.toString());
       }
       public void onAuthenticationFailed(){if(current==cancel)prompt.setMessage("Sidik jari belum cocok. Coba lagi.");}
       public void onAuthenticationSucceeded(FingerprintManager.AuthenticationResult result){
        if(current!=cancel||current.isCanceled()||Main.visible!=ui)return;
        try{
         Signature sig=result.getCryptoObject().getSignature();sig.update(nonce);
         data.put("proof",new JSONObject().put("key",key).put("signature",Base64.encodeToString(sig.sign(),Base64.NO_WRAP)));
         prompt.dismiss();ui.say("Menyimpan absensi…");
         Pro.io.execute(()->{
          try{
           Pro.call("/api/shift/"+action,data);
           ui.runOnUiThread(()->{if(action.equals("stop"))ui.stopService(new android.content.Intent(ui,Tracker.class));ui.recreate();});
          }catch(Exception e){ui.runOnUiThread(()->{busy=false;ui.say("Absen belum terkonfirmasi. Muat ulang dan periksa jadwal, radius atau perangkat.");});}
         });
        }catch(Exception e){close();ui.say("Verifikasi tidak berhasil.");}
       }
      },null);
     }catch(Exception e){close();ui.say("Sensor tidak dapat digunakan.");}
    });
   }catch(KeyPermanentlyInvalidatedException e){
    try{KeyStore ks=KeyStore.getInstance("AndroidKeyStore");ks.load(null);ks.deleteEntry("performax.punch."+account);}catch(Exception ignored){}
    ui.runOnUiThread(()->{close();ui.say("Sidik jari berubah. Minta Owner menyetujui ulang perangkat.");});
   }catch(Exception e){ui.runOnUiThread(()->{close();ui.say("Periksa perangkat terdaftar dan koneksi internet.");});}
  });
 }
}
