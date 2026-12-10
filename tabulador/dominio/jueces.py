"""Jueces: nota efectiva, reparto, operaciones manuales y valoraciones (§5, §4.10).

Dependencias: `modelo`, `motivos`, `disponibilidad`, `clasificacion`, `rondas`.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from itertools import groupby

from tabulador.dominio import motivos
from tabulador.dominio.clasificacion import clasificar_equipos
from tabulador.dominio.disponibilidad import jueces_disponibles
from tabulador.dominio.modelo import (
    ErrorDominio,
    JuecesSala,
    Ronda,
    Sala,
    Torneo,
    Valoracion,
)
from tabulador.dominio.rondas import exigir_borrador

NOTA_SIN_DATOS = 5.0
"""Nota efectiva de todos cuando nadie tiene datos (§5.1)."""

NOTA_MIN = 0.0
NOTA_MAX = 10.0
"""Rango de notas y valoraciones (§5.1)."""

PRESIDENTE = -1
"""Papel de presidente en `_papel`; los panelistas usan su índice (0, 1…)."""


@dataclass(frozen=True)
class NotaJuez:
    """Nota efectiva de un juez y cuántos datos la sostienen (§5.1)."""

    juez: str
    nota: float
    datos: int


# ── Nota efectiva (§5.1) ───────────────────────────────────────────────────


def notas_efectivas(torneo: Torneo) -> dict[str, NotaJuez]:
    """Nota efectiva de cada juez (activos e inactivos) (§5.1).

    Datos = nota inicial (si hay) + todas sus valoraciones; nota = su media.
    Sin datos: media de las notas efectivas de los que sí tienen; si nadie
    tiene datos, 5 para todos. `datos` es 0 en esos casos.
    """
    datos = {juez.id: _datos_juez(torneo, juez.id) for juez in torneo.jueces}
    con_datos = {jid: sum(valores) / len(valores) for jid, valores in datos.items() if valores}
    # Quien no tiene datos recibe la media de los demás: así no le perjudica (J1).
    por_defecto = sum(con_datos.values()) / len(con_datos) if con_datos else NOTA_SIN_DATOS
    return {
        jid: NotaJuez(jid, con_datos.get(jid, por_defecto), len(valores))
        for jid, valores in datos.items()
    }


def _datos_juez(torneo: Torneo, juez_id: str) -> list[float]:
    """Nota inicial (si hay) más todas las valoraciones del juez (§5.1)."""
    juez = torneo.juez(juez_id)
    inicial = [juez.nota_inicial] if juez.nota_inicial is not None else []
    return inicial + [v.nota for v in torneo.valoraciones if v.juez == juez_id]


# ── Reparto automático (§5.2, §5.3) ────────────────────────────────────────


def asignar_jueces(torneo: Torneo, ronda: Ronda, rng: random.Random, momento: str) -> None:
    """Rellena `sala.jueces` de todas las salas de la ronda y añade motivos (§5.2, §5.3).

    Clasificatoria (§5.2): disponibles por nota efectiva ↓ (empates al azar
    con `rng`, anotado en motivos); salas por fuerza (suma de puntos de sus
    equipos reales antes de la ronda; empates por `sala.orden`); un presidente
    por sala de la más fuerte a la más débil; sobrantes como panelistas en ronda
    desde la más fuerte; si faltan, las más débiles sin juez + motivo AVISO.
    Final (§5.3): todos los disponibles en la única sala; preside el de mayor
    nota (empates al azar), el resto panelistas, en orden de nota.
    Disponibles = `disponibilidad.jueces_disponibles`.
    """
    for sala in ronda.salas:
        sala.jueces = JuecesSala()
    notas = notas_efectivas(torneo)
    orden = _ordenar_por_nota(torneo, jueces_disponibles(torneo, ronda), notas, rng, ronda, momento)
    if ronda.es_clasificatoria:
        _repartir_clasificatoria(torneo, ronda, orden, notas, momento)
    else:
        _repartir_final(torneo, ronda, orden, notas, momento)


def _ordenar_por_nota(
    torneo: Torneo,
    jueces: list[str],
    notas: dict[str, NotaJuez],
    rng: random.Random,
    ronda: Ronda,
    momento: str,
) -> list[str]:
    """Jueces por nota efectiva ↓ con empates sorteados; anota los sorteos (§5.2.1, §4.9)."""
    # Una clave al azar por juez, sacada en orden fijo, hace el sorteo reproducible.
    azar = {jid: rng.random() for jid in jueces}
    orden = sorted(jueces, key=lambda jid: (-notas[jid].nota, azar[jid]))
    for nota, grupo in groupby(orden, key=lambda jid: notas[jid].nota):
        empatados = list(grupo)
        if len(empatados) > 1:
            nombres = ", ".join(torneo.nombre(j) for j in empatados)
            texto = f"Sorteo entre jueces empatados a nota {motivos.nota(nota)}: orden {nombres}."
            ronda.motivos.append(motivos.nuevo(motivos.JUECES, texto, momento))
    return orden


def _repartir_clasificatoria(
    torneo: Torneo, ronda: Ronda, orden: list[str], notas: dict[str, NotaJuez], momento: str
) -> None:
    """Presidentes de la sala más fuerte a la más débil y panelistas en ronda (§5.2.2–§5.2.5)."""
    salas = _salas_por_fuerza(torneo, ronda)
    if not salas:
        return
    for indice, juez in enumerate(orden):
        sala = salas[indice % len(salas)]
        if indice < len(salas):
            sala.jueces.presidente = juez
        else:
            sala.jueces.panelistas.append(juez)
    reparto = ", ".join(f"{torneo.nombre(j)} ({motivos.nota(notas[j].nota)})" for j in orden)
    salas_texto = ", ".join(s.nombre for s in salas)
    texto = (
        f"Jueces por nota efectiva: {reparto or 'ninguno'}. "
        f"Salas de la más fuerte a la más débil: {salas_texto}."
    )
    ronda.motivos.append(motivos.nuevo(motivos.JUECES, texto, momento))
    sin_juez = [s.nombre for s in salas if s.jueces.presidente is None]
    if sin_juez:
        aviso = (
            f"Faltan jueces: {len(orden)} para {len(salas)} salas. Sin juez: {', '.join(sin_juez)}."
        )
        ronda.motivos.append(motivos.nuevo(motivos.AVISO, aviso, momento))


def _salas_por_fuerza(torneo: Torneo, ronda: Ronda) -> list[Sala]:
    """Salas por suma de puntos de sus equipos reales antes de la ronda; empates por orden.

    La ronda aún no está cerrada, así que la clasificación solo recoge las
    anteriores (§5.2.2).
    """
    puntos = {fila.equipo: fila.puntos for fila in clasificar_equipos(torneo)}

    def fuerza(sala: Sala) -> int:
        return sum(puntos.get(e, 0) for e in sala.equipos())

    return sorted(ronda.salas, key=lambda s: (-fuerza(s), s.orden))


def _repartir_final(
    torneo: Torneo, ronda: Ronda, orden: list[str], notas: dict[str, NotaJuez], momento: str
) -> None:
    """Todos los disponibles en la final; preside la mayor nota (§5.3)."""
    if not ronda.salas:
        return
    sala = ronda.salas[0]
    if not orden:
        texto = f"No hay jueces disponibles para {ronda.etiqueta}."
        ronda.motivos.append(motivos.nuevo(motivos.AVISO, texto, momento))
        return
    sala.jueces = JuecesSala(orden[0], list(orden[1:]))
    panelistas = ", ".join(torneo.nombre(j) for j in orden[1:]) or "ninguno"
    texto = (
        f"Preside {torneo.nombre(orden[0])} ({motivos.nota(notas[orden[0]].nota)}); "
        f"panelistas: {panelistas}."
    )
    ronda.motivos.append(motivos.nuevo(motivos.JUECES, texto, momento))


def jueces_libres(torneo: Torneo, ronda: Ronda) -> list[str]:
    """Jueces disponibles que no están en el draw, por nota efectiva ↓ (§4.10 «añadir»)."""
    notas = notas_efectivas(torneo)
    en_draw = {j for sala in ronda.salas for j in sala.jueces.todos()}
    libres = [j for j in jueces_disponibles(torneo, ronda) if j not in en_draw]
    return sorted(libres, key=lambda j: -notas[j].nota)


# ── Operaciones manuales en borrador (§4.10). Cada una añade un motivo MANUAL
# y lanza ErrorDominio si la ronda no está en borrador o los datos no cuadran.


def intercambiar_jueces(torneo: Torneo, clave: str, juez_a: str, juez_b: str, momento: str) -> None:
    """Intercambia el sitio (sala y papel) de dos jueces del draw."""
    ronda = _ronda_borrador(torneo, clave)
    if juez_a == juez_b:
        raise ErrorDominio("Elige dos jueces distintos para intercambiarlos.")
    sala_a, papel_a = _sitio(torneo, ronda, juez_a)
    sala_b, papel_b = _sitio(torneo, ronda, juez_b)
    antes = (_describir_sitio(sala_a, papel_a), _describir_sitio(sala_b, papel_b))
    _poner(sala_a, papel_a, juez_b)
    _poner(sala_b, papel_b, juez_a)
    texto = (
        f"intercambiados {torneo.nombre(juez_a)} ({antes[0]}) "
        f"y {torneo.nombre(juez_b)} ({antes[1]})"
    )
    _motivo_manual(ronda, texto, momento)


def mover_juez(torneo: Torneo, clave: str, juez: str, sala_id: str, momento: str) -> None:
    """Mueve un juez del draw a otra sala: entra como panelista, o preside si no hay presidente.

    Si el juez movido presidía su sala, el primer panelista de esa sala pasa a presidir.
    """
    ronda = _ronda_borrador(torneo, clave)
    origen, _ = _sitio(torneo, ronda, juez)
    destino = ronda.sala(sala_id)
    if origen is destino:
        raise ErrorDominio(f"{torneo.nombre(juez)} ya está en {destino.nombre}.")
    sacar_de_sala(origen, juez)
    _colocar(destino, juez)
    texto = f"{torneo.nombre(juez)} movido de {origen.nombre} a {destino.nombre}"
    _motivo_manual(ronda, texto, momento)


def quitar_juez(torneo: Torneo, clave: str, juez: str, momento: str) -> None:
    """Quita un juez del draw (si presidía, el primer panelista pasa a presidir)."""
    ronda = _ronda_borrador(torneo, clave)
    sala, _ = _sitio(torneo, ronda, juez)
    sacar_de_sala(sala, juez)
    _motivo_manual(ronda, f"{torneo.nombre(juez)} quitado de {sala.nombre}", momento)


def anadir_juez_a_sala(torneo: Torneo, clave: str, juez: str, sala_id: str, momento: str) -> None:
    """Añade un juez libre (activo y fuera del draw) a una sala, como en `mover_juez`."""
    ronda = _ronda_borrador(torneo, clave)
    datos = torneo.juez(juez)
    if not datos.activo:
        raise ErrorDominio(f"{datos.nombre} está desactivado.")
    if ronda.sala_de_juez(juez) is not None:
        raise ErrorDominio(f"{datos.nombre} ya está en el draw: muévelo en lugar de añadirlo.")
    sala = ronda.sala(sala_id)
    _colocar(sala, juez)
    _motivo_manual(ronda, f"{datos.nombre} añadido a {sala.nombre}", momento)


def cambiar_presidente(torneo: Torneo, clave: str, sala_id: str, juez: str, momento: str) -> None:
    """Hace presidente a un panelista de la sala; el presidente anterior pasa a panelista."""
    ronda = _ronda_borrador(torneo, clave)
    sala = ronda.sala(sala_id)
    if juez not in sala.jueces.panelistas:
        raise ErrorDominio(f"{torneo.nombre(juez)} no es panelista de {sala.nombre}.")
    anterior = sala.jueces.presidente
    indice = sala.jueces.panelistas.index(juez)
    if anterior is None:
        sala.jueces.panelistas.pop(indice)
    else:
        sala.jueces.panelistas[indice] = anterior
    sala.jueces.presidente = juez
    _motivo_manual(ronda, f"{torneo.nombre(juez)} pasa a presidir {sala.nombre}", momento)


def _ronda_borrador(torneo: Torneo, clave: str) -> Ronda:
    """La ronda, comprobando que está en borrador (§4.10)."""
    ronda = torneo.ronda(clave)
    exigir_borrador(ronda)
    return ronda


def _sitio(torneo: Torneo, ronda: Ronda, juez: str) -> tuple[Sala, int]:
    """Sala y papel (PRESIDENTE o índice de panelista) del juez; ErrorDominio si no está."""
    sala = ronda.sala_de_juez(juez)
    if sala is None:
        raise ErrorDominio(f"{torneo.nombre(juez)} no está en el draw de {ronda.etiqueta}.")
    if sala.jueces.presidente == juez:
        return sala, PRESIDENTE
    return sala, sala.jueces.panelistas.index(juez)


def _describir_sitio(sala: Sala, papel: int) -> str:
    """«presidente de Sala 1» o «panelista de Sala 2»."""
    rol = "presidente" if papel == PRESIDENTE else "panelista"
    return f"{rol} de {sala.nombre}"


def _poner(sala: Sala, papel: int, juez: str) -> None:
    """Coloca al juez en el papel indicado de la sala, sustituyendo a quien estuviera."""
    if papel == PRESIDENTE:
        sala.jueces.presidente = juez
    else:
        sala.jueces.panelistas[papel] = juez


def sacar_de_sala(sala: Sala, juez: str) -> None:
    """Saca al juez de la sala; si presidía, preside el primer panelista (§4.10)."""
    if sala.jueces.presidente == juez:
        panelistas = sala.jueces.panelistas
        sala.jueces.presidente = panelistas.pop(0) if panelistas else None
    else:
        sala.jueces.panelistas.remove(juez)


def _colocar(sala: Sala, juez: str) -> None:
    """Mete al juez en la sala: preside si no hay presidente; si no, panelista (§4.10)."""
    if sala.jueces.presidente is None:
        sala.jueces.presidente = juez
    else:
        sala.jueces.panelistas.append(juez)


def _motivo_manual(ronda: Ronda, texto: str, momento: str) -> None:
    """Añade «cambio manual: …» a los motivos (§4.10)."""
    ronda.motivos.append(motivos.nuevo(motivos.MANUAL, f"cambio manual: {texto}", momento))


# ── Valoraciones (§5.1) ────────────────────────────────────────────────────


def registrar_valoracion(
    torneo: Torneo, juez: str, ronda: str, nota: float, origen: str, momento: str
) -> Valoracion:
    """Añade una valoración (0–10, como mucho un decimal) a un juez y una ronda."""
    torneo.juez(juez)
    torneo.ronda(ronda)
    if not NOTA_MIN <= nota <= NOTA_MAX:
        raise ErrorDominio("La valoración debe estar entre 0 y 10.")
    # Comparar en décimas evita falsos errores por la representación de 8.3 en coma flotante.
    if abs(nota * 10 - round(nota * 10)) > 1e-9:
        raise ErrorDominio("La valoración admite como mucho un decimal (p. ej. 8,5).")
    valoracion = Valoracion(
        id=torneo.nuevo_id("V"),
        juez=juez,
        ronda=ronda,
        nota=round(nota, 1),
        origen=origen,
        registrada=momento,
    )
    torneo.valoraciones.append(valoracion)
    return valoracion


def borrar_valoracion(torneo: Torneo, valoracion_id: str) -> None:
    """Borra una valoración (única entidad que se borra, §5.1)."""
    for valoracion in torneo.valoraciones:
        if valoracion.id == valoracion_id:
            torneo.valoraciones.remove(valoracion)
            return
    raise ErrorDominio(f"La valoración {valoracion_id} no existe.")
