"""Auditoria de la Mesa: comprueba de punta a punta que lo que se cree desplegado es lo que corre.

No mira el codigo: interroga al sistema vivo. Cada bloque imprime OK o *** y al final hay un veredicto.
"""
import datetime as dt
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))   # la raíz, no scripts/
sys.stdout.reconfigure(encoding="utf-8")
fallos, avisos = [], []


def ok(cond, et, det=""):
    (print(f"  OK  {et:52} {det}") if cond else
     (print(f"  *** {et:52} {det}"), fallos.append(et)))


def aviso(et, det=""):
    print(f"  !   {et:52} {det}"); avisos.append(et)


def titulo(t):
    print(f"\n{'='*78}\n{t}\n{'='*78}")


# ---------------------------------------------------------------- 1. proceso
titulo("1 · PROCESO Y CÓDIGO")
ps = subprocess.run(["powershell", "-NoProfile", "-Command",
                     "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
                     "Where-Object { $_.CommandLine -like '*mesa servicio*' } | "
                     "Select-Object -ExpandProperty ProcessId"], capture_output=True, text=True)
pids = [x for x in ps.stdout.split() if x.strip().isdigit()]
ok(len(pids) == 1, "una sola instancia del servicio", f"PID {pids or 'NINGUNO'}")
g = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True).stdout.strip()
ok(not g, "árbol de git limpio", g[:60] or "sin cambios sin confirmar")
t = subprocess.run([sys.executable, "-m", "pytest", "tests", "-q", "--no-header", "-x"],
                   capture_output=True, text=True)
linea = [l for l in t.stdout.splitlines() if "passed" in l or "failed" in l]
ok(t.returncode == 0, "todas las pruebas pasan", linea[-1][:60] if linea else "")

# ---------------------------------------------------------------- 2. errores
titulo("2 · ERRORES EN EL LOG DESDE EL ÚLTIMO ARRANQUE")
txt = open("logs/mesa.log", encoding="utf-8", errors="replace").read().splitlines()
ini = max((i for i, l in enumerate(txt) if "Límites de cantidad" in l), default=0)
post = txt[ini:]
errs = [l for l in post if "ERROR" in l or "Traceback" in l]
ok(not errs, f"sin errores en los {len(post)} renglones desde el arranque",
   f"{len(errs)} errores" if errs else "")
for e in errs[:3]:
    print(f"       {e[:100]}")
warns = [l for l in post if "WARNING" in l]
if warns:
    import collections
    c = collections.Counter(l.split("WARNING")[1][:52] for l in warns)
    print(f"  !   {len(warns)} avisos (no son fallos):")
    for k, n in c.most_common(4):
        print(f"       {n:>4} ×{k}")

# ---------------------------------------------------------------- 3. ciclo vivo
titulo("3 · ¿SE EVALÚAN LOS CUATRO INSTRUMENTOS?")
from mesa.config import load_settings
s = load_settings()
ciclos = [l for l in post if "INFO mesa.runner: Ciclo 2026" in l]
ult = ciclos[-12:]
vistos = {sym for sym in s.simbolos if any(f" {sym}:" in l for l in ult)}
ok(vistos == set(s.simbolos), "los cuatro aparecen en los últimos ciclos",
   f"faltan {set(s.simbolos)-vistos}" if vistos != set(s.simbolos) else ", ".join(sorted(vistos)))
if ciclos:
    print(f"       último ciclo: {ciclos[-1][:19]}")

# ---------------------------------------------------------------- 4. MT5
titulo("4 · CONEXIÓN Y CUENTA")
from mesa.mt5_client import MT5
mt = MT5(s); mt.conectar()
c = mt.cuenta()
ok(mt.es_demo(), "la cuenta es DEMO", f"{c.login}")
ok(c.balance > 0, "balance disponible", f"{c.balance:,.2f} · equity {c.equity:,.2f}")
ok(s.modo == "demo", "MODO=demo", s.modo)
ok(s.magic == 7700000, "magic de la Mesa", str(s.magic))

# ---------------------------------------------------------------- 5. despliegues
titulo("5 · DESPLIEGUES Y CANAL POR INSTRUMENTO")
from mesa import estrategia_don as don, estrategia_pa as pa
from mesa.runner import consenso_activo, consenso_despliegue, don_despliegue
d = don.despliegue()
dc = consenso_despliegue()
consenso_opera = any(consenso_activo(s, x) for x in s.simbolos)
ok(d["estado"] == "ACTIVA", "DON ACTIVA", f"riesgo {d['riesgo_pct']} %")
# DIA nació el 13-dic-2026 y la auditoría no la conocía: una familia desplegada que ninguna
# comprobación mira es exactamente lo que esta auditoría existe para impedir.
from mesa import estrategia_dia as _dia
dd_ = _dia.despliegue()
if dd_["estado"] in _dia.ESTADOS_OPERA:
    ok(True, f"DIA {dd_['estado']}", f"{dd_.get('simbolos')} · riesgo {dd_.get('riesgo_pct')} %")
    ev = (dd_.get("evidencia") or {}).get("BTCUSD") or {}
    ok(ev.get("t", 0) >= 2.0 and ev.get("percentil_azar", 0) >= 95,
       "DIA: t ≥ 2 y percentil ≥ 95", f"t {ev.get('t')} · percentil {ev.get('percentil_azar')} %")
    ok(not _dia.opera("GOLD"), "DIA no opera Oro (grado C: walk-forward 6 de 9)",
       "solo " + ", ".join(dd_.get("simbolos") or []))
else:
    ok(True, "DIA no opera", dd_["estado"])
esperado = {"BTCUSD": 200, "GOLD": 200, "US100Cash": 150, "ETHUSD": 150}
for sym, canal in esperado.items():
    real = don.params_desplegados(sym).donchian_n
    ev = d["evidencia"][sym]
    pct = ev["percentil_azar"]
    ok(real == canal, f"{sym}: canal {canal}", f"canal {real}")
    # un percentil sin fecha de medición es un número heredado: el 9-dic dos de ellos eran falsos
    ok("percentil_medido" in ev, f"{sym}: el percentil está fechado",
       (ev.get("percentil_medido") or {}).get("fecha", "SIN FECHAR"))
    if pct < 95:
        aviso(f"{sym}: percentil {pct} % por debajo del listón de 95", "ventaja probable, no inequívoca")
    else:
        ok(True, f"{sym}: percentil ≥95", f"{pct} %")
# PA y CONSENSO van cambiando de estado por decisión del usuario (ADR-0006/0011/0012). La auditoría
# NO fija cuál debe ser: informa del que hay y avisa si opera algo sin ventaja demostrada. Fijarlo
# hizo que esta comprobación se quedara obsoleta tres veces en dos días.
e_pa = pa.despliegue()["estado"]
if e_pa in pa.ESTADOS_OPERA:
    aviso("PA opera (grado D)", f"{e_pa} · PF 0,67 · t -12,53 sobre 5.221 ops · ADR-0011")
else:
    ok(True, "PA no opera", e_pa)
if consenso_opera:
    from mesa import consenso as _c
    aviso("CONSENSO opera (grado D)",
          f"{dc['estado']} · umbral {s.umbral_consenso('GOLD')} · SL {_c.SL_ATR}/TP {_c.TP_ATR} ATR · ADR-0012/0015")
else:
    ok(True, "CONSENSO no opera", dc["estado"])

# ---------------------------------------------------------------- 6. filtros
titulo("6 · FILTROS DE RIESGO")
from mesa.risk import Contexto, puede_operar
from mesa.runner import limites
lim = limites(s, None, "BTCUSD")
ok(lim.min_sl_spreads == 4.0, "SL mínimo 4 spreads", f"{lim.min_sl_spreads:g}")
ok(lim.max_cierres_ajenos == 6, "tope de cierres ajenos", f"{lim.max_cierres_ajenos}")   # ADR-0013
aj = mt.cierres_ajenos_hoy(dt.date.today())
ayer = mt.cierres_ajenos_hoy(dt.date.today() - dt.timedelta(days=1))
if len(aj) >= lim.max_cierres_ajenos:
    aviso("la guarda de cierres ajenos BLOQUEA hoy", f"{len(aj)} cierres")
else:
    ok(True, "la guarda no bloquea hoy", f"{len(aj)} cierres hoy · {len(ayer)} ayer")

# simulación: ¿pasaría una señal DON de cada instrumento?
print("\n  simulación de una señal DON por instrumento:")
for sym in s.simbolos:
    m = mt.para(sym); p = don.params_desplegados(sym)
    h1 = m.velas("H1", don.VELAS_H1)
    a = don.atr(h1, p.atr_n); d_sl = p.sl_atr * a; sp = m.spread_usd()
    ctx = Contexto(modo=s.modo, cuenta_demo=mt.es_demo(), pausado=False, confianza=100,
                   spread_usd=sp, posiciones_propias=0, ops_hoy=0, pnl_hoy=0.0,
                   balance_inicio_dia=c.balance, dist_sl=d_sl, cierres_ajenos_hoy=len(aj))
    pasa, mot = puede_operar(ctx, lim)
    print(f"    {'OK ' if pasa else '***'} {sym:10} SL {d_sl:>9,.2f} = {d_sl/sp:>5.1f} spreads · "
          f"{'pasa' if pasa else mot[:46]}")

# ---------------------------------------------------------------- 7. agentes
titulo("7 · LOS SEIS AGENTES CON DATOS REALES")
from mesa import consenso, news, sentiment, strategy
ahora = dt.datetime.now(dt.timezone.utc)
try:
    ev, cal_origen = news.calendario_cacheado(s.data_dir / "calendario.json", ahora)
    ok(len(ev) > 0, "calendario económico", f"{len(ev)} eventos · {cal_origen[:34]}")
except Exception as e:
    ok(False, "calendario económico", str(e)[:50]); ev = None
for sym in s.simbolos:
    m = mt.para(sym)
    h1, h4, d1 = m.velas("H1", 600), m.velas("H4", 400), m.velas("D1", 300)
    p = strategy.Params()
    r, gr = strategy.radar(h1, h4, d1, p), strategy.graficos(h1, p)
    n = news.analizar(s, ahora, sym, ev)
    se = sentiment.analizar(s, sym, m)
    vs = consenso.votos(r, gr, n.sesgo, se.fng, se.funding, sent=(se.voto, se.voto_razon),
                        regimen=s.usa_regimen(sym))
    act = sum(1 for v in vs if v.lado)
    sano = (r.precio == r.precio and r.atr > 0 and gr.dc_alto > 0 and len(n.fuentes_ok) > 0)
    ok(sano, f"{sym}: radar+gráficos+noticias con datos",
       f"{len(n.fuentes_ok)}/{len(n.fuentes_ok)+len(n.fuentes_mal)} fuentes · "
       f"{act}/{len(vs)} agentes votan")
    if n.fuentes_mal:
        aviso(f"{sym}: fuentes RSS caídas", ", ".join(n.fuentes_mal))

# ---------------------------------------------------------------- 8. remedir
titulo("8 · REMEDIR EL PERCENTIL (no leerlo)")
print("  Una auditoría que lee un valor almacenado no audita nada: el 9-dic BTCUSD y GOLD llevaban")
print("  guardado un 100 % heredado y lo real era 95,8 y 91,9. Esto vuelve a medir de verdad.")
if "--rapido" in sys.argv:
    print("  (omitido por --rapido)")
else:
    import numpy as np
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "research" / "montecarlo"))
    from base import BROKER, MOTOR, carga, media_r_lote, met, operaciones   # noqa: E402
    print(f"  motor: {'Rust (motor/)' if MOTOR else 'Python — el binario no está compilado'}")
    rng = np.random.default_rng(11)
    for sy, b in BROKER.items():
        nc = don.params_desplegados(b).donchian_n
        dd = carga(sy)
        # El régimen tiene que ser el que está DESPLEGADO. Oro lo mide en días desde el 14-dic;
        # remedir con la EMA200 de H1 compararía el percentil guardado contra otra estrategia y
        # el aviso pasaría desapercibido mientras la diferencia cupiera en la tolerancia de ±5.
        pd_ = don.params_desplegados(b)
        if pd_.regimen_dias:
            import pandas as _pd
            d1_ = dd[["open", "high", "low", "close"]].resample("1D").agg(
                {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
            md_ = d1_.close.ewm(span=pd_.regimen_dias, adjust=False).mean()
            arr_ = (d1_.close > md_).astype(int).shift(1)
            dias_ = _pd.Series(dd.index.normalize(), index=dd.index)
            reg = (arr_.reindex(dias_.to_numpy()).fillna(0).to_numpy() > 0)
        else:
            reg = (dd.close > dd.ema200).to_numpy()
        lad = ((dd.close > dd.high.rolling(nc).max().shift()) & reg).to_numpy().astype(int)
        o = operaciones(dd, lad); m = met(list(o.r))
        pool = np.flatnonzero(reg)
        # El sorteo sigue siendo de numpy y en este mismo orden: así un percentil medido hoy es
        # comparable con los de antes del motor de Rust. Lo único que cambia es quién simula.
        entradas = [rng.choice(pool, size=min(len(o), len(pool)), replace=False) for _ in range(200)]
        az = np.array(media_r_lote(dd, entradas))
        real = 100.0 * (m["r"] > az).mean()
        guardado = d["evidencia"][b]["percentil_azar"]
        cerca = abs(real - guardado) <= 5
        ok(cerca, f"{b}: lo guardado coincide con lo medido",
           f"guardado {guardado} % · medido {real:.1f} % (canal {nc}, "
           f"régimen {'EMA' + str(pd_.regimen_dias) + 'd' if pd_.regimen_dias else 'EMA200 H1'})")

# ---------------------------------------------------------------- veredicto
titulo("VEREDICTO")
print(f"  fallos: {len(fallos)}   ·   avisos: {len(avisos)}")
for f in fallos:
    print(f"    *** {f}")
for a in avisos:
    print(f"    !   {a}")
print(f"\n  {'TODO FUNCIONANDO' if not fallos else 'HAY FALLOS QUE REVISAR'}")
