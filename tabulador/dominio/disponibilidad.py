"""Quién juega cada ronda: participantes y equipos esperados en el draw (§4.2, §7).

Módulo base (solo depende de `modelo` y `clasificacion`) para que lo usen el
draw, la validación y el ciclo de vida de las rondas sin importaciones circulares.
"""

from __future__ import annotations

from tabulador.dominio import clasificacion
from tabulador.dominio.modelo import Ronda, Torneo


def participantes(torneo: Torneo, ronda: Ronda) -> list[str]:
    """Equipos reales activos no marcados ausentes en la ronda, en orden de alta (§4.2)."""
    ausentes = set(ronda.ausentes.equipos)
    return [e.id for e in torneo.equipos_reales() if e.id not in ausentes]


def equipos_esperados(torneo: Torneo, ronda: Ronda) -> list[str]:
    """Equipos reales que deben estar en el draw de la ronda (§4.2, §7 «Final»).

    Clasificatoria: `participantes`. Final: `clasificacion.finalistas` saltando
    los marcados ausentes en la final (decisión C6). Los swings no cuentan.
    """
    if ronda.es_clasificatoria:
        return participantes(torneo, ronda)
    return clasificacion.finalistas(torneo, excluidos=set(ronda.ausentes.equipos))


def jueces_disponibles(torneo: Torneo, ronda: Ronda) -> list[str]:
    """Jueces activos no marcados como no disponibles en la ronda (§5.2, §5.3)."""
    no_disponibles = set(ronda.ausentes.jueces)
    return [j.id for j in torneo.jueces if j.activo and j.id not in no_disponibles]
