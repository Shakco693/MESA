import csv,collections,sys
c=collections.Counter();ex=collections.Counter();est=collections.Counter()
first=None;last=None
with open('data/decisiones.csv',encoding='utf-8',errors='replace') as fh:
  for r in csv.DictReader(fh):
    first=first or r['ts_utc'];last=r['ts_utc']
    for k in ['agil','mom','orb','sqz','don','dia','lh','pa','consenso','f2_cede']:
      v=(r.get(k) or '').strip()
      if v and v not in ('0','False','None','-',''): c[(k,r['simbolo'],v[:25])]+=1
    if (r.get('ejecutada') or '').strip() in ('1','True','true','SI','si'): ex[(r['simbolo'],r.get('estrategia'),r.get('agil_patron'))]+=1
    est[(r.get('estrategia') or '')[:30]]+=1
print(first,last)
for k,v in sorted(c.items(),key=lambda x:-x[1])[:60]: print(v,k)
print('EXEC',ex.most_common(30))
print('EST',est.most_common(20))
