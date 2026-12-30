"""Tres comprobaciones: indicadores de la Mesa frente a gs-quant, quién mira el futuro, y la regla con el código de producción y lotes reales."""
import json
from comun import *
sys.path.insert(0, str(AQUI.parents[1]))
from mesa import indicators as mi, volatilidad as mv
from mesa.risk import lotes
rng = np.random.default_rng(5); dd, P = carga(); D = {s: diario(d) for s, d in dd.items()}; x = D["GOLD"]
print("CONTRASTE, diferencia máxima en oro diario")
dif = lambda a, b: f"{np.nanmax(np.abs((a - b).to_numpy()[300:])):.2e}"
print("  EMA20 ", dif(mi.ema(x, 20), gs.exponential_moving_average(x, 1 - 2 / 21)))
lo, _, up = mi.bollinger(x); b = gs.bollinger_bands(x, Window(20, 20), 2)
print("  Bollinger", dif(up, b.iloc[:, 1]), "| con la misma desviación (poblacional → muestral):", dif((up - x.rolling(20).mean()) * (20 / 19) ** .5, b.iloc[:, 1] - x.rolling(20).mean()))
print("¿MIRA EL FUTURO? valor en t con y sin lo posterior")
corte = len(x) - 400
from gs_quant.timeseries import SeasonalModel, Frequency
for nom, f in dict(exponential_volatility=lambda q: gs.exponential_volatility(q, .94), relative_strength_index=lambda q: gs.relative_strength_index(q, 14), macd=lambda q: gs.macd(q, 12, 26, 9), bollinger=lambda q: gs.bollinger_bands(q, Window(20, 20), 2).iloc[:, 1],
                   max_drawdown=lambda q: gs.max_drawdown(q, Window(90, 0)), trend=lambda q: gs.trend(q, freq=Frequency.MONTH), seasonally_adjusted=lambda q: gs.seasonally_adjusted(q, freq=Frequency.MONTH), smooth_spikes=lambda q: gs.smooth_spikes(q, .02)).items():
    try:
        a, c = f(x).reindex(x.index[corte - 60:corte]), f(x.iloc[:corte]).reindex(x.index[corte - 60:corte]); m = (np.abs(a - c) > 1e-6 * np.abs(a).max()) | (a.isna() != c.isna()); print(f"  {nom:24} {'SÍ, cambian ' + str(int(m.sum())) + ' de los últimos 60 valores' if m.any() else 'no'}")
    except Exception as e: print(f"  {nom:24} error {type(e).__name__}: {str(e)[:90]}")
base = pd.concat([p.corre().assign(dsl=lambda o: 0.) for p in P.values()]).sort_values(["ent", "fam", "sym"]).reset_index(drop=True)
prod, ref = np.ones(len(base)), np.ones(len(base))
for s, q in D.items():
    k = np.flatnonzero(base.sym == s); v = gs.exponential_volatility(q, .94); g = ayer((v.rolling(252, min_periods=126).median() / v).clip(.5, 1.), base.ent[k]); ref[k] = np.where(np.isnan(g), 1., g)
    j = q.index.searchsorted(pd.DatetimeIndex(base.ent[k]).normalize()); prod[k] = [mv.peso(q.iloc[max(0, i - mv.VELAS_D1):i]) for i in j]
print(f"PRODUCCIÓN frente a gs-quant en {len(base)} operaciones: diferencia máxima {np.abs(prod-ref).max():.4f}, distintas en más de 0,01: {(np.abs(prod-ref)>.01).sum()}")
grupos = [np.flatnonzero((base.fam == f) & (base.sym == s)) for f, s in P]; o = mide(base.r * prod, base.sal); r0 = mide(base.r, base.sal); z = []
for _ in range(1000):
    v = prod.copy()
    for k in grupos: v[k] = np.roll(prod[k], rng.integers(1, len(k)))
    z.append(mide(base.r * v, base.sal)[:2])
z = np.array(z); print(f"SOLO RECORTAR, código de producción: Sharpe {r0[0]:.2f} → {o[0]:.2f} (percentil {100*(z[:,0]<o[0]).mean():.1f}), R/caída {r0[1]:.1f} → {o[1]:.1f} (percentil {100*(z[:,1]<o[1]).mean():.1f}), R {r0[2]:.0f} → {o[2]:.0f}, caída {r0[3]:.1f} → {o[3]:.1f}, riesgo medio {prod.mean():.2f}, recorta el {np.mean(prod<.999):.0%}")
# lotes de verdad: el broker redondea, y con poca cuenta el lote mínimo se come el recorte
sp = json.load(open(AQUI.parents[1] / "data/specs_instrumentos.json")); mult = dict(DON=1.5, ORB=1.5, MOM=2.2); vmin = dict(BTCUSD=.01, ETHUSD=.1, GOLD=.01, US100Cash=.1)
for bal in (10_000, 50_000, 88_000):
    U0 = np.zeros(len(base)); U1 = U0.copy()
    for (f, s), k in zip(P, grupos):
        d = dd[s]; a = d.atr.to_numpy()[d.srv.searchsorted(base.ent[k]) - 1] * mult[f] * sp[s]["mid"] / d.close.to_numpy()[d.srv.searchsorted(base.ent[k]) - 1]
        for i, ds in zip(k, a):
            tv, ts = sp[s]["trade_tick_value"], sp[s]["trade_tick_size"]
            def tam(w):
                v = lotes(bal, .10 * w, ds, tv, ts, vmin[s], vmin[s] if s != "ETHUSD" else .01, 1e9)
                if v <= 0 and vmin[s] * ds / ts * tv <= bal * .0025: v = vmin[s]
                return v * ds / ts * tv / bal * 1000                      # en unidades de 0,10 %
            U0[i], U1[i] = tam(1.), tam(prod[i])
    a, c = mide(base.r * U0, base.sal), mide(base.r * U1, base.sal); print(f"  cuenta {bal:6}: Sharpe {a[0]:.2f} → {c[0]:.2f} | caída {a[3]:.1f} → {c[3]:.1f} | cambia el lote en el {np.mean(np.abs(U0-U1)>1e-9):.0%}")
don = base[base.fam == "DON"]; print("DON junta, H1 real:", lab.met(don.r.to_numpy()))
