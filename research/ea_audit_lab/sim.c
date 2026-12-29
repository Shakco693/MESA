
#include <math.h>
#include <stddef.h>

/* Portfolio simulation. Signal at bar i is known at close of i-1; entry at open i.
   P parameters:
   0 tpR, 1 beR, 2 beLockR, 3 trailStartR, 4 trailATR,
   5 maxBars, 6 maxOpen own-total, 7 own-total is per strategy flag,
   8 daily max, 9 conservative intrabar=always,
   10 trail timing: 1=only hourly close, 2=H1 always-trailing (no start), 0=each bar
   11 stagnation bars
   12 add only if existing protected
   13 be mode: 0 intrabar high, 1 close
   14 gold trail: trail keep fraction
   15 reentry cooldown bars after close
   16 same direction only
   17 independent: don't apply portfolio limits
   */

typedef struct {
 double dir, sl, tp, entry, r, weight;
 int strat, start, sid;
 double mfe;
} Pos;

static void closepos(Pos *p,int j,double px,double *out,int *n,int cap){
 if(*n<cap){
  double *o=out+(*n)*8;
  o[0]=p->start;o[1]=j;o[2]=p->dir;o[3]=p->dir*(px-p->entry)/p->r;
  o[4]=p->r;o[5]=p->strat;o[6]=p->weight;o[7]=p->mfe;
  (*n)++;
 }
 p->dir=0;
}

int run(int N,int start,int end,double *ts,double *O,double *H,double *L,double *C,double *SP,double *ATR,
 int S,double *SIG,double *DIST,double *W,double *P,double *out,int cap){
 Pos pos[32]; int np=0,n=0;
 for(int k=0;k<32;k++)pos[k].dir=0;
 int daycnt=0; long lastday=-1; int lastclose=-100000;
 for(int i=start;i<end;i++){
  long day=(long)ts[i]/86400;
  if(day!=lastday){daycnt=0;lastday=day;}
  // open new trades at bar open
  for(int s=0;s<S;s++){
   int ix=s*N+i;
   double d=SIG[ix];
   if(d==0 || !(DIST[ix]>0))continue;
   double *p=P+s*20;
   int active=0,same=0,opp=0,freek=-1; int unprotected=0;
   for(int k=0;k<32;k++){
    if(pos[k].dir==0){if(freek<0)freek=k;continue;}
    if(p[7]>0.5){if(pos[k].strat==s)active++;}
    else active++;
    if(pos[k].dir==d)same++;else opp++;
    if(pos[k].dir*(pos[k].sl-pos[k].entry)<0)unprotected=1;
   }
   if(freek<0)continue;
   if(!p[17]){
    if(opp)continue;
    if(active>=(int)p[6])continue;
    if(p[8]>0 && daycnt>=(int)p[8])continue;
    if(p[12]>0 && active>0 && unprotected)continue;
    if(p[15]>0 && i-lastclose<=(int)p[15])continue;
   }
   Pos *q=&pos[freek];
   q->dir=d;q->strat=s;q->start=i;q->r=DIST[ix];q->weight=W[ix];q->mfe=0;
   q->entry=O[i]+(d>0?SP[i]:0);
   q->sl=q->entry-d*q->r;
   q->tp=p[0]>0?q->entry+d*p[0]*q->r:0;
   daycnt++;
  }
  for(int k=0;k<32;k++){
   Pos *q=&pos[k];if(q->dir==0)continue;
   double *p=P+q->strat*20;
   double d=q->dir,sp=SP[i];
   double op=O[i]+(d<0?sp:0), hi=H[i]+(d<0?sp:0), lo=L[i]+(d<0?sp:0), cl=C[i]+(d<0?sp:0);
   int closed=0;
   if(d>0){
    if(op<=q->sl){closepos(q,i,op,out,&n,cap);closed=1;}
    else if(lo<=q->sl){closepos(q,i,q->sl,out,&n,cap);closed=1;}
    else if(q->tp>0 && hi>=q->tp){closepos(q,i,op>=q->tp?op:q->tp,out,&n,cap);closed=1;}
   }else{
    if(op>=q->sl){closepos(q,i,op,out,&n,cap);closed=1;}
    else if(hi>=q->sl){closepos(q,i,q->sl,out,&n,cap);closed=1;}
    else if(q->tp>0 && lo<=q->tp){closepos(q,i,op<=q->tp?op:q->tp,out,&n,cap);closed=1;}
   }
   if(closed){lastclose=i;continue;}
   double fav=((d>0?hi:lo)-q->entry)*d/q->r;
   if(fav>q->mfe)q->mfe=fav;
   double cr=(cl-q->entry)*d/q->r;
   int held=i-q->start+1;
   int hourly=(((long)ts[i]+(p[18]>0?(int)p[18]:900))%3600)==0;
   if((p[5]>0 && held>=(int)p[5]) || i==end-1){
    closepos(q,i,cl,out,&n,cap);lastclose=i;continue;
   }
   if(p[11]>0 && held>=(int)p[11] && cr<p[16]){
      // stagnation flag supplied via W? use sign convention: p[19] enables time-only stagnation
   }
   double ns=q->sl;
   double beTrig=(p[13]>0?(hourly?cr:-100):fav);
   if(p[1]>0 && beTrig>=p[1]){
     double b=q->entry+d*p[2]*q->r;
     if(d*(b-ns)>0 && d*(cl-b)>0)ns=b;
   }
   if(p[4]>0 && ATR[i]>0){
    int can=(p[10]<0.5)||hourly;
    if(can){
      if(p[10]>1.5 || cr>=p[3]){
        double b=cl-d*p[4]*ATR[i];
        if((p[10]>1.5 || d*(b-q->entry)>0) && d*(b-ns)>0 && d*(cl-b)>0)ns=b;
      }
    }
   }
   if(p[14]>0 && cr>=p[3]){
      double b=q->entry+d*p[14]*cr*q->r;
      if(d*(b-ns)>0 && d*(cl-b)>0)ns=b;
   }
   q->sl=ns;
  }
 }
 return n;
}
