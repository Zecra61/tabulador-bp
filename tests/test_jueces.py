"""Pruebas de jueces: nota efectiva, reparto y operaciones manuales (especificación §5, §4.10)."""

from __future__ import annotations

import random

import pytest

from tabulador.dominio import motivos
from tabulador.dominio.jueces import (
    anadir_juez_a_sala,
    asignar_jueces,
    borrar_valoracion,
    cambiar_presidente,
    intercambiar_jueces,
    jueces_libres,
    mover_juez,
    notas_efectivas,
    quitar_juez,
    registrar_valoracion,
)
from tabulador.dominio.modelo import ErrorDominio, EstadoRonda, Juez, Ronda, Torneo, Valoracion
from tests.fabrica import MOMENTO, jugar_ronda, poner_draw, torneo_base


def _valorar(torneo: Torneo, juez: str, nota: float) -> None:
    vid = torneo.nuevo_id("V")
    torneo.valoraciones.append(Valoracion(vid, juez, "1", nota, "", MOMENTO))


def _textos(ronda: Ronda, tipo: str) -> list[str]:
    return [m.texto for m in ronda.motivos if m.tipo == tipo]


# ── Nota efectiva (§5.1) ───────────────────────────────────────────────────


def test_nota_solo_inicial() -> None:
    """§5.1: con solo nota inicial, la nota efectiva es esa nota (1 dato)."""
    torneo = torneo_base(4, notas=[8.0])
    assert notas_efectivas(torneo)["J01"].nota == 8.0
    assert notas_efectivas(torneo)["J01"].datos == 1


def test_nota_solo_valoraciones() -> None:
    """§5.1: sin nota inicial, la media de sus valoraciones."""
    torneo = torneo_base(4, notas=[None])
    _valorar(torneo, "J01", 6.0)
    _valorar(torneo, "J01", 8.0)
    nota = notas_efectivas(torneo)["J01"]
    assert (nota.nota, nota.datos) == (7.0, 2)


def test_nota_inicial_y_valoraciones() -> None:
    """§5.1: la nota inicial cuenta como un dato más."""
    torneo = torneo_base(4, notas=[10.0])
    _valorar(torneo, "J01", 7.0)
    nota = notas_efectivas(torneo)["J01"]
    assert (nota.nota, nota.datos) == (8.5, 2)


def test_nota_sin_datos_es_media_de_los_demas() -> None:
    """§5.1: un juez sin datos recibe la media de las notas efectivas de los que tienen."""
    torneo = torneo_base(4, notas=[9.0, None, None])
    _valorar(torneo, "J02", 6.0)
    _valorar(torneo, "J02", 8.0)
    nota = notas_efectivas(torneo)["J03"]
    assert (nota.nota, nota.datos) == (8.0, 0)


def test_nota_nadie_con_datos_todos_cinco() -> None:
    """§5.1: si nadie tiene datos, todos 5."""
    torneo = torneo_base(4, notas=[None, None])
    assert {n.nota for n in notas_efectivas(torneo).values()} == {5.0}
    assert {n.datos for n in notas_efectivas(torneo).values()} == {0}


# ── Reparto en clasificatorias (§5.2) ──────────────────────────────────────


def _ronda_2_con_fuerzas(notas: list[float | None]) -> Torneo:
    """Ronda 2 en borrador con fuerzas S1 = 1, S2 = 7, S3 = 10 puntos (orden ≠ fuerza)."""
    torneo = torneo_base(12, notas=notas)
    salas_r1 = [["E01", "E02", "E03", "E04"], ["E05", "E06", "E07", "E08"]]
    jugar_ronda(torneo, "1", [*salas_r1, ["E09", "E10", "E11", "E12"]])
    salas_r2 = [
        ["E04", "E08", "E12", "E03"],
        ["E02", "E06", "E10", "E07"],
        ["E01", "E05", "E09", "E11"],
    ]
    poner_draw(torneo, "2", salas_r2, estado=EstadoRonda.BORRADOR)
    return torneo


def _tribunales(ronda: Ronda) -> dict[str, tuple[str | None, list[str]]]:
    return {s.id: (s.jueces.presidente, s.jueces.panelistas) for s in ronda.salas}


def test_mayor_nota_preside_la_sala_mas_fuerte_y_panelistas_en_ronda() -> None:
    """§5.2: presidentes de la más fuerte a la más débil; sobrantes, panelistas desde arriba."""
    torneo = _ronda_2_con_fuerzas([9.0, 8.0, 7.0, 6.0, 5.0])
    ronda = torneo.ronda("2")
    asignar_jueces(torneo, ronda, random.Random(1), MOMENTO)
    assert _tribunales(ronda) == {
        "S3": ("J01", ["J04"]),
        "S2": ("J02", ["J05"]),
        "S1": ("J03", []),
    }


def test_menos_jueces_que_salas_aviso() -> None:
    """§5.2.5: las salas más débiles quedan sin juez, con aviso en los motivos."""
    torneo = _ronda_2_con_fuerzas([9.0, 8.0])
    ronda = torneo.ronda("2")
    asignar_jueces(torneo, ronda, random.Random(1), MOMENTO)
    assert ronda.sala("S1").jueces.presidente is None
    assert ronda.sala("S3").jueces.presidente == "J01"
    avisos = _textos(ronda, motivos.AVISO)
    assert avisos and "Sala 1" in avisos[0]


def test_no_disponibles_e_inactivos_excluidos() -> None:
    """§5.2.1: solo jueces activos y no marcados como no disponibles."""
    torneo = _ronda_2_con_fuerzas([9.0, 8.0, 7.0, 6.0])
    ronda = torneo.ronda("2")
    ronda.ausentes.jueces = ["J01"]
    torneo.juez("J02").activo = False
    asignar_jueces(torneo, ronda, random.Random(1), MOMENTO)
    en_draw = {j for s in ronda.salas for j in s.jueces.todos()}
    assert en_draw == {"J03", "J04"}
    assert ronda.sala("S3").jueces.presidente == "J03"


def test_empates_al_azar_reproducibles_y_anotados() -> None:
    """§5.2.1, §4.9: empates de nota al azar con la semilla, y el sorteo queda en motivos."""
    repartos = []
    for _ in range(2):
        torneo = _ronda_2_con_fuerzas([10.0] * 4)
        ronda = torneo.ronda("2")
        asignar_jueces(torneo, ronda, random.Random(77), MOMENTO)
        repartos.append(_tribunales(ronda))
        assert any("Sorteo" in t for t in _textos(ronda, motivos.JUECES))
    assert repartos[0] == repartos[1]


def test_reasignar_borra_el_reparto_anterior() -> None:
    """§5.2: el reparto automático sustituye al que hubiera."""
    torneo = _ronda_2_con_fuerzas([9.0, 8.0, 7.0])
    ronda = torneo.ronda("2")
    ronda.sala("S1").jueces.panelistas = ["J01"]
    asignar_jueces(torneo, ronda, random.Random(1), MOMENTO)
    assert sum(len(s.jueces.todos()) for s in ronda.salas) == 3


# ── Reparto en la final (§5.3) ─────────────────────────────────────────────


@pytest.mark.parametrize("n_jueces", [1, 2, 3, 4])
def test_final_con_1_a_4_jueces(n_jueces: int) -> None:
    """§5.3: preside el de mayor nota y el resto son panelistas, en orden de nota."""
    notas: list[float | None] = [6.0, 9.0, 7.0, 8.0][:n_jueces]
    torneo = torneo_base(8, notas=notas)
    final = poner_draw(torneo, "F", [["E01", "E02", "E03", "E04"]], estado=EstadoRonda.BORRADOR)
    asignar_jueces(torneo, final, random.Random(1), MOMENTO)
    esperado = sorted(torneo.jueces, key=lambda j: -(j.nota_inicial or 0))
    ids = [j.id for j in esperado]
    assert final.salas[0].jueces.presidente == ids[0]
    assert final.salas[0].jueces.panelistas == ids[1:]


def test_final_sin_jueces_aviso() -> None:
    """§5.3: sin jueces disponibles la final queda sin tribunal, con aviso."""
    torneo = torneo_base(8, notas=[9.0])
    final = poner_draw(torneo, "F", [["E01", "E02", "E03", "E04"]], estado=EstadoRonda.BORRADOR)
    final.ausentes.jueces = ["J01"]
    asignar_jueces(torneo, final, random.Random(1), MOMENTO)
    assert final.salas[0].jueces.presidente is None
    assert _textos(final, motivos.AVISO)


# ── Jueces libres y operaciones manuales (§4.10) ───────────────────────────


def _borrador_con_jueces() -> Torneo:
    """Ronda 1 en borrador: S1 = J01 + [J03], S2 = J02 + [J04]; J05 libre."""
    torneo = torneo_base(8, notas=[9.0, 8.0, 7.0, 6.0, 5.0])
    salas = [["E01", "E02", "E03", "E04"], ["E05", "E06", "E07", "E08"]]
    jueces = [("J01", ["J03"]), ("J02", ["J04"])]
    poner_draw(torneo, "1", salas, jueces, estado=EstadoRonda.BORRADOR)
    return torneo


def test_jueces_libres() -> None:
    """§4.10: los disponibles fuera del draw, por nota."""
    torneo = _borrador_con_jueces()
    torneo.jueces.append(Juez("J06", "Juez 6", 9.5))
    torneo.jueces.append(Juez("J07", "Juez 7", 9.9, activo=False))
    assert jueces_libres(torneo, torneo.ronda("1")) == ["J06", "J05"]
    torneo.ronda("1").ausentes.jueces = ["J06"]
    assert jueces_libres(torneo, torneo.ronda("1")) == ["J05"]


def test_intercambiar_jueces() -> None:
    """§4.10: dos jueces intercambian sala y papel; motivo «cambio manual»."""
    torneo = _borrador_con_jueces()
    intercambiar_jueces(torneo, "1", "J01", "J04", MOMENTO)
    ronda = torneo.ronda("1")
    assert _tribunales(ronda) == {"S1": ("J04", ["J03"]), "S2": ("J02", ["J01"])}
    assert _textos(ronda, motivos.MANUAL)[-1].startswith("cambio manual: intercambiados Juez 1")


def test_mover_presidente_asciende_al_panelista() -> None:
    """§4.10: si el movido presidía, el primer panelista preside; en destino es panelista."""
    torneo = _borrador_con_jueces()
    mover_juez(torneo, "1", "J01", "S2", MOMENTO)
    assert _tribunales(torneo.ronda("1")) == {"S1": ("J03", []), "S2": ("J02", ["J04", "J01"])}


def test_quitar_y_anadir_juez() -> None:
    """§4.10: quitar un juez del draw y añadir uno libre (preside si no hay presidente)."""
    torneo = _borrador_con_jueces()
    quitar_juez(torneo, "1", "J02", MOMENTO)
    quitar_juez(torneo, "1", "J04", MOMENTO)
    anadir_juez_a_sala(torneo, "1", "J05", "S2", MOMENTO)
    ronda = torneo.ronda("1")
    assert _tribunales(ronda)["S2"] == ("J05", [])
    assert len(_textos(ronda, motivos.MANUAL)) == 3


def test_anadir_juez_en_draw_o_inactivo_falla() -> None:
    """§4.10: solo se añade un juez libre y activo."""
    torneo = _borrador_con_jueces()
    with pytest.raises(ErrorDominio):
        anadir_juez_a_sala(torneo, "1", "J01", "S2", MOMENTO)
    torneo.juez("J05").activo = False
    with pytest.raises(ErrorDominio):
        anadir_juez_a_sala(torneo, "1", "J05", "S2", MOMENTO)


def test_cambiar_presidente() -> None:
    """§4.10: un panelista pasa a presidir y el presidente anterior pasa a panelista."""
    torneo = _borrador_con_jueces()
    cambiar_presidente(torneo, "1", "S1", "J03", MOMENTO)
    assert _tribunales(torneo.ronda("1"))["S1"] == ("J03", ["J01"])
    with pytest.raises(ErrorDominio):
        cambiar_presidente(torneo, "1", "S1", "J02", MOMENTO)


def test_operaciones_de_jueces_exigen_borrador() -> None:
    """§4.10: con el draw aprobado no se retoca."""
    torneo = _borrador_con_jueces()
    torneo.ronda("1").estado = EstadoRonda.APROBADA
    with pytest.raises(ErrorDominio):
        intercambiar_jueces(torneo, "1", "J01", "J02", MOMENTO)
    with pytest.raises(ErrorDominio):
        quitar_juez(torneo, "1", "J01", MOMENTO)


# ── Valoraciones (§5.1) ────────────────────────────────────────────────────


def test_registrar_y_borrar_valoracion() -> None:
    """§5.1: valoración 0–10 con un decimal; cuenta en la nota; se puede borrar."""
    torneo = torneo_base(4, notas=[10.0])
    valoracion = registrar_valoracion(torneo, "J01", "1", 8.5, "Equipo 3", MOMENTO)
    assert notas_efectivas(torneo)["J01"].nota == pytest.approx(9.25)
    borrar_valoracion(torneo, valoracion.id)
    assert torneo.valoraciones == []
    with pytest.raises(ErrorDominio):
        borrar_valoracion(torneo, valoracion.id)


@pytest.mark.parametrize("nota", [-0.5, 10.5, 8.25])
def test_valoracion_invalida(nota: float) -> None:
    """§5.1: fuera de 0–10 o con más de un decimal, error."""
    torneo = torneo_base(4)
    with pytest.raises(ErrorDominio):
        registrar_valoracion(torneo, "J01", "1", nota, "", MOMENTO)
