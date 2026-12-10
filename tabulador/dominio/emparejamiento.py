"""Draw de equipos: participantes, swings, cortes, repeticiones, posiciones (§4, §7).

El equilibrio de posiciones entre rondas está en `posiciones` (§4.6).

El azar llega siempre como semilla entera: el draw se reproduce con ella (§4.9).
"""

from __future__ import annotations

import math
import random
from itertools import combinations

from tabulador.dominio import motivos, posiciones
from tabulador.dominio.clasificacion import (
    FilaEquipo,
    clasificar_equipos,
    explicar_separacion,
    finalistas,
    no_elegibles,
)
from tabulador.dominio.disponibilidad import equipos_esperados, participantes
from tabulador.dominio.jueces import asignar_jueces
from tabulador.dominio.modelo import (
    POSICIONES,
    Equipo,
    ErrorDominio,
    EstadoRonda,
    Motivo,
    Orador,
    Ronda,
    Sala,
    Torneo,
)
from tabulador.dominio.rondas import exigir_borrador, exigir_puede_generar, texto_disponibilidad

EQUIPOS_POR_SALA = len(POSICIONES)
LETRAS_SWING = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
"""Letras para los nombres «Swing A», «Swing B»… (§4.2). En el corte nunca hacen
falta más de 3; los no presentados (§4.11) pueden pedir alguno más."""

Par = frozenset[str]


# ── Generación (§4.1–§4.9, §7 «Final») ─────────────────────────────────────


def generar_draw(torneo: Torneo, clave: str, semilla: int, momento: str) -> None:
    """Genera (o regenera) el draw de la ronda en borrador (§4.1–§4.9, §7 «Final»).

    Comprueba los requisitos con `rondas.exigir_puede_generar`. Usa
    `random.Random(semilla)` para todo el azar del draw, incluidos los jueces
    (`jueces.asignar_jueces`). Clasificatoria: ronda 1 al azar (§4.3), si no
    por clasificación (§4.4), swings en la última sala creados o reutilizados
    (§4.2), evitar repeticiones si está activado (§4.5), posiciones al azar o
    equilibradas según el ajuste (§4.6, `posiciones`), nombres de sala de
    `datos.salas` ampliando la lista si faltan (§4.7). Final:
    `disponibilidad.equipos_esperados` en una sala con posiciones al azar (si
    un finalista falta, motivo de quién entra en su lugar, C6).
    Sustituye `ronda.salas`, guarda la semilla, pone el estado en BORRADOR y
    rehace los motivos de §4.9: se descartan los anteriores (decisión U1) y se
    empieza por uno de tipo GENERACION y otro con la disponibilidad usada.
    Olvida los no presentados de un draw anterior (§4.11, M3).
    """
    exigir_puede_generar(torneo, clave)
    ronda = torneo.ronda(clave)
    rng = random.Random(semilla)
    texto = f"Draw generado con la semilla {semilla} (sirve para reproducirlo)."
    ronda.motivos = [
        motivos.nuevo(motivos.GENERACION, texto, momento),
        motivos.nuevo(motivos.ESTADO, texto_disponibilidad(torneo, ronda), momento),
    ]
    ronda.ausentes.no_presentados = {}
    if ronda.es_clasificatoria:
        bloques = _bloques_clasificatoria(torneo, ronda, rng, momento)
    else:
        bloques = [_equipos_final(torneo, ronda, momento)]
    ronda.salas, opciones = _crear_salas(torneo, ronda, bloques, rng, momento)
    if opciones:
        texto = posiciones.texto_generacion(torneo, ronda, opciones)
        ronda.motivos.append(motivos.nuevo(motivos.POSICIONES, texto, momento))
    ronda.semilla = semilla
    ronda.estado = EstadoRonda.BORRADOR
    asignar_jueces(torneo, ronda, rng, momento)


def _bloques_clasificatoria(
    torneo: Torneo, ronda: Ronda, rng: random.Random, momento: str
) -> list[list[str]]:
    """Orden de corte, bloques de 4 con swings al final y §4.5 (§4.2–§4.5).

    Los nombres de sala se fijan antes (el bloque i recibirá el nombre i, §4.7)
    para que los motivos de fronteras e intercambios citen la sala por su nombre.
    """
    presentes = participantes(torneo, ronda)
    n_salas = math.ceil(len(presentes) / EQUIPOS_POR_SALA)
    nombres = _nombres_sala(torneo, ronda, n_salas, momento)
    if _es_primera_clasificatoria(torneo, ronda):
        orden = _orden_aleatorio(torneo, ronda, presentes, rng, momento)
        filas: dict[str, FilaEquipo] = {}
    else:
        filas = {f.equipo: f for f in clasificar_equipos(torneo)}
        orden = _orden_por_clasificacion(torneo, ronda, presentes, filas, nombres, momento)
    swings = _swings(torneo, EQUIPOS_POR_SALA * n_salas - len(orden))
    # La última sala recibe los sobrantes y los swings (§4.3, §4.4).
    completos = orden + swings
    bloques = [
        completos[i : i + EQUIPOS_POR_SALA] for i in range(0, len(completos), EQUIPOS_POR_SALA)
    ]
    _anotar_resumen(torneo, ronda, presentes, n_salas, swings, momento)
    if torneo.config.evitar_repeticiones and filas:
        _evitar_repeticiones(torneo, ronda, bloques, filas, nombres, rng, momento)
    return bloques


def _es_primera_clasificatoria(torneo: Torneo, ronda: Ronda) -> bool:
    """True si es la primera clasificatoria, que se sortea al azar (§4.3)."""
    return torneo.rondas_clasificatorias().index(ronda) == 0


def _orden_aleatorio(
    torneo: Torneo, ronda: Ronda, presentes: list[str], rng: random.Random, momento: str
) -> list[str]:
    """Orden aleatorio de los participantes para la ronda 1 (§4.3)."""
    orden = list(presentes)
    rng.shuffle(orden)
    nombres = ", ".join(torneo.nombre(e) for e in orden)
    texto = f"{ronda.etiqueta}: orden aleatorio para el corte: {nombres}."
    ronda.motivos.append(motivos.nuevo(motivos.CORTE, texto, momento))
    return orden


def _orden_por_clasificacion(
    torneo: Torneo,
    ronda: Ronda,
    presentes: list[str],
    filas: dict[str, FilaEquipo],
    nombres: list[str],
    momento: str,
) -> list[str]:
    """Participantes en el orden de la clasificación y motivos de cortes (§4.4, §4.9).

    `nombres`: nombre de sala que recibirá cada bloque de 4, en orden.
    """
    # `filas` conserva el orden de la clasificación (los dict mantienen la inserción).
    orden = [e for e in filas if e in presentes]
    orden += [e for e in presentes if e not in filas]  # Defensa: nadie se queda fuera.
    lista = ", ".join(
        f"{i}. {torneo.nombre(e)} ({filas[e].puntos if e in filas else 0} p.)"
        for i, e in enumerate(orden, start=1)
    )
    texto = f"Orden de clasificación usado para el corte: {lista}."
    ronda.motivos.append(motivos.nuevo(motivos.CORTE, texto, momento))
    _anotar_fronteras(torneo, ronda, orden, filas, nombres, momento)
    return orden


def _anotar_fronteras(
    torneo: Torneo,
    ronda: Ronda,
    orden: list[str],
    filas: dict[str, FilaEquipo],
    nombres: list[str],
    momento: str,
) -> None:
    """Qué criterio separó a los empatados a puntos en cada frontera de sala (§4.9).

    Cita las salas por el nombre que reciben (`nombres`, uno por bloque).
    """
    for corte in range(EQUIPOS_POR_SALA, len(orden), EQUIPOS_POR_SALA):
        arriba, abajo = filas.get(orden[corte - 1]), filas.get(orden[corte])
        if arriba is None or abajo is None or arriba.puntos != abajo.puntos:
            continue
        sala = corte // EQUIPOS_POR_SALA
        texto = (
            f"Frontera entre {nombres[sala - 1]} y {nombres[sala]}: "
            f"{explicar_separacion(torneo, arriba, abajo)}."
        )
        ronda.motivos.append(motivos.nuevo(motivos.DESEMPATE, texto, momento))


def _anotar_resumen(
    torneo: Torneo,
    ronda: Ronda,
    presentes: list[str],
    n_salas: int,
    swings: list[str],
    momento: str,
) -> None:
    """Motivo con equipos, salas y swings de la ronda (§4.2, §4.9)."""
    texto = f"{len(presentes)} equipos presentes, {n_salas} salas"
    if swings:
        nombres = ", ".join(torneo.nombre(s) for s in swings)
        texto += f" y {len(swings)} swing(s) en la última sala: {nombres}"
    ronda.motivos.append(motivos.nuevo(motivos.CORTE, texto + ".", momento))


# ── Swings (§4.2) ──────────────────────────────────────────────────────────


def _swings(torneo: Torneo, necesarios: int) -> list[str]:
    """Los `necesarios` primeros swings, creando los que falten (§4.2)."""
    existentes = [e.id for e in torneo.equipos if e.swing]
    while len(existentes) < necesarios:
        existentes.append(_crear_swing(torneo).id)
    return existentes[:necesarios]


def _crear_swing(torneo: Torneo) -> Equipo:
    """Crea «Swing X» con oradores «Swing X · 1» y «Swing X · 2» (§4.2)."""
    usados = {e.nombre for e in torneo.equipos}
    letra = next(c for c in LETRAS_SWING if f"Swing {c}" not in usados)
    nombre = f"Swing {letra}"
    equipo_id = torneo.nuevo_id("E")
    oradores = []
    for numero in (1, 2):
        orador_id = torneo.nuevo_id("O")
        torneo.oradores.append(Orador(orador_id, f"{nombre} · {numero}", equipo_id))
        oradores.append(orador_id)
    equipo = Equipo(equipo_id, nombre, oradores, swing=True, sorteo=None)
    torneo.equipos.append(equipo)
    return equipo


# ── Equipo no presentado (§4.11) ───────────────────────────────────────────


def marcar_no_presentado(torneo: Torneo, clave: str, equipo_id: str, momento: str) -> str:
    """Un swing ocupa el sitio de un equipo que no se presentó (§4.11, decisión M3).

    Solo en una clasificatoria APROBADA y en una sala sin resultado. El swing
    es el primero que no está ya en el draw de la ronda (o uno nuevo). El
    equipo pasa a `ausentes.equipos` (0 puntos y puntos de ausencia al cerrar)
    y a `ausentes.no_presentados`. Añade un motivo AVISO. Devuelve el swing.
    """
    ronda = torneo.ronda(clave)
    sala, posicion = _sitio_sustituible(torneo, ronda, equipo_id)
    swing = _swing_libre(torneo, ronda)
    sala.posiciones[posicion] = swing
    if equipo_id not in ronda.ausentes.equipos:
        ronda.ausentes.equipos.append(equipo_id)
    ronda.ausentes.no_presentados[equipo_id] = swing
    texto = (
        f"{torneo.nombre(equipo_id)} no se presentó en {sala.nombre} ({posicion}): ocupa su "
        f"sitio {torneo.nombre(swing)}. {torneo.nombre(equipo_id)} cuenta como ausente "
        f"(0 puntos y {torneo.config.puntos_ausencia} por orador)."
    )
    ronda.motivos.append(motivos.nuevo(motivos.AVISO, texto, momento))
    return swing


def deshacer_no_presentado(torneo: Torneo, clave: str, equipo_id: str, momento: str) -> None:
    """El equipo vuelve al sitio que ocupa su swing sustituto (§4.11).

    Solo en APROBADA y si esa sala aún no tiene resultado. Deja de estar
    ausente en la ronda. Añade un motivo AVISO.
    """
    ronda = torneo.ronda(clave)
    nombre = torneo.nombre(equipo_id)
    swing = ronda.ausentes.no_presentados.get(equipo_id)
    if swing is None:
        raise ErrorDominio(f"{nombre} no está marcado como no presentado en {ronda.etiqueta}.")
    _exigir_aprobada_para_no_presentado(ronda)
    if not torneo.equipo(equipo_id).activo:
        raise ErrorDominio(f"{nombre} está retirado: reactívalo antes en Participantes.")
    sala, posicion = _sitio_equipo(torneo, ronda, swing)
    _exigir_sin_resultado(sala)
    sala.posiciones[posicion] = equipo_id
    del ronda.ausentes.no_presentados[equipo_id]
    ronda.ausentes.equipos = [e for e in ronda.ausentes.equipos if e != equipo_id]
    texto = (
        f"Deshecho: {nombre} sí juega en {sala.nombre} ({posicion}) "
        f"en lugar de {torneo.nombre(swing)}."
    )
    ronda.motivos.append(motivos.nuevo(motivos.AVISO, texto, momento))


def _sitio_sustituible(torneo: Torneo, ronda: Ronda, equipo_id: str) -> tuple[Sala, str]:
    """Sala y posición del equipo, comprobando que se puede marcar no presentado (§4.11)."""
    if not ronda.es_clasificatoria:
        raise ErrorDominio(
            f"En la {ronda.etiqueta} no se usan swings: desbloquea el draw, marca al equipo "
            "como ausente y regenéralo (entra el siguiente de la clasificación)."
        )
    _exigir_aprobada_para_no_presentado(ronda)
    if torneo.equipo(equipo_id).swing:
        raise ErrorDominio("Un swing no se puede marcar como no presentado.")
    sala, posicion = _sitio_equipo(torneo, ronda, equipo_id)
    _exigir_sin_resultado(sala)
    return sala, posicion


def _exigir_aprobada_para_no_presentado(ronda: Ronda) -> None:
    """Los no presentados se marcan y deshacen con el draw aprobado (§4.11)."""
    if ronda.estado is not EstadoRonda.APROBADA:
        raise ErrorDominio(
            f"Un equipo no presentado se marca con el draw de {ronda.etiqueta} aprobado y "
            "antes de cerrar la ronda."
        )


def _exigir_sin_resultado(sala: Sala) -> None:
    """La sala no puede tener resultado guardado (decisión M3)."""
    if sala.resultado is not None:
        raise ErrorDominio(
            f"{sala.nombre} ya tiene el resultado guardado. Para cambiar quién jugó allí, "
            "vuelve a una copia anterior desde el menú Copias."
        )


def _swing_libre(torneo: Torneo, ronda: Ronda) -> str:
    """El primer swing que no está en el draw de la ronda; si no hay, uno nuevo (§4.11)."""
    en_draw = {e for sala in ronda.salas for e in sala.equipos()}
    for equipo in torneo.equipos:
        if equipo.swing and equipo.id not in en_draw:
            return equipo.id
    return _crear_swing(torneo).id


# ── Evitar repeticiones (§4.5) ─────────────────────────────────────────────


def pares_repetidos(torneo: Torneo, clave: str) -> list[tuple[str, str, str]]:
    """Cada repetición del draw de la ronda como (equipo, equipo, nombre de sala) (§4.5, §4.9).

    Una repetición es un par de equipos reales de una misma sala que ya
    compartió sala en alguna clasificatoria anterior. En orden de sala y de
    posición.
    """
    ronda = torneo.ronda(clave)
    previos = _pares_anteriores(torneo, ronda)
    lista = []
    for sala in sorted(ronda.salas, key=lambda s: s.orden):
        reales = [e for e in sala.equipos() if not torneo.equipo(e).swing]
        for a, b in combinations(reales, 2):
            if frozenset((a, b)) in previos:
                lista.append((a, b, sala.nombre))
    return lista


def repeticiones(torneo: Torneo, clave: str) -> int:
    """Pares de equipos reales de una misma sala de la ronda que ya coincidieron
    en alguna sala de una clasificatoria anterior (§4.5)."""
    ronda = torneo.ronda(clave)
    bloques = [sala.equipos() for sala in ronda.salas]
    return _contar_repeticiones(torneo, bloques, _pares_anteriores(torneo, ronda))


def _pares_anteriores(torneo: Torneo, ronda: Ronda) -> set[Par]:
    """Pares de equipos reales que compartieron sala en clasificatorias anteriores (§4.5)."""
    indice = torneo.rondas.index(ronda)
    pares: set[Par] = set()
    for anterior in torneo.rondas[:indice]:
        if anterior.es_clasificatoria:
            for sala in anterior.salas:
                pares |= _pares_sala(torneo, sala.equipos())
    return pares


def _pares_sala(torneo: Torneo, equipos: list[str]) -> set[Par]:
    """Pares de equipos reales de una sala (los swings no cuentan, §4.5)."""
    reales = [e for e in equipos if not torneo.equipo(e).swing]
    return {frozenset(par) for par in combinations(reales, 2)}


def _contar_repeticiones(torneo: Torneo, bloques: list[list[str]], previos: set[Par]) -> int:
    """Nº de pares de una misma sala que ya coincidieron antes (§4.5)."""
    return sum(len(_pares_sala(torneo, bloque) & previos) for bloque in bloques)


def _evitar_repeticiones(
    torneo: Torneo,
    ronda: Ronda,
    bloques: list[list[str]],
    filas: dict[str, FilaEquipo],
    nombres: list[str],
    rng: random.Random,
    momento: str,
) -> None:
    """Aplica el mejor intercambio entre salas contiguas hasta que ninguno mejore (§4.5).

    Solo entre equipos reales con exactamente los mismos puntos, para no mover
    a nadie de nivel; empates entre candidatos al azar con `rng`. Los motivos
    citan las salas por el nombre que reciben (`nombres`, uno por bloque).
    """
    previos = _pares_anteriores(torneo, ronda)
    actual = _contar_repeticiones(torneo, bloques, previos)
    inicial = actual
    while actual > 0:
        candidatos = _mejores_intercambios(torneo, bloques, filas, previos, actual)
        if not candidatos:
            break
        sala, a, b, nuevo = rng.choice(candidatos)
        _aplicar_intercambio(bloques, sala, a, b)
        texto = (
            f"Intercambio para evitar repeticiones: {torneo.nombre(a)} ({nombres[sala]}) "
            f"↔ {torneo.nombre(b)} ({nombres[sala + 1]}), ambos con {filas[a].puntos} puntos; "
            f"repeticiones {actual} → {nuevo}."
        )
        ronda.motivos.append(motivos.nuevo(motivos.REPETICIONES, texto, momento))
        actual = nuevo
    texto = (
        "Repeticiones (pares de equipos que ya compartieron sala en una ronda anterior): "
        f"{inicial} tras el corte; {actual} tras los intercambios."
    )
    ronda.motivos.append(motivos.nuevo(motivos.REPETICIONES, texto, momento))


def _mejores_intercambios(
    torneo: Torneo,
    bloques: list[list[str]],
    filas: dict[str, FilaEquipo],
    previos: set[Par],
    actual: int,
) -> list[tuple[int, str, str, int]]:
    """Intercambios permitidos que más reducen las repeticiones: (sala, a, b, nuevo total)."""
    mejores: list[tuple[int, str, str, int]] = []
    mejor = actual
    for sala in range(len(bloques) - 1):
        for a, b in _parejas_intercambiables(torneo, bloques[sala], bloques[sala + 1], filas):
            _aplicar_intercambio(bloques, sala, a, b)
            nuevo = _contar_repeticiones(torneo, bloques, previos)
            _aplicar_intercambio(bloques, sala, b, a)  # Deshace la prueba.
            if nuevo < mejor:
                mejor, mejores = nuevo, []
            if nuevo == mejor < actual:
                mejores.append((sala, a, b, nuevo))
    return mejores


def _parejas_intercambiables(
    torneo: Torneo, arriba: list[str], abajo: list[str], filas: dict[str, FilaEquipo]
) -> list[tuple[str, str]]:
    """Pares (a de la sala de arriba, b de la de abajo) reales y con los mismos puntos."""
    return [
        (a, b)
        for a in arriba
        for b in abajo
        if a in filas
        and b in filas
        and not torneo.equipo(a).swing
        and not torneo.equipo(b).swing
        and filas[a].puntos == filas[b].puntos
    ]


def _aplicar_intercambio(bloques: list[list[str]], sala: int, a: str, b: str) -> None:
    """Cambia `a` (en la sala `sala`) por `b` (en la sala `sala + 1`)."""
    arriba, abajo = bloques[sala], bloques[sala + 1]
    arriba[arriba.index(a)] = b
    abajo[abajo.index(b)] = a


# ── Final (§7 «Final», C6) ─────────────────────────────────────────────────


def _equipos_final(torneo: Torneo, ronda: Ronda, momento: str) -> list[str]:
    """Finalistas presentes y motivos de quién entra por un ausente (§7, C6) o
    por un equipo con demasiados irons (§6.1)."""
    equipos = equipos_esperados(torneo, ronda)
    nombres = ", ".join(torneo.nombre(e) for e in equipos)
    ronda.motivos.append(
        motivos.nuevo(motivos.CORTE, f"Finalistas por la clasificación: {nombres}.", momento)
    )
    puestos = {f.equipo: f.puesto for f in clasificar_equipos(torneo)}
    ultimo = max((puestos.get(e, 0) for e in equipos), default=0)
    # Solo se explica el salto de los que habrían entrado por su puesto.
    for fila in (f for f in no_elegibles(torneo) if f.puesto < ultimo):
        texto = (
            f"{torneo.nombre(fila.equipo)} no puede ir a la {ronda.etiqueta}: hizo iron en "
            f"{fila.irons} rondas (máximo {torneo.config.max_iron})."
        )
        ronda.motivos.append(motivos.nuevo(motivos.AVISO, texto, momento))
    sin_ausencias = finalistas(torneo)
    faltan = [e for e in sin_ausencias if e not in equipos]
    entran = [e for e in equipos if e not in sin_ausencias]
    for ausente, sustituto in zip(faltan, entran, strict=False):
        texto = (
            f"{torneo.nombre(ausente)} está ausente en {ronda.etiqueta}: "
            f"entra {torneo.nombre(sustituto)}, el siguiente de la clasificación."
        )
        ronda.motivos.append(motivos.nuevo(motivos.AVISO, texto, momento))
    _anotar_ultimo_corte_final(torneo, ronda, equipos, momento)
    return equipos


def _anotar_ultimo_corte_final(
    torneo: Torneo, ronda: Ronda, equipos: list[str], momento: str
) -> None:
    """Si el último finalista empata a puntos con el primero que se queda fuera,
    qué criterio los separó (§4.9, §7)."""
    ausentes = set(ronda.ausentes.equipos)
    candidatos = [f for f in clasificar_equipos(torneo) if f.elegible and f.equipo not in ausentes]
    dentro = [f for f in candidatos if f.equipo in equipos]
    fuera = [f for f in candidatos if f.equipo not in equipos]
    if not dentro or not fuera or dentro[-1].puntos != fuera[0].puntos:
        return
    texto = f"Último puesto de la final: {explicar_separacion(torneo, dentro[-1], fuera[0])}."
    ronda.motivos.append(motivos.nuevo(motivos.DESEMPATE, texto, momento))


# ── Salas: posiciones y nombres (§4.6, §4.7) ───────────────────────────────


def _crear_salas(
    torneo: Torneo, ronda: Ronda, bloques: list[list[str]], rng: random.Random, momento: str
) -> tuple[list[Sala], list[int]]:
    """Una sala por bloque, con sus posiciones y nombres de la lista (§4.6, §4.7).

    Posiciones equilibradas si toca (`posiciones.equilibrar`) y ya hay rondas
    anteriores; si no, al azar puro. Devuelve también cuántos repartos igual de
    buenos había en cada sala cuando se equilibraron (lista vacía si no).
    En clasificatorias los nombres ya se fijaron en `_bloques_clasificatoria`:
    `_nombres_sala` no añade nada la segunda vez y devuelve los mismos.
    """
    nombres = _nombres_sala(torneo, ronda, len(bloques), momento)
    previas = posiciones.historial(torneo, ronda) if posiciones.equilibrar(torneo, ronda) else {}
    salas, opciones = [], []
    for orden, bloque in enumerate(bloques, start=1):
        if previas:
            reparto, cuantos = posiciones.sortear_equilibrado(bloque, previas, rng)
            opciones.append(cuantos)
        else:
            reparto = _posiciones_al_azar(bloque, rng)
        sala = Sala(id=f"S{orden}", nombre=nombres[orden - 1], orden=orden, posiciones=reparto)
        salas.append(sala)
    return salas, opciones


def _posiciones_al_azar(equipos: list[str], rng: random.Random) -> dict[str, str]:
    """Permutación aleatoria pura de AG/AO/BG/BO (§4.6)."""
    mezcla = list(equipos)
    rng.shuffle(mezcla)
    return dict(zip(POSICIONES, mezcla, strict=True))


def _nombres_sala(torneo: Torneo, ronda: Ronda, cuantas: int, momento: str) -> list[str]:
    """Los `cuantas` primeros nombres de `datos.salas`, añadiendo «Sala k» si faltan (§2, §4.7)."""
    lista = torneo.datos.salas
    anadidos = []
    while len(lista) < cuantas:
        numero = 1
        while f"Sala {numero}" in lista:
            numero += 1
        lista.append(f"Sala {numero}")
        anadidos.append(lista[-1])
    if anadidos:
        texto = f"Faltaban nombres de sala; se añaden a la lista: {', '.join(anadidos)}."
        ronda.motivos.append(motivos.nuevo(motivos.AVISO, texto, momento))
    return lista[:cuantas]


# ── Operaciones manuales en borrador (§4.10). Cada una añade un motivo MANUAL
# y lanza ErrorDominio si la ronda no está en borrador o los datos no cuadran.


def resortear_posiciones(
    torneo: Torneo, clave: str, sala_id: str, semilla: int, momento: str
) -> None:
    """Vuelve a sortear las posiciones de una sala (§4.6, §4.10). La semilla va al motivo.

    Si las posiciones se equilibran (`posiciones.equilibrar`), sortea entre los
    repartos igual de equilibrados distintos del actual (ErrorDominio si no hay).
    """
    ronda = _ronda_borrador(torneo, clave)
    sala = ronda.sala(sala_id)
    rng = random.Random(semilla)
    if posiciones.equilibrar(torneo, ronda):
        sala.posiciones = posiciones.resortear_equilibrado(torneo, ronda, sala, rng)
        como = "entre los repartos igual de equilibrados"
    else:
        sala.posiciones = _posiciones_al_azar(sala.equipos(), rng)
        como = "al azar"
    reparto = ", ".join(f"{p} {torneo.nombre(e)}" for p, e in sala.posiciones.items())
    texto = f"posiciones de {sala.nombre} sorteadas de nuevo {como} (semilla {semilla}): {reparto}"
    ronda.motivos.append(_motivo_manual(texto, momento))


def intercambiar_equipos(
    torneo: Torneo, clave: str, equipo_a: str, equipo_b: str, momento: str
) -> None:
    """Intercambia sala y posición de dos equipos del draw (misma sala o distinta)."""
    ronda = _ronda_borrador(torneo, clave)
    if equipo_a == equipo_b:
        raise ErrorDominio("Elige dos equipos distintos para intercambiarlos.")
    sala_a, posicion_a = _sitio_equipo(torneo, ronda, equipo_a)
    sala_b, posicion_b = _sitio_equipo(torneo, ronda, equipo_b)
    sala_a.posiciones[posicion_a] = equipo_b
    sala_b.posiciones[posicion_b] = equipo_a
    texto = (
        f"intercambiados {torneo.nombre(equipo_a)} y {torneo.nombre(equipo_b)} "
        f"({sala_a.nombre} {posicion_a} ↔ {sala_b.nombre} {posicion_b})"
    )
    ronda.motivos.append(_motivo_manual(texto, momento))


def cambiar_nombre_sala(
    torneo: Torneo, clave: str, sala_id: str, nombre: str, momento: str
) -> None:
    """Pone a la sala otro nombre de `datos.salas`; si otra sala lo tenía, se lo cambian."""
    ronda = _ronda_borrador(torneo, clave)
    sala = ronda.sala(sala_id)
    if nombre not in torneo.datos.salas:
        raise ErrorDominio(f"«{nombre}» no está en la lista de salas del torneo.")
    if sala.nombre == nombre:
        return
    otra = next((s for s in ronda.salas if s.nombre == nombre), None)
    anterior = sala.nombre
    sala.nombre = nombre
    texto = f"la sala «{anterior}» pasa a llamarse «{nombre}»"
    if otra is not None:
        otra.nombre = anterior
        texto += f" y la que se llamaba así pasa a «{anterior}»"
    ronda.motivos.append(_motivo_manual(texto, momento))


def _ronda_borrador(torneo: Torneo, clave: str) -> Ronda:
    """La ronda, comprobando que está en borrador (§4.10)."""
    ronda = torneo.ronda(clave)
    exigir_borrador(ronda)
    return ronda


def _sitio_equipo(torneo: Torneo, ronda: Ronda, equipo: str) -> tuple[Sala, str]:
    """Sala y posición del equipo en el draw; ErrorDominio si no está."""
    sala = ronda.sala_de_equipo(equipo)
    posicion = sala.posicion_de(equipo) if sala else None
    if sala is None or posicion is None:
        raise ErrorDominio(f"{torneo.nombre(equipo)} no está en el draw de {ronda.etiqueta}.")
    return sala, posicion


def _motivo_manual(texto: str, momento: str) -> Motivo:
    """Motivo «cambio manual: …» (§4.10)."""
    return motivos.nuevo(motivos.MANUAL, f"cambio manual: {texto}", momento)
