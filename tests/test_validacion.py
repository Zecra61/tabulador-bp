"""Pruebas de lectura y validación de resultados (§6) y de avisos del draw (§3.3, §5.2)."""

from __future__ import annotations

import pytest

from tabulador.dominio.modelo import EstadoRonda, Torneo
from tabulador.dominio.validacion import (
    EntradaResultado,
    avisos_draw,
    bloqueos_aprobacion,
    leer_resultado,
)
from tests.fabrica import anadir_equipo, jugar_ronda, poner_draw, torneo_base

SALA = ["E01", "E02", "E03", "E04"]
"""Sala de las pruebas: Equipo 1 (AG), Equipo 2 (AO), Equipo 3 (BG), Equipo 4 (BO)."""


def _torneo(clave: str = "1") -> Torneo:
    torneo = torneo_base(4)
    poner_draw(torneo, clave, [SALA], jueces=[("J01", ["J02"])])
    return torneo


def _entrada(torneo: Torneo, puestos: list[str], puntos: list[tuple[str, str]]) -> EntradaResultado:
    """Formulario en orden AG…BO, con los oradores actuales de cada equipo."""
    oradores = {}
    for equipo, (p1, p2) in zip(SALA, puntos, strict=True):
        o1, o2 = torneo.equipo(equipo).oradores
        oradores[equipo] = [(o1, p1), (o2, p2)]
    return EntradaResultado(puestos=dict(zip(SALA, puestos, strict=True)), oradores=oradores)


def _leer(torneo: Torneo, entrada: EntradaResultado, clave: str = "1"):
    ronda = torneo.ronda(clave)
    return leer_resultado(torneo, ronda, ronda.salas[0], entrada)


PUNTOS_BIEN = [("80", "80"), ("77", "77"), ("76", "76"), ("75", "75")]


# ── Clasificatorias (§6.1–§6.3) ────────────────────────────────────────────


def test_resultado_valido():
    """§6.1: un formulario completo y coherente se guarda sin avisos."""
    torneo = _torneo()
    resultado, validacion = _leer(torneo, _entrada(torneo, ["1", "2", "3", "4"], PUNTOS_BIEN))
    assert validacion.valida and validacion.avisos == []
    assert resultado is not None
    assert resultado.puestos == {"E01": 1, "E02": 2, "E03": 3, "E04": 4}
    assert resultado.oradores["E02"] == {"O03": 77, "O04": 77}
    assert list(resultado.oradores["E02"]) == ["O03", "O04"]  # orden de intervención


def test_espacios_alrededor_se_aceptan():
    """§6.2: «80 » es un entero válido (espacios del formulario)."""
    torneo = _torneo()
    puntos = [(" 80", "80 "), ("77", "77"), ("76", "76"), ("75", "75")]
    resultado, validacion = _leer(torneo, _entrada(torneo, [" 1", "2", "3", "4"], puntos))
    assert validacion.valida and resultado is not None
    assert resultado.oradores["E01"] == {"O01": 80, "O02": 80}


def test_bloquea_puestos_repetidos():
    """§6.2: los puestos son exactamente {1, 2, 3, 4}, sin repetir."""
    torneo = _torneo()
    resultado, validacion = _leer(torneo, _entrada(torneo, ["1", "2", "2", "4"], PUNTOS_BIEN))
    assert resultado is None and not validacion.valida
    assert validacion.errores == ["El puesto 2.º está repetido: Equipo 2 y Equipo 3."]


@pytest.mark.parametrize("puesto", ["0", "5", "uno", "1.5", "-1"])
def test_bloquea_puestos_fuera_de_rango(puesto: str):
    """§6.2: el puesto debe estar entre 1 y 4."""
    torneo = _torneo()
    _, validacion = _leer(torneo, _entrada(torneo, ["1", "2", "3", puesto], PUNTOS_BIEN))
    assert validacion.errores == ["El puesto de Equipo 4 debe ser 1, 2, 3 o 4."]


@pytest.mark.parametrize("puntos", ["49", "101", "-60", "0"])
def test_bloquea_puntos_fuera_de_rango(puntos: str):
    """§6.2: cada punto de orador está dentro del rango (50–100)."""
    torneo = _torneo()
    entrada = _entrada(torneo, ["1", "2", "3", "4"], [(puntos, "80"), *PUNTOS_BIEN[1:]])
    resultado, validacion = _leer(torneo, entrada)
    assert resultado is None
    assert validacion.errores == ["Los puntos de Equipo 1 · 1 deben estar entre 50 y 100."]


@pytest.mark.parametrize("puntos", ["75.5", "75,0", "setenta", "7 5", "²"])
def test_bloquea_puntos_no_enteros(puntos: str):
    """§6.2: cada punto de orador es un entero."""
    torneo = _torneo()
    entrada = _entrada(torneo, ["1", "2", "3", "4"], [(puntos, "80"), *PUNTOS_BIEN[1:]])
    _, validacion = _leer(torneo, entrada)
    assert validacion.errores == ["Los puntos de Equipo 1 · 1 deben ser un número entero."]


def test_rango_configurable():
    """§2: el rango de puntos de orador sale de la configuración."""
    torneo = _torneo()
    torneo.config.orador_min, torneo.config.orador_max = 60, 80
    entrada = _entrada(torneo, ["1", "2", "3", "4"], [("81", "80"), *PUNTOS_BIEN[1:]])
    _, validacion = _leer(torneo, entrada)
    assert validacion.errores == ["Los puntos de Equipo 1 · 1 deben estar entre 60 y 80."]


def test_bloquea_datos_que_faltan():
    """§6.2: no falta ningún dato en la sala que se guarda."""
    torneo = _torneo()
    puntos = [("80", ""), ("77", "77"), ("76", "76"), ("75", "75")]
    entrada = _entrada(torneo, ["1", "", "3", "4"], puntos)
    _, validacion = _leer(torneo, entrada)
    assert validacion.errores == [
        "Faltan los puntos de Equipo 1 · 2.",
        "Falta el puesto de Equipo 2.",
    ]


def test_bloquea_orador_sin_elegir_o_equipo_sin_datos():
    """§6.2: falta el orador, o un equipo no viene en el formulario."""
    torneo = _torneo()
    entrada = _entrada(torneo, ["1", "2", "3", "4"], PUNTOS_BIEN)
    entrada.oradores["E01"][0] = ("", "80")
    del entrada.oradores["E04"]
    _, validacion = _leer(torneo, entrada)
    assert validacion.errores == [
        "Falta elegir el orador 1 de Equipo 1.",
        "Falta elegir el orador 1 de Equipo 4.",
        "Falta elegir el orador 2 de Equipo 4.",
    ]


def test_bloquea_orador_repetido_o_de_otro_equipo():
    """Decisión C12: dos oradores distintos y del propio equipo."""
    torneo = _torneo()
    entrada = _entrada(torneo, ["1", "2", "3", "4"], PUNTOS_BIEN)
    entrada.oradores["E01"][1] = ("O01", "80")
    entrada.oradores["E02"][0] = ("O05", "77")
    _, validacion = _leer(torneo, entrada)
    assert validacion.errores == [
        "Equipo 1 · 1 aparece dos veces en Equipo 1.",
        "Equipo 3 · 1 no es orador de Equipo 2.",
    ]


def test_admite_orador_sustituido():
    """Decisión C12: vale un orador anterior del equipo (p. ej. al corregir)."""
    torneo = _torneo()
    torneo.orador("O01").activo = False
    entrada = _entrada(torneo, ["1", "2", "3", "4"], PUNTOS_BIEN)
    _, validacion = _leer(torneo, entrada)
    assert validacion.valida


def test_avisa_victoria_con_menos_puntos():
    """§6.3: un equipo por delante de otro con menos suma ⇒ aviso, sin bloquear."""
    torneo = _torneo()
    puntos = [("80", "80"), ("77", "77"), ("78", "78"), ("75", "75")]
    resultado, validacion = _leer(torneo, _entrada(torneo, ["1", "2", "3", "4"], puntos))
    assert validacion.valida and resultado is not None
    assert validacion.avisos == [
        "Victoria con menos puntos de orador: Equipo 2 (2.º, 154) queda por delante de "
        "Equipo 3 (3.º, 156)."
    ]


def test_avisa_empate_de_sumas():
    """§6.3: dos equipos con la misma suma ⇒ aviso «empate en puntos de orador»."""
    torneo = _torneo()
    puntos = [("80", "80"), ("77", "77"), ("76", "78"), ("75", "75")]
    resultado, validacion = _leer(torneo, _entrada(torneo, ["1", "2", "3", "4"], puntos))
    assert resultado is not None
    assert validacion.avisos == ["Empate en puntos de orador: Equipo 2 y Equipo 3 suman 154."]


# ── Final (§6.4) ───────────────────────────────────────────────────────────


def test_final_solo_ganador():
    """§6.4: en la final basta con el ganador; lo vacío no se guarda."""
    torneo = _torneo("F")
    vacio = [("", "")] * 4
    resultado, validacion = _leer(torneo, _entrada(torneo, ["", "", "1", ""], vacio), "F")
    assert validacion.valida and resultado is not None
    assert resultado.puestos == {"E03": 1}
    assert resultado.oradores == {}


def test_final_sin_ganador_bloquea():
    """§6.4: el ganador es obligatorio."""
    torneo = _torneo("F")
    _, validacion = _leer(torneo, _entrada(torneo, ["", "2", "", ""], PUNTOS_BIEN), "F")
    assert validacion.errores == ["Falta el ganador de la Final (el 1.º)."]


def test_final_datos_opcionales_coherentes():
    """§6.4: lo que se rellena en la final debe ser coherente."""
    torneo = _torneo("F")
    puntos = [("80", "120"), ("", ""), ("76", ""), ("", "")]
    entrada = _entrada(torneo, ["1", "1", "", ""], puntos)
    entrada.oradores["E04"][0] = ("", "70")
    _, validacion = _leer(torneo, entrada, "F")
    assert validacion.errores == [
        "Los puntos de Equipo 1 · 2 deben estar entre 50 y 100.",
        "Falta elegir el orador 1 de Equipo 4.",
        "El puesto 1.º está repetido: Equipo 1 y Equipo 2.",
    ]


def test_final_puntos_parciales_se_guardan():
    """§6.4: puestos y puntos opcionales que sí se rellenan se guardan."""
    torneo = _torneo("F")
    puntos = [("80", "81"), ("", ""), ("76", ""), ("", "")]
    resultado, validacion = _leer(torneo, _entrada(torneo, ["1", "2", "", ""], puntos), "F")
    assert validacion.valida and resultado is not None
    assert resultado.puestos == {"E01": 1, "E02": 2}
    assert resultado.oradores == {"E01": {"O01": 80, "O02": 81}, "E03": {"O05": 76}}


# ── Avisos y bloqueos del draw (§3.3, §5.2.5, decisión C4) ─────────────────


def test_draw_correcto_sin_avisos_ni_bloqueos():
    """§3.3: un draw que cuadra con la disponibilidad no avisa ni bloquea."""
    torneo = _torneo()
    ronda = torneo.ronda("1")
    assert avisos_draw(torneo, ronda) == []
    assert bloqueos_aprobacion(torneo, ronda) == []


def test_sin_draw_lista_vacia():
    """§4.10: sin draw no hay nada que avisar."""
    torneo = torneo_base(4)
    assert avisos_draw(torneo, torneo.ronda("1")) == []
    assert bloqueos_aprobacion(torneo, torneo.ronda("1")) == []


def test_sala_sin_juez_avisa_pero_no_bloquea():
    """§5.2.5: salas sin juez ⇒ aviso visible, pero se puede aprobar."""
    torneo = torneo_base(8)
    ronda = poner_draw(
        torneo,
        "1",
        [SALA, ["E05", "E06", "E07", "E08"]],
        jueces=[(None, ["J01"]), (None, [])],
        estado=EstadoRonda.BORRADOR,
    )
    assert avisos_draw(torneo, ronda) == ["Sala 1 no tiene presidente.", "Sala 2 no tiene juez."]
    assert bloqueos_aprobacion(torneo, ronda) == []


def test_equipo_ausente_o_retirado_en_el_draw_bloquea():
    """§3.3, C4: un equipo ausente o inactivo dentro del draw bloquea la aprobación."""
    torneo = _torneo()
    ronda = torneo.ronda("1")
    ronda.estado = EstadoRonda.BORRADOR
    ronda.ausentes.equipos = ["E02"]
    torneo.equipo("E03").activo = False
    esperado = [
        "Equipo 2 está en el draw pero está marcado como ausente.",
        "Equipo 3 está en el draw pero está retirado.",
    ]
    assert bloqueos_aprobacion(torneo, ronda) == esperado
    assert avisos_draw(torneo, ronda) == esperado


def test_participante_fuera_del_draw_bloquea():
    """§3.3, C4: un participante que no está en el draw bloquea."""
    torneo = _torneo()
    anadir_equipo(torneo)
    ronda = torneo.ronda("1")
    assert bloqueos_aprobacion(torneo, ronda) == ["Equipo 5 debería jugar y no está en el draw."]


@pytest.mark.parametrize("estado", [EstadoRonda.APROBADA, EstadoRonda.CERRADA])
def test_draw_fijo_sin_avisos_de_disponibilidad(estado):
    """§4.10: un draw aprobado o cerrado no avisa de equipos o jueces que faltan o
    sobran (p. ej. un equipo dado de alta después); sí de salas sin presidente."""
    torneo = torneo_base(8)
    ronda = poner_draw(torneo, "1", [SALA], jueces=[(None, ["J01"])], estado=estado)
    anadir_equipo(torneo)
    torneo.juez("J01").activo = False
    assert avisos_draw(torneo, ronda) == ["Sala 1 no tiene presidente."]
    ronda.estado = EstadoRonda.BORRADOR
    assert "Equipo 9 debería jugar y no está en el draw." in avisos_draw(torneo, ronda)


def test_juez_no_disponible_o_retirado_bloquea():
    """§3.3, C4: jueces no disponibles o inactivos en el draw bloquean."""
    torneo = _torneo()
    ronda = torneo.ronda("1")
    ronda.ausentes.jueces = ["J01"]
    torneo.juez("J02").activo = False
    assert bloqueos_aprobacion(torneo, ronda) == [
        "Juez 1 está en el draw (Sala 1) pero no está disponible.",
        "Juez 2 está en el draw (Sala 1) pero está retirado.",
    ]


def test_final_con_equipo_que_no_es_finalista():
    """§7 «Final», C4: en la final se esperan los 4 primeros de la clasificación."""
    torneo = torneo_base(8)
    jugar_ronda(torneo, "1", [SALA, ["E05", "E06", "E07", "E08"]])
    jugar_ronda(torneo, "2", [SALA, ["E05", "E06", "E07", "E08"]])
    # Finalistas: Equipo 1, 5, 2 y 6. Equipo 3 no lo es.
    ronda = poner_draw(torneo, "F", [["E01", "E05", "E02", "E03"]], jueces=[("J01", [])])
    assert bloqueos_aprobacion(torneo, ronda) == [
        "Equipo 3 está en el draw pero no le corresponde jugar.",
        "Equipo 6 debería jugar y no está en el draw.",
    ]
