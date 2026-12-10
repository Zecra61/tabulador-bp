"""Creación del torneo, ajustes y edición de participantes (§2, §3)."""

from __future__ import annotations

import random
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import date

from tabulador.dominio import motivos
from tabulador.dominio.jueces import sacar_de_sala
from tabulador.dominio.modelo import (
    CLAVE_FINAL,
    EQUIPOS_FINAL,
    Config,
    DatosTorneo,
    Eliminatoria,
    Equipo,
    ErrorDominio,
    EstadoRonda,
    Juez,
    Orador,
    Ronda,
    TipoRonda,
    Torneo,
)

_FECHA = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


@dataclass(frozen=True)
class AltaEquipo:
    """Equipo a dar de alta: nombre y dos oradores (§3.1)."""

    nombre: str
    orador_1: str
    orador_2: str


@dataclass(frozen=True)
class AltaJuez:
    """Juez a dar de alta, con nota inicial opcional 0–10 (§3.1)."""

    nombre: str
    nota_inicial: float | None = None


@dataclass(frozen=True)
class Ajustes:
    """Campos editables del torneo (§2). Las rondas no pueden bajar de las que
    ya tienen draw; `horarios` usa las claves de ronda ("1", "2"…, "F")."""

    organizador: str
    nombre: str
    fecha: str
    rondas_clasificatorias: int
    salas: list[str]
    horarios: dict[str, str]
    config: Config


def clave_de_nombre(nombre: str) -> str:
    """Forma de comparar nombres únicos de equipos y jueces (§3.1, §3.2).

    Sin distinguir mayúsculas ni espacios: «Equipo1», «equipo 1» y « Equipo  1 » son el
    mismo nombre. La usan las altas, las correcciones y la importación.
    """
    return "".join(nombre.split()).casefold()


def salas_por_defecto(numero_equipos: int) -> list[str]:
    """`Sala 1` … `Sala N` con N = ⌈equipos/4⌉, mínimo 1 (§2)."""
    numero = max(1, -(-numero_equipos // 4))
    return [f"Sala {i}" for i in range(1, numero + 1)]


# ── Creación y ajustes (§2) ────────────────────────────────────────────────


def crear_torneo(
    ajustes: Ajustes,
    equipos: Sequence[AltaEquipo],
    jueces: Sequence[AltaJuez],
    rng: random.Random,
    momento: str,
) -> Torneo:
    """Crea el torneo con sus participantes y todas sus rondas en SIN_DRAW (§2).

    Rondas "1"…"N" clasificatorias y "F" (Final, 4 equipos) eliminatoria.
    Cada equipo recibe un número de sorteo aleatorio y único (permutación de
    1..n con `rng`).
    """
    _validar_ajustes(ajustes)
    claves = [str(i) for i in range(1, ajustes.rondas_clasificatorias + 1)] + [CLAVE_FINAL]
    torneo = Torneo(
        datos=DatosTorneo(
            organizador=ajustes.organizador.strip(),
            nombre=ajustes.nombre.strip(),
            fecha=ajustes.fecha,
            rondas_clasificatorias=ajustes.rondas_clasificatorias,
            eliminatorias=[Eliminatoria(CLAVE_FINAL, "Final", EQUIPOS_FINAL)],
            salas=_limpiar_salas(ajustes.salas) or salas_por_defecto(len(equipos)),
            horarios=_limpiar_horarios(ajustes.horarios, claves),
            creado=momento,
            modificado=momento,
        ),
        config=_copiar_config(ajustes.config),
    )
    torneo.rondas = [_clasificatoria(int(c)) for c in claves[:-1]]
    torneo.rondas.append(Ronda(CLAVE_FINAL, TipoRonda.ELIMINATORIA, "Final"))
    # Con el torneo vacío, «los siguientes números libres» son 1..n al azar.
    anadir_equipos(torneo, equipos, rng)
    anadir_jueces(torneo, jueces)
    return torneo


def actualizar_ajustes(torneo: Torneo, ajustes: Ajustes) -> None:
    """Aplica los ajustes (§2, decisión C19).

    Al cambiar el número de clasificatorias se añaden (antes de la final, que
    siempre va la última en `torneo.rondas`) o se quitan rondas SIN_DRAW.
    ErrorDominio si se intenta quitar una ronda con draw, añadir rondas con la
    final ya generada, o cambiar puntos por puesto, rango de orador o puntos de
    ausencia cuando ya hay algún resultado guardado.
    """
    _validar_ajustes(ajustes)
    _exigir_puntuacion_editable(torneo, ajustes.config)
    _exigir_rondas_editables(torneo, ajustes.rondas_clasificatorias)
    _cambiar_numero_de_rondas(torneo, ajustes.rondas_clasificatorias)
    datos = torneo.datos
    datos.organizador = ajustes.organizador.strip()
    datos.nombre = ajustes.nombre.strip()
    datos.fecha = ajustes.fecha
    datos.rondas_clasificatorias = ajustes.rondas_clasificatorias
    activos = len(torneo.equipos_reales())
    datos.salas = _limpiar_salas(ajustes.salas) or salas_por_defecto(activos)
    datos.horarios = _limpiar_horarios(ajustes.horarios, [r.clave for r in torneo.rondas])
    torneo.config = _copiar_config(ajustes.config)


def _validar_ajustes(ajustes: Ajustes) -> None:
    """Comprueba los campos de §2 antes de tocar nada."""
    if not ajustes.nombre.strip():
        raise ErrorDominio("El torneo necesita un nombre.")
    if not _fecha_valida(ajustes.fecha):
        raise ErrorDominio(f"La fecha «{ajustes.fecha}» no tiene el formato AAAA-MM-DD.")
    if ajustes.rondas_clasificatorias < 1:
        raise ErrorDominio("Tiene que haber al menos una ronda clasificatoria.")
    salas = _limpiar_salas(ajustes.salas)
    repetidas = sorted({s for s in salas if salas.count(s) > 1})
    if repetidas:
        raise ErrorDominio(f"Hay nombres de sala repetidos: {', '.join(repetidas)}.")
    _validar_config(ajustes.config)


def _fecha_valida(fecha: str) -> bool:
    """AAAA-MM-DD y una fecha que existe."""
    if not _FECHA.fullmatch(fecha):
        return False
    try:
        date.fromisoformat(fecha)
    except ValueError:
        return False
    return True


def _validar_config(config: Config) -> None:
    """Puntos por puesto, rango de orador y premios coherentes (§2)."""
    if len(config.puntos_por_puesto) != 4:
        raise ErrorDominio("Hacen falta cuatro valores de puntos por puesto (1.º a 4.º).")
    if config.orador_min > config.orador_max:
        raise ErrorDominio("El mínimo de puntos de orador no puede superar al máximo.")
    if config.puntos_ausencia < 0:
        raise ErrorDominio("Los puntos de ausencia no pueden ser negativos.")
    if config.premios_orador < 0:
        raise ErrorDominio("El número de premios de orador no puede ser negativo.")
    if config.max_iron < 0:
        raise ErrorDominio("El máximo de rondas en iron no puede ser negativo.")


def _exigir_puntuacion_editable(torneo: Torneo, config: Config) -> None:
    """Con resultados guardados no cambia la puntuación (decisión C19)."""
    actual = torneo.config
    cambia = (
        list(config.puntos_por_puesto) != list(actual.puntos_por_puesto)
        or config.orador_min != actual.orador_min
        or config.orador_max != actual.orador_max
        or config.puntos_ausencia != actual.puntos_ausencia
    )
    hay_resultados = any(s.resultado is not None for r in torneo.rondas for s in r.salas)
    if cambia and hay_resultados:
        raise ErrorDominio(
            "Ya hay resultados guardados: no se pueden cambiar los puntos por puesto, "
            "el rango de puntos de orador ni los puntos de ausencia."
        )


def _exigir_rondas_editables(torneo: Torneo, numero: int) -> None:
    """Solo se quitan rondas sin draw y no se añaden con la final generada (C19)."""
    clasificatorias = torneo.rondas_clasificatorias()
    if numero > len(clasificatorias) and _tiene_draw(torneo.ronda(CLAVE_FINAL)):
        raise ErrorDominio("La final ya tiene draw: no se pueden añadir clasificatorias.")
    for ronda in clasificatorias[numero:]:
        if _tiene_draw(ronda):
            raise ErrorDominio(f"La {ronda.etiqueta} ya tiene draw y no se puede quitar.")


def _tiene_draw(ronda: Ronda) -> bool:
    """True si la ronda ya pasó de SIN_DRAW o tiene salas."""
    return ronda.estado is not EstadoRonda.SIN_DRAW or bool(ronda.salas)


def _cambiar_numero_de_rondas(torneo: Torneo, numero: int) -> None:
    """Añade clasificatorias antes de la final o quita las últimas (decisión C19)."""
    actuales = len(torneo.rondas_clasificatorias())
    if numero < actuales:
        quitar = {r.clave for r in torneo.rondas_clasificatorias()[numero:]}
        torneo.rondas = [r for r in torneo.rondas if r.clave not in quitar]
        return
    posicion = len(torneo.rondas_clasificatorias())
    nuevas = [_clasificatoria(i) for i in range(actuales + 1, numero + 1)]
    torneo.rondas[posicion:posicion] = nuevas


def _clasificatoria(numero: int) -> Ronda:
    """Ronda clasificatoria vacía «Ronda N» (decisión C1)."""
    return Ronda(str(numero), TipoRonda.CLASIFICATORIA, f"Ronda {numero}")


def _limpiar_salas(salas: Sequence[str]) -> list[str]:
    """Nombres de sala sin espacios sobrantes ni vacíos."""
    return [s.strip() for s in salas if s.strip()]


def _limpiar_horarios(horarios: dict[str, str], claves: Sequence[str]) -> dict[str, str]:
    """Solo horarios no vacíos de rondas que existen (§2)."""
    return {c: horarios[c].strip() for c in claves if horarios.get(c, "").strip()}


def _copiar_config(config: Config) -> Config:
    """Copia propia para que el torneo no comparta listas con quien llama."""
    return replace(config, puntos_por_puesto=list(config.puntos_por_puesto))


# ── Altas (§3.1, §3.2) ─────────────────────────────────────────────────────


def anadir_equipos(torneo: Torneo, filas: Sequence[AltaEquipo], rng: random.Random) -> list[Equipo]:
    """Da de alta equipos en cualquier momento (§3.2).

    Sorteo: los siguientes números libres (máx+1…máx+k) repartidos al azar
    entre los nuevos. En cada clasificatoria ya cerrada cuentan como ausentes:
    se congelan sus oradores en `ausentes.oradores` (§3.2, §4.2).
    """
    _validar_altas_equipos(torneo, filas)
    primero = max((e.sorteo for e in torneo.equipos if e.sorteo is not None), default=0) + 1
    sorteos = list(range(primero, primero + len(filas)))
    rng.shuffle(sorteos)
    nuevos = [
        _alta_equipo(torneo, fila, sorteo) for fila, sorteo in zip(filas, sorteos, strict=True)
    ]
    for ronda in torneo.rondas_clasificatorias():
        if ronda.estado is EstadoRonda.CERRADA:
            for equipo in nuevos:
                ronda.ausentes.oradores[equipo.id] = list(equipo.oradores)
    return nuevos


def _validar_altas_equipos(torneo: Torneo, filas: Sequence[AltaEquipo]) -> None:
    """Nombres obligatorios y sin repetir, ni entre sí ni con los existentes (§3.1)."""
    for fila in filas:
        if not fila.nombre.strip():
            raise ErrorDominio("Hay un equipo sin nombre.")
        if not fila.orador_1.strip() or not fila.orador_2.strip():
            raise ErrorDominio(f"El equipo {fila.nombre.strip()} necesita dos oradores.")
    _exigir_nombres_libres([f.nombre for f in filas], [e.nombre for e in torneo.equipos], "equipo")


def _exigir_nombres_libres(nuevos: Sequence[str], existentes: Sequence[str], tipo: str) -> None:
    """ErrorDominio si algún nombre se repite (`clave_de_nombre`, §3.1)."""
    vistos = {clave_de_nombre(n) for n in existentes}
    for nombre in nuevos:
        clave = clave_de_nombre(nombre)
        if clave in vistos:
            raise ErrorDominio(f"Ya hay un {tipo} llamado «{nombre.strip()}».")
        vistos.add(clave)


def _alta_equipo(torneo: Torneo, fila: AltaEquipo, sorteo: int) -> Equipo:
    """Crea el equipo y sus dos oradores con ids nuevos."""
    equipo_id = torneo.nuevo_id("E")
    oradores = []
    for nombre in (fila.orador_1, fila.orador_2):
        orador = Orador(torneo.nuevo_id("O"), nombre.strip(), equipo_id)
        torneo.oradores.append(orador)
        oradores.append(orador.id)
    equipo = Equipo(equipo_id, fila.nombre.strip(), oradores, sorteo=sorteo)
    torneo.equipos.append(equipo)
    return equipo


def anadir_jueces(torneo: Torneo, filas: Sequence[AltaJuez]) -> list[Juez]:
    """Da de alta jueces (§3.2). Nota inicial en 0–10 o ninguna."""
    for fila in filas:
        if not fila.nombre.strip():
            raise ErrorDominio("Hay un juez sin nombre.")
        _validar_nota(fila.nota_inicial, fila.nombre.strip())
    _exigir_nombres_libres([f.nombre for f in filas], [j.nombre for j in torneo.jueces], "juez")
    nuevos = [Juez(torneo.nuevo_id("J"), f.nombre.strip(), f.nota_inicial) for f in filas]
    torneo.jueces.extend(nuevos)
    return nuevos


def _validar_nota(nota: float | None, nombre: str) -> None:
    """Nota inicial entre 0 y 10, o ninguna (§3.1, §5.1)."""
    if nota is not None and not 0 <= nota <= 10:
        raise ErrorDominio(f"La nota de {nombre} debe estar entre 0 y 10.")


# ── Edición (§3.2) ─────────────────────────────────────────────────────────


def renombrar(torneo: Torneo, entidad_id: str, nombre: str) -> None:
    """Corrige el nombre de un equipo (también swings), orador o juez (§3.2)."""
    nombre = nombre.strip()
    if not nombre:
        raise ErrorDominio("El nombre no puede quedar vacío.")
    for equipo in torneo.equipos:
        if equipo.id == entidad_id:
            otros = [e.nombre for e in torneo.equipos if e.id != entidad_id]
            _exigir_nombres_libres([nombre], otros, "equipo")
            equipo.nombre = nombre
            return
    for juez in torneo.jueces:
        if juez.id == entidad_id:
            _exigir_nombres_libres(
                [nombre], [j.nombre for j in torneo.jueces if j is not juez], "juez"
            )
            juez.nombre = nombre
            return
    # Dos oradores pueden llamarse igual: se distinguen por su equipo.
    torneo.orador(entidad_id).nombre = nombre


def sustituir_orador(torneo: Torneo, orador_id: str, nombre: str) -> Orador:
    """Crea un orador nuevo que ocupa el puesto del indicado en su equipo (§3.2).

    El antiguo queda inactivo y conserva sus resultados.
    """
    antiguo = torneo.orador(orador_id)
    equipo = torneo.equipo(antiguo.equipo)
    if orador_id not in equipo.oradores:
        raise ErrorDominio(f"{antiguo.nombre} ya fue sustituido en {equipo.nombre}.")
    if not nombre.strip():
        raise ErrorDominio("El orador nuevo necesita un nombre.")
    nuevo = Orador(torneo.nuevo_id("O"), nombre.strip(), equipo.id)
    torneo.oradores.append(nuevo)
    equipo.oradores[equipo.oradores.index(orador_id)] = nuevo.id
    antiguo.activo = False
    return nuevo


@dataclass(frozen=True)
class Retirada:
    """Qué pasó al retirar a un equipo o juez (§3.2).

    `borrado`: True si se borró del todo; False si se desactivó porque ya había
    jugado. `rondas`: etiquetas de las rondas en borrador afectadas (el
    borrador descartado, si es un equipo, también si solo se desactivó; la
    sala de la que salió, si es un juez que se borró).
    """

    borrado: bool
    rondas: list[str]


def retirar_equipo(torneo: Torneo, equipo_id: str, momento: str) -> Retirada:
    """Borra el equipo si no ha jugado; si ya jugó, lo desactiva (§3.2, decisión U6).

    «Ha jugado» = está en una sala de un draw APROBADO o CERRADO, o no se
    presentó en uno (estaba en el draw aprobado, §4.11) (`_ha_jugado`). En los
    dos casos se descarta cada borrador en el que estaba: la ronda vuelve a
    SIN_DRAW (decisión M4). Al borrarlo se quitan además sus oradores y su
    rastro en las ausencias de todas las rondas (también las congeladas al
    darlo de alta tras cerrar una ronda). Los swings no se retiran.
    """
    equipo = torneo.equipo(equipo_id)
    if equipo.swing:
        raise ErrorDominio("Los swings no se retiran: solo se usan cuando hacen falta.")
    if not equipo.activo:
        raise ErrorDominio(f"{equipo.nombre} ya está retirado.")
    jugo = _ha_jugado(
        torneo,
        lambda r: r.sala_de_equipo(equipo_id) is not None or equipo_id in r.ausentes.no_presentados,
    )
    descartados = []
    for ronda in torneo.rondas:
        en_sala = ronda.sala_de_equipo(equipo_id) is not None
        if ronda.estado is EstadoRonda.BORRADOR and en_sala:
            _descartar_borrador(ronda, f"se retiró {equipo.nombre}", momento)
            descartados.append(ronda.etiqueta)
    if jugo:
        equipo.activo = False
        return Retirada(borrado=False, rondas=descartados)
    for ronda in torneo.rondas:
        ronda.ausentes.equipos = [e for e in ronda.ausentes.equipos if e != equipo_id]
        ronda.ausentes.oradores.pop(equipo_id, None)
        ronda.ausentes.no_presentados.pop(equipo_id, None)
    torneo.equipos.remove(equipo)
    torneo.oradores = [o for o in torneo.oradores if o.equipo != equipo_id]
    return Retirada(borrado=True, rondas=descartados)


def _ha_jugado(torneo: Torneo, esta_en: Callable[[Ronda], bool]) -> bool:
    """True si está en el draw de alguna ronda APROBADA o CERRADA (§3.2, U6).

    Los borradores no cuentan, ni las ausencias congeladas: un equipo añadido
    por error después de cerrar una ronda las tiene sin haber jugado nunca.
    """
    jugadas = (EstadoRonda.APROBADA, EstadoRonda.CERRADA)
    return any(r.estado in jugadas and esta_en(r) for r in torneo.rondas)


def _descartar_borrador(ronda: Ronda, porque: str, momento: str) -> None:
    """Deja la ronda en SIN_DRAW sin salas, con un motivo que lo explica (decisión M4)."""
    ronda.salas = []
    ronda.semilla = None
    ronda.estado = EstadoRonda.SIN_DRAW
    texto = f"Borrador del draw descartado porque {porque}: hay que generarlo de nuevo."
    ronda.motivos = [motivos.nuevo(motivos.ESTADO, texto, momento)]


def reactivar_equipo(torneo: Torneo, equipo_id: str) -> None:
    """Vuelve a activar un equipo desactivado (§3.2)."""
    equipo = torneo.equipo(equipo_id)
    if equipo.activo:
        raise ErrorDominio(f"{equipo.nombre} ya está activo.")
    equipo.activo = True


def retirar_juez(torneo: Torneo, juez_id: str, momento: str) -> Retirada:
    """Borra el juez si no ha juzgado (`_ha_jugado`) ni tiene valoraciones; si no,
    lo desactiva (§3.2, decisión U6).

    Al borrarlo, sale de las salas de los borradores en los que estaba (si
    presidía, preside su primer panelista) con un motivo de cambio manual, y
    de las listas de no disponibles.
    """
    juez = torneo.juez(juez_id)
    if not juez.activo:
        raise ErrorDominio(f"{juez.nombre} ya está retirado.")
    valorado = any(v.juez == juez_id for v in torneo.valoraciones)
    if valorado or _ha_jugado(torneo, lambda r: r.sala_de_juez(juez_id) is not None):
        juez.activo = False
        return Retirada(borrado=False, rondas=[])
    afectadas = []
    for ronda in torneo.rondas:
        sala = ronda.sala_de_juez(juez_id)
        if sala is not None:
            sacar_de_sala(sala, juez_id)
            texto = f"cambio manual: {juez.nombre} sale de {sala.nombre} (retirado del torneo)"
            ronda.motivos.append(motivos.nuevo(motivos.MANUAL, texto, momento))
            afectadas.append(ronda.etiqueta)
        ronda.ausentes.jueces = [j for j in ronda.ausentes.jueces if j != juez_id]
    torneo.jueces.remove(juez)
    return Retirada(borrado=True, rondas=afectadas)


def reactivar_juez(torneo: Torneo, juez_id: str) -> None:
    """Vuelve a activar un juez desactivado (§3.2)."""
    juez = torneo.juez(juez_id)
    if juez.activo:
        raise ErrorDominio(f"{juez.nombre} ya está activo.")
    juez.activo = True


def cambiar_nota_inicial(torneo: Torneo, juez_id: str, nota: float | None) -> None:
    """Cambia o quita la nota inicial de un juez (0–10) (§5.1)."""
    juez = torneo.juez(juez_id)
    _validar_nota(nota, juez.nombre)
    juez.nota_inicial = nota
