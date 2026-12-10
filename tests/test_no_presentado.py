"""Pruebas del equipo no presentado con el draw aprobado (§4.11, U5, M3)."""

from __future__ import annotations

import pytest

from tabulador.dominio import clasificacion, rondas
from tabulador.dominio import torneo as dominio_torneo
from tabulador.dominio.emparejamiento import (
    deshacer_no_presentado,
    generar_draw,
    marcar_no_presentado,
)
from tabulador.dominio.modelo import ErrorDominio, EstadoRonda, Torneo
from tests.fabrica import (
    MOMENTO,
    anadir_equipo,
    entrada_sala,
    jugar_ronda,
    poner_draw,
    poner_resultado,
    torneo_base,
)

SALAS = [["E01", "E02", "E03", "E04"], ["E05", "E06", "E07", "E08"]]


def _aprobada() -> Torneo:
    torneo = torneo_base(8)
    poner_draw(torneo, "1", SALAS)
    return torneo


def test_un_swing_ocupa_el_sitio_y_el_equipo_queda_ausente():
    """§4.11: mismo sitio, swing nuevo si no hay ninguno libre, equipo ausente y motivo."""
    torneo = _aprobada()
    swing = marcar_no_presentado(torneo, "1", "E02", MOMENTO)
    ronda = torneo.ronda("1")
    assert torneo.equipo(swing).swing and torneo.nombre(swing) == "Swing A"
    assert ronda.sala("S1").posiciones["AO"] == swing
    assert ronda.ausentes.equipos == ["E02"]
    assert ronda.ausentes.no_presentados == {"E02": swing}
    assert "Equipo 2 no se presentó en Sala 1 (AO)" in ronda.motivos[-1].texto
    assert ronda.estado is EstadoRonda.APROBADA


def test_reutiliza_un_swing_que_no_esta_en_la_ronda():
    """§4.2, §4.11: los swings existentes se reutilizan; los que ya juegan, no."""
    torneo = torneo_base(7)
    swing_a = anadir_equipo(torneo, swing="A")
    swing_b = anadir_equipo(torneo, swing="B")
    poner_draw(torneo, "1", [["E01", "E02", "E03", "E04"], ["E05", "E06", "E07", swing_a.id]])
    assert marcar_no_presentado(torneo, "1", "E01", MOMENTO) == swing_b.id
    nuevo = marcar_no_presentado(torneo, "1", "E05", MOMENTO)
    assert torneo.nombre(nuevo) == "Swing C"


def test_al_cerrar_cuenta_como_ausente_y_el_swing_puntua():
    """§4.2, §4.11: 0 puntos y 50 por orador para el no presentado; el swing tiene
    su resultado como cualquier swing y no clasifica."""
    torneo = _aprobada()
    swing = marcar_no_presentado(torneo, "1", "E02", MOMENTO)
    for sala in torneo.ronda("1").salas:
        entrada = entrada_sala(
            torneo, "1", sala.id, [1, 2, 3, 4], [(80, 80), (78, 78), (76, 76), (74, 74)]
        )
        rondas.guardar_resultado_sala(torneo, "1", sala.id, entrada, MOMENTO, aceptar_avisos=False)
    ronda = torneo.ronda("1")
    assert ronda.estado is EstadoRonda.CERRADA
    assert ronda.ausentes.oradores == {"E02": ["O03", "O04"]}
    acts = {a.equipo: a for a in clasificacion.actuaciones(torneo)}
    assert acts["E02"].ausente and acts["E02"].puntos == 0
    assert acts["E02"].oradores == (("O03", 50), ("O04", 50))
    assert acts[swing].puesto == 2
    assert all(f.equipo != swing for f in clasificacion.clasificar_equipos(torneo))


def test_deshacer_devuelve_el_equipo_a_su_sitio():
    torneo = _aprobada()
    swing = marcar_no_presentado(torneo, "1", "E03", MOMENTO)
    deshacer_no_presentado(torneo, "1", "E03", MOMENTO)
    ronda = torneo.ronda("1")
    assert ronda.sala("S1").posiciones["BG"] == "E03"
    assert swing not in ronda.sala("S1").equipos()
    assert ronda.ausentes.equipos == [] and ronda.ausentes.no_presentados == {}
    assert ronda.motivos[-1].texto.startswith("Deshecho: Equipo 3 sí juega en Sala 1 (BG)")


def test_no_se_puede_con_la_sala_con_resultado():
    """M3: con resultado guardado en la sala, ni marcar ni deshacer."""
    torneo = _aprobada()
    marcar_no_presentado(torneo, "1", "E05", MOMENTO)
    poner_resultado(torneo, "1", "S1", [1, 2, 3, 4], [(80, 80), (78, 78), (76, 76), (74, 74)])
    with pytest.raises(ErrorDominio, match="ya tiene el resultado guardado"):
        marcar_no_presentado(torneo, "1", "E01", MOMENTO)
    poner_resultado(torneo, "1", "S2", [1, 2, 3, 4], [(80, 80), (78, 78), (76, 76), (74, 74)])
    with pytest.raises(ErrorDominio, match="ya tiene el resultado guardado"):
        deshacer_no_presentado(torneo, "1", "E05", MOMENTO)


@pytest.mark.parametrize("estado", [EstadoRonda.BORRADOR, EstadoRonda.CERRADA])
def test_solo_con_el_draw_aprobado(estado: EstadoRonda):
    torneo = torneo_base(8)
    poner_draw(torneo, "1", SALAS, estado=estado)
    with pytest.raises(ErrorDominio, match="aprobado"):
        marcar_no_presentado(torneo, "1", "E01", MOMENTO)


def test_errores_claros():
    """En la final no hay swings; un swing o un equipo fuera del draw no se marcan;
    no se deshace lo que no está marcado."""
    torneo = torneo_base(8)
    swing = anadir_equipo(torneo, swing="A")
    poner_draw(torneo, "1", [["E01", "E02", "E03", swing.id]])
    poner_draw(torneo, "F", [["E01", "E02", "E03", "E04"]])
    with pytest.raises(ErrorDominio, match="En la Final no se usan swings"):
        marcar_no_presentado(torneo, "F", "E01", MOMENTO)
    with pytest.raises(ErrorDominio, match="Un swing no"):
        marcar_no_presentado(torneo, "1", swing.id, MOMENTO)
    with pytest.raises(ErrorDominio, match="no está en el draw"):
        marcar_no_presentado(torneo, "1", "E07", MOMENTO)
    with pytest.raises(ErrorDominio, match="no está marcado como no presentado"):
        deshacer_no_presentado(torneo, "1", "E01", MOMENTO)


def test_desbloquear_y_regenerar_olvidan_la_sustitucion():
    """M3: tras desbloquear, el equipo sigue ausente y el swing es uno más del draw;
    al regenerar, el swing va a la última sala como siempre."""
    torneo = torneo_base(8)
    poner_draw(torneo, "1", SALAS)
    marcar_no_presentado(torneo, "1", "E02", MOMENTO)
    rondas.desbloquear(torneo, "1", MOMENTO)
    ronda = torneo.ronda("1")
    assert ronda.ausentes.no_presentados == {} and ronda.ausentes.equipos == ["E02"]
    generar_draw(torneo, "1", 3, MOMENTO)
    equipos = [e for sala in ronda.salas for e in sala.equipos()]
    assert "E02" not in equipos
    swings_por_sala = [sum(torneo.equipo(e).swing for e in s.equipos()) for s in ronda.salas]
    assert swings_por_sala == [0, 1]


def test_ronda_siguiente_tras_un_no_presentado():
    """§4.4: la ronda 2 se genera con normalidad y el no presentado vuelve a jugar."""
    torneo = torneo_base(8)
    jugar_ronda(torneo, "1", SALAS)
    torneo.ronda("1").estado = EstadoRonda.APROBADA
    for sala in torneo.ronda("1").salas:
        sala.resultado = None
    marcar_no_presentado(torneo, "1", "E08", MOMENTO)
    for sala in torneo.ronda("1").salas:
        entrada = entrada_sala(
            torneo, "1", sala.id, [1, 2, 3, 4], [(80, 80), (78, 78), (76, 76), (74, 74)]
        )
        rondas.guardar_resultado_sala(torneo, "1", sala.id, entrada, MOMENTO, aceptar_avisos=False)
    generar_draw(torneo, "2", 5, MOMENTO)
    equipos = [e for sala in torneo.ronda("2").salas for e in sala.equipos()]
    assert "E08" in equipos
    assert not any(torneo.equipo(e).swing for e in equipos)


def test_retirar_un_no_presentado_lo_desactiva_y_descarta_el_borrador():
    """M6: el no presentado ya estaba en un draw aprobado; si está en un borrador
    posterior, el borrador se descarta."""
    torneo = torneo_base(8)
    poner_draw(torneo, "1", SALAS)
    marcar_no_presentado(torneo, "1", "E02", MOMENTO)
    poner_draw(torneo, "2", SALAS, estado=EstadoRonda.BORRADOR)
    retirada = dominio_torneo.retirar_equipo(torneo, "E02", MOMENTO)
    assert retirada.borrado is False and retirada.rondas == ["Ronda 2"]
    assert not torneo.equipo("E02").activo
    assert torneo.ronda("1").ausentes.no_presentados == {
        "E02": torneo.ronda("1").sala("S1").posiciones["AO"]
    }
    assert torneo.ronda("2").estado is EstadoRonda.SIN_DRAW


def test_no_se_deshace_con_el_equipo_retirado():
    """M7."""
    torneo = _aprobada()
    marcar_no_presentado(torneo, "1", "E02", MOMENTO)
    torneo.equipo("E02").activo = False
    with pytest.raises(ErrorDominio, match="está retirado"):
        deshacer_no_presentado(torneo, "1", "E02", MOMENTO)
