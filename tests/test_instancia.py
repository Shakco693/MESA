"""Aviso de doble instancia: otra Mesa operando la misma cuenta desde otra computadora."""
from mesa import instancia
from mesa.journal import Estado


class S:
    magic = 7700000


class Pos:
    def __init__(self, ticket, symbol="BTCUSD", tipo=0, volume=0.01):
        self.ticket, self.symbol, self.type, self.volume = ticket, symbol, tipo, volume


class Deal:
    def __init__(self, position_id, symbol="GOLD", tipo=1, volume=0.01):
        self.position_id, self.symbol, self.type, self.volume = position_id, symbol, tipo, volume


class MT:
    def __init__(self, posiciones=(), entradas=()):
        self.posiciones, self.entradas = list(posiciones), list(entradas)

    def posiciones_propias_todas(self):
        return self.posiciones

    def entradas_recientes(self, segundos):
        assert segundos == 2 * 3600
        return self.entradas


def _estado(tmp_path, **d):
    est = Estado(tmp_path / "state.json")
    for k, v in d.items():
        est[k] = v
    return est


def test_primer_arranque_adopta_lo_que_ya_hay_sin_avisar(tmp_path):
    est = _estado(tmp_path)
    mt = MT([Pos(111)], [Deal(222)])
    assert instancia.revisar(S(), mt, est) is None
    assert est.d["tickets_propios"] == ["111", "222"]
    # ya adoptados: en la siguiente vuelta siguen siendo nuestros
    assert instancia.revisar(S(), mt, est) is None


def test_posicion_abierta_que_no_abrio_este_proceso(tmp_path):
    est = _estado(tmp_path, tickets_propios=["111"])
    aviso = instancia.revisar(S(), MT([Pos(111), Pos(999, "US100Cash")]), est)
    assert "otra mesa corriendo en la misma cuenta" in aviso
    assert "#999 US100Cash COMPRA" in aviso and "#111" not in aviso


def test_deal_reciente_que_no_abrio_este_proceso(tmp_path):
    est = _estado(tmp_path, tickets_propios=["111"])
    aviso = instancia.revisar(S(), MT([], [Deal(111), Deal(555)]), est)
    assert "#555 GOLD VENTA" in aviso and "#111" not in aviso


def test_no_repite_el_aviso_del_mismo_ticket(tmp_path):
    est = _estado(tmp_path, tickets_propios=["111"])
    mt = MT([Pos(999)])
    assert instancia.revisar(S(), mt, est) is not None
    assert instancia.revisar(S(), mt, est) is None          # ya avisado: no se repite cada 10 min
    mt.posiciones.append(Pos(1000))
    assert "#1000" in instancia.revisar(S(), mt, est)       # uno nuevo sí vuelve a avisar


def test_los_tickets_propios_y_los_de_pa_no_disparan_aviso(tmp_path):
    est = _estado(tmp_path, tickets_propios=["111"], pa_abiertas={"222": {"patron": "RR"}})
    assert instancia.revisar(S(), MT([Pos(111), Pos(222)], [Deal(111)]), est) is None


def test_registrar_no_duplica_y_recorta(tmp_path):
    est = _estado(tmp_path, tickets_propios=[])
    instancia.registrar(est, 111)
    instancia.registrar(est, "111")
    assert est.d["tickets_propios"] == ["111"]
    for i in range(instancia.MAX_TICKETS + 10):
        instancia.registrar(est, i)
    reg = est.d["tickets_propios"]
    assert len(reg) == instancia.MAX_TICKETS and reg[-1] == str(instancia.MAX_TICKETS + 9)
    # sobrevive al reinicio del proceso (se relee del state.json)
    assert Estado(tmp_path / "state.json").d["tickets_propios"] == reg
