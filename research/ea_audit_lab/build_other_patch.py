import os,json,re
HERE=os.path.dirname(os.path.abspath(__file__))
def read(f):return open(os.path.join(HERE,'ea',f),encoding='utf-8').read()
patches={}
def rep(f,old,new,count=1):
 patches.setdefault(f,[]).append([old,new,count])
def between(s,a,b):
 i=s.index(a);j=s.index(b,i)
 return s[i:j]

E='NEXUS_ETH/NEXUS_ETH.mq5'
B='NEXUS_BTC_V858/NEXUS_BTC_V858.mq5'
U='NEXUS_US100/NEXUS_US100.mq5'
eth=read(E);btc=read(B)

rep(E,'#property version   "1.01"','#property version   "1.02"')
rep(E,'#define EA_VER   "v1.01-ETH"','#define EA_VER   "v1.02-ETH"')
rep(E,'input int    S8_DON          = 32;','input int    S8_DON          = 16;')
rep(E,'input double InpS8TP_RR      = 2.0;','input double InpS8TP_RR      = 0.0;')
rep(E,'input int    S8_MaxHoldH     = 24;','input int    S8_MaxHoldH     = 72;')
rep(E,'input double InpS8BE_R       = 0.75;','input double InpS8BE_R       = 1.00;')

inputs='''input bool   InpS8RunnerMode = true;  // v1.02-ETH: runner sin techo TP, hold 72h, BE 1R y trailing
input bool   InpS8AlignH1Ema = true;  // v1.02-ETH: S8 a favor de H1 EMA20/EMA50
input double InpS8BELockR    = 0.10;  // Ganancia asegurada al activar BE (R)
input double InpS8TrailStartR= 1.50;  // Inicio del trailing (R)
input double InpS8TrailATR   = 2.50;  // Distancia del trailing (x ATR14 H1)
input bool   InpS8Momentum   = true;  // v1.02-ETH: entrada adicional por impulso M15 a favor de H1
'''
line=next(l for l in eth.splitlines() if l.startswith('input double InpS8H1MinADX'))
rep(E,line,line+'\n'+inputs.rstrip())

old=between(eth,'void S8Exits()','//==================== v8.64 BOTONES COMPRAR / VENDER MANUALES ====================')
new=between(btc,'void S8Exits()','//==================== v8.64 BOTONES COMPRAR / VENDER MANUALES ====================')
new=new.replace('(sig>0?"NB7 S8 L":"NB7 S8 S")','(sig>0?"NEXUS_ETH S8 L":"NEXUS_ETH S8 S")')
assert 'NB7 S8' not in new
# Preserve the climax limit used in the ETH backtest.
a='double effClimax=(InpS8RunnerMode?MathMax(InpS8MaxClimaxATR,2.50):InpS8MaxClimaxATR);'
assert a in new
new=new.replace(a,'double effClimax=InpS8MaxClimaxATR;')

def momentum_block(prefix):
 return f'''   bool momentum=false;
   double momentumLevel=0;
   if(sig==0 && InpS8Momentum && ArraySize(r)>=16){{
      double mh=-DBL_MAX,ml=DBL_MAX;
      for(int mi=1;mi<=8;mi++){{ mh=MathMax(mh,r[mi].high); ml=MathMin(ml,r[mi].low); }}
      MqlRates mr[]; ArraySetAsSeries(mr,true);
      int nm=CopyRates(_Symbol,PERIOD_M15,1,120,mr);
      if(nm>=30){{
         double ma=0;
         // ATR14 M15 suavizado, solo velas cerradas
         for(int mi=nm-2;mi>=0;mi--){{
            double trm=MathMax(mr[mi].high-mr[mi].low,MathMax(MathAbs(mr[mi].high-mr[mi+1].close),MathAbs(mr[mi].low-mr[mi+1].close)));
            if(mi==nm-2) ma=trm; else ma+=(trm-ma)/14.0;
         }}
         double hc[]; ArraySetAsSeries(hc,false);
         int nh=CopyClose(_Symbol,PERIOD_H1,1,300,hc);
         if(nh>=60 && ma>0){{
            double e20=hc[0],e50=hc[0];
            for(int hi_=1;hi_<nh;hi_++){{ e20+=(2.0/21.0)*(hc[hi_]-e20); e50+=(2.0/51.0)*(hc[hi_]-e50); }}
            double body=r[0].close-r[0].open;
            if(body>0.60*ma && c>mh && hc[nh-1]>e20 && e20>e50){{ sig=1; momentum=true; momentumLevel=mh; }}
            else if(-body>0.60*ma && c<ml && hc[nh-1]<e20 && e20<e50){{ sig=-1; momentum=true; momentumLevel=ml; }}
         }}
      }}
   }}
'''

signal='int sig=(c>hi+pen8?1:(c<lo-pen8?-1:0)); if(sig==0) return;'
assert signal in new
replacement='int sig=(c>hi+pen8?1:(c<lo-pen8?-1:0));\n'+momentum_block('eth')+'   if(sig==0) return;'
new=new.replace(signal,replacement.rstrip())
new,n=re.subn(r'int need=S8_DON\+2;', 'int need=MathMax(S8_DON+2,16);',new)
assert n==1
brk='double brkLvl=(sig>0?hi:lo);'
assert brk in new
new=new.replace(brk,'double brkLvl=(momentum?momentumLevel:(sig>0?hi:lo));')
send='SendEntry(s,magic,sig,dist,lots,(sig>0?"NEXUS_ETH S8 L":"NEXUS_ETH S8 S"),true);'
assert send in new
new=new.replace(send,'if(momentum && !IsTester()) PrintFormat("[S8] entrada adicional por impulso M15 %s, nivel %.2f",(sig>0?"BUY":"SELL"),momentumLevel);\n   '+send)
rep(E,old,new)
rep(E,'double tpR=(s==8?g_s8TpRR:0), stopL=', 'double tpR=(s==8?(InpS8RunnerMode?0.0:g_s8TpRR):0), stopL=')
rep(E,'S8_SL,(g_s8TpRR>0?StringFormat("TP %.1fR",g_s8TpRR):"SIN TP (solo SL y cierre por tiempo)"),S8_MaxHoldH,InpS8MaxPerDay,S8_MaxOpen',
      'S8_SL,((!InpS8RunnerMode && g_s8TpRR>0)?StringFormat("TP %.1fR",g_s8TpRR):"SIN TP (runner)"),(InpS8RunnerMode?MathMax(S8_MaxHoldH,72):S8_MaxHoldH),InpS8MaxPerDay,S8_MaxOpen')

# US100
rep(U,'#property version   "1.00"','#property version   "1.01"')
rep(U,'#define EA_VER   "v1.00-US100"','#define EA_VER   "v1.01-US100"')
us=read(U)
line=next(l for l in us.splitlines() if l.startswith('input int    InpS8BlockEndHour'))
rep(U,line,line+'''
input bool   InpS8Momentum       = true;   // v1.01-US100: entrada adicional por impulso M15 de 8 velas a favor de H1
input double InpS8MomentumRiskPct= 0.10;   // v1.01-US100: riesgo % de esa entrada adicional''')
rep(U,signal,'int sig=(c>hi+pen8?1:(c<lo-pen8?-1:0));\n'+momentum_block('us').rstrip()+'\n   if(sig==0) return;')
rep(U,'int need=S8_DON+2;','int need=MathMax(S8_DON+2,16);')
rep(U,brk,'double brkLvl=(momentum?momentumLevel:(sig>0?hi:lo));')

# US100 duplicates the lot calculation? find exact expression
us8=between(us,'void ManageS8()','//==================== v8.64') if '//==================== v8.64' in us else us
m=re.search(r'double lots=MathFloor\(AccountInfoDouble\(ACCOUNT_EQUITY\)\*InpS8RiskPct/100\.0/\(dist/ts\*tv\)/step\)\*step;',us)
assert m
rep(U,m.group(0),'double riskS8=(momentum?MathMin(InpS8RiskPct,MathMax(0.0,InpS8MomentumRiskPct)):InpS8RiskPct);\n   double lots=MathFloor(AccountInfoDouble(ACCOUNT_EQUITY)*riskS8/100.0/(dist/ts*tv)/step)*step;')
send='SendEntry(s,magic,sig,dist,lots,(sig>0?"NXUS100 S8 L":"NXUS100 S8 S"),true);'
rep(U,send,'if(momentum && !IsTester()) PrintFormat("[S8] entrada adicional por impulso M15 %s, nivel %.2f, riesgo %.2f%%",(sig>0?"BUY":"SELL"),momentumLevel,riskS8);\n   '+send)

# Add a throttled status log so that no-trade periods can be diagnosed.
# Insert before returns? Use the OnInit path instead.
idx=us.index('int OnInit()')
status='''            '''
# Find initialization message containing EA_VER.
for mm in re.finditer(r'.*EA_VER.*',us[idx:idx+14000]):
 pass

# BTC version
rep(B,'#property version   "8.70"','#property version   "8.72"')
rep(B,'#define EA_VER   "v8.71-BTC"','#define EA_VER   "v8.72-BTC"')

# ETH advisor plan: copy BTC target selection.
EC='NEXUS_ETH/NEXUS_ETH_CMD.mqh'
BC='NEXUS_BTC_V858/NEXUS_BTC_CMD.mqh'
ec=read(EC);bc=read(BC)
a='   int i1,i2,i3;\n   CmdPickTPs(d,p.e,atr,'
end='   double tv=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_VALUE), ts=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE);\n   double st=SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_STEP), vmin=SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MIN), vmax=SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MAX);\n   double eq=AccountInfoDouble(ACCOUNT_EQUITY);\n   p.dist='
old=between(ec[ec.index('void CmdBuildPlan'):],a,end)
bsub=bc[bc.index('void CmdBuildPlan'):]
new=between(bsub,'   double slDistPre=',end)
rep(EC,old,new)

# Align displayed targets of already open positions, including cached targets.
for f in [BC,EC]:
 s=read(f)
 start=s.index('int CmdPtGet(ulong tk,int dir,double op)')
 # Wrap the existing function by renaming it and adding an aligned wrapper.
 if f==BC:
  name='CmdPtGet'
 rep(f,'int CmdPtGet(ulong tk,int dir,double op)\n{',
'''void CmdAlignPositionTargets(int q,ulong tk,int dir,double op)
  {
   if(q<0 || g_beR<=0) return;
   double sl0=0;
   if(!PositionSelectByTicket(tk)) return;
   long pid=PositionGetInteger(POSITION_IDENTIFIER);
   string gk=StringFormat("NXBE_%I64d_%I64u",AccountInfoInteger(ACCOUNT_LOGIN),tk);
   if(!IsTester() && GlobalVariableCheck(gk)) sl0=GlobalVariableGet(gk);
   if(sl0<=0 && HistorySelectByPosition((ulong)pid))
     {
      for(int j=0;j<HistoryOrdersTotal();j++)
        {
         ulong o=HistoryOrderGetTicket(j);
         if(o==0) continue;
         sl0=HistoryOrderGetDouble(o,ORDER_SL);
         if(sl0>0) break;
        }
      if(sl0>0 && !IsTester()) GlobalVariableSet(gk,sl0);
     }
   if(!PositionSelectByTicket(tk)) return;
   if(sl0<=0)
     {
      double cur=PositionGetDouble(POSITION_SL);
      if(cur>0 && dir*(op-cur)>0) sl0=cur;
     }
   if(sl0<=0) return;
   double risk=MathAbs(op-sl0);
   double beR=g_beR;
   int strat=(int)(PositionGetInteger(POSITION_MAGIC)-InpMagicBase);
   if(strat==8 && InpS8BE_R>0) beR=MathMax(beR,MathMax(InpS8BE_R,1.0));
   double minimum=(beR+0.35)*risk;
   double first=g_ptTp[q*3];
   if(first>0 && dir*(first-op)>=minimum) return;

   double vals[3]; string labs[3]; int n=0;
   for(int j=0;j<3;j++)
     {
      double v=g_ptTp[q*3+j];
      if(v>0 && dir*(v-op)>=minimum){ vals[n]=v; labs[n]=g_ptLab[q*3+j]; n++; }
     }
   if(n==0 || (n>0 && dir*(vals[0]-op)<minimum))
     {
      vals[0]=op+dir*MathMax(1.50,beR+0.50)*risk;
      labs[0]=StringFormat("proyeccion %.2fR (> BE %.1fR)",MathMax(1.50,beR+0.50),beR);
      n=1;
     }
   while(n<3)
     {
      double next=vals[n-1]+dir*risk;
      vals[n]=next; labs[n]="proyeccion"; n++;
     }
   int dg=(int)SymbolInfoInteger(_Symbol,SYMBOL_DIGITS);
   for(int j=0;j<3;j++)
     {
      g_ptTp[q*3+j]=NormalizeDouble(vals[j],dg);
      g_ptLab[q*3+j]=labs[j];
     }
   g_ptHit[q]=0;
  }

int CmdPtGet(ulong tk,int dir,double op)
  {
   int q=CmdPtGetRaw(tk,dir,op);
   // Solo recalcular cuando el TP1 guardado queda antes o demasiado cerca del break-even.
   CmdAlignPositionTargets(q,tk,dir,op);
   return q;
  }

int CmdPtGetRaw(ulong tk,int dir,double op)
{''')

json.dump(patches,open(os.path.join(HERE,'other_patch.json'),'w'),ensure_ascii=False,indent=1)
json.dump({**json.load(open(os.path.join(HERE,'gold_patch.json'),encoding='utf-8')),**patches},
          open(os.path.join(HERE,'all_patches.json'),'w'),ensure_ascii=False,indent=1)
