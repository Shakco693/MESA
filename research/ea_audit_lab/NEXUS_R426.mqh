//+------------------------------------------------------------------+
//| NEXUS_R426.mqh - v4.26: filtros de ubicacion, lote por riesgo,   |
//| segundo cupo para un runner H1 distinto (no duplica la misma senal)|
//+------------------------------------------------------------------+
datetime g_r426Bar=0;
datetime g_r426Manage=0;

string R426Key(string suffix)
  { return "NX426_"+IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN))+"_"+IntegerToString(InpMagic)+"_"+suffix; }

bool R426Selected()
  {
   return ((long)PositionGetInteger(POSITION_MAGIC)==(long)InpMagic &&
           StringFind(PositionGetString(POSITION_COMMENT),"NEXUS AUTO H1R426")==0);
  }

int R426Open()
  {
   int n=0;
   for(int i=PositionsTotal()-1;i>=0;i--)
     {
      ulong tk=PositionGetTicket(i);
      if(tk==0) continue;
      if(PositionGetString(POSITION_SYMBOL)==g_sym && R426Selected()) n++;
     }
   return n;
  }

int R426Trend(ENUM_TIMEFRAMES tf)
  {
   static datetime h4bar=0,d1bar=0;
   static int h4=0,d1=0;
   datetime bar=iTime(g_sym,tf,0);
   if(tf==PERIOD_H4 && bar>0 && bar==h4bar) return h4;
   if(tf==PERIOD_D1 && bar>0 && bar==d1bar) return d1;
   double c[];
   ArraySetAsSeries(c,false);
   int n=CopyClose(g_sym,tf,1,300,c);
   if(n<60) return 0;
   double e20=c[0],e50=c[0];
   for(int i=1;i<n;i++)
     {
      e20+= (2.0/21.0)*(c[i]-e20);
      e50+= (2.0/51.0)*(c[i]-e50);
     }
   int t=0;
   if(c[n-1]>e20 && e20>e50) t=1;
   else if(c[n-1]<e20 && e20<e50) t=-1;
   if(tf==PERIOD_H4){ h4bar=bar; h4=t; }
   if(tf==PERIOD_D1){ d1bar=bar; d1=t; }
   return t;
  }

bool R426Aligned(int dir)
  { return (dir!=0 && R426Trend(PERIOD_H4)==dir && R426Trend(PERIOD_D1)==dir); }

bool R426OpposingZone(int dir,double px,Zone &z,double &distance)
  {
   distance=-1;
   if(dir<0)
     {
      if(px<z.lo) return false;                 // demanda ya quedo por encima
      distance=(px<=z.hi?0.0:px-z.hi);
     }
   else
     {
      if(px>z.hi) return false;                 // oferta ya quedo por debajo
      distance=(px>=z.lo?0.0:z.lo-px);
     }
   return true;
  }

bool R426EntryOK(Signal &s,string &code,string &why)
  {
   code=""; why="";
   MqlTick q;
   if(!SymbolInfoTick(g_sym,q)) { code="SIN_TICK"; why="Sin cotizacion"; return false; }
   double px=(s.dir>0?q.ask:q.bid);

   if(InpR426LateVeto && R426Aligned(-s.dir))
     {
      double atr1=AtrVal(InpTrigTF,1);
      if(atr1>0)
        {
         double vm=1.0;
         int ti=TfIdx(InpTrigTF);
         if(ti>=0 && ti<ArraySize(g_hAtr) && g_hAtr[ti]!=INVALID_HANDLE)
           {
            double ab[];
            int got=CopyBuffer(g_hAtr[ti],0,1,50,ab);
            if(got>=20)
              {
               double sum=0;
               for(int i=0;i<got;i++) sum+=ab[i];
               double avg=sum/got;
               if(avg>0) vm=MathMax(0.85,MathMin(1.25,MathSqrt(atr1/avg)));
              }
           }
         int n=MathMax(3,MathMin(60,InpLateLookback292));
         double hh[],ll[];
         if(CopyHigh(g_sym,InpTrigTF,1,n,hh)==n && CopyLow(g_sym,InpTrigTF,1,n,ll)==n)
           {
            ArraySetAsSeries(hh,false); ArraySetAsSeries(ll,false);
            double orig=(s.dir>0?ll[ArrayMinimum(ll)]:hh[ArrayMaximum(hh)]);
            double imp=(s.dir>0?px-orig:orig-px)/atr1;
            double mm=(s.motor=="MOMENTO"?MathMax(1.0,InpLateMomMult292):1.0);
            double lim=InpLateImpAtr292*vm*mm;
            if(lim>0 && imp>lim)
              {
               code="TARDIA_H4_D1";
               why=StringFormat("impulso tardio %.2f > %.2f ATR contra H4 y D1",imp,lim);
               return false;
              }
           }
        }
     }

   bool sweep=(StringFind(s.detail,"SWEEP424")>=0);
   if(InpR426ZoneATR>0 && !sweep)
     {
      RebuildZones(false);
      double az=(g_atrZone>0?g_atrZone:AtrVal(InpZoneTF,1));
      if(az>0)
        {
         int nf=ArraySize(g_zones), nt=ArraySize(g_zonesTested);
         for(int i=0;i<nf+nt;i++)
           {
            Zone z=(i<nf?g_zones[i]:g_zonesTested[i-nf]);
            if(z.dir!=-s.dir) continue;
            double d=-1;
            if(!R426OpposingZone(s.dir,q.bid,z,d)) continue;
            if(d>=0 && d<InpR426ZoneATR*az)
              {
               code="ZONA_CONTRARIA";
               why=StringFormat("%s a %.2f ATR de %s %.2f-%.2f (min %.2f ATR)",
                    (s.dir>0?"COMPRA":"VENTA"),d/az,(s.dir>0?"oferta":"demanda"),z.lo,z.hi,InpR426ZoneATR);
               return false;
              }
           }
        }
     }
   return true;
  }

double R426RiskLots(double dist,double riskPct)
  {
   double per=DistToMoneyLoss(dist,1.0);
   double step=SymVolStep();
   if(per<=0 || step<=0 || riskPct<=0) return 0;
   double v=AccountInfoDouble(ACCOUNT_EQUITY)*riskPct/100.0/per;
   v=MathFloor(v/step+1e-8)*step;
   v=MathMin(v,SymVolMax());
   return NormalizeDouble(v,2);
  }

void R426LogSkip(string why)
  {
   Print("[H1R426] sin entrada: ",why);
  }

int R426Today()
  {
   int n=0;
   datetime from=DayStartServer();
   if(!HistorySelect(from,TimeCurrent()+60)) return 0;
   for(int i=0;i<HistoryDealsTotal();i++)
     {
      ulong d=HistoryDealGetTicket(i);
      if(d==0) continue;
      if((ENUM_DEAL_ENTRY)HistoryDealGetInteger(d,DEAL_ENTRY)!=DEAL_ENTRY_IN) continue;
      if((long)HistoryDealGetInteger(d,DEAL_MAGIC)!=(long)InpMagic) continue;
      if(HistoryDealGetString(d,DEAL_SYMBOL)!=g_sym) continue;
      if(StringFind(HistoryDealGetString(d,DEAL_COMMENT),"NEXUS AUTO H1R426")==0) n++;
     }
   return n;
  }

double R426InitialRisk(ulong tk,double entry,double sl,double tp)
  {
   string key=R426Key("R_"+IntegerToString((long)tk));
   if(!MQLInfoInteger(MQL_TESTER) && GlobalVariableCheck(key))
     {
      double saved=GlobalVariableGet(key);
      if(saved>0) return saved;
     }
   double r0=0;
   if(tp>0) r0=MathAbs(tp-entry)/10.0;
   if(r0<=0)
     {
      long pid=PositionGetInteger(POSITION_IDENTIFIER);
      if(HistorySelectByPosition((ulong)pid))
        {
         for(int j=0;j<HistoryOrdersTotal();j++)
           {
            ulong o=HistoryOrderGetTicket(j);
            if(o==0) continue;
            double os=HistoryOrderGetDouble(o,ORDER_SL);
            if(os>0){ r0=MathAbs(entry-os); break; }
           }
        }
      PositionSelectByTicket(tk);
     }
   if(r0<=0 && sl>0) r0=MathAbs(entry-sl);
   if(r0>0 && !MQLInfoInteger(MQL_TESTER)) GlobalVariableSet(key,r0);
   return r0;
  }

void R426Manage()
  {
   if(!g_lockOwner && !MQLInfoInteger(MQL_TESTER)) return;
   for(int i=PositionsTotal()-1;i>=0;i--)
     {
      ulong tk=PositionGetTicket(i);
      if(tk==0) continue;
      if(PositionGetString(POSITION_SYMBOL)!=g_sym || !R426Selected()) continue;

      datetime opened=(datetime)PositionGetInteger(POSITION_TIME);
      if(TimeCurrent()-opened>=120*3600)
        {
         ClosePos(tk,"H1R426 cierre por tiempo 120 h");
         continue;
        }

      datetime bar=iTime(g_sym,PERIOD_H1,0);
      static ulong lastTickets[16];
      static datetime lastBars[16];
      int slot=-1,empty=-1;
      for(int k=0;k<16;k++)
        {
         if(lastTickets[k]==tk){ slot=k; break; }
         if(empty<0 && (lastTickets[k]==0 || !PositionSelectByTicket(lastTickets[k]))) empty=k;
        }
      if(!PositionSelectByTicket(tk)) continue;
      if(slot<0) slot=(empty>=0?empty:0);
      if(lastTickets[slot]==tk && lastBars[slot]==bar) continue;

      int dir=((long)PositionGetInteger(POSITION_TYPE)==POSITION_TYPE_BUY?1:-1);
      double entry=PositionGetDouble(POSITION_PRICE_OPEN);
      double sl=PositionGetDouble(POSITION_SL);
      double tp=PositionGetDouble(POSITION_TP);
      double r0=R426InitialRisk(tk,entry,sl,tp);
      if(r0<=0) continue;

      MqlRates h[];
      ArraySetAsSeries(h,false);
      if(CopyRates(g_sym,PERIOD_H1,1,15,h)!=15) continue;
      MqlTick q;
      if(!SymbolInfoTick(g_sym,q)) continue;
      double atr=0;
      for(int k=1;k<15;k++)
         atr+=MathMax(h[k].high-h[k].low,MathMax(MathAbs(h[k].high-h[k-1].close),MathAbs(h[k].low-h[k-1].close)));
      atr/=14.0;
      if(atr<=0) continue;
      lastTickets[slot]=tk; lastBars[slot]=bar;

      double sp=q.ask-q.bid;
      double cl=(dir>0?h[14].close:h[14].close+sp);
      double cur=(dir>0?q.bid:q.ask);
      double ns=sl;
      if(dir*(cl-entry)/r0>=1.5)
        {
         double be=entry+dir*0.10*r0;
         if(ns<=0 || dir*(be-ns)>0) ns=be;
        }
      double tl=NormPrice(cl-dir*4.0*atr);
      // Igual que en el backtest: el trailing H1 solo aprieta el stop.
      if(dir*(tl-entry)>0 && (ns<=0 || dir*(tl-ns)>0)) ns=tl;
      if(ns<=0) continue;
      ns=NormPrice(ns);
      double md=BrokerStopDistance();
      bool better=(sl<=0 || dir*(ns-sl)>SymbolInfoDouble(g_sym,SYMBOL_POINT));
      bool valid=(dir*(cur-ns)>md);
      if(better && valid)
        {
         if(ModifyPositionChecked(tk,ns,tp,"v4.26 H1 runner"))
            PrintFormat("[H1R426] #%I64u SL %.2f -> %.2f",tk,sl,ns);
        }
     }
  }

void R426Enter()
  {
   if(!InpR426Runner) return;
   datetime bar=iTime(g_sym,PERIOD_H1,0);
   if(bar<=0) return;
   if(g_r426Bar==0 && !MQLInfoInteger(MQL_TESTER) && GlobalVariableCheck(R426Key("LAST")))
      g_r426Bar=(datetime)GlobalVariableGet(R426Key("LAST"));
   if(bar==g_r426Bar) return;
   if(TimeCurrent()-bar>15*60)
     {
      g_r426Bar=bar;
      if(!MQLInfoInteger(MQL_TESTER)) GlobalVariableSet(R426Key("LAST"),(double)bar);
      return;
     }

   MqlRates h[];
   ArraySetAsSeries(h,false);
   int need=800;
   int n=CopyRates(g_sym,PERIOD_H1,1,need,h);
   if(n<need)
     {
      // Esperar datos historicos, pero probar con el historial disponible tras 1 minuto.
      if(TimeCurrent()-bar<60) return;
      n=CopyRates(g_sym,PERIOD_H1,1,600,h);
      if(n<600) return;
     }
   g_r426Bar=bar;
   if(!MQLInfoInteger(MQL_TESTER)) GlobalVariableSet(R426Key("LAST"),(double)bar);

   int e=n-1;
   double e20=h[0].close,e50=h[0].close,sma=0,sma20=0,atr=0;
   for(int i=0;i<n;i++)
     {
      if(i==0){ e20=h[i].close; e50=h[i].close; }
      else
        {
         e20+=(2.0/21.0)*(h[i].close-e20);
         e50+=(2.0/51.0)*(h[i].close-e50);
        }
      sma+=h[i].close;
      if(i>e-20) sma20+=h[i].close;
      if(i>e-14)
         atr+=MathMax(h[i].high-h[i].low,MathMax(MathAbs(h[i].high-h[i-1].close),MathAbs(h[i].low-h[i-1].close)));
     }
   sma/=n; sma20/=20.0; atr/=14.0;
   if(atr<=0) return;
   double hi=-DBL_MAX,lo=DBL_MAX;
   for(int i=e-24;i<e;i++){ hi=MathMax(hi,h[i].high); lo=MathMin(lo,h[i].low); }
   double c=h[e].close;
   bool bull=(c>sma && e20>e50);
   bool bear=(c<sma && e20<e50);
   int dir=0; string kind="";
   if(bull && c>hi){ dir=1; kind="ruptura H1 24"; }
   else if(bear && c<lo){ dir=-1; kind="ruptura H1 24"; }
   else if(bull && h[e].low<=e20+0.30*atr && c>e20 && c>h[e].open){ dir=1; kind="retroceso EMA20 H1"; }
   else if(bear && h[e].high>=e20-0.30*atr && c<e20 && c<h[e].open){ dir=-1; kind="retroceso EMA20 H1"; }
   if(dir==0) return;

   if(MathAbs(c-sma20)>2.5*atr){ R426LogSkip("anti-tarde: H1 a mas de 2.5 ATR de SMA20"); return; }
   if((dir>0 && !InpEnableBuys) || (dir<0 && !InpEnableSells)) return;
   if(!InpEnableExecution || !g_auto || g_paused){ R426LogSkip("AUTO apagado o en pausa"); return; }
   if(!g_lockOwner && !MQLInfoInteger(MQL_TESTER)){ R426LogSkip("otra instancia tiene el candado"); return; }
   if(InpRequireHedging3 && g_netting3){ R426LogSkip("cuenta netting"); return; }
   if(!TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) || !MQLInfoInteger(MQL_TRADE_ALLOWED)){ R426LogSkip("trading algoritmico desactivado"); return; }
   if(InRolloverBlock()){ R426LogSkip("cierre diario"); return; }
   if(InpUseSession && !InSession()){ R426LogSkip("fuera de sesion"); return; }
   if(g_lossHit || (g_dailyLoss>0 && g_dayTotal<=-g_dailyLoss)){ R426LogSkip("perdida diaria"); return; }
   if(g_targetHit || (g_dailyTarget>0 && g_dayTotal>=g_dailyTarget)){ R426LogSkip("meta diaria"); return; }
   string news="";
   if(IsNewsBlocked(news)){ R426LogSkip("noticias: "+news); return; }
   string sw="";
   if(Sess406SpreadBlocked(sw)){ R426LogSkip(sw); return; }
   if(R426Open()>0){ R426LogSkip("ya hay un runner H1"); return; }
   if(InpR426MaxDay>0 && R426Today()>=InpR426MaxDay){ R426LogSkip("tope diario del runner H1"); return; }
   if(HasOppositePositionOnSymbol(g_sym,dir)){ R426LogSkip("ANTI-HEDGE: posicion contraria abierta"); return; }

   MqlTick q;
   if(!SymbolInfoTick(g_sym,q)) return;
   double entry=(dir>0?q.ask:q.bid);
   if(dir*(entry-c)>0.65*atr){ R426LogSkip("anti-tarde: precio alejado del cierre H1"); return; }
   double dist=1.5*atr;
   if((q.ask-q.bid)>0.20*dist){ R426LogSkip("spread alto respecto al SL H1"); return; }

   double risk=MathMax(0.0,MathMin(InpR426RiskPct,0.25));
   double vol=R426RiskLots(dist,risk);
   if(InpDiscoveryLot408>0 && vol>InpDiscoveryLot408)
      vol=MathFloor(InpDiscoveryLot408/SymVolStep()+1e-8)*SymVolStep();
   if(vol<SymVolMin()){ R426LogSkip("lote calculado menor al minimo"); return; }
   if(!CheckExposure(vol)){ R426LogSkip("tope de exposicion o margen"); return; }
   double margin=0;
   if(OrderCalcMargin(dir>0?ORDER_TYPE_BUY:ORDER_TYPE_SELL,g_sym,vol,entry,margin))
     {
      if(margin>AccountInfoDouble(ACCOUNT_MARGIN_FREE)){ R426LogSkip("margen insuficiente"); return; }
     }

   double sl=NormPrice(entry-dir*dist);
   double tp=NormPrice(entry+dir*10.0*dist);   // objetivo lejano; la salida principal es el trailing H1
   int savedEntries=g_entriesToday;
   datetime savedLast=g_lastEntry;
   bool ok=SendOrder(dir,vol,sl,tp,"NEXUS AUTO H1R426");
   // El runner tiene su propio cupo: no consume las entradas diarias del motor anterior.
   g_entriesToday=savedEntries;
   g_lastEntry=savedLast;
   if(ok)
     {
      for(int i=PositionsTotal()-1;i>=0;i--)
        {
         ulong tk=PositionGetTicket(i);
         if(tk>0 && PositionGetString(POSITION_SYMBOL)==g_sym && R426Selected() && !MQLInfoInteger(MQL_TESTER))
            GlobalVariableSet(R426Key("R_"+IntegerToString((long)tk)),dist);
        }
      PrintFormat("[H1R426] %s %s lote %.2f entrada %.2f SL %.2f TP %.2f riesgo %.2f%%",
                  (dir>0?"BUY":"SELL"),kind,vol,entry,sl,tp,risk);
     }
   SyncPositions();
  }

void R426Tick()
  {
   if(TimeCurrent()==g_r426Manage) return;
   g_r426Manage=TimeCurrent();
   R426Manage();
   if(!g_lossHit) R426Enter();
  }
