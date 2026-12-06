"""Genera QUANT_MASTER_BACKTEST.html desde research/ilms/resultados.json (datos reales del simulador; nada inventado).
Uso: python -m research.ilms.informe"""
from __future__ import annotations

import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RES = json.loads((Path(__file__).resolve().parent / "resultados.json").read_text(encoding="utf-8"))

W, H, PL, PR, PT, PB = 520, 220, 44, 12, 14, 26
SERIE, TXT, MUTED, GRID, SURF = "#2a6fdb", "#1d2433", "#5b6475", "#e3e6ec", "#ffffff"
ESTADO = {"APRUEBA": ("#1f8f4e", "✔"), "RECHAZADA": ("#c0392b", "✖"), "INSUFFICIENT_SAMPLE": ("#b7791f", "⚠")}


def curva_svg(e: dict) -> str:
    pts = e["curva"]
    if not pts:
        return "<p>Sin operaciones.</p>"
    ys = [0.0] + [p[1] for p in pts]
    lo, hi = min(ys + [0]), max(ys + [0])
    pad = max(1.0, (hi - lo) * 0.1)
    lo, hi = lo - pad, hi + pad
    n = len(ys) - 1
    X = lambda i: PL + (W - PL - PR) * i / max(n, 1)
    Y = lambda v: PT + (H - PT - PB) * (hi - v) / (hi - lo)
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="R acumulado {e["simbolo"]}">']
    # bloques walk-forward (por fecha de la operación)
    fechas = [p[0] for p in pts]
    for corte, nombre in ((e["corte_60"], "VALID"), (e["corte_80"], "TEST")):
        i = sum(1 for f in fechas if f < corte)
        out.append(f'<line x1="{X(i):.1f}" x2="{X(i):.1f}" y1="{PT}" y2="{H - PB}" stroke="{MUTED}" stroke-dasharray="3 3"/>'
                   f'<text x="{X(i) + 3:.1f}" y="{PT + 10}" font-size="10" fill="{MUTED}">{nombre} →</text>')
    out.append(f'<text x="{PL + 3}" y="{PT + 10}" font-size="10" fill="{MUTED}">TRAIN</text>')
    for v in sorted({round(lo), 0, round(hi)}):
        out.append(f'<line x1="{PL}" x2="{W - PR}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{GRID}"/>'
                   f'<text x="{PL - 6}" y="{Y(v) + 3:.1f}" font-size="10" fill="{MUTED}" text-anchor="end">{v:+d} R</text>')
    d = " ".join(f"{'M' if i == 0 else 'L'}{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(ys))
    out.append(f'<path d="{d}" fill="none" stroke="{SERIE}" stroke-width="2" stroke-linejoin="round"/>')
    for i, (f, v) in enumerate(pts, start=1):     # objetivo de hover más grande que la marca
        out.append(f'<circle cx="{X(i):.1f}" cy="{Y(v):.1f}" r="7" fill="transparent"><title>op {i} · {html.escape(f[:16])}'
                   f' · acumulado {v:+.2f} R</title></circle>')
    out.append(f'<text x="{(PL + W - PR) / 2}" y="{H - 6}" font-size="10" fill="{MUTED}" text-anchor="middle">'
               f'operaciones en orden temporal ({n})</text></svg>')
    return "".join(out)


def fila(nombre, m):
    return (f"<tr><td>{nombre}</td><td>{m['n']}</td><td>{m['pf']}</td><td>{m['r_medio']:+.3f}</td><td>{m['t']}</td>"
            f"<td>{m['dd_r']}</td><td>{m['win']}%</td><td>{m['total_r']:+.1f}</td></tr>")


def main() -> int:
    tarjetas = []
    for sym, e in RES.items():
        col, ico = ESTADO[e["veredicto"]]
        filas = "".join(fila(b, m) for b, m in e["metricas"].items()) + fila("A+ (score ≥ 90)", e["A_mas"])
        crit = "".join(f"<li>{'✔' if v else '✖'} {html.escape(k)}</li>" for k, v in e["criterios"].items())
        tarjetas.append(f"""
<section class="card"><h2>{sym} <span class="badge" style="border-color:{col};color:{col}">{ico} {e['veredicto']}</span></h2>
<p class="sub">M15 {e['desde'][:10]} → {e['hasta'][:10]} · corte 60 % {e['corte_60'][:10]} · corte 80 % {e['corte_80'][:10]}</p>
<h3>R acumulado (score ≥ 80)</h3>{curva_svg(e)}
<table><thead><tr><th>Bloque</th><th>n</th><th>PF</th><th>R medio</th><th>t</th><th>Caída R</th><th>Aciertos</th><th>R total</th></tr></thead>
<tbody>{filas}</tbody></table>
<p class="sub">Largos {e['largos']['total_r']:+.1f} R · cortos {e['cortos']['total_r']:+.1f} R · vecindad PF {e['vecindad_pf']} · costes ×1,5 PF {e['pf_costes_x1.5']}</p>
<ul class="crit">{crit}</ul></section>""")
    doc = f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><title>QUANT MASTER — Backtest ILMS-PA</title>
<style>
body{{font:14px/1.45 system-ui,Segoe UI,sans-serif;color:{TXT};background:#f5f6f8;margin:0;padding:24px}}
h1{{font-size:20px;margin:0 0 4px}} .sub{{color:{MUTED};font-size:12px;margin:4px 0}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(540px,1fr));gap:16px;margin-top:16px}}
.card{{background:{SURF};border:1px solid {GRID};border-radius:10px;padding:14px 16px}}
h2{{font-size:16px;margin:0}} h3{{font-size:12px;color:{MUTED};margin:10px 0 2px;font-weight:600}}
.badge{{font-size:11px;border:1px solid;border-radius:6px;padding:2px 6px;margin-left:6px}}
table{{border-collapse:collapse;width:100%;font-size:12px;margin-top:8px;font-variant-numeric:tabular-nums}}
th,td{{text-align:right;padding:3px 6px;border-bottom:1px solid {GRID}}} th:first-child,td:first-child{{text-align:left}}
.crit{{font-size:12px;columns:2;margin:6px 0 0;padding-left:16px}} .aviso{{background:#fff8e6;border:1px solid #f0d48a;border-radius:8px;padding:10px 12px;margin-top:12px}}
</style></head><body>
<h1>QUANT MASTER — Backtest ILMS-PA (walk-forward 60/20/20, M15)</h1>
<p class="sub">Simulación con costes reales de XM (spread, deslizamiento, swap) sobre velas históricas del terminal. <b>Son resultados
SIMULADOS, no operaciones de la cuenta DEMO.</b> Protocolo pre-registrado: research/ilms/PROTOCOLO.md.</p>
<div class="aviso"><b>Conclusión:</b> ningún activo alcanza la muestra mínima de 200 operaciones (INSUFFICIENT_SAMPLE) y, con la muestra
disponible, el resultado es negativo en GOLD, US100Cash y BTCUSD; EURUSD es levemente positivo pero falla TEST, vecindad y costes.
El histórico M15 del broker empieza en 2022 (BTC 2024): aunque se usara completo, no llegaría a 200 setups por activo.
ILMS-PA queda en SOLO ANALIZA; no se despliega.</div>
<div class="grid">{''.join(tarjetas)}</div></body></html>"""
    (ROOT / "QUANT_MASTER_BACKTEST.html").write_text(doc, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
