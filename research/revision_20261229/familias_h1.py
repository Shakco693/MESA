from banco import *
s=sys.argv[1]; d=carga(s); n=len(d); print("##",s,d.srv.iloc[0].date(),d.srv.iloc[-1].date(),"piso spread bps",round((d.sp/d.close).iloc[-1]*1e4,2))
F={"BTCUSD":["DON","MOM","SQZ"],"GOLD":["DON","MOM","ORB"],"US100Cash":["DON"]}[s]; rng=np.random.default_rng(7); rec=int((d.srv<"2021-01-01").sum())
for f in F:
    for et,ks,kw in(("sin swap",1,0),("NETO",1,1),("spread x1.5",1.5,1)):
        sl,ss,rl,rs,T=prepara(d,s,f,ks,kw); r,e,la=corre(sl,ss,T,400,n); x=r[e>=rec]
        print(f"{f:4}{et:12} todo {met(r)} | 2021+ {met(x)}")
        if et=="NETO":
            for q,de in(("todo",400),("2021+",rec)):
                k=e>=de; az=azar(rl,rs,T,int((la[k]>0).sum()),int((la[k]<0).sum()),1000,rng,de,n); print(f"     azar {q}: media {az.mean():+.3f} percentil {(az<r[k].mean()).mean()*100:.1f}")
            y=d.srv.dt.year.to_numpy()[e]; print("     por año",{int(a):round(float(r[y==a].sum()),1) for a in np.unique(y) if a>=2014})
            if (la<0).any(): print("     compras",met(r[la>0]),"| ventas",met(r[la<0]),"| ventas 2021+",met(r[(la<0)&(e>=rec)]))
