import shutil,sys
E=r"C:\Users\Shaken\AppData\Roaming\MetaQuotes\Terminal\BB16F565FAAA6B23A20C26C49416FF05\MQL5\Experts"
jobs={
 E+r"\NEXUS_BTC_V858\NEXUS_BTC_V858.mq5":[(b'#property version   "8.72"',b'#property version   "8.73"'),(b'#define EA_VER   "v8.72-BTC"',b'#define EA_VER   "v8.73-BTC"'),(b'input double InpS6RiskMult = 0.5; //',b'input double InpS6RiskMult = 0.25; // v8.73: 0.5->0.25 (S6 OOS PF 0.00, IS 0.72; aprendizaje ganadoras).')],
 E+r"\NEXUS_ETH\NEXUS_ETH.mq5":[(b'#property version   "1.02"',b'#property version   "1.03"'),(b'input bool   InpUseS6 = true;    //',b'input bool   InpUseS6 = false;   // v1.03: apagada (S6 ETH OOS PF 0.07, -19.5R).')],
}
for f,reps in jobs.items():
 b=open(f,'rb').read()
 for o,n in reps:
  c=b.count(o)
  print(f.split(chr(92))[-1],o[:40],c)
  if c!=1: sys.exit('abort')
for f,reps in jobs.items():
 shutil.copy2(f,f+'.bak_aprender_ganadoras')
 ex=f[:-4]+'.ex5'
 shutil.copy2(ex,ex+'.bak_aprender_ganadoras')
 b=open(f,'rb').read()
 for o,n in reps:b=b.replace(o,n)
 open(f,'wb').write(b)
 print('patched',f)

