"""Equilibrio de posiciones entre rondas (§4.6, decisión U11).

Con el ajuste «Equilibrar posiciones», dentro de cada sala ya formada se elige
el reparto de AG/AO/BG/BO que menos repite las posiciones que cada equipo ya
hizo en las clasificatorias anteriores y, entre los repartos igual de buenos,
uno al azar. Nunca cambia a un equipo de sala: el nivel de las salas (§4.4) y
las repeticiones de emparejamientos (§4.5) mandan; esto solo ordena por dentro.
"""

from __future__ import annotations

import random
from itertools import permutations

from tabulador.dominio.modelo import POSICIONES, ErrorDominio, EstadoRonda, Ronda, Sala, Torneo

COSTE_REPETIDA = 4
"""Coste por cada vez que el equipo ya hizo esa posición (§4.6). Minimizar la
suma equivale a minimizar la varianza de las posiciones de cada equipo: con
4 rondas o menos, nadie repite si se puede; con más, se reparten por igual."""

COSTE_SEGUIDA = 1
"""Coste extra si la posición es la misma que la de su última ronda (§4.6): a
igualdad de repeticiones, mejor no hacerla dos veces seguidas."""

Historial = dict[str, list[str]]
"""Equipo real → posiciones que hizo en las clasificatorias anteriores, en orden."""

Reparto = dict[str, str]
"""Posición → equipo, como `Sala.posiciones`."""


def equilibrar(torneo: Torneo, ronda: Ronda) -> bool:
    """True si las posiciones de la ronda se equilibran (§4.6): ajuste activado y
    clasificatoria (en la final siguen al azar)."""
    return torneo.config.equilibrar_posiciones and ronda.es_clasificatoria


def historial(torneo: Torneo, ronda: Ronda) -> Historial:
    """Posiciones de cada equipo real en las clasificatorias anteriores a `ronda` (§4.6).

    Los swings no tienen historial. Un equipo ausente o no presentado (§4.11)
    no está en el draw de esa ronda, así que esa ronda no le suma posición.
    """
    indice = torneo.rondas.index(ronda)
    previas: Historial = {}
    for anterior in torneo.rondas[:indice]:
        if anterior.es_clasificatoria:
            for sala in anterior.salas:
                for posicion, equipo in sala.posiciones.items():
                    if not torneo.equipo(equipo).swing:
                        previas.setdefault(equipo, []).append(posicion)
    return previas


def coste(previas: list[str], posicion: str) -> int:
    """Lo que penaliza dar `posicion` a un equipo que ya hizo `previas` (§4.6)."""
    seguida = bool(previas) and previas[-1] == posicion
    return COSTE_REPETIDA * previas.count(posicion) + COSTE_SEGUIDA * seguida


def repartos_optimos(equipos: list[str], previas: Historial) -> list[Reparto]:
    """Los repartos de AG/AO/BG/BO de una sala con el menor coste total (§4.6).

    Se prueban las 24 permutaciones en un orden fijo, para que el sorteo
    posterior se reproduzca con la semilla (§4.9).
    """
    repartos = [dict(zip(POSICIONES, orden, strict=True)) for orden in permutations(equipos)]
    costes = [_coste_reparto(reparto, previas) for reparto in repartos]
    minimo = min(costes)
    return [reparto for reparto, valor in zip(repartos, costes, strict=True) if valor == minimo]


def _coste_reparto(reparto: Reparto, previas: Historial) -> int:
    """Suma de `coste` de los equipos de la sala (los swings no tienen historial)."""
    return sum(coste(previas.get(equipo, []), posicion) for posicion, equipo in reparto.items())


def sortear_equilibrado(
    equipos: list[str], previas: Historial, rng: random.Random
) -> tuple[Reparto, int]:
    """Un reparto óptimo al azar y cuántos había igual de buenos (§4.6)."""
    candidatos = repartos_optimos(equipos, previas)
    return rng.choice(candidatos), len(candidatos)


def resortear_equilibrado(torneo: Torneo, ronda: Ronda, sala: Sala, rng: random.Random) -> Reparto:
    """Otro reparto óptimo de la sala, distinto del actual (§4.10 «Volver a sortear»).

    ErrorDominio si el actual es el único con menos posiciones repetidas.
    """
    candidatos = [
        reparto
        for reparto in repartos_optimos(sala.equipos(), historial(torneo, ronda))
        if reparto != sala.posiciones
    ]
    if not candidatos:
        raise ErrorDominio(
            f"En {sala.nombre} no hay otro reparto de posiciones igual de equilibrado: cualquier "
            "otro repetiría más posiciones. Si aun así quieres cambiarlo, intercambia dos "
            "equipos a mano (clic en uno y después en el otro)."
        )
    return rng.choice(candidatos)


def repetidas(torneo: Torneo, ronda: Ronda) -> list[tuple[str, str, int, str]]:
    """Equipos reales del draw en una posición que ya hicieron antes (§4.6, §4.9).

    Cada una como (equipo, posición, veces que ya la hizo, nombre de sala),
    en orden de sala y de posición.
    """
    if not ronda.es_clasificatoria:
        return []
    previas = historial(torneo, ronda)
    lista = []
    for sala in sorted(ronda.salas, key=lambda s: s.orden):
        for posicion, equipo in sala.posiciones.items():
            veces = previas.get(equipo, []).count(posicion)
            if veces:
                lista.append((equipo, posicion, veces, sala.nombre))
    return lista


def texto_generacion(torneo: Torneo, ronda: Ronda, opciones: list[int]) -> str:
    """Motivo de cómo se eligieron las posiciones al generar el draw (§4.6, §4.9).

    `opciones`: cuántos repartos igual de buenos había en cada sala, en orden.
    """
    salas = sorted(ronda.salas, key=lambda s: s.orden)
    detalle = ", ".join(f"{s.nombre}: {n}" for s, n in zip(salas, opciones, strict=True))
    texto = (
        "Posiciones equilibradas: en cada sala se sorteó entre los repartos que menos "
        f"repiten posiciones ya hechas (repartos igual de buenos: {detalle}). "
    )
    lista = repetidas(torneo, ronda)
    if not lista:
        return texto + "Ningún equipo repite posición."
    return texto + "Repiten posición: " + _texto_repetidas(torneo, lista) + "."


def _texto_repetidas(torneo: Torneo, lista: list[tuple[str, str, int, str]]) -> str:
    """«Equipo 3 (BO por 2.ª vez, Sala 2); …»."""
    return "; ".join(
        f"{torneo.nombre(equipo)} ({posicion} por {veces + 1}.ª vez, {sala})"
        for equipo, posicion, veces, sala in lista
    )


def conteo(torneo: Torneo) -> dict[str, dict[str, int]]:
    """Veces que cada equipo real hizo cada posición en las clasificatorias cerradas
    (§4.6; columnas de la exportación)."""
    veces: dict[str, dict[str, int]] = {}
    cerradas = [r for r in torneo.rondas_clasificatorias() if r.estado is EstadoRonda.CERRADA]
    for ronda in cerradas:
        for sala in ronda.salas:
            for posicion, equipo in sala.posiciones.items():
                if not torneo.equipo(equipo).swing:
                    fila = veces.setdefault(equipo, dict.fromkeys(POSICIONES, 0))
                    fila[posicion] += 1
    return veces
