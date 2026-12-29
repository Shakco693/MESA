
import os, re, shutil

SRC = r"C:\Users\Shaken\AppData\Roaming\MetaQuotes\Terminal\BB16F565FAAA6B23A20C26C49416FF05\MQL5\Experts\NEXUS_BTC_V858"
DST = r"C:\Users\Shaken\AppData\Roaming\MetaQuotes\Terminal\BB16F565FAAA6B23A20C26C49416FF05\MQL5\Experts\NEXUS_US100"

os.makedirs(DST, exist_ok=True)

FILE_MAP = {
    "NEXUS_BTC_V858.mq5": "NEXUS_US100.mq5",
    "NEXUS_BTC_CMD.mqh": "NEXUS_US100_CMD.mqh",
    "NEXUS_BTC_CMD_CORE.mqh": "NEXUS_US100_CMD_CORE.mqh",
    "NEXUS_BTC_MANUAL.mqh": "NEXUS_US100_MANUAL.mqh",
    "NEXUS_BTC_MAP.mqh": "NEXUS_US100_MAP.mqh",
    "NEXUS_BTC_TG.mqh": "NEXUS_US100_TG.mqh",
    "NEXUS_BTC_UI.mqh": "NEXUS_US100_UI.mqh",
    "NEXUS_BTC_V840VIS.mqh": "NEXUS_US100_V840VIS.mqh",
}

def read_text(path):
    with open(path, "rb") as f:
        raw = f.read()
    # Try utf-8-sig first, fallback cp1252
    for enc in ("utf-8-sig", "utf-8", "cp1252"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("latin1"), "latin1"

def write_text(path, txt, enc="utf-8"):
    with open(path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(txt)

def common_isolate(txt):
    # Includes & guards
    for old_f, new_f in FILE_MAP.items():
        txt = txt.replace(old_f, new_f)
    txt = txt.replace("NEXUS_BTC_CMD_CORE", "NEXUS_US100_CMD_CORE")
    txt = txt.replace("NEXUS_BTC_MANUAL", "NEXUS_US100_MANUAL")
    txt = txt.replace("NEXUS_BTC_UI", "NEXUS_US100_UI")
    txt = txt.replace("NEXUS_BTC_V840VIS", "NEXUS_US100_V840VIS")

    # CSV / data files
    txt = txt.replace("NEXUS_BTC_perf_ui.csv", "NEXUS_US100_perf_ui.csv")
    txt = txt.replace("NEXUS_BTC_alerts.csv", "NEXUS_US100_alerts.csv")
    txt = txt.replace("NEXUS_BTC_signals.csv", "NEXUS_US100_signals.csv")
    txt = txt.replace("NEXUS_BTC_cmdlog.csv", "NEXUS_US100_cmdlog.csv")
    txt = txt.replace("NEXUS_BTC_research.txt", "NEXUS_US100_research.txt")
    txt = txt.replace("NEXUS_BTC_EXPERIMENTS.csv", "NEXUS_US100_EXPERIMENTS.csv")
    txt = txt.replace("NEXUS_UI_SHOT.txt", "NEXUS_US100_UI_SHOT.txt")

    # GlobalVariable prefixes
    txt = txt.replace("NB7LOCK_", "NEXUS_US100_LOCK_")
    txt = txt.replace("NB7ST_", "NEXUS_US100_ST_")
    txt = txt.replace('"NB7_%I64d_%s"', '"NEXUS_US100_%I64d_%s"')
    txt = txt.replace("NB8C_", "NEXUS_US100_C_")

    # Chart object prefixes
    txt = txt.replace('"NB8D_"', '"NX_US100_D_"')
    txt = txt.replace('"NB7D_"', '"NX_US100_D0_"')
    txt = txt.replace('"NB8A_"', '"NX_US100_A_"')
    txt = txt.replace('"NB8T_"', '"NX_US100_T_"')
    txt = txt.replace('"NB8M_"', '"NX_US100_M_"')
    txt = txt.replace('"NB9P_"', '"NX_US100_P_"')
    txt = txt.replace('"NB9C_"', '"NX_US100_C_"')
    txt = txt.replace('"NB9S_"', '"NX_US100_S_"')
    txt = txt.replace('"NB9K_"', '"NX_US100_K_"')
    txt = txt.replace('"NB9H_"', '"NX_US100_H_"')

    # Order comments
    txt = txt.replace('"NB7 S%d %s"', '"NXUS100 S%d %s"')
    txt = txt.replace('"NB7 S8 L"', '"NXUS100 S8 L"')
    txt = txt.replace('"NB7 S8 S"', '"NXUS100 S8 S"')
    txt = txt.replace('"NB7 S9 L"', '"NXUS100 S9 L"')
    txt = txt.replace('"NB7 S9 S"', '"NXUS100 S9 S"')
    txt = txt.replace('"NB8 MANUAL"', '"NXUS100 MANUAL"')

    # Branding
    txt = txt.replace("NEXUS BITCOIN V8", "NEXUS US100 V1")
    txt = txt.replace("NEXUS BTC", "NEXUS US100")
    txt = txt.replace("NEXUS_BTC", "NEXUS_US100")
    return txt

for src_name, dst_name in FILE_MAP.items():
    txt, enc = read_text(os.path.join(SRC, src_name))
    txt = common_isolate(txt)

    if dst_name == "NEXUS_US100.mq5":
        # Version & copyright
        txt = re.sub(r'#property version\s+"[^"]+"', '#property version   "1.00"', txt)
        txt = txt.replace('#define EA_VER   "v8.71-BTC"', '#define EA_VER   "v1.00-US100"')

        # Magic base: 2026122800
        txt = re.sub(
            r'input long\s+InpMagicBase\s*=\s*\d+;',
            'input long   InpMagicBase    = 2026122800;',
            txt
        )

        # H1 calibrated Nasdaq defaults: S1/S4/S6 BUY-only + TR 6/5/5
        txt = txt.replace(
            'input double InpVolExp       = 1.2;     // VolExp: ATR14/ATR100 >',
            'input double InpVolExp       = 1.2;     // VolExp: ATR14/ATR100 >\n'
            'input bool   InpH1BuyOnly    = true;    // v1.00-US100: S1/S4/S6 H1 solo-compras (validado XM 2016-2026: +161R vs -85R en ventas H1)'
        )
        txt = txt.replace(
            'input int S4_DON = 120; input double S4_SL = 1.5; input double S4_TR = 4.0; input int S4_MB = 0;',
            'input int S4_DON = 120; input double S4_SL = 1.5; input double S4_TR = 5.0; input int S4_MB = 0;'
        )
        txt = txt.replace(
            'input int S6_DON = 72; input double S6_SL = 1.5; input double S6_TR = 4.0;',
            'input int S6_DON = 72; input double S6_SL = 1.5; input double S6_TR = 5.0;'
        )

        # Apply InpH1BuyOnly in Signal(int s) for S1, S4, S6
        txt = txt.replace(
            'if(c<lo-pen && BearOK(c,sm,smp,atr) && vexp) return -1;',
            'if(!InpH1BuyOnly && c<lo-pen && BearOK(c,sm,smp,atr) && vexp) return -1;'
        )
        txt = txt.replace(
            'if(c<lo-pen && BearOK(c,sm,smp,atr)) return -1;',
            'if(!InpH1BuyOnly && c<lo-pen && BearOK(c,sm,smp,atr)) return -1;'
        )
        txt = txt.replace(
            'if(BearOK(c,sm,smp,atr) && nd>0){ g_s4Frac=nd/3.0; return -1; }',
            'if(!InpH1BuyOnly && BearOK(c,sm,smp,atr) && nd>0){ g_s4Frac=nd/3.0; return -1; }'
        )

        # Spread & Slippage calibrated for XM US100Cash (median live spread 2.60 index pts)
        txt = re.sub(
            r'input double InpMaxSpread\s*=\s*[0-9.]+;.*',
            'input double InpMaxSpread       = 8.0;   // Spread maximo para abrir (en puntos de indice US100Cash; XM normal = 2.2-2.9). 0 = off',
            txt
        )
        txt = re.sub(
            r'input double InpSlippageUsd\s*=\s*[0-9.]+;.*',
            'input double InpSlippageUsd     = 4.0;   // Desviacion maxima al ejecutar a mercado (puntos de indice US100Cash; 4.0 = 400 pts)',
            txt
        )

        # S8 calibrated Nasdaq Runner defaults + Session Filter (block Asian server hours 01:00..07:59)
        txt = re.sub(
            r'input double InpS8TrailATR\s*=\s*[0-9.]+;.*',
            'input double InpS8TrailATR         = 2.00;   // v1.00-US100: trailing M15 = 2.0 x ATR14 H1 (OOS PF 1.39, +25.1R, DD 8.9R)\n'
            'input bool   InpS8UseSessionFilter = true;   // v1.00-US100: filtrar sesion asiatica iliquida en US100Cash\n'
            'input int    InpS8BlockStartHour   = 1;      // Hora servidor inicio bloqueo asiatico (inclusive; 01:00..07:59 srv)\n'
            'input int    InpS8BlockEndHour     = 7;      // Hora servidor fin bloqueo asiatico (inclusive; opera Londres+NY 08:00..00:59)',
            txt
        )

        # Inject session check in ManageS8() right after daily count check
        sess_anchor = 'if(S8EntriesToday(day)>=InpS8MaxPerDay){ g_sigNote[8]="no abierta: S8 maximo diario"; return; }'
        sess_code = (
            sess_anchor + '\n'
            '   if(InpS8UseSessionFilter){\n'
            '      MqlDateTime dt; TimeToStruct(now,dt);\n'
            '      bool blk=(InpS8BlockStartHour<=InpS8BlockEndHour\n'
            '                ? (dt.hour>=InpS8BlockStartHour && dt.hour<=InpS8BlockEndHour)\n'
            '                : (dt.hour>=InpS8BlockStartHour || dt.hour<=InpS8BlockEndHour));\n'
            '      if(blk){ g_sigNote[8]=StringFormat("no abierta: sesion asiatica (%02dh srv)",dt.hour); return; }\n'
            '   }'
        )
        assert sess_anchor in txt, "sess_anchor not found in ManageS8"
        txt = txt.replace(sess_anchor, sess_code, 1)

        # Inject strict Symbol Guard at top of OnInit()
        oninit_anchor = 'int OnInit()\n{'
        if oninit_anchor not in txt:
            oninit_anchor = 'int OnInit()\r\n{'
        assert oninit_anchor in txt, "OnInit anchor not found"
        sym_guard = (
            oninit_anchor + '\n'
            '   //--- Symbol Guard: NEXUS_US100 solo opera simbolos Nasdaq (US100Cash, US100, NAS100, USTEC)\n'
            '   {\n'
            '      string symUp = _Symbol;\n'
            '      StringToUpper(symUp);\n'
            '      if(StringFind(symUp, "US100") < 0 && StringFind(symUp, "NAS100") < 0 && StringFind(symUp, "USTEC") < 0)\n'
            '      {\n'
            '         string msg = StringFormat("[INIT] ERROR: NEXUS_US100 esta calibrado exclusivamente para Nasdaq (US100Cash / NAS100 / USTEC). Simbolo actual: %s", _Symbol);\n'
            '         Print(msg);\n'
            '         Alert(msg);\n'
            '         return INIT_FAILED;\n'
            '      }\n'
            '   }\n'
        )
        txt = txt.replace(oninit_anchor, sym_guard, 1)

        # Log Nasdaq H1BuyOnly + S8 session filter in OnInit summary
        init_log_anchor = '(InpS8RunnerMode?MathMax(InpS8MaxClimaxATR,2.50):InpS8MaxClimaxATR));'
        assert init_log_anchor in txt, "init_log_anchor not found"
        txt = txt.replace(
            init_log_anchor,
            init_log_anchor + '\n'
            '   PrintFormat("[INIT] NEXUS_US100 %s | H1BuyOnly=%s (S4_TR=%.1f S6_TR=%.1f) | S8 SessionFilter=%s (bloqueo %02d-%02dh srv) | MagicBase=%I64d",\n'
            '               EA_VER,(InpH1BuyOnly?"ON":"OFF"),S4_TR,S6_TR,(InpS8UseSessionFilter?"ON":"OFF"),InpS8BlockStartHour,InpS8BlockEndHour,InpMagicBase);',
            1
        )

    elif dst_name == "NEXUS_US100_UI.mqh":
        txt = txt.replace('"v8.55"', '"v1.00"')

    elif dst_name == "NEXUS_US100_V840VIS.mqh":
        # Nasdaq cyan/blue accent instead of Bitcoin orange
        txt = txt.replace("C'247,147,26'", "C'56,189,248'")
        txt = txt.replace("C'46,30,10'", "C'12,34,54'")

    write_text(os.path.join(DST, dst_name), txt)
    print(f"Wrote {dst_name} ({len(txt)} chars)")

# Print manual protection inputs to confirm widened BE 1.5 / TrailStart 1.8 / TrailAtr 1.6
man_txt, _ = read_text(os.path.join(DST, "NEXUS_US100_MANUAL.mqh"))
for ln in man_txt.splitlines()[:45]:
    if "input " in ln:
        print("MANUAL:", ln.strip())
