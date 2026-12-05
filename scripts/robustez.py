"""Control de robustez (informativo, NO para elegir): variante elegida año a año desde 2019, spread 40."""
import json, sys
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from mesa.backtest import run
from scripts.backtest import VARIANTES, sub

nombre = sys.argv[1] if len(sys.argv) > 1 else "E_cruceH4_sl1.5_tp3"
df = pd.read_csv(ROOT / "data" / "btcusd_h1_largo.csv", index_col=0, parse_dates=True)
res = run(df, VARIANTES[nombre], spread=40.0)
out = {"TOTAL": res.metricas()}
for y in sorted(set(t.t_entrada.year for t in res.trades)):
    out[str(y)] = sub(res, pd.Timestamp(f"{y}-01-01"), pd.Timestamp(f"{y+1}-01-01")).metricas()
for k, v in out.items():
    print(k, v)
(ROOT / "data" / f"robustez_{nombre}.json").write_text(json.dumps(out, indent=2))
