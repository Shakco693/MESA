"""Excepciones de AGIL y de riesgo validadas con historial XM; las protecciones siguen activas."""
import base64
import json
import zlib
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from mesa import estrategia_agil as agil
from mesa import runner
from mesa.config import Settings
from mesa.risk import Contexto, puede_operar, verificar_conflicto_cuenta

# Velas cerradas del historial XM M15/H1.
_DATOS = json.loads(zlib.decompress(base64.b64decode(
    "eNrtfUuvLbuN3l9pnGmuN/R+3GkSIPNOjxqG4SBGu4FuxPCNB0Gj/3v0kVStVfzknLv38SRJ+QJetetIFEWRFMWH6t++/eWX3/35L3/69vO/ff"
    "vlf/3rt5+//cPfxxD+4+9/+eO3n779a6zffv7Hf/yWQmq/iek3Yf5dij/H+nMI/yGE9f/ffkpt5PaRy3qYYX6MiTchfJQhD+Nj9t/+5CHkcIew"
    "mo36U+ohZgVV4vxoDTD7+CiTIZQ7DnOkj5QBYQ0dk2A1P6YgM9ZD8RDyz+GOw5zzozRASO2jZ7xJC2bFQ5kflQE4MswaPkLEQxsfUQCE8hHkty"
    "1yMABHhRn6R5fxZrGBw8JAqDDDesMQPBVm/MhDqNANQisGs8eF3TuEGP5OOt4h9GC4z/zR5KHkjzFsfqkxhAMZdMRFd+0Yg2C1CJo/AgPwZLjI"
    "vgk6xvio0ZbyTgaF4MiAZtcCSMfe80eV375w8gCip0Lv86OD7iMZgNarLCV+a2QAjghoJlNek1Ay1qkYtJjWvzAAR4QWo/ZrOSmkkowXyuLPEw"
    "qOCCVVlcFS+sfEQ5pNZKSVRZZJOCRPhRI2hMVEQs+86CKgyhJ5XojkySDNZPYXqJAMh7aWMjMERwc0k5WodepKlFZVPGvqCyuG4OhQF7mUkrHJ"
    "EpbeZCUqMCB+Jr0gzaT9sH5LseiSVqcWtL+jQW1B161OW8CajZ3rCEcMHA3QTAaefdPCplRHXrLGADwJVrOoTFg2BOPr2sCfHkJhItQNYSo7Ao"
    "I+LA7nSRQiw6wmSWUj0+demHKYRWGRyKpYmgixvVEILRxYoXg6LEIo67StoUFSBRXygQ7V0wHNZA3bUuk6/cWFwtm1nCF4OpSkS9DWnqd8VaLi"
    "UI8iUYkdlorWRVwP2jHtRSmntajED6VuBiwGIW+CtHlQT435YVjHxdTKiosg+kamwxCIDsHEuNt+UVPe0xkHSjaiQ9o4Z9MRZTZbiww+ZwieDt"
    "mm38ow0Uym5nNg0e7EDdlQXyNvGTcMoLZ5Dp32ia3dl2LcIm1aZo6DUHQiwsXAeYvVMM5scR6EopNQxGFCdNG/7aVsp91yMDN03aeFpbeC0jVt"
    "5bBPDNaRydr3reKi2SE1zsNuN4gOaxZzbL6qsk8YHcqIRxz8frmaBYFkplOpm8fjyXSaRIZt5tRRbY8bmx9TPEjVJDIkQwF6SsgRLuXSD+w0iQ"
    "rFuKH2vUOsjdco25ijJ0lEb3uzM8asm8dr7mS8RbIf69rxjQ2n8nEyo7aWQgjEwGrBTI0WoumovGVLrECGQLvl5udwddwKUx4YAm2X0fh5Lbxp"
    "2gurzrwUI28T3dqPtvcX05Otp48DALIfrXkv0aQZ/QSpcRDryAbkMB5qc2+byURqGYLMTJEMSDSzHbtuZV9t78r1gENi/bjbl20+bEvyvBRkQK"
    "KZmcGX1ZDMju681cXERsNeiRdjFZXOlgprt5iYDLvjUvJhmytKhRMzZKZCUYwXW+lCxG0K9XnAgCzIBvtPTjHR9Otii724lS35SBZk25Z/XwfE"
    "svdY3X5b4H0msgnZtijszaG0bcXGw2Yb2YRcs1bV0u1cWNYWF+JWsAzA88JqFTfKCqCYjln6snJ/rxiaHalw0rdtythynjaZSPbjNAlax2sDNd"
    "KGsN4wO5L9OJf9uD0CKtZhmyD1YMJGMh+XglQqXg9lMUVOtoGVwRD8iWo1G21bohg6r+OBuG3qErJ0wIHMpnVmkHVbp2oZOu+zZs5rjWgpyHzM"
    "a1MJgvPaHRKGzosOWY53y6afiSH4k+VqFqodi+UhLwGfXQ6pSyYOODg65GVqNBkaMgQICSpTD8qLHwtDcHRAswpnVYY1jIe07EihTF7qnteCDM"
    "i0OFHWIrd1eBAc1rIKVqkvxR8ZgqNDgr2eDJmpOJg3bv330QpDcHRIzbRLWuKYZPrLKFWHwZKvecDB02HNegqEZQgWDB2vB7hNiKPIgoxLn1XM"
    "Iq7jhCAf4I3DasZlVZXy29/+9O2P8e6KzKxre4DdvgD1tFi5iydsWbURrsW0ePTuR8yspVarIkToZQlFE0hLvgKEHtrmzpmA4EW8lyXIoF6X8z"
    "4gYHEnHnC4uut7QPDS0XEigl7sHcjgodbFq4ssfYm90/eA4PlKmmVMui+c+8SbrI7V3vpw2hoQBkFYzYZ0XFyR4RatS/llQWZZ2IPoMGkWZbdf"
    "EGRNaggfqQiotbjZQUiBIMAAqYK8buLyBr8w7YLvH2kOdobo0K0y7jR6wnHACBA3tYt6yyyOsqZ1LSV+15bsABT2pnZY0bLyDYdivFjnbFmFtb"
    "LUnSeweLckWwQouY7z0bCpDd8/nQhQhACpaf+YFP+4lGWrHgARIC67rYnwLEo0ESe4ffC7KMIEIHFCMzSPcFXg75K1+1IZJfnuJEtoJt3WiUrC"
    "CVMJsvbPZUIR/o23Wx0+VNst0E/Hj0y/zsMv67PLQ7X+a7/SB/jJCQIptrkkvgiAJAy0LA1V9MuEWNqECEhSFNYSysqFWkUYxK0+5V8qsRCdx1"
    "arpAuwpiKstF8EWGG+e+T1m9Z9bDRMEiIm0j0AYsG4hhMZTsvEkn7raCQiEXHC9P2ZA5e1MoFBGqYMECKK+tCYh1mjh6g8tLhHhEHCCkOZYNle"
    "zQM4MOFCoRkXSVBg7bA9Gnu16QEcuHAZyJgLdHC2+ESTNcSRlqbAfLiaCRHiGjDOHRgSdlqneloFZkO4vruYvkM2kjWHLtvbOh1WZ/8DAjk3ph"
    "3l1g67LDwJScHjsmWie1ZKHFlKuo8uUEMjdH2IMljkaH5jLazOV7NqIcHFU6IFxrKmY5d/Kmt+NwjtEOIboyvzBtPLy36PxkwLO4dDPyj0sLek"
    "UKMOvTYVUU19JK/R+imytOe8rK5sviIx/GRBhu9PR+qxmFfaz3WqbDLw2qkNQvEquR/iGWgmKgzKVDTK2if0Te/YJjyEwtEx1cZ9qi5Yx8toNF"
    "inoe77V6ZBsYGn2e7rkK3rsQ7LH0QEEii0akr8qJBwGtLlWKZCpSmQ4Y1men4Tbbj+jjoVkID7DyaBLWPaU2lNAS3RpjWYTIG5t4OmlDN2GJF2"
    "hX7wskkzDXLbxtTh07kePAnZQ9WNkRdDDUU8GQUQu2+eAuzbGcEEYCxVJA91BlsM2SQ9BPaLJJ07/COymghLRD3P58Mc2KNQrSOsKT0DGmfWEA"
    "8YECPCAdHU+x4VUlkMJYQtzXtsAYE4sSzpv1wYU05yfSgVCnbK4iF0htA+kgwN55qcJpetINtEFvPTQyBezGtvlmNoWSooCA6IUCZDJjYPgdgR"
    "R2FRqDi7VB06ytllPXR3mF4QWLmjWc7mdW8KIYutLU6a6GfB2h2Uly2qLNNaDrIlWawN4ef7MRQQOFALj3G3CFRTx4Yp17xU3R2Fcch9yIuBlf"
    "/CxU/9o1gs3Rk746DcpZk4ppbZpADWzi3CAW+ZE+xxCrk364jAUBzGiMNCt8P3ZxqsVrKScL0KI8MhH6rtNIQAy9TSzXPnHcwd5S7Z/MeFIHCI"
    "NKkqaz3YVGJ5KfdIVDxqd9UjY4tn3W9a91b3OMXlmmp3OE6H+X417Fu8WhgH5d7svC5uVp0CDI1hjmyGQAKFAXWDCqaQpmlXhMgIACt4NLvaVw"
    "2fyMlRIvHOUBkH/S7NZM5VaVGbHYHkhe/PrvvVShi3DTO25MxdLVRZCANW72VvB7XtKQTjyZqYk0763XYWGE0lb0dx3dElImNlbh4vcVB3YbPw"
    "e1ni4HnxoN9hqgyLqqo6Q3qTTmJpGQ+AWLEu7ZebMbNoaeQJKB2XDTGICsyNSF3aVlZWgVqSNSwAUTwAZkZ4T8Q0WHbzsBwO8feu/310TwRW7i"
    "J1aiPUj25yFFVCs/ObAwCHw4bmwTXYh7ocY3u9szc2xkG1I78jpPcHhIVHNx9+99l9rNvRDL6nNaLtjYhnCjJQeQwhnjSjdERcXRIL65IIC+g0"
    "546aB92OVnEzo0AqiJcXe8g+TZK1e1kDZtlNFk+kvb8IGUoulKLI2r1kiwUW7O8KIBgAaJzkIbDJdKG8LGYBUG0hylLzg+bAEhU1Goa9UvplaK"
    "opoOEe9AA679JrP5L2COMUc+AbWfoBAknUTgArY77mrihgv/fJpqze0ayXrUTKnYxr2/QQWL+jmbavNjSCMErY2mglYzyZjYayyVRZe5QtROJc"
    "UdbwaKYSZOlleXYlI5JgGADbGsvqFhRg72tHy7CTLAK/Dgf9bjmV4zKilzaw3N3mHeXzoN5HVs/y0oz9Y4hLIQdVtwOJNbQOjSHEpQHNgyBzWU"
    "wl6r0jguPZmfU7mg1RrsjJu9R0sths8BJ10O/rFC2zx7E43l70tZC+P58ll3aWnakvE1P2h7Ls2KGQlkxHnzUcThhI1Gq0ZGE8BMtlIZa9Uzj5"
    "mpwSmptwSN/+evL1lfr81cTlH875/XK+7M40vdJlP51qemV6Xqmin8zTvHIkrzzNz2c47vzEK8Pxk7mBV1ZdeWXFfTGt7ocz0v6WyVyfS4R6JR"
    "HtTKjPJhFdOUA/kH+jqStX+s0nU1eutJGvJn28MiZ2zsZXEyZ+PNXgx4P0Prz925++/fKnP//h9//9289r9//p2x/Lt59/E//9J5TW/PKHf/mX"
    "3/3pv/3q8ppfo+AhDrLFYKMthbeIyFl9EjZoQc/mZemX0mzHboMBZF7G2mR/tVyJ1x6DyNZkCD6LCmc/gdDqK0dU87A+uUv1pRODaqht06fGRl"
    "ei3EI0UwFcEGR3uva5ssyFzgAym8868pILdXelqBYIDgXuSCsQKNm2m9t1b7VYEjFnP7fVLmroYW7AV5Wt3ilXBvAUaz3FWk+x1lOs9RRrPcVa"
    "T7HWU6z1FGs9xVpPsdZTrPUUaz3FWk+x1lOs9RRr/X9erHUuraFU8LQ0tBbSQFFoMv+UbDFN8qaKkEMueBZX7HqwRL/Zi6XfwoTzBRlPec9T3v"
    "OU9zzlPU95z1Pe85T3POU9T3nPU97zlPc85T1Pec9T3vOU9zzlPU95z1Pe85T3POU9T3nPU97zlPc85T1Pec9T3vOU9zzlPU95z/875T3fK635"
    "9XU1lIUG72LI5tsVV3cvTctiekFUlHW7i62jWXtT7X3bnF9V7U9hz1PY8xT2PIU9T2HPU9jzFPY8hT1PYc9T2PMU9jyFPU9hz1PY8xT2PIU9T2"
    "HPU9jzFPb831DYcy6qoYTTiP1A8p8tOanHxc7Tym2Kr8J4inKeopynKOcpynmKcp6inKco5ynKeYpynqKcpyjnKcp5inKeopynKOcpynmKcp6i"
    "nKco5ynKeYpynqKcpyjnKcp5inKeopynKOcpynmKcp6inFd4/P9UU/P7X/7597+mpiaYj+4WGM8RoYOMX/XyrAekYMtvu50id/9bdoA2W+cWAC"
    "o4jK2HJtEf/FO6HT82hOIw6DjnyMOwh3WsmvIgxzEPwbEhmsFkx281AKkbLsuUe3cobACeCDnb5HPVkcPs9gaZCoMheDKka+ipQyMcoQ/z7nHe"
    "EBwZ0EwJGaPMBlFBpcKSsuZR8LKkzRQFcY8KSF3KMCdTweeQrX7wacqcQ9MVDCPuOcQjBEcFNGvaPutkEAkVpIKsKUPwVKhG99CyDZ2NHOUWig"
    "snjy36hz1wtoGD9Uc+0gGAIwIyIbRfUp4IqCGJ+nDE4E4DaaUYqH9svWnTAIzJ7OwTyLTZxkAB9I1T7AdOSEQELW0CBBPFEKO9ieOwDImoEA2F"
    "tcmAlRYnKciAuqJDf08EHBGyAVIqdtUzQZxEDMDzQUjGwykZEbCzKMjA8uS1sjZTBrIVlZUxlmgfBwCeBhI9N0g2B6HKQqWc+nsajPpaBV3/kO"
    "yhnHgxEyNoEAqoGAuOuZdBXGUegttZlHd1/eAYNZDXepBy9slj2kylsGv/apoSlVJjcn+vEbCLK4BlMQlVOhJedE79MANihAjvNFYhYVeGOEXk"
    "myjsd493OMUvtNmyslUXDV2/iPgukJq32PaG4Dkhy/ETEDYHRfFYq4AwM1YiQw466/WEeLCqo9ltp8kHHGh7aLhXGhsMDHboZpgC+L3ntYZTDE"
    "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"
    "4ISEwQ=="
)).decode())


def _caso(nombre):
    v = _DATOS[nombre]
    def frame(rows):
        return pd.DataFrame([r[1:] for r in rows], columns=["open", "high", "low", "close"],
                            index=pd.to_datetime([r[0] for r in rows], utc=True))
    m15, h1 = frame(v["m15"]), frame(v["h1"])
    return v, m15, h1


def _eval(nombre, precio_atr=0.0, tend_h4="orig", usadas=None, sym=None):
    v, m15, h1 = _caso(nombre)
    precio = float(m15["close"].iloc[-1]) + precio_atr * float(agil.calc_atr(m15, 14).iloc[-1])
    return agil.evaluar(m15, h1, precio, v["spread"], sym or v["sym"], usadas or set(),
                        tend_h4=v["h4"] if tend_h4 == "orig" else tend_h4)


@pytest.mark.parametrize("nombre,patron,lado", [
    ("us_asia", "PULLBACK_M15", 1),
    ("us_sell", "GIRO_M15", -1),
    ("eth_rup", "RUPTURA_M15", 1),
])
def test_nuevas_excepciones_agil_y_protecciones(nombre, patron, lado):
    sig, mot = _eval(nombre)
    assert sig is not None, mot
    assert (sig.patron, sig.lado) == (patron, lado)
    assert (sig.tp - sig.entrada) / (sig.entrada - sig.stop) == pytest.approx(12.0)

    # H4 contrario, entrada tardía y vela repetida siguen bloqueados.
    assert _eval(nombre, tend_h4=-lado)[0] is None
    assert _eval(nombre, precio_atr=lado * 1.0)[0] is None
    _, m15, _ = _caso(nombre)
    sym = _DATOS[nombre]["sym"]
    sig2, mot2 = _eval(nombre, usadas={f"{sym}|{m15.index[-1]}"})
    assert sig2 is None and "1 senal = 1 trade" in mot2

    for magic in (0, 20261124, 7700000):
        pos = SimpleNamespace(ticket=1, symbol=sym, type=1 if lado == 1 else 0, magic=magic)
        ok, motivo = verificar_conflicto_cuenta(sym, lado, [pos], magic_propio=7700000)
        assert not ok and "anti-cobertura" in motivo
    manual = SimpleNamespace(ticket=2, symbol=sym, type=0 if lado == 1 else 1, magic=0)
    assert verificar_conflicto_cuenta(sym, lado, [manual], magic_propio=7700000)[0]

    assert not agil.verificar_anti_salto_ejecucion(lado, sig.entrada, sig.entrada + lado * .30 * abs(sig.entrada-sig.stop),
                                                   abs(sig.entrada-sig.stop))[0]


@pytest.mark.parametrize("nombre,texto", [
    ("us_asia_giro", "sesion asiatica"),
    ("us_rup", "sin RUPTURA_M15"),
    ("us_sell_pb", "solo compras"),
])
def test_us100_conserva_los_demas_bloqueos(nombre, texto):
    sig, mot = _eval(nombre)
    assert sig is None and texto in mot, mot


def test_ruptura_anticipada_solo_eth_compras():
    sig, mot = _eval("eth_rup", sym="BTCUSD")
    assert sig is None and "alineacion H1" in mot, mot

    # Reflejar las velas convierte la compra en venta: no se concede la excepción a ventas.
    v, m15, h1 = _caso("eth_rup")
    def espejo(df):
        out = df.copy()
        out["open"] = 10000 - df["open"]
        out["close"] = 10000 - df["close"]
        out["high"] = 10000 - df["low"]
        out["low"] = 10000 - df["high"]
        return out
    ms, hs = espejo(m15), espejo(h1)
    sig, mot = agil.evaluar(ms, hs, float(ms["close"].iloc[-1]), v["spread"], "ETHUSD", set(), tend_h4=0)
    assert sig is None, mot


def _ctx(**kw):
    base = dict(modo="demo", cuenta_demo=True, pausado=False, confianza=80, spread_usd=1.0,
                posiciones_propias=0, ops_hoy=0, pnl_hoy=0.0, balance_inicio_dia=80000.0)
    base.update(kw)
    return Contexto(**base)


def test_btc_permite_tercera_oportunidad_tras_dos_perdidas_sin_quitar_stops():
    s = Settings(modo="demo", max_posiciones=2, max_ops_dia=4, stop_diario_pct=1.5,
                 max_perdidas_simbolo_dia=2, max_perdidas_seguidas=3)
    for sym in ("BTCUSD", "ETHUSD", "GOLD", "US100Cash"):
        lim = runner.limites(s, 100.0, sym)
        assert lim.max_perdidas_simbolo_dia == (3 if sym == "BTCUSD" else 2)
        ok, mot = puede_operar(_ctx(perdidas_simbolo_hoy=2), lim)
        assert ok == (sym == "BTCUSD"), (sym, mot)
    lim = runner.limites(s, 100.0, "BTCUSD")
    assert not puede_operar(_ctx(perdidas_simbolo_hoy=3), lim)[0]
    assert not puede_operar(_ctx(perdidas_seguidas_hoy=3), lim)[0]
    assert not puede_operar(_ctx(pnl_hoy=-1200.0), lim)[0]
    assert not puede_operar(_ctx(ops_hoy=4), lim)[0]
    for personalizado in (0, 1, 4):
        s2 = Settings(modo="demo", max_perdidas_simbolo_dia=personalizado)
        assert runner.limites(s2, 100.0, "BTCUSD").max_perdidas_simbolo_dia == personalizado


def test_panel_muestra_stop_diario_configurado():
    html = (Path(runner.__file__).parent / "static" / "centro.html").read_text(encoding="utf-8")
    assert 'id="k-stop-diario"' in html
    assert "c.stop_diario_texto" in html
    assert "stop diario −0,75 % (global)" not in html
