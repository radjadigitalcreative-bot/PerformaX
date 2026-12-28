package id.rdc.performaxpro;
import android.content.Context;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.view.*;
import android.widget.*;
import java.util.*;

final class Emerald {
 static int SURFACE=Color.WHITE;
 static int INK=0xff102c32, PINE=0xff006555, MINT=0xffe0f6ee, CREAM=0xfff3f7f7;
 static void theme(boolean night){
  INK=night?0xffe2f6ee:0xff102c32;PINE=night?0xff49c9a4:0xff006555;
  MINT=night?0xff193e38:0xffe0f6ee;CREAM=night?0xff0c1d21:0xfff6f9f8;SURFACE=night?0xff142b30:Color.WHITE;
 }
 static int dp(Context c,int n){return Math.round(c.getResources().getDisplayMetrics().density*n);}
 static GradientDrawable shape(Context c,int color,int radius){
  GradientDrawable d=new GradientDrawable();d.setColor(color);d.setCornerRadius(dp(c,radius));return d;
 }
 static void row(Button b,int icon){
  Context c=b.getContext();
  GradientDrawable surface=shape(c,SURFACE,15);
  surface.setStroke(dp(c,1),0xffdce8e6);
  b.setBackgroundTintList(null);
  b.setBackground(new android.graphics.drawable.RippleDrawable(android.content.res.ColorStateList.valueOf(0x3379c8ad),surface,null));
  b.setGravity(Gravity.START|Gravity.CENTER_VERTICAL);
  b.setAllCaps(false);b.setTypeface(Typeface.create("sans-serif-medium",0));b.setTextSize(15);
  b.setTextColor(INK);b.setMinHeight(dp(c,60));b.setElevation(0);
  b.setPadding(dp(c,15),dp(c,13),dp(c,14),dp(c,13));
  b.setCompoundDrawablesWithIntrinsicBounds(icon,0,R.drawable.ic_next,0);
  b.setCompoundDrawablePadding(dp(c,13));
  LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.topMargin=dp(c,7);b.setLayoutParams(lp);
 }
 static void style(Button b,boolean alt){
  b.setBackgroundTintList(null);
  b.setBackground(new android.graphics.drawable.RippleDrawable(
     android.content.res.ColorStateList.valueOf(0x4079c8ad),shape(b.getContext(),alt?MINT:PINE,15),null));
  b.setAllCaps(false);b.setTextColor(alt?PINE:(SURFACE==Color.WHITE?Color.WHITE:CREAM));b.setTypeface(Typeface.DEFAULT_BOLD);
  b.setTextSize(15);b.setPadding(dp(b.getContext(),12),dp(b.getContext(),12),dp(b.getContext(),12),dp(b.getContext(),12));b.setMinHeight(dp(b.getContext(),52));b.setElevation(0);
  LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.topMargin=dp(b.getContext(),10);b.setLayoutParams(lp);
 }
 static class Card extends LinearLayout{
  TextView state,detail;TextClock clock;
  Card(Context context){
   super(context);setOrientation(VERTICAL);setWillNotDraw(false);
   int pad=dp(context,20);setPadding(pad,pad,pad,pad);
   GradientDrawable hero=new GradientDrawable(GradientDrawable.Orientation.TL_BR,new int[]{0xff007362,0xff003e3d});
   hero.setCornerRadius(dp(context,24));setBackground(hero);
   state=line("Performax Pro",16,0xffbef8dc);
   clock=new TextClock(context);clock.setFormat12Hour("HH:mm");clock.setFormat24Hour("HH:mm");
   clock.setTimeZone("Asia/Jakarta");clock.setTextSize(46);clock.setTypeface(Typeface.DEFAULT_BOLD);clock.setTextColor(Color.WHITE);addView(clock);
   detail=line("Waktu Indonesia Barat",14,Color.WHITE);detail.setLineSpacing(dp(context,4),1);
  }
  TextView line(String name,int size,int color){
   TextView text=new TextView(getContext());text.setText(name);text.setTextSize(size);text.setTextColor(color);
   text.setTypeface(Typeface.DEFAULT_BOLD);addView(text);return text;
  }
  protected void onDraw(Canvas c){
   super.onDraw(c);Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);p.setStyle(Paint.Style.STROKE);
   float w=getWidth(),h=getHeight();p.setStrokeWidth(w/600);
   p.setColor(0x4266dfad);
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
