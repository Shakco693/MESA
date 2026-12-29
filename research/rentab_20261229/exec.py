import csv,json
cl={str(json.loads(l)['ticket']):json.loads(l) for l in open('data/operaciones_cerradas.jsonl',encoding='utf-8') if l.strip()}
with open('data/decisiones.csv',encoding='utf-8',errors='replace') as fh:
  for r in csv.DictReader(fh):
    if r['ts_utc']<'2026-12-22': continue
    tk=(r.get('ticket') or '').strip()
    if (r.get('ejecutada') or '').strip() in ('1','True','true') and tk:
      c=cl.get(tk.split('.')[0],{})
      print(r['ts_local'][5:16],r['simbolo'][:5],r['accion'][:6],(r['estrategia'] or '')[:6],r['agil_patron'][:8],r.get('agil_regimen','')[:10],r.get('agil_calidad','')[:5],'edad',r['senal_edad_min'][:4],'mov',r['senal_mov_atr'][:5],'H1',r['tend_h1'],'H4',r['tend_h4'],'D1',r['tend_d1'],'e',r['entrada'][:9],'sl',r['sl'][:9],'pnl',round(c.get('pnl_usd') or 0,1) if c else 'OPEN',c.get('cerrada_por',''))
