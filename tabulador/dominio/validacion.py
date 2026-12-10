"""Lectura y validación de resultados (§6.2–§6.4) y avisos del draw (§4.10, §5.2).

El formulario llega en bruto (`EntradaResultado`, todo texto) para que las
reglas «entero», «dentro del rango» y «no falta nada» vivan aquí y no en la web.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from itertools import combinations

from tabulador.dominio import disponibilidad
from tabulador.dominio.modelo import EstadoRonda, Iron, ResultadoSala, Ronda, Sala, Torneo

_ENTERO = re.compile(r"-?[0-9]+")
_ORADORES_POR_EQUIPO = 2


@dataclass(frozen=True)
class EntradaResultado:
    """Lo que se escribió en el formulario de una sala, sin interpretar (§6.1).

    `puestos`: equipo → texto ("1".."4", o "" si no se eligió).
    `oradores`: equipo → lista de pares (id de orador o "", puntos en texto o ""),
    en orden de intervención; siempre dos pares por equipo en clasificatorias.
    `ausentes`: equipo → por cada par, si se marcó su casilla «ausente» (iron).
    `segundos`: equipo → por cada par, el texto del 2.º discurso de ese orador
    (solo cuenta si su compañero está marcado ausente). Si faltan, nadie está
    ausente y no hay segundos discursos.
    """

    puestos: dict[str, str] = field(default_factory=dict)
    oradores: dict[str, list[tuple[str, str]]] = field(default_factory=dict)
    ausentes: dict[str, list[bool]] = field(default_factory=dict)
    segundos: dict[str, list[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class Validacion:
    """Errores que bloquean el guardado y avisos que solo piden confirmación."""

    errores: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def valida(self) -> bool:
        """True si no hay errores (los avisos no bloquean)."""
        return not self.errores


@dataclass
class _Lectura:
    """Estado de la lectura de un formulario: lo leído y los errores."""

    torneo: Torneo
    final: bool
    resultado: ResultadoSala = field(default_factory=ResultadoSala)
    errores: list[str] = field(default_factory=list)


# ── Resultados (§6) ────────────────────────────────────────────────────────


def leer_resultado(
    torneo: Torneo, ronda: Ronda, sala: Sala, entrada: EntradaResultado
) -> tuple[ResultadoSala | None, Validacion]:
    """Interpreta y valida el formulario de una sala (§6.2, §6.3, §6.4).

    Clasificatoria: los cuatro equipos de la sala con puestos exactamente
    {1,2,3,4}; dos oradores distintos por equipo, del propio equipo (actuales
    o anteriores), con puntos enteros (texto de dígitos, sin decimales) en
    [orador_min, orador_max]; nada sin rellenar. Avisos: «victoria con menos
    puntos de orador» y «empate en puntos de orador», con nombres de equipos.
    Final: obligatorio un único 1.º; el resto de puestos y puntos son
    opcionales, pero lo que se rellene debe ser coherente (puestos sin repetir
    en 1–4, puntos enteros en rango, orador elegido si hay puntos). Las
    entradas vacías no se guardan.
    Iron (§6.1): con un orador marcado ausente, este recibe los puntos de
    ausencia y su compañero necesita los dos discursos (`_leer_iron`).
    Devuelve el resultado (None si hay errores) y la validación; los errores
    citan equipo u orador por su nombre.
    """
    lectura = _Lectura(torneo, final=not ronda.es_clasificatoria)
    for equipo in sala.equipos():
        _leer_puesto(lectura, equipo, entrada.puestos.get(equipo, ""))
        pares = entrada.oradores.get(equipo, [])
        ausentes = entrada.ausentes.get(equipo, [])
        if any(ausentes[:2]):
            _leer_iron(lectura, equipo, pares, ausentes, entrada.segundos.get(equipo, []))
        else:
            _leer_oradores(lectura, equipo, pares)
    _comprobar_puestos(lectura)
    if lectura.errores:
        return None, Validacion(errores=lectura.errores)
    resultado = lectura.resultado
    return resultado, Validacion(avisos=_avisos_puntos(torneo, resultado))


def _leer_puesto(lectura: _Lectura, equipo: str, texto: str) -> None:
    """Puesto 1–4; obligatorio en clasificatorias, opcional en la final (§6.2, §6.4)."""
    texto = texto.strip()
    nombre = lectura.torneo.nombre(equipo)
    if not texto:
        if not lectura.final:
            lectura.errores.append(f"Falta el puesto de {nombre}.")
        return
    if texto not in {"1", "2", "3", "4"}:
        lectura.errores.append(f"El puesto de {nombre} debe ser 1, 2, 3 o 4.")
        return
    lectura.resultado.puestos[equipo] = int(texto)


def _comprobar_puestos(lectura: _Lectura) -> None:
    """Puestos sin repetir; en la final, además, debe haber un 1.º (§6.2, §6.4)."""
    torneo = lectura.torneo
    por_puesto: dict[int, list[str]] = {}
    for equipo, puesto in lectura.resultado.puestos.items():
        por_puesto.setdefault(puesto, []).append(torneo.nombre(equipo))
    for puesto, nombres in sorted(por_puesto.items()):
        if len(nombres) > 1:
            lectura.errores.append(f"El puesto {puesto}.º está repetido: {' y '.join(nombres)}.")
    if lectura.final and 1 not in por_puesto:
        lectura.errores.append(f"Falta el ganador de la {_etiqueta_final(torneo)} (el 1.º).")


def _etiqueta_final(torneo: Torneo) -> str:
    """Nombre visible de la ronda eliminatoria (hoy siempre «Final»)."""
    return next((r.etiqueta for r in torneo.rondas if not r.es_clasificatoria), "Final")


def _leer_oradores(lectura: _Lectura, equipo: str, pares: list[tuple[str, str]]) -> None:
    """Oradores y puntos de un equipo (§6.1, §6.2, decisión C12).

    En clasificatorias hacen falta dos pares completos. En la final solo se
    leen los pares con puntos: un orador sin puntos es una casilla vacía.
    """
    limpios = [(o.strip(), p.strip()) for o, p in pares]
    if not lectura.final:
        limpios += [("", "")] * (_ORADORES_POR_EQUIPO - len(limpios))
    leidos: dict[str, int] = {}
    for numero, (orador, texto) in enumerate(limpios, start=1):
        if lectura.final and not texto:
            continue
        if not _orador_valido(lectura, equipo, numero, orador):
            continue
        puntos = _leer_puntos(lectura, f"de {lectura.torneo.nombre(orador)}", texto)
        if orador in leidos:
            lectura.errores.append(
                f"{lectura.torneo.nombre(orador)} aparece dos veces en "
                f"{lectura.torneo.nombre(equipo)}."
            )
        elif puntos is not None:
            leidos[orador] = puntos
    if leidos:
        lectura.resultado.oradores[equipo] = leidos


def _orador_valido(lectura: _Lectura, equipo: str, numero: int, orador: str) -> bool:
    """El orador está elegido y es (o fue) del propio equipo (decisión C12)."""
    torneo = lectura.torneo
    if not orador:
        lectura.errores.append(f"Falta elegir el orador {numero} de {torneo.nombre(equipo)}.")
        return False
    if all(o.id != orador or o.equipo != equipo for o in torneo.oradores):
        lectura.errores.append(f"{torneo.nombre(orador)} no es orador de {torneo.nombre(equipo)}.")
        return False
    return True


def _leer_puntos(lectura: _Lectura, de_quien: str, texto: str) -> int | None:
    """Puntos enteros dentro del rango de la configuración (§6.2).

    `de_quien` completa los mensajes: «de Ana», «del 2.º discurso de Ana».
    """
    config = lectura.torneo.config
    if not texto:
        lectura.errores.append(f"Faltan los puntos {de_quien}.")
        return None
    if not _ENTERO.fullmatch(texto):
        lectura.errores.append(f"Los puntos {de_quien} deben ser un número entero.")
        return None
    puntos = int(texto)
    if not config.orador_min <= puntos <= config.orador_max:
        lectura.errores.append(
            f"Los puntos {de_quien} deben estar entre {config.orador_min} y {config.orador_max}."
        )
        return None
    return puntos


def _leer_iron(
    lectura: _Lectura,
    equipo: str,
    pares: list[tuple[str, str]],
    ausentes: list[bool],
    segundos: list[str],
) -> None:
    """Un orador ausente y su compañero con los dos discursos (§6.1, decisión M1).

    Los dos oradores deben estar elegidos, ser del equipo y distintos. El
    ausente recibe `puntos_ausencia`; el presente necesita los dos discursos,
    enteros y en rango. En `oradores` se guarda el mejor discurso del presente
    (y los puntos de ausencia del otro); en `iron`, los dos discursos. En la
    final, si no se escribió ningún discurso, no se guardan puntos del equipo
    (§6.4).
    """
    torneo = lectura.torneo
    nombre_equipo = torneo.nombre(equipo)
    filas = [(o.strip(), p.strip()) for o, p in pares[:2]]
    filas += [("", "")] * (2 - len(filas))
    marcas = [bool(m) for m in ausentes[:2]]
    marcas += [False] * (2 - len(marcas))
    if all(marcas):
        lectura.errores.append(
            f"Los dos oradores de {nombre_equipo} están marcados como ausentes: desmarca uno. "
            "Si el equipo no se presentó, en una ronda aprobada usa «No se presentó» en su "
            "sala (antes de guardar su resultado); si no, márcalo en Equipos ausentes."
        )
        return
    presente = marcas.index(False)
    validos = [_orador_valido(lectura, equipo, i + 1, o) for i, (o, _) in enumerate(filas)]
    if not all(validos):
        return
    id_presente, id_ausente = filas[presente][0], filas[1 - presente][0]
    if id_presente == id_ausente:
        nombre = torneo.nombre(id_presente)
        lectura.errores.append(f"{nombre} aparece dos veces en {nombre_equipo}.")
        return
    segundo = segundos[presente].strip() if presente < len(segundos) else ""
    textos = (filas[presente][1], segundo)
    if lectura.final and not any(textos):
        return
    nombre = torneo.nombre(id_presente)
    discursos = [
        _leer_puntos(lectura, f"del {orden} discurso de {nombre}", texto)
        for orden, texto in zip(("1.er", "2.º"), textos, strict=True)
    ]
    leidos = [p for p in discursos if p is not None]
    if len(leidos) != len(discursos):
        return
    puntos = {id_presente: max(leidos), id_ausente: torneo.config.puntos_ausencia}
    # En el orden de las filas del formulario, como los demás equipos.
    lectura.resultado.oradores[equipo] = {o: puntos[o] for o, _ in filas}
    lectura.resultado.iron[equipo] = Iron(orador=id_presente, discursos=leidos)


def _avisos_puntos(torneo: Torneo, resultado: ResultadoSala) -> list[str]:
    """Avisos de §6.3: el orden de puestos debe seguir al de la suma de puntos.

    La suma es la de los discursos dados (en un iron, los dos del orador
    presente, decisión M1). Solo se comparan equipos con puesto y con sus
    puntos completos (en la final pueden faltar).
    """
    sumas = {
        e: sum(resultado.discursos(e))
        for e in resultado.puestos
        if len(resultado.discursos(e)) == _ORADORES_POR_EQUIPO
    }
    ordenados = sorted(sumas, key=lambda e: resultado.puestos[e])
    avisos = []
    for arriba, abajo in combinations(ordenados, 2):
        nombre_arriba, nombre_abajo = torneo.nombre(arriba), torneo.nombre(abajo)
        if sumas[arriba] < sumas[abajo]:
            avisos.append(
                f"Victoria con menos puntos de orador: {nombre_arriba} "
                f"({resultado.puestos[arriba]}.º, {sumas[arriba]}) queda por delante de "
                f"{nombre_abajo} ({resultado.puestos[abajo]}.º, {sumas[abajo]})."
            )
        elif sumas[arriba] == sumas[abajo]:
            avisos.append(
                f"Empate en puntos de orador: {nombre_arriba} y {nombre_abajo} "
                f"suman {sumas[arriba]}."
            )
    return avisos


# ── Avisos y bloqueos del draw (§3.3, §4.10, §5.2) ─────────────────────────


def avisos_draw(torneo: Torneo, ronda: Ronda) -> list[str]:
    """Avisos vivos de un draw (§4.10, §5.2.5, §3.3).

    En cualquier estado con draw: salas sin juez o sin presidente. Solo en
    BORRADOR, además, los de disponibilidad: equipos del draw marcados
    ausentes o inactivos, equipos esperados (`disponibilidad.equipos_esperados`)
    que no están en el draw y jueces no disponibles o inactivos en él. Un draw
    aprobado o cerrado ya es fijo: cambios posteriores de participantes (p. ej.
    un equipo dado de alta después) no lo convierten en erróneo. Vacía si no
    hay draw.
    """
    if not ronda.salas:
        return []
    avisos = _avisos_salas(ronda)
    if ronda.estado is EstadoRonda.BORRADOR:
        avisos += _problemas_equipos(torneo, ronda) + _problemas_jueces(torneo, ronda)
    return avisos


def bloqueos_aprobacion(torneo: Torneo, ronda: Ronda) -> list[str]:
    """Lo que impide aprobar el draw (§3.3, decisión C4).

    El conjunto de equipos reales del draw no coincide con
    `disponibilidad.equipos_esperados`, o hay jueces no disponibles o inactivos
    en él. Las salas sin juez no bloquean (solo avisan, §5.2.5).
    """
    if not ronda.salas:
        return []
    return _problemas_equipos(torneo, ronda) + _problemas_jueces(torneo, ronda)


def _avisos_salas(ronda: Ronda) -> list[str]:
    """Salas sin juez o con panelistas pero sin presidente (§5.2.5)."""
    avisos = []
    for sala in sorted(ronda.salas, key=lambda s: s.orden):
        if not sala.jueces.todos():
            avisos.append(f"{sala.nombre} no tiene juez.")
        elif sala.jueces.presidente is None:
            avisos.append(f"{sala.nombre} no tiene presidente.")
    return avisos


def _problemas_equipos(torneo: Torneo, ronda: Ronda) -> list[str]:
    """Equipos reales del draw que no deberían estar y esperados que faltan (§3.3, C4)."""
    reales = {e.id for e in torneo.equipos_reales(solo_activos=False)}
    en_draw = [e for s in ronda.salas for e in s.equipos() if e in reales]
    esperados = disponibilidad.equipos_esperados(torneo, ronda)
    problemas = [_sobra(torneo, ronda, e) for e in en_draw if e not in esperados]
    problemas += [
        f"{torneo.nombre(e)} debería jugar y no está en el draw."
        for e in esperados
        if e not in en_draw
    ]
    return problemas


def _sobra(torneo: Torneo, ronda: Ronda, equipo: str) -> str:
    """Explica por qué sobra un equipo del draw."""
    nombre = torneo.nombre(equipo)
    if not torneo.equipo(equipo).activo:
        return f"{nombre} está en el draw pero está retirado."
    if equipo in ronda.ausentes.equipos:
        return f"{nombre} está en el draw pero está marcado como ausente."
    return f"{nombre} está en el draw pero no le corresponde jugar."


def _problemas_jueces(torneo: Torneo, ronda: Ronda) -> list[str]:
    """Jueces del draw retirados o marcados como no disponibles (§3.3, C4)."""
    problemas = []
    for sala in sorted(ronda.salas, key=lambda s: s.orden):
        for juez in sala.jueces.todos():
            nombre = torneo.nombre(juez)
            if not torneo.juez(juez).activo:
                problemas.append(f"{nombre} está en el draw ({sala.nombre}) pero está retirado.")
            elif juez in ronda.ausentes.jueces:
                problemas.append(
                    f"{nombre} está en el draw ({sala.nombre}) pero no está disponible."
                )
    return problemas
