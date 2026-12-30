"""LH con el M1 que da XM (unos 3,5 meses). MESA_M1=<carpeta con SIMBOLO_M1.parquet>. ¿Puede abrir? ¿Y ganaría?"""
import os, multiprocessing as mp
from comun import *
from mesa import estrategia_lh as lh
from mesa.strategy import Propuesta, esceptico
P = lh.params_desplegados()
def una(a):
    """`ya` = minutos tras ABRIR la vela H4 de contexto desde los que se mira. En vivo son 240: hay que esperar a que cierre."""
    s, h4, m1, t, ya = a
    k = h4.index.get_loc(t); H = h4.iloc[max(0, k - 5):k + 1]
    if lh.contexto_h4(H, P)[0] == 0: return None
    fin = t + pd.Timedelta(hours=8); post = m1[(m1.index >= t) & (m1.index < fin)]
    for T in pd.date_range(t + pd.Timedelta(minutes=ya), fin, freq="1min", inclusive="left"):
        g, _ = lh.evaluar(H, post[post.index < T], P, set())
        if g: return s, T, g.lado, g.entrada, g.stop
    return None
if __name__ == "__main__":
    for s in ("GOLD", "US100Cash"):
        x = pd.read_parquet(f"{os.environ['MESA_M1']}/{s}_M1.parquet"); m1 = x[["open", "high", "low", "close"]]; sp = x.spread * .01; h4 = m1.resample("4h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
        f = lambda ya: [(s, h4, m1[(m1.index >= t) & (m1.index < t + pd.Timedelta(hours=8))], t, ya) for t in h4.index[5:-2]]
        with mp.get_context("fork").Pool(6) as p: G, F = ([g for g in p.map(una, f(ya), chunksize=8) if g] for ya in (240, 10)); G, F = list(G), list(F)
        print(f"  LH {s:10} desde {m1.index[0]:%Y-%m-%d}: señales como en vivo {len(G)}; usando el cierre de la vela H4 ANTES de que ocurra {sum(T < t0 for t0, T in [(x[1].floor('4h') + pd.Timedelta(hours=4), x[1]) for x in F])} de {len(F)}", flush=True)
        G = F                                                 # lo que sigue mide esas señales, imposibles en vivo
        for tp in (1., 1.5):
            r = []; pasa = 0
            for _, T, l, e, st in G:
                v = m1[(m1.index >= T) & (m1.index < T + pd.Timedelta(hours=P.max_horas))]
                if not len(v): continue
                e = float(v.open.iloc[0]); R = l * (e - st); c = float(sp.asof(T))
                if R <= 0: continue
                pr = esceptico(Propuesta("COMPRA" if l > 0 else "VENTA", e, st, e + l * tp * R), c, 1e9, 1.5); pasa += pr.accion != "ESPERAR"; z = l * (float(v.close.iloc[-1]) - e) / R
                for h, lo in zip(v.high, v.low):
                    if (lo <= st if l > 0 else h >= st): z = -1.; break
                    if (h >= e + tp * R if l > 0 else lo <= e - tp * R): z = tp; break
                r.append(z - c / R)
            r = np.array(r); print(f"  LH {s:10} objetivo {tp} R: n {len(r)} acierto {100*np.mean(r>0):.0f}% R {r.sum():+.1f} t {r.mean()/r.std(ddof=1)*len(r)**.5:+.2f} | pasan el mínimo de 1,5: {pasa} de {len(r)}", flush=True)
    # ¿y si se corrige? Mismo detector sobre las 4 h que siguen al cierre de la vela de contexto, sin futuro
    def limpio(a):
        s, h4, m1, t, _ = a; H = h4.iloc[max(0, h4.index.get_loc(t) - 5):h4.index.get_loc(t) + 1]
        if lh.contexto_h4(H, P)[0] == 0: return None
        ini = t + pd.Timedelta(hours=4); post = m1[m1.index >= ini]; H2 = H.copy(); H2.index = list(H.index[:-1]) + [ini]
        for T in pd.date_range(ini + pd.Timedelta(minutes=10), ini + pd.Timedelta(hours=4), freq="1min", inclusive="left"):
            g, _ = lh.evaluar(H2, post[post.index < T], P, set())
            if g: return s, T, g.lado, g.entrada, g.stop
        return None
    for s in ("GOLD", "US100Cash"):
        x = pd.read_parquet(f"{os.environ['MESA_M1']}/{s}_M1.parquet"); m1 = x[["open", "high", "low", "close"]]; sp = x.spread * .01; h4 = m1.resample("4h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna(); globals()["_limpio"] = limpio; r = []
        for a in [(s, h4, m1[(m1.index >= t) & (m1.index < t + pd.Timedelta(hours=8))], t, 0) for t in h4.index[5:-2]]:
            g = limpio(a)
            if not g: continue
            _, T, l, e, st = g; v = m1[(m1.index >= T) & (m1.index < T + pd.Timedelta(hours=P.max_horas))]
            if not len(v): continue
            e = float(v.open.iloc[0]); R = l * (e - st); z = None
            if R <= 0: continue
            for h, lo in zip(v.high, v.low):
                if (lo <= st if l > 0 else h >= st): z = -1.; break
                if (h >= e + 2 * R if l > 0 else lo <= e - 2 * R): z = 2.; break
            r.append((z if z is not None else l * (float(v.close.iloc[-1]) - e) / R) - float(sp.asof(T)) / R)
        r = np.array(r); print(f"  LH {s:10} CORREGIDA, objetivo 2 R: n {len(r)} acierto {100*np.mean(r>0):.0f}% R {r.sum():+.1f} t {r.mean()/r.std(ddof=1)*len(r)**.5:+.2f}", flush=True)
