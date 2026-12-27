package id.rdc.performaxpro;
import android.content.Context;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.view.*;
import android.widget.*;
import java.util.*;

final class Emerald {
 static final int INK=0xff101827, PINE=0xff005d50, MINT=0xffdef4eb, CREAM=0xfff6fbf9;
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
  TextView state,detail;TextClock clock;
  Card(Context context){
   super(context);setOrientation(VERTICAL);setWillNotDraw(false);
   int pad=dp(context,20);setPadding(pad,pad,pad,pad);
   setBackground(shape(context,0xff00483f,22));
   state=line("Performax Pro",16,0xffbef8dc);
   clock=new TextClock(context);clock.setFormat12Hour("HH:mm");clock.setFormat24Hour("HH:mm");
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
   p.setColor(0x8066dfad);
   c.save();c.translate(w*.52f,h*.12f);c.scale(w*.48f/160f,h*.73f/140f);
   Path tower=new Path();tower.moveTo(48,125);tower.lineTo(62,120);tower.lineTo(68,42);
   tower.lineTo(61,36);tower.lineTo(84,36);tower.lineTo(77,42);tower.lineTo(83,120);tower.lineTo(99,125);
   tower.moveTo(72,36);tower.lineTo(72,12);c.drawPath(tower,p);
   for(int x=3;x<160;x+=16){
    if(x>52&&x<94)continue;
    int top=45+(x*13)%54;c.drawRect(x,top,x+14,124,p);
    for(int y=top+6;y<120;y+=7)c.drawLine(x+3,y,x+10,y,p);
   }
   c.drawLine(0,127,160,127,p);c.restore();
  }
 }
}
