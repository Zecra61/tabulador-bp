"""Actuaciones y clasificaciones de equipos (§7) y oradores (§8).

Todo se calcula a partir de los puestos y puntos guardados; nada de esto se
guarda en disco (arquitectura §4).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from fractions import Fraction

from tabulador.dominio import motivos
from tabulador.dominio.modelo import (
    CLAVE_FINAL,
    POSICIONES,
    EstadoRonda,
    ResultadoSala,
    Ronda,
    Sala,
    Torneo,
)

MEDIA_ORADOR = "media de orador"
FUERZA_OPONENTES = "fuerza de oponentes"
SORTEO = "sorteo"


@dataclass(frozen=True)
class Actuacion:
    """Lo que hizo un equipo en una ronda (§4.2, §6; hoja «Actuaciones»).

    `sala` y `posicion` son None si el equipo estuvo ausente. `puesto` es None
    si estuvo ausente o si en la final no se registró su puesto. `oradores`:
    pares (orador, puntos) en orden; para un ausente, sus dos oradores
    congelados con los puntos de ausencia; en un iron, el mejor discurso del
    presente y los puntos de ausencia del otro (§6.1, §8). `oponentes`: los
    otros equipos de la sala (reales y swings). `discursos`: puntos de los
    discursos dados por el equipo, los que cuentan para el equipo (§6.3, §7.2;
    en un iron, los dos del orador presente). `iron`: orador que hizo los dos
    discursos, o None.
    """

    ronda: str
    equipo: str
    sala: str | None
    posicion: str | None
    puesto: int | None
    puntos: int
    oradores: tuple[tuple[str, int], ...]
    ausente: bool
    oponentes: tuple[str, ...]
    discursos: tuple[int, ...] = ()
    iron: str | None = None


@dataclass(frozen=True)
class FilaEquipo:
    """Fila de la clasificación de equipos (§7).

    `criterio` y `desempate` se rellenan solo si el equipo está empatado a
    puntos con el siguiente: `criterio` es "media de orador", "fuerza de
    oponentes" o "sorteo"; `desempate` es el texto de transparencia, p. ej.
    «por delante de Equipo 7 por media de orador: 74,25 vs 73,50». `irons`:
    rondas en las que hizo iron; `elegible` es False si supera
    `config.max_iron`: entonces no puede ir a la final (§6.1, §7).
    """

    equipo: str
    puesto: int
    puntos: int
    media_orador: float
    fuerza_oponentes: float
    sorteo: int
    rondas: int
    criterio: str | None = None
    desempate: str | None = None
    irons: int = 0
    elegible: bool = True


@dataclass(frozen=True)
class FilaOrador:
    """Fila de la clasificación de oradores (§8). `puesto` puede ser compartido."""

    orador: str
    equipo: str
    puesto: int
    media: float
    rondas: int
    premiado: bool


@dataclass(frozen=True)
class _Datos:
    """Valores exactos de un equipo para ordenar (§7).

    Se usan fracciones para que dos medias iguales comparen iguales siempre;
    los floats de `FilaEquipo` son solo para mostrar.
    """

    equipo: str
    puntos: int
    media: Fraction
    fuerza: Fraction
    sorteo: int
    rondas: int
    irons: int = 0


# ── Actuaciones ────────────────────────────────────────────────────────────


def actuaciones(torneo: Torneo, claves: Sequence[str] | None = None) -> list[Actuacion]:
    """Actuaciones de cada equipo en las rondas indicadas (§4.2, §6, §7).

    `claves=None` significa todas las clasificatorias cerradas. Se incluyen las
    salas con resultado (también swings). En una clasificatoria cerrada, cada
    equipo real activo que no está en el draw cuenta como ausente: 0 puntos y
    `config.puntos_ausencia` a cada uno de los oradores congelados en
    `ronda.ausentes.oradores` (o sus oradores actuales si no hay congelados).
    Orden: por ronda, y dentro por orden de sala y posición; ausentes al final.
    """
    lista: list[Actuacion] = []
    for ronda in _rondas_pedidas(torneo, claves):
        for sala in sorted(ronda.salas, key=lambda s: s.orden):
            if sala.resultado is not None:
                lista.extend(_actuaciones_sala(torneo, ronda, sala, sala.resultado))
        if _cuenta_ausencias(ronda):
            lista.extend(_actuacion_ausente(torneo, ronda, e) for e in _ausentes(torneo, ronda))
    return lista


def _rondas_pedidas(torneo: Torneo, claves: Sequence[str] | None) -> list[Ronda]:
    """Rondas a recorrer, siempre en el orden del torneo."""
    if claves is None:
        return [r for r in torneo.rondas_clasificatorias() if r.estado is EstadoRonda.CERRADA]
    pedidas = set(claves)
    return [r for r in torneo.rondas if r.clave in pedidas]


def _cuenta_ausencias(ronda: Ronda) -> bool:
    """Las ausencias solo se registran en clasificatorias cerradas (§4.2)."""
    return ronda.es_clasificatoria and ronda.estado is EstadoRonda.CERRADA


def _actuaciones_sala(
    torneo: Torneo, ronda: Ronda, sala: Sala, resultado: ResultadoSala
) -> list[Actuacion]:
    """Una actuación por equipo de la sala, en orden AG, AO, BG, BO (§6)."""
    lista = []
    equipos = sala.equipos()
    for posicion in POSICIONES:
        equipo = sala.posiciones.get(posicion)
        if equipo is None:
            continue
        puesto = resultado.puestos.get(equipo)
        iron = resultado.iron.get(equipo)
        lista.append(
            Actuacion(
                ronda=ronda.clave,
                equipo=equipo,
                sala=sala.id,
                posicion=posicion,
                puesto=puesto,
                puntos=_puntos_de_puesto(torneo, puesto),
                oradores=tuple(resultado.oradores.get(equipo, {}).items()),
                ausente=False,
                oponentes=tuple(e for e in equipos if e != equipo),
                discursos=tuple(resultado.discursos(equipo)),
                iron=iron.orador if iron else None,
            )
        )
    return lista


def _puntos_de_puesto(torneo: Torneo, puesto: int | None) -> int:
    """Puntos de equipo derivados del puesto (§2, §7.1); sin puesto, 0."""
    if puesto is None:
        return 0
    return torneo.config.puntos_por_puesto[puesto - 1]


def _ausentes(torneo: Torneo, ronda: Ronda) -> list[str]:
    """Equipos ausentes de una clasificatoria cerrada (§4.2, decisión C2).

    Los reales activos fuera del draw y, además, los que tienen oradores
    congelados aunque después se hayan desactivado: su ausencia es historia y
    debe seguir saliendo en resultados y exportación.
    """
    en_draw = {e for sala in ronda.salas for e in sala.posiciones.values()}
    ausentes = [e.id for e in torneo.equipos_reales() if e.id not in en_draw]
    congelados = [e for e in ronda.ausentes.oradores if e not in en_draw and e not in ausentes]
    orden = {e.id: i for i, e in enumerate(torneo.equipos)}
    return sorted(ausentes + congelados, key=lambda e: orden.get(e, len(orden)))


def _actuacion_ausente(torneo: Torneo, ronda: Ronda, equipo: str) -> Actuacion:
    """Equipo ausente: 0 puntos y puntos de ausencia a cada orador (§4.2)."""
    oradores = ronda.ausentes.oradores.get(equipo) or torneo.equipo(equipo).oradores
    puntos = torneo.config.puntos_ausencia
    return Actuacion(
        ronda=ronda.clave,
        equipo=equipo,
        sala=None,
        posicion=None,
        puesto=None,
        puntos=0,
        oradores=tuple((o, puntos) for o in oradores),
        ausente=True,
        oponentes=(),
        discursos=tuple(puntos for _ in oradores),
    )


# ── Clasificación de equipos ───────────────────────────────────────────────


def clasificar_equipos(torneo: Torneo) -> list[FilaEquipo]:
    """Clasificación de equipos reales activos sobre las clasificatorias cerradas (§7).

    Orden estricto: puntos de equipo ↓, media de orador ↓, fuerza de
    oponentes ↓ (media de puntos actuales de los oponentes reales, cada
    encuentro una vez; sin oponentes reales, media de puntos de todos los
    equipos reales activos) y número de sorteo ↑. Con 0 rondas cerradas todos
    tienen 0 y decide el sorteo. Cada fila dice además cuántas rondas hizo
    iron y si puede ir a la final (`irons ≤ config.max_iron`, §6.1).
    """
    datos = sorted(_datos_equipos(torneo), key=_clave_orden)
    filas = []
    for i, actual in enumerate(datos):
        criterio = desempate = None
        siguiente = datos[i + 1] if i + 1 < len(datos) else None
        if siguiente is not None and siguiente.puntos == actual.puntos:
            criterio, texto = _separacion(actual, siguiente)
            desempate = f"por delante de {torneo.nombre(siguiente.equipo)} {texto}"
        filas.append(_fila(actual, i + 1, criterio, desempate, torneo.config.max_iron))
    return filas


def _clave_orden(datos: _Datos) -> tuple[int, Fraction, Fraction, int]:
    """Clave de orden de §7: puntos ↓, media ↓, fuerza ↓, sorteo ↑."""
    return (-datos.puntos, -datos.media, -datos.fuerza, datos.sorteo)


def _fila(
    datos: _Datos, puesto: int, criterio: str | None, desempate: str | None, max_iron: int
) -> FilaEquipo:
    """Convierte los valores exactos en la fila que se muestra."""
    return FilaEquipo(
        equipo=datos.equipo,
        puesto=puesto,
        puntos=datos.puntos,
        media_orador=float(datos.media),
        fuerza_oponentes=float(datos.fuerza),
        sorteo=datos.sorteo,
        rondas=datos.rondas,
        criterio=criterio,
        desempate=desempate,
        irons=datos.irons,
        elegible=datos.irons <= max_iron,
    )


def _datos_equipos(torneo: Torneo) -> list[_Datos]:
    """Puntos, media de orador (de sus discursos, §7.2), fuerza de oponentes y
    rondas en iron de cada real activo (§7, §6.1)."""
    por_equipo: dict[str, list[Actuacion]] = defaultdict(list)
    for actuacion in actuaciones(torneo):
        por_equipo[actuacion.equipo].append(actuacion)
    # Puntos de todos los equipos (también desactivados): la fuerza de
    # oponentes habla de los oponentes que hubo (decisión C3).
    puntos = {e: sum(a.puntos for a in lista) for e, lista in por_equipo.items()}
    activos = torneo.equipos_reales()
    reales = {e.id for e in torneo.equipos_reales(solo_activos=False)}
    media_general = _media([puntos.get(e.id, 0) for e in activos])
    return [
        _Datos(
            equipo=e.id,
            puntos=puntos.get(e.id, 0),
            media=_media([p for a in por_equipo[e.id] for p in a.discursos]),
            fuerza=_fuerza(por_equipo[e.id], puntos, reales, media_general),
            sorteo=e.sorteo if e.sorteo is not None else 0,
            rondas=len(por_equipo[e.id]),
            irons=sum(1 for a in por_equipo[e.id] if a.iron is not None),
        )
        for e in activos
    ]


def _fuerza(
    lista: list[Actuacion], puntos: dict[str, int], reales: set[str], media_general: Fraction
) -> Fraction:
    """Media de puntos actuales de los oponentes reales, cada encuentro una vez (§7.3).

    Si coincidió dos veces con el mismo equipo, cuenta dos veces. Los swings
    no cuentan (decisión R7) y sin oponentes reales se usa la media general.
    """
    oponentes = [o for a in lista for o in a.oponentes if o in reales]
    if not oponentes:
        return media_general
    return _media([puntos.get(o, 0) for o in oponentes])


def _media(valores: Sequence[int]) -> Fraction:
    """Media exacta; 0 si no hay valores."""
    if not valores:
        return Fraction(0)
    return Fraction(sum(valores), len(valores))


def explicar_separacion(torneo: Torneo, arriba: FilaEquipo, abajo: FilaEquipo) -> str:
    """Texto de qué criterio puso a `arriba` por delante de `abajo` (§4.9, §7).

    P. ej. «Equipo 3 por delante de Equipo 7 por media de orador: 74,25 vs 73,50».
    Si difieren en puntos: «… por puntos: 6 vs 4».
    """
    exactos = {d.equipo: d for d in _datos_equipos(torneo)}
    datos_arriba = exactos.get(arriba.equipo, _datos_de_fila(arriba))
    datos_abajo = exactos.get(abajo.equipo, _datos_de_fila(abajo))
    nombres = f"{torneo.nombre(arriba.equipo)} por delante de {torneo.nombre(abajo.equipo)}"
    if datos_arriba.puntos != datos_abajo.puntos:
        return f"{nombres} por puntos: {datos_arriba.puntos} vs {datos_abajo.puntos}"
    _, texto = _separacion(datos_arriba, datos_abajo)
    return f"{nombres} {texto}"


def _datos_de_fila(fila: FilaEquipo) -> _Datos:
    """Valores de una fila que ya no está en la clasificación (p. ej. desactivado)."""
    return _Datos(
        equipo=fila.equipo,
        puntos=fila.puntos,
        media=Fraction(fila.media_orador),
        fuerza=Fraction(fila.fuerza_oponentes),
        sorteo=fila.sorteo,
        rondas=fila.rondas,
    )


def _separacion(arriba: _Datos, abajo: _Datos) -> tuple[str, str]:
    """Criterio que separa a dos equipos empatados a puntos y su texto (§7).

    Sin nombres: los pone quien llama, porque la fila y el motivo los colocan
    de forma distinta.
    """
    if arriba.media != abajo.media:
        valores = _par_numeros(arriba.media, abajo.media)
        return MEDIA_ORADOR, f"por {MEDIA_ORADOR}: {valores}"
    if arriba.fuerza != abajo.fuerza:
        valores = _par_numeros(arriba.fuerza, abajo.fuerza)
        return FUERZA_OPONENTES, f"por {FUERZA_OPONENTES}: {valores}"
    return SORTEO, f"por {SORTEO}: {arriba.sorteo} vs {abajo.sorteo}"


def _par_numeros(a: Fraction, b: Fraction) -> str:
    """«74,25 vs 73,50»; con más decimales si a dos no se distinguen."""
    for decimales in (2, 3, 4):
        texto_a = motivos.numero(float(a), decimales)
        texto_b = motivos.numero(float(b), decimales)
        if texto_a != texto_b:
            break
    return f"{texto_a} vs {texto_b}"


# ── Clasificación de oradores ──────────────────────────────────────────────


def clasificar_oradores(torneo: Torneo) -> list[FilaOrador]:
    """Clasificación de oradores de equipos reales activos (§8).

    Entran también los oradores sustituidos (`Orador.activo=False`): sus rondas
    y las de su sustituto se cuentan por separado (§3.2).

    Media de sus puntuaciones en clasificatorias cerradas (las de ausencia
    cuentan). Solo aparecen oradores con al menos una ronda puntuada. Puestos
    compartidos en empate exacto de media (1, 2, 2, 4); premiados todos los de
    puesto ≤ `config.premios_orador`. Orden: puesto, y a igualdad, nombre.
    """
    medias = _medias_oradores(torneo)
    ordenados = sorted(medias, key=lambda o: (-medias[o][0], torneo.nombre(o), o))
    filas = []
    for orador in ordenados:
        media, rondas = medias[orador]
        # Puesto compartido: 1 + cuántos tienen una media estrictamente mayor.
        puesto = 1 + sum(1 for m, _ in medias.values() if m > media)
        filas.append(
            FilaOrador(
                orador=orador,
                equipo=torneo.orador(orador).equipo,
                puesto=puesto,
                media=float(media),
                rondas=rondas,
                premiado=puesto <= torneo.config.premios_orador,
            )
        )
    return filas


def _medias_oradores(torneo: Torneo) -> dict[str, tuple[Fraction, int]]:
    """Orador → (media exacta, rondas puntuadas), solo de equipos reales activos (§8)."""
    activos = {e.id for e in torneo.equipos_reales()}
    del_equipo = {o.id for o in torneo.oradores if o.equipo in activos}
    puntuaciones: dict[str, list[int]] = defaultdict(list)
    for actuacion in actuaciones(torneo):
        for orador, puntos in actuacion.oradores:
            if orador in del_equipo:
                puntuaciones[orador].append(puntos)
    return {o: (_media(p), len(p)) for o, p in puntuaciones.items()}


# ── Final ──────────────────────────────────────────────────────────────────


def finalistas(torneo: Torneo, excluidos: Collection[str] = ()) -> list[str]:
    """Los N primeros de la clasificación para la final (§7, «Final»).

    N = `equipos` de la eliminatoria final. Se saltan los `excluidos`
    (ausentes en la final) y los que superan el máximo de rondas en iron
    (§6.1), y entra el siguiente de la clasificación.
    """
    plazas = torneo.equipos_eliminatoria(CLAVE_FINAL)
    candidatos = [
        f.equipo for f in clasificar_equipos(torneo) if f.elegible and f.equipo not in excluidos
    ]
    return candidatos[:plazas]


def no_elegibles(torneo: Torneo) -> list[FilaEquipo]:
    """Filas de los equipos que no pueden ir a la final por exceso de irons (§6.1, §7)."""
    return [f for f in clasificar_equipos(torneo) if not f.elegible]


def oradores_swing(torneo: Torneo) -> list[tuple[str, dict[str, int]]]:
    """Puntos de los oradores de swings en clasificatorias cerradas (§8, decisión U7).

    Lista de (orador, {clave de ronda → puntos}) en el orden de alta de los
    oradores; solo los que tienen alguna ronda puntuada. No clasifican: es solo
    un registro para la exportación.
    """
    swings = {e.id for e in torneo.equipos if e.swing}
    puntos: dict[str, dict[str, int]] = defaultdict(dict)
    for actuacion in actuaciones(torneo):
        if actuacion.equipo in swings:
            for orador, valor in actuacion.oradores:
                puntos[orador][actuacion.ronda] = valor
    return [(o.id, puntos[o.id]) for o in torneo.oradores if o.id in puntos]
