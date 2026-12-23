package id.rdc.performaxpro;
import android.content.Context;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.view.*;
import android.widget.*;
import java.util.*;

final class Emerald {
 static final int INK=0xff101827, PINE=0xff005d50, MINT=0xffdef4eb, CREAM=0xfffaf8f3;
 static int dp(Context c,int n){return Math.round(c.getResources().getDisplayMetrics().density*n);}
 static GradientDrawable shape(Context c,int color,int radius){
  GradientDrawable d=new GradientDrawable();d.setColor(color);d.setCornerRadius(dp(c,radius));return d;
 }
 static void style(Button b,boolean alt){
  b.setBackgroundTintList(null);
  b.setBackground(new android.graphics.drawable.RippleDrawable(
     android.content.res.ColorStateList.valueOf(0x4079c8ad),shape(b.getContext(),alt?MINT:PINE,15),null));
  b.setAllCaps(false);b.setTextColor(alt?PINE:Color.WHITE);b.setTypeface(Typeface.DEFAULT_BOLD);
  b.setMinHeight(dp(b.getContext(),52));b.setElevation(0);
  LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.topMargin=dp(b.getContext(),10);b.setLayoutParams(lp);
 }
 static class Card extends LinearLayout{
  TextView state,detail;
  Card(Context context){
   super(context);setOrientation(VERTICAL);setWillNotDraw(false);
   int pad=dp(context,20);setPadding(pad,pad,pad,pad);
   setBackground(shape(context,0xff00483f,22));
   state=line("Performax Pro",16,0xffc2fb79);
   TextClock clock=new TextClock(context);clock.setFormat12Hour("HH:mm");clock.setFormat24Hour("HH:mm");
   clock.setTimeZone("Asia/Jakarta");clock.setTextSize(46);clock.setTypeface(Typeface.DEFAULT_BOLD);clock.setTextColor(Color.WHITE);addView(clock);
   detail=line("Waktu Indonesia Barat",14,Color.WHITE);
  }
  TextView line(String name,int size,int color){
   TextView text=new TextView(getContext());text.setText(name);text.setTextSize(size);text.setTextColor(color);
   text.setTypeface(Typeface.DEFAULT_BOLD);addView(text);return text;
  }
  protected void onDraw(Canvas c){
   super.onDraw(c);Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);p.setStyle(Paint.Style.STROKE);
   float w=getWidth(),h=getHeight();p.setStrokeWidth(w/600);
   for(int i=0;i<16;i++){
    float dx=w*i*.024f;
    Path path=new Path();path.moveTo(w*.43f+dx,h);
    path.cubicTo(w*.44f+dx,h*.65f,w*.8f+dx,h*.9f,w*.71f+dx,h*.51f);
    path.cubicTo(w*.64f+dx,h*.17f,w*.95f+dx,h*.3f,w*.94f+dx,0);
    p.setColor(i%5==2?0xb0bbfa71:0x6655a98d);c.drawPath(path,p);
   }
  }
 }
}
