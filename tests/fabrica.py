"""Fábrica de torneos para las pruebas: construye el modelo a mano, sin el dominio.

Así las pruebas de un módulo no dependen de que otro funcione. Los equipos se
llaman «Equipo 1»…, con ids E01…, oradores O01/O02 para E01, O03/O04 para E02…,
y número de sorteo igual a su número (Equipo 1 → 1).
"""

from __future__ import annotations

import random

from tabulador.dominio.modelo import (
    CLAVE_FINAL,
    POSICIONES,
    Config,
    DatosTorneo,
    Eliminatoria,
    Equipo,
    EstadoRonda,
    JuecesSala,
    Juez,
    Orador,
    ResultadoSala,
    Ronda,
    Sala,
    TipoRonda,
    Torneo,
)
from tabulador.dominio.validacion import EntradaResultado

MOMENTO = "2026-11-20T14:00:00"


def torneo_base(
    n_equipos: int = 8,
    n_jueces: int = 4,
    rondas: int = 2,
    notas: list[float | None] | None = None,
    config: Config | None = None,
) -> Torneo:
    """Torneo con `n_equipos` equipos reales, `n_jueces` jueces y sus rondas sin draw."""
    torneo = Torneo(
        datos=DatosTorneo(
            organizador="Club de debate",
            nombre="Torneo de prueba",
            fecha="2026-11-20",
            rondas_clasificatorias=rondas,
            eliminatorias=[Eliminatoria(CLAVE_FINAL, "Final", 4)],
            salas=[f"Sala {i}" for i in range(1, (n_equipos + 3) // 4 + 1)],
            horarios={},
            creado=MOMENTO,
            modificado=MOMENTO,
        ),
        config=config or Config(),
    )
    for _ in range(n_equipos):
        anadir_equipo(torneo)
    notas = notas if notas is not None else [10.0] * n_jueces
    for i, nota in enumerate(notas, start=1):
        jid = torneo.nuevo_id("J")
        torneo.jueces.append(Juez(jid, f"Juez {i}", nota))
    for r in range(1, rondas + 1):
        torneo.rondas.append(Ronda(str(r), TipoRonda.CLASIFICATORIA, f"Ronda {r}"))
    torneo.rondas.append(Ronda(CLAVE_FINAL, TipoRonda.ELIMINATORIA, "Final"))
    return torneo


def anadir_equipo(torneo: Torneo, *, swing: str | None = None) -> Equipo:
    """Añade un equipo real, o un swing si se da su letra (`swing="A"` → «Swing A»)."""
    eid = torneo.nuevo_id("E")
    numero = int(eid[1:])
    nombre = f"Swing {swing}" if swing else f"Equipo {numero}"
    oradores = []
    for k in (1, 2):
        oid = torneo.nuevo_id("O")
        torneo.oradores.append(Orador(oid, f"{nombre} · {k}", eid))
        oradores.append(oid)
    equipo = Equipo(eid, nombre, oradores, swing=bool(swing), sorteo=None if swing else numero)
    torneo.equipos.append(equipo)
    return equipo


def poner_draw(
    torneo: Torneo,
    clave: str,
    salas: list[list[str]],
    jueces: list[tuple[str | None, list[str]]] | None = None,
    estado: EstadoRonda = EstadoRonda.APROBADA,
) -> Ronda:
    """Pone un draw a mano: cada sala es una lista de equipos en orden AG, AO, BG, BO."""
    ronda = torneo.ronda(clave)
    ronda.salas = []
    for i, equipos in enumerate(salas, start=1):
        presidente, panelistas = jueces[i - 1] if jueces else (None, [])
        ronda.salas.append(
            Sala(
                id=f"S{i}",
                nombre=f"Sala {i}",
                orden=i,
                posiciones=dict(zip(POSICIONES, equipos, strict=True)),
                jueces=JuecesSala(presidente, list(panelistas)),
            )
        )
    ronda.estado = estado
    ronda.semilla = 1
    return ronda


def poner_resultado(
    torneo: Torneo,
    clave: str,
    sala_id: str,
    puestos: list[int],
    puntos: list[tuple[int, int]],
) -> ResultadoSala:
    """Resultado de una sala: `puestos` y `puntos` van en orden AG, AO, BG, BO.

    Usa los oradores actuales de cada equipo.
    """
    sala = torneo.ronda(clave).sala(sala_id)
    resultado = ResultadoSala()
    for equipo_id, puesto, (p1, p2) in zip(sala.equipos(), puestos, puntos, strict=True):
        o1, o2 = torneo.equipo(equipo_id).oradores
        resultado.puestos[equipo_id] = puesto
        resultado.oradores[equipo_id] = {o1: p1, o2: p2}
    sala.resultado = resultado
    return resultado


def jugar_ronda(torneo: Torneo, clave: str, salas: list[list[str]], puntos_base: int = 75) -> Ronda:
    """Draw a mano + resultados en el orden de la sala (AG 1.º … BO 4.º) + CERRADA.

    Los puntos son coherentes: el 1.º saca `puntos_base`+3 por orador, el 4.º
    `puntos_base`. No congela ausencias (eso es del dominio).
    """
    ronda = poner_draw(torneo, clave, salas)
    for sala in ronda.salas:
        puntos = [(puntos_base + 3 - i, puntos_base + 3 - i) for i in range(4)]
        poner_resultado(torneo, clave, sala.id, [1, 2, 3, 4], puntos)
    ronda.estado = EstadoRonda.CERRADA
    return ronda


def entrada_sala(
    torneo: Torneo,
    clave: str,
    sala_id: str,
    puestos: list[int],
    puntos: list[tuple[int, int]],
) -> EntradaResultado:
    """Formulario de una sala tal como llegaría de la web (todo texto, orden AG…BO)."""
    sala = torneo.ronda(clave).sala(sala_id)
    textos_puestos: dict[str, str] = {}
    textos_oradores: dict[str, list[tuple[str, str]]] = {}
    for equipo_id, puesto, (p1, p2) in zip(sala.equipos(), puestos, puntos, strict=True):
        o1, o2 = torneo.equipo(equipo_id).oradores
        textos_puestos[equipo_id] = str(puesto)
        textos_oradores[equipo_id] = [(o1, str(p1)), (o2, str(p2))]
    return EntradaResultado(puestos=textos_puestos, oradores=textos_oradores)


def cerrar_al_azar(torneo: Torneo, clave: str, rng: random.Random) -> Ronda:
    """Pone resultados al azar (coherentes) en el draw ya existente y lo deja CERRADA."""
    ronda = torneo.ronda(clave)
    for sala in ronda.salas:
        puestos = [1, 2, 3, 4]
        rng.shuffle(puestos)
        puntos = [(80 - 3 * p + rng.randint(0, 1),) * 2 for p in puestos]
        poner_resultado(torneo, clave, sala.id, puestos, puntos)
    ronda.estado = EstadoRonda.CERRADA
    return ronda
