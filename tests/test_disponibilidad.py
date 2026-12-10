"""Pruebas de quién juega cada ronda y qué jueces están disponibles (§3.3, §4.2, §5)."""

from __future__ import annotations

from tabulador.dominio.disponibilidad import (
    equipos_esperados,
    jueces_disponibles,
    participantes,
)
from tests.fabrica import anadir_equipo, jugar_ronda, torneo_base


def test_participantes_sin_ausentes_ni_retirados_ni_swings():
    """§4.2: participantes = equipos reales activos no marcados ausentes, en orden de alta."""
    torneo = torneo_base(6)
    anadir_equipo(torneo, swing="A")
    ronda = torneo.ronda("1")
    ronda.ausentes.equipos = ["E02"]
    torneo.equipo("E05").activo = False
    assert participantes(torneo, ronda) == ["E01", "E03", "E04", "E06"]


def test_ausencias_son_por_ronda():
    """§3.3: marcar ausente en una ronda no afecta a las demás."""
    torneo = torneo_base(4)
    torneo.ronda("1").ausentes.equipos = ["E01"]
    assert participantes(torneo, torneo.ronda("2")) == ["E01", "E02", "E03", "E04"]


def test_esperados_en_clasificatoria_son_los_participantes():
    """§4.2: en una clasificatoria se espera a todos los participantes."""
    torneo = torneo_base(5)
    ronda = torneo.ronda("2")
    ronda.ausentes.equipos = ["E03"]
    assert equipos_esperados(torneo, ronda) == participantes(torneo, ronda)


def test_esperados_en_la_final_son_los_finalistas():
    """§7 «Final»: los 4 primeros de la clasificación."""
    torneo = torneo_base(8)
    salas = [["E01", "E02", "E03", "E04"], ["E05", "E06", "E07", "E08"]]
    jugar_ronda(torneo, "1", salas)
    jugar_ronda(torneo, "2", salas)
    assert equipos_esperados(torneo, torneo.ronda("F")) == ["E01", "E05", "E02", "E06"]


def test_finalista_ausente_entra_el_siguiente():
    """Decisión C6: el finalista marcado ausente en la final deja sitio al siguiente."""
    torneo = torneo_base(8)
    salas = [["E01", "E02", "E03", "E04"], ["E05", "E06", "E07", "E08"]]
    jugar_ronda(torneo, "1", salas)
    torneo.ronda("F").ausentes.equipos = ["E05"]
    assert equipos_esperados(torneo, torneo.ronda("F")) == ["E01", "E02", "E06", "E03"]


def test_jueces_disponibles():
    """§5.2.1: jueces activos y no marcados como no disponibles en la ronda."""
    torneo = torneo_base(4, n_jueces=4)
    ronda = torneo.ronda("1")
    ronda.ausentes.jueces = ["J02"]
    torneo.juez("J04").activo = False
    assert jueces_disponibles(torneo, ronda) == ["J01", "J03"]
    assert jueces_disponibles(torneo, torneo.ronda("F")) == ["J01", "J02", "J03"]
