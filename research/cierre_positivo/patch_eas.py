
import io,os,shutil,re,sys
E=r'C:\Users\Shaken\AppData\Roaming\MetaQuotes\Terminal\BB16F565FAAA6B23A20C26C49416FF05\MQL5\Experts'
def rd(p):
  b=open(p,'rb').read()
  if b[:2] in (b'\xff\xfe',b'\xfe\xff'): return b.decode('utf-16'),'utf-16'
  if b[:3]==b'\xef\xbb\xbf': return b[3:].decode('utf-8'),'utf-8-sig'
  return b.decode('utf-8'),'utf-8'
def wr(p,s,enc): open(p,'w',encoding=enc,newline='').write(s)
def once(s,a,b):
  assert s.count(a)==1,(a[:60],s.count(a)); return s.replace(a,b)
# GOLD
g=os.path.join(E,'GOLD_NEXUS','GOLD_NEXUS.mq5'); shutil.copy2(g,g+'.bak_v426'); shutil.copy2(g.replace('.mq5','.ex5'),g.replace('.mq5','.ex5')+'.bak_v426')
s,enc=rd(g); nl='\r\n' if '\r\n' in s else '\n'
s=once(s,'#property version   "4.26"','#property version   "4.27"')
s=once(s,'#define EA_VER     "v4.26-NEXUS"','#define EA_VER     "v4.27-NEXUS"')
a='input ENUM_R426_SIZE InpR426Sizing = R426_SIZE_ALIGNED;'
i=s.index(a); j=s.index(nl,i)
s=s[:j]+nl+'input double InpR427MaxLotAligned = 0.10; // v4.27 (28-dic): tope del lote AUTO por riesgo con H4+D1 a favor (0.20% daba 0.13 lot; nunca menor que el lote anterior). 0 = sin tope (=v4.26)'+s[j:]
a='      double v426=R426RiskLots(MathAbs(execPrice-slP),MathMin(InpR426RiskPct,0.25)/copies426);'
s=once(s,a,a+nl+'      if(InpR427MaxLotAligned>0) v426=MathMax(vol,MathMin(v426,InpR427MaxLotAligned));   // v4.27: tope validado IS/OOS 2024-2026')
wr(g,s,enc)
# US100
u=os.path.join(E,'NEXUS_US100','NEXUS_US100.mq5'); shutil.copy2(u,u+'.bak_v101'); shutil.copy2(u.replace('.mq5','.ex5'),u.replace('.mq5','.ex5')+'.bak_v101')
s,enc=rd(u); nl='\r\n' if '\r\n' in s else '\n'
s=once(s,'#property version   "1.01"','#property version   "1.02"')
s=once(s,'#define EA_VER   "v1.01-US100"','#define EA_VER   "v1.02-US100"')
a='input double InpS8MomentumRiskPct= 0.10;'
i=s.index(a); j=s.index(nl,i)
s=s[:j]+nl+'input int    InpS8PreOpenBlockMin = 15;  // v1.02-US100: no abrir S8 en los N minutos previos a la apertura de contado NY 9:30 (28-dic: compra 08:15 UTC-6 -1R en 15 min). 0 = off'+s[j:]
a='      if(blk){ g_sigNote[8]=StringFormat("no abierta: sesion asiatica (%02dh srv)",dt.hour); return; }'
i=s.index(a); j=s.index(nl,i); k=s.index(nl,j+1)  # line after = closing brace
assert s[j+len(nl):k].strip()=='}', repr(s[j:k])
s=s[:k]+nl+'   if(InpS8PreOpenBlockMin>0 && US100PreOpenBlocked(now,InpS8PreOpenBlockMin)){ g_sigNote[8]=StringFormat("no abierta: %d min previos a apertura NY",InpS8PreOpenBlockMin); return; }   // v1.02-US100'+s[k:]
# helper before enclosing function
pos=s.index('US100PreOpenBlocked(now'); hdr=s.rfind(nl+'void ',0,pos)
helper=nl.join(['','//--- v1.02-US100: minutos previos a la apertura de contado de Nueva York (9:30, horario de verano de EE.UU.)',
'datetime US100NthSunday(int y,int mon,int n){ MqlDateTime d; ZeroMemory(d); d.year=y; d.mon=mon; d.day=1; datetime t=StructToTime(d); MqlDateTime w; TimeToStruct(t,w); int first=1+(7-w.day_of_week)%7; d.day=first+7*(n-1); return StructToTime(d); }',
'bool US100PreOpenBlocked(datetime srv,int mins){',
'   long off=(long)MathRound((double)(TimeTradeServer()-TimeGMT())/3600.0)*3600; datetime gmt=(datetime)(srv-off);',
'   MqlDateTime g; TimeToStruct(gmt,g);',
'   datetime ds=US100NthSunday(g.year,3,2)+7*3600, de=US100NthSunday(g.year,11,1)+6*3600;',
'   datetime ny=gmt+((gmt>=ds && gmt<de)?-4:-5)*3600; MqlDateTime n; TimeToStruct(ny,n);',
'   if(n.day_of_week<1 || n.day_of_week>5) return false;',
'   int m=n.hour*60+n.min; return (m>=570-mins && m<570);',
'}'])
s=s[:hdr]+helper+s[hdr:]
wr(u,s,enc)
print('ok',enc)
