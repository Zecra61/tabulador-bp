"""Pruebas del equilibrio de posiciones entre rondas (especificación §4.6, decisión U11)."""

from __future__ import annotations

import random
from itertools import permutations

import pytest

from tabulador.dominio import motivos, posiciones
from tabulador.dominio.emparejamiento import generar_draw, resortear_posiciones
from tabulador.dominio.modelo import CLAVE_FINAL, POSICIONES, Config, ErrorDominio, Torneo
from tests.fabrica import MOMENTO, cerrar_al_azar, jugar_ronda, torneo_base


def _salas(torneo: Torneo, clave: str) -> list[frozenset[str]]:
    return [frozenset(sala.equipos()) for sala in torneo.ronda(clave).salas]


def _textos(torneo: Torneo, clave: str) -> list[str]:
    return [m.texto for m in torneo.ronda(clave).motivos if m.tipo == motivos.POSICIONES]


def _torneo_rotado() -> Torneo:
    """4 equipos que han jugado 3 rondas juntos rotando posiciones.

    A cada uno le falta una posición distinta (Equipo 1 → AO, Equipo 2 → BG,
    Equipo 3 → BO, Equipo 4 → AG): solo hay un reparto sin repetir.
    """
    torneo = torneo_base(4, rondas=4)
    jugar_ronda(torneo, "1", [["E01", "E02", "E03", "E04"]])
    jugar_ronda(torneo, "2", [["E02", "E03", "E04", "E01"]])
    jugar_ronda(torneo, "3", [["E03", "E04", "E01", "E02"]])
    return torneo


def _total_repetidas(semilla: int, equilibrar: bool, rondas: int = 4) -> int:
    torneo = torneo_base(16, rondas=rondas, config=Config(equilibrar_posiciones=equilibrar))
    rng = random.Random(semilla)
    total = 0
    for r in range(1, rondas + 1):
        generar_draw(torneo, str(r), rng.randrange(2**31), MOMENTO)
        total += len(posiciones.repetidas(torneo, torneo.ronda(str(r))))
        cerrar_al_azar(torneo, str(r), rng)
    return total


# ── Coste (§4.6) ───────────────────────────────────────────────────────────


def test_coste_cuenta_repeticiones_y_castiga_la_seguida() -> None:
    assert posiciones.coste([], "BO") == 0
    assert posiciones.coste(["AG"], "BO") == 0
    assert posiciones.coste(["BO", "AG"], "BO") == posiciones.COSTE_REPETIDA
    assert posiciones.coste(["AG", "BO"], "BO") == (
        posiciones.COSTE_REPETIDA + posiciones.COSTE_SEGUIDA
    )
    assert posiciones.coste(["BO", "AG", "BO"], "BO") == (
        2 * posiciones.COSTE_REPETIDA + posiciones.COSTE_SEGUIDA
    )


def test_con_mas_de_cuatro_rondas_evita_la_seguida() -> None:
    """Si todos ya hicieron las cuatro, el óptimo no repite la de la ronda anterior."""
    previas = {
        "A": ["AO", "BG", "BO", "AG"],
        "B": ["BG", "BO", "AG", "AO"],
        "C": ["BO", "AG", "AO", "BG"],
        "D": ["AG", "AO", "BG", "BO"],
    }
    for reparto in posiciones.repartos_optimos(["A", "B", "C", "D"], previas):
        assert all(previas[e][-1] != p for p, e in reparto.items())


def test_repartos_optimos_son_los_de_menor_coste() -> None:
    previas = {"A": ["AG"], "B": ["AG"], "C": ["BO"]}
    equipos = ["A", "B", "C", "D"]
    todos = [dict(zip(POSICIONES, orden, strict=True)) for orden in permutations(equipos)]
    minimo = min(sum(posiciones.coste(previas.get(e, []), p) for p, e in r.items()) for r in todos)
    optimos = posiciones.repartos_optimos(equipos, previas)
    assert optimos
    for reparto in optimos:
        assert sum(posiciones.coste(previas.get(e, []), p) for p, e in reparto.items()) == minimo
    assert minimo == 0  # A y B fueron AG, pero D (sin historial) puede serlo


# ── Generar el draw (§4.6) ─────────────────────────────────────────────────


def test_ronda_1_al_azar_sin_motivo_de_posiciones() -> None:
    torneo = torneo_base(8)
    generar_draw(torneo, "1", 7, MOMENTO)
    assert _textos(torneo, "1") == []


def test_reparto_unico_se_elige_siempre() -> None:
    """Con un único reparto sin repetir, el draw lo encuentra con cualquier semilla."""
    for semilla in range(10):
        torneo = _torneo_rotado()
        generar_draw(torneo, "4", semilla, MOMENTO)
        sala = torneo.ronda("4").salas[0]
        assert sala.posiciones == {"AG": "E04", "AO": "E01", "BG": "E02", "BO": "E03"}
        assert posiciones.repetidas(torneo, torneo.ronda("4")) == []
        assert "Ningún equipo repite posición" in _textos(torneo, "4")[0]


def test_sigue_habiendo_azar_entre_repartos_igual_de_buenos() -> None:
    """Ronda 2: hay varios repartos sin repetir y cada semilla puede dar uno distinto."""
    vistos = set()
    for semilla in range(30):
        torneo = torneo_base(4, rondas=2)
        jugar_ronda(torneo, "1", [["E01", "E02", "E03", "E04"]])
        generar_draw(torneo, "2", semilla, MOMENTO)
        sala = torneo.ronda("2").salas[0]
        assert posiciones.repetidas(torneo, torneo.ronda("2")) == []
        vistos.add(tuple(sala.posiciones.values()))
    assert len(vistos) > 3  # 9 repartos sin repetir posibles (desarreglos de 4)


@pytest.mark.parametrize("semilla", range(5))
def test_nunca_cambia_las_salas(semilla: int) -> None:
    """Equilibrar solo reordena dentro de la sala: el corte por nivel y los
    intercambios de §4.5 dan las mismas salas con el ajuste o sin él (§4.4)."""
    salas = {}
    for equilibrar in (True, False):
        torneo = torneo_base(14, rondas=3, config=Config(equilibrar_posiciones=equilibrar))
        jugar_ronda(
            torneo,
            "1",
            [["E01", "E02", "E03", "E04"], ["E05", "E06", "E07", "E08"]],
        )
        jugar_ronda(torneo, "2", [["E09", "E10", "E11", "E12"], ["E13", "E14", "E01", "E05"]])
        generar_draw(torneo, "3", semilla, MOMENTO)
        salas[equilibrar] = _salas(torneo, "3")
    assert salas[True] == salas[False]


def test_reduce_las_repeticiones_de_posicion() -> None:
    """En 4 rondas con 16 equipos, equilibrar repite muchas menos posiciones que el azar."""
    con = sum(_total_repetidas(s, True) for s in range(4))
    sin = sum(_total_repetidas(s, False) for s in range(4))
    assert con < sin / 2


def test_desactivado_no_equilibra_ni_anota() -> None:
    torneo = _torneo_rotado()
    torneo.config.equilibrar_posiciones = False
    generar_draw(torneo, "4", 3, MOMENTO)
    assert _textos(torneo, "4") == []


def test_la_final_sigue_al_azar() -> None:
    torneo = torneo_base(4, rondas=1)
    jugar_ronda(torneo, "1", [["E01", "E02", "E03", "E04"]])
    generar_draw(torneo, CLAVE_FINAL, 5, MOMENTO)
    assert _textos(torneo, CLAVE_FINAL) == []
    assert posiciones.repetidas(torneo, torneo.ronda(CLAVE_FINAL)) == []


def test_motivo_cita_quien_repite() -> None:
    """Si todos fueron AG antes (salas distintas), en la ronda 2 juntos uno repite."""
    torneo = torneo_base(16, rondas=2)
    jugar_ronda(
        torneo,
        "1",
        [
            ["E01", "E05", "E09", "E13"],
            ["E02", "E06", "E10", "E14"],
            ["E03", "E07", "E11", "E15"],
            ["E04", "E08", "E12", "E16"],
        ],
    )
    generar_draw(torneo, "2", 11, MOMENTO)
    previas = posiciones.historial(torneo, torneo.ronda("2"))
    for sala in torneo.ronda("2").salas:
        assert sala.posiciones in posiciones.repartos_optimos(sala.equipos(), previas)
    # El corte junta a los cuatro que fueron AG, a los cuatro AO…: uno repite en cada sala.
    assert len(posiciones.repetidas(torneo, torneo.ronda("2"))) == 4
    texto = _textos(torneo, "2")[0]
    assert "Repiten posición" in texto and "por 2.ª vez" in texto


# ── Historial ──────────────────────────────────────────────────────────────


def test_historial_ignora_swings_y_ausentes() -> None:
    """Un swing no tiene historial; un ausente (o no presentado) no estuvo en el draw."""
    torneo = torneo_base(9, rondas=2)
    torneo.equipo("E08").swing = True
    jugar_ronda(torneo, "1", [["E01", "E02", "E03", "E04"], ["E05", "E06", "E07", "E08"]])
    previas = posiciones.historial(torneo, torneo.ronda("2"))
    assert previas["E01"] == ["AG"]
    assert previas["E07"] == ["BG"]
    assert "E08" not in previas
    assert "E09" not in previas


def test_conteo_para_la_exportacion() -> None:
    torneo = _torneo_rotado()
    veces = posiciones.conteo(torneo)
    assert veces["E01"] == {"AG": 1, "AO": 0, "BG": 1, "BO": 1}


# ── Volver a sortear (§4.10) ───────────────────────────────────────────────


def test_resortear_busca_otro_reparto_igual_de_bueno() -> None:
    torneo = torneo_base(4, rondas=2)
    jugar_ronda(torneo, "1", [["E01", "E02", "E03", "E04"]])
    generar_draw(torneo, "2", 1, MOMENTO)
    sala = torneo.ronda("2").salas[0]
    antes = dict(sala.posiciones)
    resortear_posiciones(torneo, "2", sala.id, 2, MOMENTO)
    assert sala.posiciones != antes
    assert posiciones.repetidas(torneo, torneo.ronda("2")) == []


def test_resortear_avisa_si_no_hay_otro_igual_de_bueno() -> None:
    torneo = _torneo_rotado()
    generar_draw(torneo, "4", 1, MOMENTO)
    sala = torneo.ronda("4").salas[0]
    with pytest.raises(ErrorDominio, match="no hay otro reparto"):
        resortear_posiciones(torneo, "4", sala.id, 2, MOMENTO)


def test_resortear_desactivado_es_azar_puro() -> None:
    torneo = _torneo_rotado()
    torneo.config.equilibrar_posiciones = False
    generar_draw(torneo, "4", 1, MOMENTO)
    sala = torneo.ronda("4").salas[0]
    vistos = set()
    for semilla in range(20):
        resortear_posiciones(torneo, "4", sala.id, semilla, MOMENTO)
        vistos.add(tuple(sala.posiciones.values()))
    assert len(vistos) > 1
