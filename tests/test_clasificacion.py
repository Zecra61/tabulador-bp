"""Pruebas de actuaciones y clasificaciones de equipos (§7) y oradores (§8)."""

from __future__ import annotations

import pytest

from tabulador.dominio import clasificacion
from tabulador.dominio.modelo import EstadoRonda, Orador, ResultadoSala, Torneo
from tests.fabrica import (
    anadir_equipo,
    jugar_ronda,
    poner_draw,
    poner_resultado,
    torneo_base,
)


def _escenario_criterios() -> Torneo:
    """Caso hecho a mano en que decide cada criterio de §7.

    Ronda 1 cerrada: Sala 1 = Equipo 1–4; Sala 2 = Equipo 5, 6, 7 y Swing A; Equipo 8
    ausente. En las dos salas el orden de puestos es AG, AO, BG, BO.
    - Equipo 1 y Equipo 5 (3 puntos): decide la media de orador (80 vs 78).
    - Equipo 6 y Equipo 2 (2 puntos, misma media 77): decide la fuerza de oponentes,
      porque el swing no cuenta (2,00 vs 1,33).
    - Equipo 7 y Equipo 3 (1 punto, misma media 76): fuerza (2,50 vs 1,67).
    - Equipo 4 y Equipo 8 (0 puntos): media (75 vs 50 de la ausencia).
    """
    torneo = torneo_base(8)
    swing = anadir_equipo(torneo, swing="A")
    poner_draw(torneo, "1", [["E01", "E02", "E03", "E04"], ["E05", "E06", "E07", swing.id]])
    poner_resultado(torneo, "1", "S1", [1, 2, 3, 4], [(80, 80), (77, 77), (76, 76), (75, 75)])
    poner_resultado(torneo, "1", "S2", [1, 2, 3, 4], [(78, 78), (77, 77), (76, 76), (70, 70)])
    torneo.ronda("1").estado = EstadoRonda.CERRADA
    return torneo


def _fila(filas: list[clasificacion.FilaEquipo], equipo: str) -> clasificacion.FilaEquipo:
    return next(f for f in filas if f.equipo == equipo)


# ── Clasificación de equipos (§7) ──────────────────────────────────────────


def test_orden_por_cada_criterio():
    """§7: puntos → media de orador → fuerza de oponentes, en el caso hecho a mano."""
    filas = clasificacion.clasificar_equipos(_escenario_criterios())
    assert [f.equipo for f in filas] == ["E01", "E05", "E06", "E02", "E07", "E03", "E04", "E08"]
    assert [f.puesto for f in filas] == list(range(1, 9))
    assert [f.puntos for f in filas] == [3, 3, 2, 2, 1, 1, 0, 0]


def test_desempate_dice_el_criterio_y_los_valores():
    """§7 transparencia: junto a cada empatado a puntos, criterio y valores."""
    filas = clasificacion.clasificar_equipos(_escenario_criterios())
    eq1, eq5, eq6, eq2, eq7, _, eq4, eq8 = filas
    assert eq1.criterio == "media de orador"
    assert eq1.desempate == "por delante de Equipo 5 por media de orador: 80,00 vs 78,00"
    assert eq6.criterio == "fuerza de oponentes"
    assert eq6.desempate == "por delante de Equipo 2 por fuerza de oponentes: 2,00 vs 1,33"
    assert eq7.desempate == "por delante de Equipo 3 por fuerza de oponentes: 2,50 vs 1,67"
    assert eq4.desempate == "por delante de Equipo 8 por media de orador: 75,00 vs 50,00"
    # Sin empate a puntos con el siguiente no hay desempate que explicar.
    for fila in (eq5, eq2, eq8):
        assert fila.criterio is None and fila.desempate is None


def test_decide_el_sorteo_fijo():
    """§7.4: con todo lo demás igual decide el número de sorteo, menor primero."""
    torneo = torneo_base(8)
    jugar_ronda(torneo, "1", [["E01", "E02", "E03", "E04"], ["E05", "E06", "E07", "E08"]])
    torneo.equipo("E01").sorteo, torneo.equipo("E05").sorteo = 5, 1
    filas = clasificacion.clasificar_equipos(torneo)
    assert [f.equipo for f in filas[:2]] == ["E05", "E01"]
    assert filas[0].criterio == "sorteo"
    assert filas[0].desempate == "por delante de Equipo 1 por sorteo: 1 vs 5"


def test_sin_rondas_cerradas_decide_el_sorteo():
    """§7: con 0 clasificatorias cerradas todos tienen 0 y decide el sorteo."""
    torneo = torneo_base(4)
    filas = clasificacion.clasificar_equipos(torneo)
    assert [f.equipo for f in filas] == ["E01", "E02", "E03", "E04"]
    assert all(f.puntos == 0 and f.rondas == 0 for f in filas)
    assert filas[0].desempate == "por delante de Equipo 2 por sorteo: 1 vs 2"


def test_media_y_fuerza_en_la_fila():
    """§7.2 y §7.3: la fila muestra media de orador, fuerza y rondas contadas."""
    filas = clasificacion.clasificar_equipos(_escenario_criterios())
    eq2 = _fila(filas, "E02")
    assert eq2.media_orador == 77.0
    assert eq2.fuerza_oponentes == pytest.approx(4 / 3)
    assert eq2.rondas == 1
    assert _fila(filas, "E08").rondas == 1  # la ausencia también es una ronda


def test_fuerza_con_puntos_actuales_y_encuentros_repetidos():
    """§7.3: puntos actuales de los oponentes; quien coincide dos veces cuenta dos."""
    torneo = torneo_base(8)
    jugar_ronda(torneo, "1", [["E01", "E02", "E03", "E04"], ["E05", "E06", "E07", "E08"]])
    jugar_ronda(torneo, "2", [["E01", "E05", "E02", "E06"], ["E03", "E07", "E04", "E08"]])
    # Puntos tras dos rondas: E01 6, E02 3, E04 1, E07 3, E08 0. Equipo 3 se
    # enfrentó a E01, E02, E04 y después a E07, E04, E08: Equipo 4 cuenta dos veces.
    eq3 = _fila(clasificacion.clasificar_equipos(torneo), "E03")
    assert eq3.puntos == 4
    assert eq3.fuerza_oponentes == pytest.approx((6 + 3 + 1 + 3 + 1 + 0) / 6)


def test_sin_oponentes_reales_usa_la_media_de_todos():
    """§7.3: sin oponentes reales, media de puntos de todos los equipos reales."""
    torneo = torneo_base(5)
    swings = [anadir_equipo(torneo, swing=letra).id for letra in "ABC"]
    poner_draw(torneo, "1", [["E01", "E02", "E03", "E04"], ["E05", *swings]])
    poner_resultado(torneo, "1", "S1", [1, 2, 3, 4], [(75, 75)] * 4)
    poner_resultado(torneo, "1", "S2", [1, 2, 3, 4], [(75, 75)] * 4)
    torneo.ronda("1").estado = EstadoRonda.CERRADA
    eq5 = _fila(clasificacion.clasificar_equipos(torneo), "E05")
    assert eq5.fuerza_oponentes == pytest.approx((3 + 2 + 1 + 0 + 3) / 5)


def test_swings_fuera_de_la_clasificacion():
    """§0, §7: los swings nunca aparecen en la clasificación de equipos."""
    filas = clasificacion.clasificar_equipos(_escenario_criterios())
    assert "E09" not in {f.equipo for f in filas}


def test_desactivado_sale_pero_cuenta_como_oponente():
    """Decisión C3: el retirado sale de la clasificación; sus puntos siguen en la fuerza."""
    torneo = _escenario_criterios()
    torneo.equipo("E01").activo = False
    filas = clasificacion.clasificar_equipos(torneo)
    assert "E01" not in {f.equipo for f in filas}
    assert filas[0].equipo == "E05"
    assert _fila(filas, "E02").fuerza_oponentes == pytest.approx(4 / 3)


def test_puntos_por_puesto_configurables():
    """§2: los puntos de equipo salen de `config.puntos_por_puesto`."""
    torneo = _escenario_criterios()
    torneo.config.puntos_por_puesto = [5, 3, 1, 0]
    assert [f.puntos for f in clasificacion.clasificar_equipos(torneo)[:4]] == [5, 5, 3, 3]


def test_ronda_no_cerrada_no_cuenta():
    """§7: solo cuentan las clasificatorias cerradas."""
    torneo = _escenario_criterios()
    torneo.ronda("1").estado = EstadoRonda.APROBADA
    assert all(f.puntos == 0 for f in clasificacion.clasificar_equipos(torneo))


def test_la_final_no_cuenta():
    """§6.4: nada de la final cuenta para ninguna clasificación."""
    torneo = _escenario_criterios()
    antes_equipos = clasificacion.clasificar_equipos(torneo)
    antes_oradores = clasificacion.clasificar_oradores(torneo)
    poner_draw(torneo, "F", [["E08", "E04", "E03", "E07"]])
    poner_resultado(torneo, "F", "S1", [1, 2, 3, 4], [(100, 100)] * 4)
    torneo.ronda("F").estado = EstadoRonda.CERRADA
    assert clasificacion.clasificar_equipos(torneo) == antes_equipos
    assert clasificacion.clasificar_oradores(torneo) == antes_oradores


def test_explicar_separacion_por_puntos_y_por_desempate():
    """§4.9, §7: texto con los nombres de los dos equipos y el criterio."""
    torneo = _escenario_criterios()
    filas = clasificacion.clasificar_equipos(torneo)
    eq1, eq5, eq6 = filas[:3]
    assert (
        clasificacion.explicar_separacion(torneo, eq5, eq6)
        == "Equipo 5 por delante de Equipo 6 por puntos: 3 vs 2"
    )
    assert (
        clasificacion.explicar_separacion(torneo, eq1, eq5)
        == "Equipo 1 por delante de Equipo 5 por media de orador: 80,00 vs 78,00"
    )


# ── Actuaciones y ausencias (§4.2, §6) ─────────────────────────────────────


def test_ausente_suma_cero_y_puntos_de_ausencia():
    """§4.2: un equipo ausente obtiene 0 puntos y 50 para cada orador."""
    acts = clasificacion.actuaciones(_escenario_criterios())
    eq8 = next(a for a in acts if a.equipo == "E08")
    assert eq8.ausente and eq8.puntos == 0 and eq8.puesto is None
    assert eq8.sala is None and eq8.posicion is None and eq8.oponentes == ()
    assert eq8.oradores == (("O15", 50), ("O16", 50))
    assert acts[-1] == eq8  # ausentes al final


def test_ausencia_usa_los_oradores_congelados():
    """Decisión C2: una sustitución posterior no cambia quién recibió la ausencia."""
    torneo = _escenario_criterios()
    torneo.ronda("1").ausentes.oradores["E08"] = ["O15", "O16"]
    torneo.oradores.append(Orador("O99", "Sustituto", "E08"))
    torneo.orador("O15").activo = False
    torneo.equipo("E08").oradores = ["O99", "O16"]
    eq8 = next(a for a in clasificacion.actuaciones(torneo) if a.equipo == "E08")
    assert eq8.oradores == (("O15", 50), ("O16", 50))


def test_puntos_de_ausencia_configurables():
    """§4.2: los puntos de ausencia salen de la configuración."""
    torneo = _escenario_criterios()
    torneo.config.puntos_ausencia = 55
    eq8 = next(a for a in clasificacion.actuaciones(torneo) if a.equipo == "E08")
    assert {p for _, p in eq8.oradores} == {55}


def test_actuaciones_de_una_sala():
    """§6: sala, posición, puesto, puntos, oradores y oponentes (reales y swings)."""
    acts = clasificacion.actuaciones(_escenario_criterios())
    eq6 = next(a for a in acts if a.equipo == "E06")
    assert (eq6.ronda, eq6.sala, eq6.posicion, eq6.puesto, eq6.puntos) == (
        "1",
        "S2",
        "AO",
        2,
        2,
    )
    assert eq6.oradores == (("O11", 77), ("O12", 77))
    assert eq6.oponentes == ("E05", "E07", "E09")
    assert [a.equipo for a in acts[:4]] == ["E01", "E02", "E03", "E04"]


def test_actuaciones_de_rondas_pedidas_sin_cerrar():
    """§6: con claves explícitas salen las salas con resultado; sin ausentes si no está cerrada."""
    torneo = torneo_base(8)
    poner_draw(torneo, "1", [["E01", "E02", "E03", "E04"], ["E05", "E06", "E07", "E08"]])
    poner_resultado(torneo, "1", "S2", [1, 2, 3, 4], [(75, 75)] * 4)
    acts = clasificacion.actuaciones(torneo, ["1"])
    assert [a.equipo for a in acts] == ["E05", "E06", "E07", "E08"]
    assert clasificacion.actuaciones(torneo) == []


def test_actuaciones_de_la_final_con_solo_ganador():
    """§6.4: en la final puede faltar el puesto; entonces no hay puesto ni puntos."""
    torneo = torneo_base(4)
    ronda = poner_draw(torneo, "F", [["E01", "E02", "E03", "E04"]])
    ronda.salas[0].resultado = ResultadoSala(puestos={"E03": 1})
    acts = clasificacion.actuaciones(torneo, ["F"])
    assert [(a.equipo, a.puesto, a.puntos, a.oradores) for a in acts] == [
        ("E01", None, 0, ()),
        ("E02", None, 0, ()),
        ("E03", 1, 3, ()),
        ("E04", None, 0, ()),
    ]


# ── Clasificación de oradores (§8) ─────────────────────────────────────────


def _escenario_oradores() -> Torneo:
    """Medias: O01 90; O02 y O03 85; O04 80; O05, O06 y O07 75; el resto 60."""
    torneo = torneo_base(8)
    poner_draw(torneo, "1", [["E01", "E02", "E03", "E04"], ["E05", "E06", "E07", "E08"]])
    poner_resultado(torneo, "1", "S1", [1, 2, 3, 4], [(90, 85), (85, 80), (75, 75), (75, 60)])
    poner_resultado(torneo, "1", "S2", [1, 2, 3, 4], [(60, 60)] * 4)
    torneo.ronda("1").estado = EstadoRonda.CERRADA
    return torneo


def test_oradores_puestos_compartidos():
    """§8: empate exacto ⇒ puesto compartido (1, 2, 2, 4…)."""
    filas = clasificacion.clasificar_oradores(_escenario_oradores())
    puestos = {f.orador: f.puesto for f in filas}
    assert [puestos[f"O0{i}"] for i in range(1, 9)] == [1, 2, 2, 4, 5, 5, 5, 8]
    assert [f.puesto for f in filas] == sorted(f.puesto for f in filas)


def test_oradores_premiados_con_empate_en_el_quinto():
    """§8: premiados todos los de puesto ≤ 5, aunque sean más de cinco."""
    filas = clasificacion.clasificar_oradores(_escenario_oradores())
    assert {f.orador for f in filas if f.premiado} == {f"O0{i}" for i in range(1, 8)}


def test_oradores_orden_por_nombre_a_igualdad():
    """§8: a igual media, orden por nombre."""
    filas = clasificacion.clasificar_oradores(_escenario_oradores())
    empatados = [f.orador for f in filas if f.puesto == 2]
    assert empatados == ["O02", "O03"]  # «Equipo 1 · 2» antes que «Equipo 2 · 1»


def test_oradores_ausencias_cuentan():
    """§8: los 50 de un equipo ausente y de un orador ausente cuentan en la media."""
    torneo = _escenario_criterios()
    jugar_ronda(torneo, "2", [["E01", "E02", "E03", "E04"], ["E05", "E06", "E07", "E08"]])
    poner_resultado(torneo, "2", "S1", [1, 2, 3, 4], [(50, 80), (75, 75), (75, 75), (75, 75)])
    filas = {f.orador: f for f in clasificacion.clasificar_oradores(torneo)}
    assert filas["O15"].media == pytest.approx((50 + 75) / 2)
    assert filas["O15"].rondas == 2
    assert filas["O01"].media == pytest.approx((80 + 50) / 2)


def test_oradores_sin_swings_ni_retirados():
    """§8, decisión C3: ni oradores de swings ni de equipos desactivados."""
    torneo = _escenario_criterios()
    torneo.equipo("E02").activo = False
    oradores = {f.orador for f in clasificacion.clasificar_oradores(torneo)}
    assert "O17" not in oradores and "O18" not in oradores  # Swing A
    assert "O03" not in oradores and "O04" not in oradores  # Equipo 2
    assert len(oradores) == 14


def test_sustituto_y_sustituido_por_separado():
    """§3.2, §8: el sustituido conserva sus rondas; el sustituto acumula las suyas."""
    torneo = torneo_base(4)
    jugar_ronda(torneo, "1", [["E01", "E02", "E03", "E04"]])
    torneo.oradores.append(Orador("O99", "Nueva", "E01"))
    torneo.orador("O01").activo = False
    torneo.equipo("E01").oradores = ["O99", "O02"]
    jugar_ronda(torneo, "2", [["E02", "E01", "E03", "E04"]], puntos_base=60)
    filas = {f.orador: f for f in clasificacion.clasificar_oradores(torneo)}
    assert (filas["O01"].media, filas["O01"].rondas) == (78.0, 1)
    assert (filas["O99"].media, filas["O99"].rondas) == (62.0, 1)
    assert (filas["O02"].media, filas["O02"].rondas) == (70.0, 2)
    assert filas["O99"].equipo == "E01"


# ── Finalistas (§7 «Final») ────────────────────────────────────────────────


def test_finalistas_los_cuatro_primeros():
    """§7 «Final»: los 4 primeros de la clasificación."""
    torneo = _escenario_criterios()
    assert clasificacion.finalistas(torneo) == ["E01", "E05", "E06", "E02"]


def test_finalista_ausente_entra_el_siguiente():
    """Decisión C6: si un finalista falta, entra el siguiente de la clasificación."""
    torneo = _escenario_criterios()
    assert clasificacion.finalistas(torneo, excluidos={"E05"}) == ["E01", "E06", "E02", "E07"]
