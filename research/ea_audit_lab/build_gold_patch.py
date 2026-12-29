import os,json
HERE=os.path.dirname(os.path.abspath(__file__))
patches={}
def rep(f,old,new,count=1):
    patches.setdefault(f,[]).append([old,new,count])

G='GOLD_NEXUS/GOLD_NEXUS.mq5'
rep(G,'#property version   "4.25"','#property version   "4.26"')
rep(G,'#define EA_VER     "v4.25-NEXUS"','#define EA_VER     "v4.26-NEXUS"')
rep(G,'#include "NEXUS_RUN402_v4.mqh"', '''enum ENUM_R426_SIZE { R426_SIZE_PREVIOUS=0, R426_SIZE_ALIGNED=1, R426_SIZE_ALL=2 };
input group "=== v4.26 Runner H1, ubicacion y riesgo ==="
input bool   InpR426LateVeto = true;  // Vetar impulso tardio solo si H4 y D1 van en contra
input double InpR426ZoneATR = 1.5;    // No vender cerca de demanda ni comprar cerca de oferta (x ATR zona; 0=off)
input bool   InpR426Runner = true;    // Segundo cupo independiente: runner H1 ruptura/retroceso, misma direccion
input int    InpR426MaxDay = 3;       // Maximo diario del runner H1 (cupo separado del motor anterior)
input double InpR426RiskPct = 0.20;   // Riesgo % del runner H1 y de entradas AUTO por riesgo (max 0.25)
input ENUM_R426_SIZE InpR426Sizing = R426_SIZE_ALIGNED; // Lote AUTO anterior: anterior / riesgo si H4+D1 alineados / riesgo todas

double R426RiskLots(double dist,double riskPct);
int R426Open();
bool R426Selected();
bool R426Aligned(int dir);
bool R426EntryOK(Signal &s,string &code,string &why);

#include "NEXUS_RUN402_v4.mqh"''')

# Struct Signal is declared later in the original. Fix declaration placement below after checking.
rep(G,'int  RobotPos38()        { return (InpMaxPosRobot38 ? g_posAuto : g_posCount); }',
      'int  g_posR426=0;   // v4.26: runner H1, excluido del cupo del motor anterior\nint  RobotPos38()        { return (InpMaxPosRobot38 ? g_posAuto : MathMax(0,g_posCount-g_posR426)); }')
rep(G,'int  RobotPosDir38(int d){ if(InpMaxPosRobot38) return (d>0?g_posAutoBuy:g_posAutoSell); return (d>0?g_posBuy:g_posSell); }',
      'int g_posR426Buy=0,g_posR426Sell=0;\nint  RobotPosDir38(int d){ if(InpMaxPosRobot38) return (d>0?g_posAutoBuy:g_posAutoSell); return (d>0?MathMax(0,g_posBuy-g_posR426Buy):MathMax(0,g_posSell-g_posR426Sell)); }')
rep(G,'g_posCount=0; g_posBuy=0; g_posSell=0; g_totalLots=0; g_floatPL=0; g_posAuto=0; g_posAutoBuy=0; g_posAutoSell=0;',
      'g_posCount=0; g_posBuy=0; g_posSell=0; g_totalLots=0; g_floatPL=0; g_posAuto=0; g_posAutoBuy=0; g_posAutoSell=0;\n   g_posR426=0; g_posR426Buy=0; g_posR426Sell=0;')
rep(G,'if(IsRobotComment38(PositionGetString(POSITION_COMMENT))) { g_posAuto++; if(type==POSITION_TYPE_BUY) g_posAutoBuy++; else g_posAutoSell++; }',
      '''if(StringFind(PositionGetString(POSITION_COMMENT),"NEXUS AUTO H1R426")==0)
           { g_posR426++; if(type==POSITION_TYPE_BUY) g_posR426Buy++; else g_posR426Sell++; }
      else if(IsRobotComment38(PositionGetString(POSITION_COMMENT))) { g_posAuto++; if(type==POSITION_TYPE_BUY) g_posAutoBuy++; else g_posAutoSell++; }''')

rep(G,'   // 3. Plan: vol, SL, TP (validados)',
'''   // v4.26: misma comprobacion para todas las rutas automaticas, sin depender de la cache de LateEntryOK.
   {
    string c426="",w426="";
    if(!R426EntryOK(s,c426,w426))
      {
       g_autoState=AUTO_REJECTED;
       g_autoLastBlock=w426;
       SetBlock(c426,w426);
       static string last426="";
       string key426=c426+IntegerToString(s.dir)+IntegerToString((int)iTime(g_sym,PERIOD_M1,0));
       if(key426!=last426){ last426=key426; PrintFormat("[%s] %s",c426,w426); }
       LogAuditCSV(s,"REJECTED",0,0,0,s.rr,0,SpreadPoints(),c426+" "+w426,0,0,execPrice);
       g_inAutoExec=false;
       return false;
      }
   }

   // 3. Plan: vol, SL, TP (validados)''')

rep(G,'   string riskErr="";\n   if(!CapRiskToSL(execPrice,slP,vol,riskErr))',
'''   // v4.26: lote por riesgo sobre el SL real. Por defecto solo con H4 y D1 a favor.
   if(InpR426Sizing==R426_SIZE_ALL || (InpR426Sizing==R426_SIZE_ALIGNED && R426Aligned(s.dir)))
     {
      int copies426=MathMax(1,g_maxPos);
      double v426=R426RiskLots(MathAbs(execPrice-slP),MathMin(InpR426RiskPct,0.25)/copies426);
      if(v426>=SymVolMin())
        {
         PrintFormat("[RIESGO426] %s lote %.2f -> %.2f (%.2f%% equity / %d copia(s), SL %.2f)",
                     (s.dir>0?"COMPRA":"VENTA"),vol,v426,MathMin(InpR426RiskPct,0.25),copies426,slP);
         vol=v426;
        }
     }

   string riskErr="";
   if(!CapRiskToSL(execPrice,slP,vol,riskErr))''')

rep(G,'if(!IsTPPosition(mgTP)) continue;',
 '''if(!IsTPPosition(mgTP)) continue;
         if(R426Selected()) continue;   // v4.26: el runner H1 se gestiona solo en R426Manage''')

rep(G,'''      if(!InpManageAllSymbols && PositionGetString(POSITION_SYMBOL)!=g_sym) continue;
      if(!InpBasketAllMagic && !BasketOwn336((long)PositionGetInteger(POSITION_MAGIC))) continue;''',
'''      if(!InpManageAllSymbols && PositionGetString(POSITION_SYMBOL)!=g_sym) continue;
      if(!InpBasketAllMagic && !BasketOwn336((long)PositionGetInteger(POSITION_MAGIC))) continue;
      if(R426Selected()) continue;   // v4.26: runner H1 fuera de la cesta corta''',2)

rep(G,'   bool own=(openMagic==(long)InpMagic) || (InpTPIncludeManual && openMagic==0);\n   // v1.967/968:',
'''   bool own=(openMagic==(long)InpMagic) || (InpTPIncludeManual && openMagic==0);
   bool runner426=false;
   if(openMagic==(long)InpMagic && HistorySelectByPosition(posId))
     {
      for(int j426=0;j426<HistoryDealsTotal();j426++)
        {
         ulong d426=HistoryDealGetTicket(j426);
         if(d426>0 && (long)HistoryDealGetInteger(d426,DEAL_ENTRY)==DEAL_ENTRY_IN)
           { runner426=(StringFind(HistoryDealGetString(d426,DEAL_COMMENT),"NEXUS AUTO H1R426")==0); break; }
        }
     }
   // v1.967/968:''')
rep(G,'if(InpBasketTPSL && (g_tpMoney>0 || g_slMoney>0) && (own || InpBasketAllMagic || BasketOwn336(openMagic)) && sym==g_sym)',
    'if(InpBasketTPSL && !runner426 && (g_tpMoney>0 || g_slMoney>0) && (own || InpBasketAllMagic || BasketOwn336(openMagic)) && sym==g_sym)')
rep(G,'if(HistoryDealGetString(d,DEAL_SYMBOL)!=g_sym) continue;\n      datetime t=(datetime)HistoryDealGetInteger(d,DEAL_TIME);',
'''if(HistoryDealGetString(d,DEAL_SYMBOL)!=g_sym) continue;
      if(StringFind(HistoryDealGetString(d,DEAL_COMMENT),"NEXUS AUTO H1R426")==0) continue;
      datetime t=(datetime)HistoryDealGetInteger(d,DEAL_TIME);''')

rep(G,'   g_lossHit', '   g_lossHit') # removed below if irrelevant
patches[G].pop()

rep(G,'void OnDeinit(const int reason)', '#include "NEXUS_R426.mqh"\n\nvoid OnDeinit(const int reason)')
rep(G,'    TryEnter();\n       WhyNoEntry414Report();','unused') 
patches[G].pop()
rep(G,'   TryEnter();\n   WhyNoEntry414Report();','   R426Tick();\n   TryEnter();\n   WhyNoEntry414Report();')
rep(G,'''   if(g_lossHit)
     {
      SetBlock("PERDIDA_DIARIA"''','''   if(g_lossHit)
     {
      R426Manage();
      SetBlock("PERDIDA_DIARIA"''')

T='GOLD_NEXUS/NEXUS_TELEGRAM_v3.mqh'
rep(T,'if(InpSig322 && IsSigComment322(PositionGetString(POSITION_COMMENT))) continue;   // v3.22: Winner no toca senales',
      'if(InpSig322 && IsSigComment322(PositionGetString(POSITION_COMMENT))) continue;   // v3.22: Winner no toca senales\n      if(R426Selected()) continue;   // v4.26: preservar runner H1',2)
rep(T,'''      if(tk==0 || PositionGetString(POSITION_SYMBOL)!=g_sym || (long)PositionGetInteger(POSITION_MAGIC)!=(long)InpMagic) continue;
      if(InpSig322 && IsSigComment322(PositionGetString(POSITION_COMMENT))) continue;   // v3.22: Winner no toca senales
      if(R426Selected()) continue;   // v4.26: preservar runner H1''','unused')
patches[T].pop()

def save():
 json.dump(patches,open(os.path.join(HERE,'gold_patch.json'),'w'),ensure_ascii=False,indent=1)
if __name__=='__main__':
 save()
