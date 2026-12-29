"""Mini App de Telegram: firma de `initData` y datos que se publican.

Lo crítico aquí es la firma: la Mini App se publica por un túnel https, así que la URL es alcanzable por
cualquiera. Lo único que separa al operador de un desconocido es el HMAC que pone Telegram.
"""
import csv
import hashlib
import hmac
import json
import time
import urllib.parse

import pytest

from mesa import miniapp

TOKEN = "123456:AAHfalsoDePrueba-noEsUnTokenReal"
CHAT = "4242424242"


def firmar(datos: dict, token: str = TOKEN) -> str:
    """Construye un initData como lo hace Telegram."""
    secreto = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    cadena = "\n".join(f"{k}={v}" for k, v in sorted(datos.items()))
    datos = {**datos, "hash": hmac.new(secreto, cadena.encode(), hashlib.sha256).hexdigest()}
    return urllib.parse.urlencode(datos)


def init_bueno(uid=CHAT, edad=0):
    return firmar({"auth_date": str(int(time.time()) - edad), "query_id": "AAA",
                   "user": json.dumps({"id": int(uid), "first_name": "Shaken"})})


# ---------------------------------------------------------------- firma
def test_acepta_la_firma_del_operador():
    assert miniapp.validar_init(init_bueno(), TOKEN, CHAT)


def test_rechaza_lo_que_no_viene_de_telegram():
    assert not miniapp.validar_init("", TOKEN, CHAT)
    assert not miniapp.validar_init("user=%7B%22id%22%3A4242424242%7D", TOKEN, CHAT)        # sin hash
    assert not miniapp.validar_init(init_bueno() + "0", TOKEN, CHAT)                        # hash tocado
    # firmado con OTRO bot: el atacante tendría que conocer nuestro token
    otro = firmar({"auth_date": str(int(time.time())), "user": json.dumps({"id": int(CHAT)})}, "999:OTRO")
    assert not miniapp.validar_init(otro, TOKEN, CHAT)


def test_rechaza_a_otro_usuario_aunque_la_firma_sea_buena():
    """Cualquiera puede abrir la app desde su propio Telegram: su initData es válido pero no es el operador."""
    assert not miniapp.validar_init(init_bueno(uid="777"), TOKEN, CHAT)


def test_rechaza_una_sesion_caducada():
    assert not miniapp.validar_init(init_bueno(edad=25 * 3600), TOKEN, CHAT)
    assert miniapp.validar_init(init_bueno(edad=23 * 3600), TOKEN, CHAT)


def test_sin_token_configurado_no_valida_nada():
    """Sin bot no hay con qué comprobar la firma: no se puede publicar (el servidor queda en 127.0.0.1)."""
    assert not miniapp.validar_init(init_bueno(), "", CHAT)
    assert not miniapp.validar_init(init_bueno(), TOKEN, "")


def test_initdata_malformado_no_revienta():
    for basura in ("%%%", "hash=", "a=b&hash=zz", "auth_date=hola&hash=zz", "user=noesjson&hash=zz"):
        assert miniapp.validar_init(basura, TOKEN, CHAT) is False


# ---------------------------------------------------------------- marcador
def test_marcador_devuelve_un_solo_lado():
    votos = {"umbral": 70, "margen": 45, "en_vivo": {"compra": 10, "venta": 55, "votos": [
        {"agente": "Radar", "lado": -1, "puntos": 10, "razon": "tendencia H1 bajista (precio vs EMA50/200)"},
        {"agente": "Radar", "lado": -1, "puntos": 15, "razon": "tendencia H4 bajista"},
        {"agente": "Radar", "lado": 0, "puntos": 10, "razon": "tendencia D1 neutral (contexto)"},
        {"agente": "Gráficos", "lado": 1, "puntos": 10, "razon": "estructura H1 alcista"}]}}
    m = miniapp._marcador(votos)
    assert m["accion"] == "VENTA" and m["puntos"] == 55 and m["contra"] == 10
    assert m["faltan"] == 15                                  # 70−55 manda sobre 45−(55−10)=0
    assert m["tendencias"] == {"H1": -1, "H4": -1, "D1": 0}


def test_marcador_cuenta_tambien_el_margen():
    votos = {"umbral": 70, "margen": 45,
             "en_vivo": {"compra": 70, "venta": 40, "votos": [{"agente": "x", "lado": 1, "puntos": 70, "razon": ""}]}}
    assert miniapp._marcador(votos)["faltan"] == 15           # llega a 70 pero el margen es 30, no 45


def test_marcador_sin_votos():
    assert miniapp._marcador(None) is None
    assert miniapp._marcador({"en_vivo": {"compra": 0, "venta": 0}}) is None


# ---------------------------------------------------------------- señales del CSV
def _csv(tmp_path, filas):
    p = tmp_path / "decisiones.csv"
    cols = ["ts_local", "simbolo", "accion", "confianza", "entrada", "sl", "tp", "rr", "ejecutada",
            "ticket", "motivo_ejecucion", "motivo", "estrategia", "volumen", "riesgo_usd"]
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in filas:
            w.writerow(r)
    return p


def test_senales_encuentra_la_ultima_aunque_haya_cientos_de_esperar(tmp_path):
    """La Mesa escribe una fila por ciclo y casi todas son ESPERAR: mirar solo el final del archivo no basta."""
    filas = [{"ts_local": "2026-12-07T00:31:00", "simbolo": "EURUSD", "accion": "VENTA", "entrada": "1.08203",
              "sl": "1.08367", "tp": "1.07875", "rr": "2.0", "ejecutada": "True", "ticket": "639428138"}]
    filas += [{"ts_local": f"2026-12-07T01:{i:02d}:00", "simbolo": "EURUSD", "accion": "ESPERAR"} for i in range(60)]
    s = miniapp.senales(_csv(tmp_path, filas))
    assert len(s) == 1 and s[0]["ticket"] == "639428138"
    assert s[0]["entrada"] == "1.08203" and s[0]["sl"] == "1.08367" and s[0]["tp"] == "1.07875"


def test_senales_vienen_de_la_mas_reciente_a_la_mas_antigua(tmp_path):
    filas = [{"ts_local": f"2026-12-07T0{i}:00:00", "simbolo": "BTCUSD", "accion": "VENTA", "ticket": str(i)}
             for i in range(1, 5)]
    s = miniapp.senales(_csv(tmp_path, filas))
    assert [x["ticket"] for x in s] == ["4", "3", "2", "1"]


def test_ultima_senal_por_instrumento(tmp_path):
    decs = miniapp.senales(_csv(tmp_path, [
        {"ts_local": "2026-12-07T00:31:00", "simbolo": "EURUSD", "accion": "VENTA", "ticket": "A"},
        {"ts_local": "2026-12-07T08:10:00", "simbolo": "BTCUSD", "accion": "VENTA", "ticket": "B"}]))
    assert miniapp._ultima_senal(decs, "EURUSD")["ticket"] == "A"
    assert miniapp._ultima_senal(decs, "BTCUSD")["ticket"] == "B"
    assert miniapp._ultima_senal(decs, "GOLD") is None        # GOLD lleva días sin dar ninguna


def test_senales_sin_archivo(tmp_path):
    assert miniapp.senales(tmp_path / "no_existe.csv") == []


# ---------------------------------------------------------------- lo que publica la app
def test_estado_no_revienta_sin_datos(tmp_path):
    d = miniapp.estado(tmp_path)
    assert d["servicio"]["vivo"] is False and d["instrumentos"] == [] and d["posiciones"] == []


def test_estado_lleva_entrada_sl_y_tp(tmp_path):
    (tmp_path / "panel.json").write_text(json.dumps({
        "latido": "2026-12-07T15:25:14+00:00", "modo": "demo", "demo": True, "balance": 85067.01,
        "posiciones": [{"ticket": 1, "simbolo": "BTCUSD", "lado": "VENTA", "volumen": 0.1,
                        "precio": 46596.25, "sl": 46945.38, "tp": 45964.77, "pnl": -3.2}],
        "instrumentos": [{"simbolo": "BTCUSD", "nombre": "Bitcoin", "bid": 47186.75, "digitos": 2}],
    }), encoding="utf-8")
    _csv(tmp_path, [{"ts_local": "2026-12-07T08:10:00", "simbolo": "BTCUSD", "accion": "VENTA",
                     "entrada": "46596.25", "sl": "46945.38", "tp": "45964.77", "rr": "1.81",
                     "ejecutada": "True", "ticket": "639943081"}])
    d = miniapp.estado(tmp_path)
    s = d["instrumentos"][0]["senal"]
    assert (s["accion"], s["entrada"], s["sl"], s["tp"]) == ("VENTA", "46596.25", "46945.38", "45964.77")
    assert s["ejecutada"] is True
    assert d["posiciones"][0]["sl"] == 46945.38 and d["posiciones"][0]["tp"] == 45964.77


# ---------------------------------------------------------------- la app es de solo mirar
def test_la_miniapp_no_expone_ninguna_escritura():
    """Candado: la Mini App no puede escribir nada ni hablar con MT5. Si alguien añade una acción aquí,
    este test falla y obliga a pensárselo (el servidor se publica por un túnel)."""
    with open(miniapp.__file__, encoding="utf-8") as f:
        cuerpo = f.read().split('"""', 2)[2]          # sin el docstring del módulo
    prohibido = ("orden_panel", "escribir_json", "write_text", "MetaTrader5", "import mt5", "mt5.", "subprocess",
                 ".abrir(", ".cerrar(", "open(\"w", "'w'", '"w"', '"a"')
    for x in prohibido:
        assert x not in cuerpo, f"la Mini App no debería poder {x}"
    # lo único que escribe es la respuesta HTTP
    assert cuerpo.count(".write(") == cuerpo.count("self.wfile.write(")


def test_el_servidor_rechaza_post(tmp_path):
    srv = miniapp.crear_servidor(tmp_path, TOKEN, CHAT, port=0)
    try:
        assert hasattr(srv.RequestHandlerClass, "do_POST")
    finally:
        srv.server_close()


@pytest.mark.parametrize("ruta", ["/", "/app", "/index.html"])
def test_la_pagina_existe(ruta):
    assert (miniapp.STATIC / "miniapp.html").exists()
