"""F2 en BTCUSD con las funciones de producción (mesa/estrategia_f2.py), gestión una vez al día."""
from comun import *
from mesa import estrategia_f2 as f2
from research.oro.sim import atr, ema, remuestrear
for s in ("BTCUSD",):
    d = lab.carga(s); h = d.set_index("srv")[["open", "high", "low", "close"]]; g = remuestrear(h, "1D"); c = g.close
    reg = np.sign(ema(c, f2.RAPIDA) - ema(c, f2.LENTA)); at = atr(g, f2.ATR_N); hh, ll = g.high.rolling(20).max().shift(), g.low.rolling(20).min().shift()
    x = np.where(reg == 0, 0, np.where(reg != reg.shift(), reg, np.where((reg > 0) & (c > hh), 1, np.where((reg < 0) & (c < ll), -1, 0))))
    dias = pd.DataFrame(dict(reg=reg, at=at, x=x, hi=g.high, lo=g.low)); dia = d.srv.dt.normalize().to_numpy(); o, hi, lo, cl, sp, noc = [d[k].to_numpy(float) for k in ("open", "high", "low", "close", "sp", "noches")]
    j_ = dias.index.searchsorted(pd.DatetimeIndex(dia)) - 1; ops = []; i = 24 * 260
    while i < len(d) - 1:
        if dia[i] == dia[i - 1] or dias.x.iloc[j_[i]] == 0: i += 1; continue
        l, a, e = int(dias.x.iloc[j_[i]]), float(dias["at"].iloc[j_[i]]), o[i]; R = f2.SL_ATR * a; st = e - l * R; tp = e + l * f2.TP_ATR * a; ext = e; px = None; k = i
        while k < len(d):
            if k > i and dia[k] != dia[k - 1]:
                q = dias.iloc[j_[k]]
                if q.reg != l: px = o[k]; break
                ext = max(ext, q.hi) if l > 0 else min(ext, q.lo); ns = ext - l * f2.SL_ATR * q["at"]; st = max(st, ns) if l > 0 else min(st, ns)
            if l * (o[k] - st) <= 0: px = o[k]; break
            if (lo[k] <= st if l > 0 else hi[k] >= st): px = st; break
            if (hi[k] >= tp if l > 0 else lo[k] <= tp): px = tp; break
            k += 1
        if px is None: k = len(d) - 1; px = cl[k]
        ops.append((d.srv[i], d.srv[k], l, (l * (px - e) - sp[i] - (lab.SW[s][0] if l > 0 else lab.SW[s][1]) * e * (noc[k] - noc[i])) / R)); i = max(k, i) + 1
    t = pd.DataFrame(ops, columns=["ent", "sal", "la", "r"]); print("F2", s, linea(t[t.ent >= DESDE])); print("   toda la historia", linea(t))
