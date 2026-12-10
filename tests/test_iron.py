"""Pruebas del iron: un orador ausente y su compañero con los dos discursos (§6.1, U4, M1).

Lectura del formulario, avisos de §6.3, clasificación de equipos y oradores
(§7.2, §8) y límite de rondas en iron para ir a la final (§7).
"""

from __future__ import annotations

import pytest

from tabulador.dominio import clasificacion, rondas
from tabulador.dominio.emparejamiento import generar_draw
from tabulador.dominio.modelo import Config, EstadoRonda, Iron, Torneo
from tabulador.dominio.validacion import EntradaResultado, leer_resultado
from tests.fabrica import (
    MOMENTO,
    anadir_equipo,
    jugar_ronda,
    poner_draw,
    poner_resultado,
    torneo_base,
)

SALA = ["E01", "E02", "E03", "E04"]
"""Sala de las pruebas: Equipo 1 (AG), Equipo 2 (AO), Equipo 3 (BG), Equipo 4 (BO)."""

PUNTOS = {"E01": ("80", "80"), "E02": ("77", "77"), "E03": ("76", "76"), "E04": ("75", "75")}


def _torneo(clave: str = "1") -> Torneo:
    torneo = torneo_base(4)
    poner_draw(torneo, clave, [SALA])
    return torneo


def _entrada(
    torneo: Torneo,
    *,
    ausentes: dict[str, list[bool]],
    segundos: dict[str, list[str]],
    puntos: dict[str, tuple[str, str]] | None = None,
    puestos: tuple[str, ...] = ("1", "2", "3", "4"),
) -> EntradaResultado:
    """Formulario completo en orden AG…BO con casillas de iron."""
    puntos = {**PUNTOS, **(puntos or {})}
    oradores = {}
    for equipo in SALA:
        o1, o2 = torneo.equipo(equipo).oradores
        oradores[equipo] = [(o1, puntos[equipo][0]), (o2, puntos[equipo][1])]
    return EntradaResultado(
        puestos=dict(zip(SALA, puestos, strict=True)),
        oradores=oradores,
        ausentes=ausentes,
        segundos=segundos,
    )


def _leer(torneo: Torneo, entrada: EntradaResultado, clave: str = "1"):
    ronda = torneo.ronda(clave)
    return leer_resultado(torneo, ronda, ronda.salas[0], entrada)


# ── Lectura (§6.1, §6.2) ───────────────────────────────────────────────────


def test_iron_guarda_mejor_discurso_y_ausencia():
    """§6.1: el ausente recibe 50 (aunque se escribiera otra cosa) y el presente,
    su mejor discurso; los dos discursos quedan en `iron`."""
    torneo = _torneo()
    entrada = _entrada(
        torneo,
        ausentes={"E02": [False, True]},
        segundos={"E02": ["79", ""]},
        puntos={"E02": ("76", "99")},
    )
    resultado, validacion = _leer(torneo, entrada)
    assert validacion.valida, validacion.errores
    assert resultado.oradores["E02"] == {"O03": 79, "O04": 50}
    assert list(resultado.oradores["E02"]) == ["O03", "O04"]  # orden de las filas
    assert resultado.iron == {"E02": Iron("O03", [76, 79])}
    assert resultado.discursos("E02") == [76, 79]


def test_iron_del_segundo_orador():
    """§6.1: si falta el primero, el segundo hace los dos discursos."""
    torneo = _torneo()
    entrada = _entrada(torneo, ausentes={"E01": [True, False]}, segundos={"E01": ["", "82"]})
    resultado, validacion = _leer(torneo, entrada)
    assert validacion.valida, validacion.errores
    assert resultado.oradores["E01"] == {"O01": 50, "O02": 82}
    assert resultado.iron["E01"] == Iron("O02", [80, 82])


def test_puntos_de_ausencia_configurables_en_iron():
    """§2: el ausente recibe `config.puntos_ausencia`."""
    torneo = _torneo()
    torneo.config = Config(orador_min=40, puntos_ausencia=40)
    entrada = _entrada(torneo, ausentes={"E02": [False, True]}, segundos={"E02": ["77", ""]})
    resultado, _ = _leer(torneo, entrada)
    assert resultado.oradores["E02"]["O04"] == 40


@pytest.mark.parametrize(
    ("segundo", "mensaje"),
    [
        ("", "Faltan los puntos del 2.º discurso de Equipo 2 · 1."),
        ("101", "Los puntos del 2.º discurso de Equipo 2 · 1 deben estar entre 50 y 100."),
        ("7,5", "Los puntos del 2.º discurso de Equipo 2 · 1 deben ser un número entero."),
    ],
)
def test_iron_exige_el_segundo_discurso_valido(segundo: str, mensaje: str):
    """§6.1, §6.2: los dos discursos son obligatorios, enteros y en rango."""
    torneo = _torneo()
    entrada = _entrada(torneo, ausentes={"E02": [False, True]}, segundos={"E02": [segundo, ""]})
    resultado, validacion = _leer(torneo, entrada)
    assert resultado is None
    assert validacion.errores == [mensaje]


def test_iron_exige_el_primer_discurso():
    torneo = _torneo()
    entrada = _entrada(
        torneo,
        ausentes={"E02": [False, True]},
        segundos={"E02": ["77", ""]},
        puntos={"E02": ("", "")},
    )
    _, validacion = _leer(torneo, entrada)
    assert validacion.errores == ["Faltan los puntos del 1.er discurso de Equipo 2 · 1."]


def test_dos_ausentes_bloquea_y_remite_a_no_presentado():
    """§6.1: dos oradores ausentes es un equipo no presentado (§4.11)."""
    torneo = _torneo()
    entrada = _entrada(torneo, ausentes={"E02": [True, True]}, segundos={})
    resultado, validacion = _leer(torneo, entrada)
    assert resultado is None
    assert "No se presentó" in validacion.errores[0]


def test_iron_comprueba_los_oradores():
    """C12: también en un iron, los dos oradores son del equipo y distintos."""
    torneo = _torneo()
    entrada = _entrada(torneo, ausentes={"E02": [False, True]}, segundos={"E02": ["77", ""]})
    entrada.oradores["E02"][1] = ("O03", "")
    _, validacion = _leer(torneo, entrada)
    assert validacion.errores == ["Equipo 2 · 1 aparece dos veces en Equipo 2."]
    entrada.oradores["E02"][1] = ("", "")
    _, validacion = _leer(torneo, entrada)
    assert validacion.errores == ["Falta elegir el orador 2 de Equipo 2."]


def test_casilla_ausente_ignorada_si_no_hay_marca():
    """Sin casillas marcadas todo funciona como antes (también sin el campo)."""
    torneo = _torneo()
    entrada = _entrada(torneo, ausentes={"E02": [False, False]}, segundos={"E02": ["99", "99"]})
    resultado, validacion = _leer(torneo, entrada)
    assert validacion.valida
    assert resultado.iron == {}
    assert resultado.oradores["E02"] == {"O03": 77, "O04": 77}


# ── Avisos (§6.3, M1) ──────────────────────────────────────────────────────


def test_aviso_compara_los_dos_discursos():
    """M1: con 50 + mejor, Equipo 2 (2.º) «perdería» puntos y daría un falso aviso;
    con sus dos discursos (78 + 78 = 156) queda entre el 1.º y el 3.º."""
    torneo = _torneo()
    entrada = _entrada(
        torneo,
        ausentes={"E02": [False, True]},
        segundos={"E02": ["78", ""]},
        puntos={"E02": ("78", "")},
    )
    _, validacion = _leer(torneo, entrada)
    assert validacion.valida and validacion.avisos == []


def test_aviso_si_el_iron_gana_con_menos():
    torneo = _torneo()
    entrada = _entrada(
        torneo,
        ausentes={"E01": [False, True]},
        segundos={"E01": ["70", ""]},
        puntos={"E01": ("70", "")},
    )
    _, validacion = _leer(torneo, entrada)
    assert validacion.avisos[0].startswith("Victoria con menos puntos de orador: Equipo 1")


# ── Final (§6.4) ───────────────────────────────────────────────────────────


def _torneo_final() -> Torneo:
    torneo = torneo_base(4)
    poner_draw(torneo, "F", [SALA])
    return torneo


def test_final_iron_opcional():
    """§6.4: en la final, un iron sin discursos no guarda puntos del equipo."""
    torneo = _torneo_final()
    entrada = _entrada(
        torneo,
        ausentes={"E02": [False, True]},
        segundos={"E02": ["", ""]},
        puntos={"E02": ("", "")},
    )
    resultado, validacion = _leer(torneo, entrada, "F")
    assert validacion.valida, validacion.errores
    assert "E02" not in resultado.oradores and resultado.iron == {}


def test_final_iron_con_un_solo_discurso_bloquea():
    torneo = _torneo_final()
    entrada = _entrada(
        torneo, ausentes={"E02": [False, True]}, segundos={"E02": ["", ""]}, puntos={}
    )
    _, validacion = _leer(torneo, entrada, "F")
    assert validacion.errores == ["Faltan los puntos del 2.º discurso de Equipo 2 · 1."]


# ── Guardado y clasificación (§7.2, §8) ────────────────────────────────────


def _guardar_iron(torneo: Torneo, clave: str, sala_id: str, equipo: str, discursos: list[int]):
    """Convierte en iron el resultado ya puesto de `equipo`: su primer orador
    hace los dos discursos y el segundo falta."""
    resultado = torneo.ronda(clave).sala(sala_id).resultado
    o1, o2 = torneo.equipo(equipo).oradores
    resultado.oradores[equipo] = {o1: max(discursos), o2: torneo.config.puntos_ausencia}
    resultado.iron[equipo] = Iron(o1, list(discursos))


def test_guardar_resultado_con_iron_y_cerrar():
    """§6.1: el iron se guarda por el ciclo normal y la sala queda completa."""
    torneo = _torneo()
    entrada = _entrada(torneo, ausentes={"E03": [True, False]}, segundos={"E03": ["", "74"]})
    hecho = rondas.guardar_resultado_sala(torneo, "1", "S1", entrada, MOMENTO, aceptar_avisos=True)
    assert hecho.guardado
    ronda = torneo.ronda("1")
    assert ronda.estado is EstadoRonda.CERRADA
    assert ronda.salas[0].resultado.iron["E03"] == Iron("O06", [76, 74])


def test_media_de_equipo_con_los_discursos_y_ranking_con_el_mejor():
    """§7.2: el equipo cuenta sus dos discursos (76 y 70); §8: el orador presente
    cuenta con el mejor (76) y el ausente con 50."""
    torneo = torneo_base(4)
    jugar_ronda(torneo, "1", [SALA])
    _guardar_iron(torneo, "1", "S1", "E02", [76, 70])
    fila = next(f for f in clasificacion.clasificar_equipos(torneo) if f.equipo == "E02")
    assert fila.media_orador == 73.0
    assert fila.irons == 1 and fila.elegible
    oradores = {f.orador: f.media for f in clasificacion.clasificar_oradores(torneo)}
    assert (oradores["O03"], oradores["O04"]) == (76.0, 50.0)
    [actuacion] = [a for a in clasificacion.actuaciones(torneo) if a.equipo == "E02"]
    assert (actuacion.iron, actuacion.discursos) == ("O03", (76, 70))


def test_demasiados_irons_no_puede_ir_a_la_final():
    """§6.1, §7, M2: con más irons que el máximo, sigue en la clasificación pero
    no es finalista; entra el siguiente."""
    torneo = torneo_base(8, rondas=3)
    torneo.config = Config(max_iron=1)
    for clave in ("1", "2", "3"):
        jugar_ronda(torneo, clave, [SALA, ["E05", "E06", "E07", "E08"]])
        _guardar_iron(torneo, clave, "S1", "E01", [80, 79])
    filas = clasificacion.clasificar_equipos(torneo)
    primera = filas[0]
    assert (primera.equipo, primera.irons, primera.elegible) == ("E01", 3, False)
    assert "E01" not in clasificacion.finalistas(torneo)
    assert len(clasificacion.finalistas(torneo)) == 4
    assert [f.equipo for f in clasificacion.no_elegibles(torneo)] == ["E01"]


def test_el_limite_es_inclusivo_y_por_defecto_dos():
    torneo = torneo_base(8)
    for clave in ("1", "2"):
        jugar_ronda(torneo, clave, [SALA, ["E05", "E06", "E07", "E08"]])
        _guardar_iron(torneo, clave, "S1", "E01", [80, 79])
    assert torneo.config.max_iron == 2
    assert "E01" in clasificacion.finalistas(torneo)


def test_draw_de_la_final_explica_el_salto():
    """§7: el motivo de la final dice quién no puede ir por los irons."""
    torneo = torneo_base(8)
    torneo.config = Config(max_iron=0)
    for clave in ("1", "2"):
        jugar_ronda(torneo, clave, [SALA, ["E05", "E06", "E07", "E08"]])
    _guardar_iron(torneo, "1", "S1", "E01", [80, 79])
    generar_draw(torneo, "F", 1, MOMENTO)
    final = torneo.ronda("F")
    assert "E01" not in final.salas[0].equipos()
    assert any("Equipo 1 no puede ir a la Final" in m.texto for m in final.motivos)


def test_oradores_swing():
    """U7: los oradores de swings no clasifican pero sus puntos se recogen."""
    torneo = torneo_base(3)
    swing = anadir_equipo(torneo, swing="A")
    poner_draw(torneo, "1", [["E01", "E02", "E03", swing.id]], estado=EstadoRonda.CERRADA)
    poner_resultado(torneo, "1", "S1", [1, 2, 3, 4], [(80, 80), (78, 78), (76, 76), (71, 73)])
    o1, o2 = swing.oradores
    assert clasificacion.oradores_swing(torneo) == [(o1, {"1": 71}), (o2, {"1": 73})]
    assert all(f.equipo != swing.id for f in clasificacion.clasificar_oradores(torneo))
