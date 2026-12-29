
import pickle,numpy as np,pandas as pd,json
RISK_USD=81495.50*0.0025
SPLIT=pd.Timestamp('2025-05-26')
def met(r,days):
    r=np.asarray(r,float); u=r*RISK_USD
    gp=u[u>0].sum(); gl=-u[u<0].sum(); eq=np.r_[0,np.cumsum(u)]
    d=pd.Series(u).groupby(np.asarray(days)).sum() if len(u) else pd.Series(dtype=float)
    span=max(1,(pd.Timestamp(max(days))-pd.Timestamp(min(days))).days+1) if len(u) else 1
    return dict(n=len(u),usd=round(u.sum()),pf=round(gp/gl,2) if gl else 99,gol=int((u>100).sum()),
        dpos=int((d>0).sum()),dact=int(len(d)),tpd=round(len(u)/span,2),dd=round(float(np.max(np.maximum.accumulate(eq)-eq))))
out={}
# ---- GOLD H1R426 standalone 2023-01..2026-12-29 (lab gold_protection, v4.29 rules, risk-based lots)
S=pickle.load(open('/workspace/gold_protection_20261229/trades.pkl','rb'))
rows=[]
for per in ['IS','OOS']:
    t,_=S[('both | Actual v4.29',per)] if ('both | Actual v4.29',per) in S else (None,None)
    rows.append(t.assign(per=per))
G=pd.concat(rows); G['time']=pd.to_datetime(G.time)-pd.Timedelta(hours=8); G['exit']=pd.to_datetime(G.exit)-pd.Timedelta(hours=8)
for s,nm in [(0,'GOLD_H1R426'),(1,'GOLD_TENDENCIA')]:
    g=G[G.s==s]
    for per in ['IS','OOS']:
        x=g[g.per==per]; out[(nm,per,'solo')]=met(x.r,x.exit.dt.floor('D'))
# ---- EA sims (ea_audit_lab) + MESA sims (mesa_blocks), times UTC
E=pickle.load(open('/workspace/aprender_ganadoras/ea_trades.pkl','rb'))
M=pickle.load(open('/workspace/aprender_ganadoras/mesa_trades.pkl','rb'))
def combine(mesa,copy):
    ev=[(r.entry,r.exit,r.side,r.R,'M') for r in mesa.itertuples()]+[(r.entry_utc,r.exit_utc,int(r.dir),r.r,'C') for r in copy.itertuples()]
    ev.sort(key=lambda z:z[0]); busy=None; kept=[]; blockedC=0; blockedM=0
    for e in ev:
        if busy is not None and e[0]<busy: 
            if e[4]=='C': blockedC+=1
            else: blockedM+=1
            continue
        kept.append(e); busy=e[1]
    return kept,blockedC,blockedM
for sym,slot,nm in [('GOLD','H1runner','GOLD_H1R426'),('BTCUSD','S8_M15don','BTC_S8')]:
    c=E[sym]; c=c[c.slot==slot].copy(); m=M[sym].copy()
    lo=max(c.entry_utc.min(),m.entry.min()); hi=min(c.entry_utc.max(),m.entry.max())
    c=c[(c.entry_utc>=lo)&(c.entry_utc<=hi)]; m=m[(m.entry>=lo)&(m.entry<=hi)]
    # overlap with MESA's own existing trades (same dir open at copy entry or entering within 2h)
    ov=[((m.side==d)&(m.entry<=e+pd.Timedelta(hours=2))&(m.exit>e-pd.Timedelta(hours=0))).any() for e,d in zip(c.entry_utc,c.dir)]
    c['mesa_ov']=ov
    for per,(a,b) in {'IS':(lo,SPLIT),'OOS':(SPLIT,hi+pd.Timedelta(days=1))}.items():
        cc=c[(c.entry_utc>=a)&(c.entry_utc<b)]; mm=m[(m.entry>=a)&(m.entry<b)]
        if nm=='BTC_S8': out[(nm,per,'solo')]=met(cc.r,(cc.exit_utc-pd.Timedelta(hours=6)).dt.floor('D'))
        out[(nm,per,'solo_ventana')]=met(cc.r,(cc.exit_utc-pd.Timedelta(hours=6)).dt.floor('D'))
        out[(nm,per,'MESA_actual')]=met(mm.R,(mm.exit-pd.Timedelta(hours=6)).dt.floor('D'))
        k,bc,bm=combine(mm,cc)
        out[(nm,per,'MESA+copia')]=met([z[3] for z in k],[(z[1]-pd.Timedelta(hours=6)).floor('D') for z in k])
        out[(nm,per,'MESA+copia')]['copia_bloq']=bc; out[(nm,per,'MESA+copia')]['mesa_bloq']=bm
        out[(nm,per,'overlap')]=dict(copias=len(cc),ya_en_mesa=int(cc.mesa_ov.sum()),pct=round(100*cc.mesa_ov.mean()) if len(cc) else 0,
           ventana=f"{a.date() if hasattr(a,'date') else a}->{(b.date() if hasattr(b,'date') else b)}")
for k,v in out.items(): print(' | '.join(k),v)
