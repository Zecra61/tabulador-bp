"""Pruebas del draw de equipos (especificación §4.1–§4.10 y §7 «Final»)."""

from __future__ import annotations

import copy
import math
import random
from collections import Counter
from itertools import pairwise

import pytest

from tabulador.dominio import motivos
from tabulador.dominio.clasificacion import clasificar_equipos
from tabulador.dominio.emparejamiento import (
    cambiar_nombre_sala,
    generar_draw,
    intercambiar_equipos,
    pares_repetidos,
    repeticiones,
    resortear_posiciones,
)
from tabulador.dominio.modelo import POSICIONES, Config, ErrorDominio, EstadoRonda, Torneo
from tests.fabrica import MOMENTO, cerrar_al_azar, jugar_ronda, poner_draw, torneo_base


def _equipos_draw(torneo: Torneo, clave: str) -> list[str]:
    return [e for sala in torneo.ronda(clave).salas for e in sala.equipos()]


def _es_swing(torneo: Torneo, equipo: str) -> bool:
    return torneo.equipo(equipo).swing


def _tipos(torneo: Torneo, clave: str) -> list[str]:
    return [m.tipo for m in torneo.ronda(clave).motivos]


def _textos(torneo: Torneo, clave: str, tipo: str) -> list[str]:
    return [m.texto for m in torneo.ronda(clave).motivos if m.tipo == tipo]


def _torneo_tres_rondas(evitar: bool) -> Torneo:
    """8 equipos con dos rondas jugadas: Equipo 4 y Equipo 7 empatan a 3 puntos en la frontera.

    Tras las dos rondas el corte pone a Equipo 4 en la sala 1 (8 repeticiones);
    cambiarlo por Equipo 7, con los mismos puntos, deja 4 (§4.5).
    """
    torneo = torneo_base(8, rondas=3, config=Config(evitar_repeticiones=evitar))
    jugar_ronda(torneo, "1", [["E01", "E02", "E03", "E04"], ["E05", "E06", "E07", "E08"]])
    jugar_ronda(torneo, "2", [["E03", "E08", "E01", "E06"], ["E04", "E07", "E05", "E02"]])
    return torneo


# ── Requisitos (§4.1) ──────────────────────────────────────────────────────


def test_ronda_2_exige_la_ronda_1_cerrada() -> None:
    """§4.1: la ronda r ≥ 2 necesita la anterior cerrada."""
    torneo = torneo_base(8)
    with pytest.raises(ErrorDominio):
        generar_draw(torneo, "2", 1, MOMENTO)


def test_ronda_1_exige_dos_equipos_presentes() -> None:
    """§4.1: ronda 1 con menos de 2 equipos presentes no se genera."""
    torneo = torneo_base(2)
    torneo.ronda("1").ausentes.equipos = ["E01"]
    with pytest.raises(ErrorDominio):
        generar_draw(torneo, "1", 1, MOMENTO)


def test_no_se_regenera_un_draw_aprobado() -> None:
    """§4.10: solo se genera desde «sin draw» o borrador."""
    torneo = torneo_base(8)
    generar_draw(torneo, "1", 1, MOMENTO)
    torneo.ronda("1").estado = EstadoRonda.APROBADA
    with pytest.raises(ErrorDominio):
        generar_draw(torneo, "1", 2, MOMENTO)


# ── Equipos, salas y swings (§4.2, §4.3) ───────────────────────────────────


def test_cada_presente_una_vez_y_ausentes_ninguna() -> None:
    """§4.2: cada equipo presente aparece exactamente una vez; los ausentes, ninguna."""
    torneo = torneo_base(14)
    torneo.ronda("1").ausentes.equipos = ["E03", "E09"]
    generar_draw(torneo, "1", 7, MOMENTO)
    reales = [e for e in _equipos_draw(torneo, "1") if not _es_swing(torneo, e)]
    esperados = {e.id for e in torneo.equipos_reales()} - {"E03", "E09"}
    assert Counter(reales) == Counter(esperados)


@pytest.mark.parametrize("n", range(2, 42))
def test_salas_y_swings_segun_participantes(n: int) -> None:
    """§4.2–§4.3: salas = ⌈n/4⌉, swings = 4·salas − n, y solo en la última sala."""
    torneo = torneo_base(n)
    generar_draw(torneo, "1", n, MOMENTO)
    salas = torneo.ronda("1").salas
    n_salas = math.ceil(n / 4)
    assert len(salas) == n_salas
    swings = [e for e in _equipos_draw(torneo, "1") if _es_swing(torneo, e)]
    assert len(swings) == 4 * n_salas - n
    for sala in salas[:-1]:
        assert not any(_es_swing(torneo, e) for e in sala.equipos())
    assert all(swing in salas[-1].equipos() for swing in swings)


def test_swings_con_nombre_y_reutilizados() -> None:
    """§4.2: los swings se llaman «Swing A»…, sus oradores «Swing A · 1»/«· 2», y se reutilizan."""
    torneo = torneo_base(13)
    generar_draw(torneo, "1", 1, MOMENTO)
    swings = [e for e in torneo.equipos if e.swing]
    assert [s.nombre for s in swings] == ["Swing A", "Swing B", "Swing C"]
    assert [torneo.nombre(o) for o in swings[0].oradores] == ["Swing A · 1", "Swing A · 2"]
    assert all(s.sorteo is None for s in swings)
    total = len(torneo.equipos)
    generar_draw(torneo, "1", 2, MOMENTO)
    assert len(torneo.equipos) == total


def test_solo_se_crean_los_swings_necesarios() -> None:
    """§4.2: los swings se crean solo cuando hacen falta."""
    torneo = torneo_base(15)
    generar_draw(torneo, "1", 1, MOMENTO)
    assert [e.nombre for e in torneo.equipos if e.swing] == ["Swing A"]


def test_misma_semilla_mismo_draw() -> None:
    """§4.3, §4.9: con la misma semilla el draw (equipos, posiciones y jueces) se repite."""
    a, b = torneo_base(14), torneo_base(14)
    generar_draw(a, "1", 1234, MOMENTO)
    generar_draw(b, "1", 1234, MOMENTO)
    assert a.ronda("1").salas == b.ronda("1").salas
    assert a.ronda("1").semilla == 1234


def test_distinta_semilla_normalmente_distinto() -> None:
    """§4.3: la ronda 1 es aleatoria: semillas distintas dan draws distintos."""
    draws = set()
    for semilla in range(5):
        torneo = torneo_base(14)
        generar_draw(torneo, "1", semilla, MOMENTO)
        draws.add(tuple(_equipos_draw(torneo, "1")))
    assert len(draws) > 1


def test_motivo_generacion_con_semilla_primero() -> None:
    """§4.9: cada generación empieza con un motivo GENERACION con la semilla."""
    torneo = torneo_base(8)
    generar_draw(torneo, "1", 987, MOMENTO)
    primero = torneo.ronda("1").motivos[0]
    assert primero.tipo == motivos.GENERACION
    assert "987" in primero.texto
    assert torneo.ronda("1").estado is EstadoRonda.BORRADOR
    assert motivos.CORTE in _tipos(torneo, "1")


def test_regenerar_descarta_los_motivos_anteriores() -> None:
    """§4.9, U1: tras regenerar solo quedan los motivos del draw vigente."""
    torneo = torneo_base(14)
    ronda = torneo.ronda("1")
    ronda.ausentes.equipos = ["E03"]
    generar_draw(torneo, "1", 1, MOMENTO)
    ronda.motivos.append(motivos.nuevo(motivos.MANUAL, "cambio manual: viejo", MOMENTO))
    generar_draw(torneo, "1", 2, MOMENTO)
    textos = [m.texto for m in ronda.motivos]
    assert [m.tipo for m in ronda.motivos].count(motivos.GENERACION) == 1
    assert "semilla 2" in textos[0]
    assert "Equipo 3" in textos[1]  # La disponibilidad usada va justo después.
    assert not any("viejo" in t or "semilla 1 " in t for t in textos)


# ── Rondas siguientes por fuerza (§4.4) ────────────────────────────────────


@pytest.mark.parametrize("semilla", range(6))
def test_ronda_2_sala_k_nunca_peor_que_k_mas_1(semilla: int) -> None:
    """§4.4: sin §4.5, los equipos de la sala k tienen mejor clasificación que los de k+1."""
    torneo = torneo_base(18, config=Config(evitar_repeticiones=False))
    generar_draw(torneo, "1", semilla, MOMENTO)
    cerrar_al_azar(torneo, "1", random.Random(semilla))
    generar_draw(torneo, "2", semilla, MOMENTO)
    puesto = {f.equipo: f.puesto for f in clasificar_equipos(torneo)}
    salas = torneo.ronda("2").salas
    for arriba, abajo in pairwise(salas):
        peor_arriba = max(puesto[e] for e in arriba.equipos() if not _es_swing(torneo, e))
        mejor_abajo = min(puesto[e] for e in abajo.equipos() if not _es_swing(torneo, e))
        assert peor_arriba < mejor_abajo
    assert all(not _es_swing(torneo, e) for s in salas[:-1] for e in s.equipos())


def test_ronda_2_motivo_de_frontera_empatada() -> None:
    """§4.9: se explica qué criterio separó a los empatados a puntos en una frontera."""
    torneo = _torneo_tres_rondas(evitar=False)
    generar_draw(torneo, "3", 1, MOMENTO)
    fronteras = _textos(torneo, "3", motivos.DESEMPATE)
    assert len(fronteras) == 1
    assert "Equipo 4 por delante de Equipo 7" in fronteras[0]


# ── Evitar repeticiones (§4.5) ─────────────────────────────────────────────


def test_repeticiones_sin_evitar() -> None:
    """§4.5: desactivado, se deja el corte tal cual aunque repita."""
    torneo = _torneo_tres_rondas(evitar=False)
    generar_draw(torneo, "3", 1, MOMENTO)
    assert "E04" in torneo.ronda("3").sala("S1").equipos()
    assert repeticiones(torneo, "3") == 8
    assert motivos.REPETICIONES not in _tipos(torneo, "3")


def test_evitar_repeticiones_intercambia_mismos_puntos_contiguas() -> None:
    """§4.5: se intercambia Equipo 4 por Equipo 7 (mismos puntos, salas contiguas)
    y queda anotado."""
    torneo = _torneo_tres_rondas(evitar=True)
    generar_draw(torneo, "3", 1, MOMENTO)
    ronda = torneo.ronda("3")
    assert "E07" in ronda.sala("S1").equipos()
    assert "E04" in ronda.sala("S2").equipos()
    assert repeticiones(torneo, "3") == 4
    textos = _textos(torneo, "3", motivos.REPETICIONES)
    assert any("Equipo 4" in t and "Equipo 7" in t and "8 → 4" in t for t in textos)


@pytest.mark.parametrize("semilla", range(8))
def test_evitar_repeticiones_nunca_empeora_ni_cambia_niveles(semilla: int) -> None:
    """§4.5: nunca aumenta repeticiones, no cambia los puntos de cada sala ni mueve swings."""
    historia = torneo_base(22, rondas=3, config=Config(evitar_repeticiones=False))
    for clave in ("1", "2"):
        generar_draw(historia, clave, semilla, MOMENTO)
        cerrar_al_azar(historia, clave, random.Random(semilla + int(clave)))
    resultados = {}
    for evitar in (False, True):
        torneo = copy.deepcopy(historia)
        torneo.config.evitar_repeticiones = evitar
        generar_draw(torneo, "3", semilla, MOMENTO)
        puntos = {f.equipo: f.puntos for f in clasificar_equipos(torneo)}
        salas = torneo.ronda("3").salas
        niveles = [sorted(puntos.get(e, -1) for e in sala.equipos()) for sala in salas]
        swings = [sorted(e for e in s.equipos() if _es_swing(torneo, e)) for s in salas]
        resultados[evitar] = (repeticiones(torneo, "3"), niveles, swings)
    assert resultados[True][0] <= resultados[False][0]
    assert resultados[True][1] == resultados[False][1]
    assert resultados[True][2] == resultados[False][2]


# ── Posiciones y nombres (§4.6, §4.7) ──────────────────────────────────────


def test_posiciones_son_permutacion() -> None:
    """§4.6: cada sala tiene AG, AO, BG y BO con cuatro equipos distintos."""
    torneo = torneo_base(14)
    generar_draw(torneo, "1", 3, MOMENTO)
    for sala in torneo.ronda("1").salas:
        assert list(sala.posiciones) == list(POSICIONES)
        assert len(set(sala.posiciones.values())) == 4


def test_ids_orden_y_nombres_de_sala() -> None:
    """§4.7: las salas reciben los nombres de la lista en orden; ids S1… y orden 1…."""
    torneo = torneo_base(12)
    torneo.datos.salas = ["Aula 3", "Aula 1", "Aula 2"]
    generar_draw(torneo, "1", 1, MOMENTO)
    salas = torneo.ronda("1").salas
    assert [s.nombre for s in salas] == ["Aula 3", "Aula 1", "Aula 2"]
    assert [s.id for s in salas] == ["S1", "S2", "S3"]
    assert [s.orden for s in salas] == [1, 2, 3]


def test_nombres_de_sala_se_amplian_si_faltan() -> None:
    """§2, §4.7: si faltan nombres se añaden «Sala k» con números libres."""
    torneo = torneo_base(16)
    torneo.datos.salas = ["Sala 1", "Sala 3"]
    generar_draw(torneo, "1", 1, MOMENTO)
    assert [s.nombre for s in torneo.ronda("1").salas] == ["Sala 1", "Sala 3", "Sala 2", "Sala 4"]
    assert torneo.datos.salas == ["Sala 1", "Sala 3", "Sala 2", "Sala 4"]


# ── Final (§7 «Final», C6) ─────────────────────────────────────────────────


def _torneo_clasificatorias_cerradas() -> Torneo:
    torneo = torneo_base(8, rondas=1)
    jugar_ronda(torneo, "1", [["E01", "E02", "E03", "E04"], ["E05", "E06", "E07", "E08"]])
    return torneo


def test_final_exige_clasificatorias_cerradas() -> None:
    """§7: la final solo se genera con todas las clasificatorias cerradas."""
    torneo = torneo_base(8)
    with pytest.raises(ErrorDominio):
        generar_draw(torneo, "F", 1, MOMENTO)


def test_final_con_los_cuatro_primeros() -> None:
    """§7: la final la juegan los 4 primeros, posiciones al azar, en una sola sala."""
    torneo = _torneo_clasificatorias_cerradas()
    generar_draw(torneo, "F", 5, MOMENTO)
    final = torneo.ronda("F")
    assert len(final.salas) == 1
    primeros = [f.equipo for f in clasificar_equipos(torneo)][:4]
    assert set(final.salas[0].equipos()) == set(primeros)
    assert list(final.salas[0].posiciones) == list(POSICIONES)
    assert final.estado is EstadoRonda.BORRADOR


def test_final_con_finalista_ausente_entra_el_siguiente() -> None:
    """C6: si un finalista está ausente entra el siguiente y queda en los motivos."""
    torneo = _torneo_clasificatorias_cerradas()
    orden = [f.equipo for f in clasificar_equipos(torneo)]
    torneo.ronda("F").ausentes.equipos = [orden[0]]
    generar_draw(torneo, "F", 5, MOMENTO)
    assert set(torneo.ronda("F").salas[0].equipos()) == set(orden[1:5])
    avisos = _textos(torneo, "F", motivos.AVISO)
    assert any(torneo.nombre(orden[4]) in t for t in avisos)


# ── Operaciones manuales (§4.10) ───────────────────────────────────────────


def _borrador(n: int = 8) -> Torneo:
    torneo = torneo_base(n)
    generar_draw(torneo, "1", 11, MOMENTO)
    return torneo


def test_intercambiar_equipos_de_salas_distintas() -> None:
    """§4.10: se intercambian sala y posición, con motivo «cambio manual: …»."""
    torneo = _borrador()
    s1, s2 = torneo.ronda("1").salas
    a, b = s1.posiciones["AG"], s2.posiciones["BO"]
    intercambiar_equipos(torneo, "1", a, b, MOMENTO)
    assert s1.posiciones["AG"] == b
    assert s2.posiciones["BO"] == a
    texto = _textos(torneo, "1", motivos.MANUAL)[-1]
    assert texto.startswith(
        f"cambio manual: intercambiados {torneo.nombre(a)} y {torneo.nombre(b)}"
    )


def test_intercambiar_equipos_misma_sala() -> None:
    """§4.10: también dentro de la misma sala (cambian de posición)."""
    torneo = _borrador()
    sala = torneo.ronda("1").salas[0]
    a, b = sala.posiciones["AG"], sala.posiciones["AO"]
    intercambiar_equipos(torneo, "1", a, b, MOMENTO)
    assert (sala.posiciones["AG"], sala.posiciones["AO"]) == (b, a)


def test_intercambiar_equipos_errores() -> None:
    """§4.10: el mismo equipo, uno fuera del draw o una ronda no en borrador fallan."""
    torneo = torneo_base(9)
    torneo.ronda("1").ausentes.equipos = ["E09"]
    generar_draw(torneo, "1", 1, MOMENTO)
    with pytest.raises(ErrorDominio):
        intercambiar_equipos(torneo, "1", "E01", "E01", MOMENTO)
    with pytest.raises(ErrorDominio):
        intercambiar_equipos(torneo, "1", "E01", "E09", MOMENTO)
    torneo.ronda("1").estado = EstadoRonda.APROBADA
    with pytest.raises(ErrorDominio):
        intercambiar_equipos(torneo, "1", "E01", "E02", MOMENTO)


def test_resortear_posiciones() -> None:
    """§4.6, §4.10: mismos equipos en otra permutación; la semilla queda en el motivo."""
    torneo = _borrador()
    sala = torneo.ronda("1").salas[0]
    antes = set(sala.equipos())
    resortear_posiciones(torneo, "1", "S1", 4242, MOMENTO)
    assert set(sala.equipos()) == antes
    assert list(sala.posiciones) == list(POSICIONES)
    texto = _textos(torneo, "1", motivos.MANUAL)[-1]
    assert texto.startswith("cambio manual:")
    assert "4242" in texto


def test_cambiar_nombre_sala_intercambia() -> None:
    """§4.10: elegir otro nombre de la lista intercambia con la fila que lo tenía."""
    torneo = _borrador()
    cambiar_nombre_sala(torneo, "1", "S1", "Sala 2", MOMENTO)
    assert [s.nombre for s in torneo.ronda("1").salas] == ["Sala 2", "Sala 1"]
    assert _textos(torneo, "1", motivos.MANUAL)[-1].startswith("cambio manual:")


def test_cambiar_nombre_sala_no_de_la_lista() -> None:
    """§4.10: solo se eligen nombres de la lista de salas."""
    torneo = _borrador()
    with pytest.raises(ErrorDominio):
        cambiar_nombre_sala(torneo, "1", "S1", "Aula Magna", MOMENTO)


def test_pares_repetidos_dice_que_pares_y_en_que_sala() -> None:
    """§4.9, U8: cada repetición es un par de reales que ya compartió sala; los
    swings no cuentan. Una sala con tres que ya se vieron cuenta tres pares."""
    torneo = torneo_base(8)
    jugar_ronda(torneo, "1", [["E01", "E02", "E03", "E04"], ["E05", "E06", "E07", "E08"]])
    poner_draw(
        torneo,
        "2",
        [["E01", "E02", "E03", "E05"], ["E04", "E06", "E07", "E08"]],
        estado=EstadoRonda.BORRADOR,
    )
    pares = pares_repetidos(torneo, "2")
    assert pares[:3] == [
        ("E01", "E02", "Sala 1"),
        ("E01", "E03", "Sala 1"),
        ("E02", "E03", "Sala 1"),
    ]
    assert ("E06", "E07", "Sala 2") in pares
    assert len(pares) == repeticiones(torneo, "2") == 6
