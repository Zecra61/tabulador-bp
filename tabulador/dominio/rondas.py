"""Ciclo de vida de una ronda, resultados y «siguiente paso» (§4.1, §4.10, §6, §9, §11).

Dependencias: `modelo`, `motivos`, `disponibilidad`, `clasificacion`,
`validacion`. No importa `emparejamiento` ni `jueces` (ellos importan este).
"""

from __future__ import annotations

from dataclasses import dataclass

from tabulador.dominio import motivos
from tabulador.dominio.clasificacion import clasificar_equipos
from tabulador.dominio.disponibilidad import equipos_esperados, participantes
from tabulador.dominio.modelo import (
    CLAVE_FINAL,
    ErrorDominio,
    EstadoRonda,
    Ronda,
    Sala,
    Torneo,
)
from tabulador.dominio.validacion import (
    EntradaResultado,
    Validacion,
    bloqueos_aprobacion,
    leer_resultado,
)

PUESTOS_SALA = [1, 2, 3, 4]
"""Puestos de una sala BP completa (§6.2)."""


@dataclass(frozen=True)
class Paso:
    """Qué toca hacer ahora (§11). `destino`: "participantes", "ronda",
    "clasificacion" o "resumen"; `clave` es la ronda si `destino` es "ronda"."""

    texto: str
    destino: str
    clave: str | None = None


@dataclass(frozen=True)
class Guardado:
    """Resultado de intentar guardar una sala (§6.2, §6.3).

    `guardado` es False si hubo errores, o avisos sin `aceptar_avisos`; en ese
    caso el torneo no se ha modificado.
    """

    validacion: Validacion
    guardado: bool


# ── Requisitos y estados (§4.1, §4.10) ─────────────────────────────────────


def exigir_puede_generar(torneo: Torneo, clave: str) -> None:
    """Lanza ErrorDominio si no se puede generar el draw (§4.1, §4.10, §7 «Final»).

    Ronda 1: ≥ 2 participantes. Ronda r ≥ 2: la anterior cerrada. Final: todas
    las clasificatorias cerradas y al menos 4 equipos esperados. Solo desde
    SIN_DRAW o BORRADOR.
    """
    ronda = torneo.ronda(clave)
    if ronda.estado not in (EstadoRonda.SIN_DRAW, EstadoRonda.BORRADOR):
        raise ErrorDominio(
            f"El draw de {ronda.etiqueta} ya está aprobado: desbloquéalo antes de regenerarlo."
        )
    if ronda.es_clasificatoria:
        _exigir_requisitos_clasificatoria(torneo, ronda)
    else:
        _exigir_requisitos_eliminatoria(torneo, ronda)


def _exigir_requisitos_clasificatoria(torneo: Torneo, ronda: Ronda) -> None:
    """Ronda anterior cerrada y al menos 2 equipos presentes (§4.1)."""
    anterior = _clasificatoria_anterior(torneo, ronda)
    if anterior is not None and anterior.estado is not EstadoRonda.CERRADA:
        raise ErrorDominio(
            f"Para generar el draw de {ronda.etiqueta}, {anterior.etiqueta} debe estar "
            "cerrada (con los resultados de todas sus salas)."
        )
    # También en rondas r ≥ 2: un draw con menos de dos equipos no es un debate.
    if len(participantes(torneo, ronda)) < 2:
        raise ErrorDominio(
            f"Hacen falta al menos 2 equipos presentes para generar el draw de {ronda.etiqueta}."
        )


def _exigir_requisitos_eliminatoria(torneo: Torneo, ronda: Ronda) -> None:
    """Todas las clasificatorias cerradas y equipos suficientes (§7 «Final»)."""
    if not todas_clasificatorias_cerradas(torneo):
        raise ErrorDominio(
            f"Para generar el draw de {ronda.etiqueta} deben estar cerradas todas las "
            "rondas clasificatorias."
        )
    necesarios = torneo.equipos_eliminatoria(ronda.clave)
    if len(equipos_esperados(torneo, ronda)) < necesarios:
        raise ErrorDominio(f"Hacen falta {necesarios} equipos disponibles para {ronda.etiqueta}.")


def _clasificatoria_anterior(torneo: Torneo, ronda: Ronda) -> Ronda | None:
    """Clasificatoria inmediatamente anterior, o None si es la primera (§4.1)."""
    clasificatorias = torneo.rondas_clasificatorias()
    indice = clasificatorias.index(ronda)
    return clasificatorias[indice - 1] if indice > 0 else None


def exigir_borrador(ronda: Ronda) -> None:
    """Lanza ErrorDominio si la ronda no está en borrador (§4.10)."""
    if ronda.estado is not EstadoRonda.BORRADOR:
        raise ErrorDominio(
            f"El draw de {ronda.etiqueta} no está en borrador: solo se puede retocar "
            "un draw en borrador."
        )


def marcar_ausencias(
    torneo: Torneo, clave: str, equipos: list[str], jueces: list[str], momento: str
) -> None:
    """Fija los equipos ausentes y jueces no disponibles de la ronda (§3.3).

    Solo en SIN_DRAW o BORRADOR. Sustituye las listas anteriores. Solo admite
    equipos reales y jueces existentes.
    """
    ronda = torneo.ronda(clave)
    if ronda.estado not in (EstadoRonda.SIN_DRAW, EstadoRonda.BORRADOR):
        raise ErrorDominio(
            f"El draw de {ronda.etiqueta} ya está aprobado: desbloquéalo para cambiar ausencias."
        )
    for equipo_id in equipos:
        if torneo.equipo(equipo_id).swing:
            raise ErrorDominio("Un swing no se puede marcar como ausente.")
    for juez_id in jueces:
        torneo.juez(juez_id)
    # dict.fromkeys quita duplicados conservando el orden en que llegaron.
    ronda.ausentes.equipos = list(dict.fromkeys(equipos))
    ronda.ausentes.jueces = list(dict.fromkeys(jueces))
    texto = texto_disponibilidad(torneo, ronda)
    ronda.motivos.append(motivos.nuevo(motivos.ESTADO, texto, momento))


def texto_disponibilidad(torneo: Torneo, ronda: Ronda) -> str:
    """Motivo legible con la disponibilidad marcada (§3.3, §4.9)."""
    equipos = ", ".join(torneo.nombre(e) for e in ronda.ausentes.equipos) or "ninguno"
    jueces = ", ".join(torneo.nombre(j) for j in ronda.ausentes.jueces) or "ninguno"
    return f"Disponibilidad: equipos ausentes: {equipos}; jueces no disponibles: {jueces}."


def aprobar(torneo: Torneo, clave: str, momento: str) -> None:
    """BORRADOR → APROBADA si no hay bloqueos (`validacion.bloqueos_aprobacion`)."""
    ronda = torneo.ronda(clave)
    exigir_borrador(ronda)
    bloqueos = bloqueos_aprobacion(torneo, ronda)
    if bloqueos:
        raise ErrorDominio(
            f"No se puede aprobar el draw de {ronda.etiqueta}: " + " ".join(bloqueos)
        )
    ronda.estado = EstadoRonda.APROBADA
    ronda.motivos.append(motivos.nuevo(motivos.ESTADO, "Draw aprobado.", momento))


def desbloquear(
    torneo: Torneo, clave: str, momento: str, *, borrar_resultados: bool = False
) -> None:
    """APROBADA o CERRADA → BORRADOR (§4.10).

    Si la ronda tiene algún resultado, exige `borrar_resultados=True` y los
    borra (también las ausencias congeladas). Olvida qué swing sustituía a
    cada no presentado (§4.11, M3): el equipo sigue ausente. No se permite si una ronda
    posterior ya tiene draw (decisión C5). Lanza ErrorDominio antes de
    modificar nada si no se puede.
    """
    ronda = torneo.ronda(clave)
    _exigir_desbloqueable(torneo, ronda, borrar_resultados=borrar_resultados)
    tenia_resultados = _tiene_resultados(ronda)
    for sala in ronda.salas:
        sala.resultado = None
    ronda.ausentes.oradores = {}
    # El swing de un no presentado pasa a ser un swing más del draw (M3).
    ronda.ausentes.no_presentados = {}
    ronda.estado = EstadoRonda.BORRADOR
    texto = "Draw desbloqueado"
    texto += " y resultados borrados." if tenia_resultados else "."
    ronda.motivos.append(motivos.nuevo(motivos.ESTADO, texto, momento))


def _exigir_desbloqueable(torneo: Torneo, ronda: Ronda, *, borrar_resultados: bool) -> None:
    """Comprobaciones de `desbloquear`, sin modificar nada (§4.10, R15, C5)."""
    if ronda.estado not in (EstadoRonda.APROBADA, EstadoRonda.CERRADA):
        raise ErrorDominio(f"El draw de {ronda.etiqueta} no está aprobado.")
    posteriores = rondas_posteriores_con_draw(torneo, ronda.clave)
    if posteriores:
        raise ErrorDominio(
            f"No se puede desbloquear {ronda.etiqueta}: {posteriores[0].etiqueta} ya tiene "
            "draw. Para volver tan atrás, restaura una copia."
        )
    if _tiene_resultados(ronda) and not borrar_resultados:
        raise ErrorDominio(
            f"{ronda.etiqueta} ya tiene resultados guardados: para desbloquearla hay que "
            "borrarlos (se hace una copia antes)."
        )


def _tiene_resultados(ronda: Ronda) -> bool:
    """True si alguna sala tiene resultado guardado (§4.10)."""
    return any(sala.resultado is not None for sala in ronda.salas)


# ── Resultados (§6) ────────────────────────────────────────────────────────


def guardar_resultado_sala(
    torneo: Torneo,
    clave: str,
    sala_id: str,
    entrada: EntradaResultado,
    momento: str,
    *,
    aceptar_avisos: bool,
) -> Guardado:
    """Lee, valida y, si procede, guarda el resultado de una sala (§6.1–§6.5).

    Solo en APROBADA o CERRADA (corrección, §6.5). Usa
    `validacion.leer_resultado`. Con errores no guarda; con avisos solo guarda
    si `aceptar_avisos`, y entonces los copia en `resultado.avisos` y en
    motivos (AVISO). Añade un motivo RESULTADO («guardado» o «corregido»). Si
    con esto todas las salas quedan completas y la ronda estaba APROBADA, pasa
    a CERRADA y se congelan las ausencias (`ausentes.oradores` de cada equipo
    real activo fuera del draw, decisión C2).
    """
    ronda = torneo.ronda(clave)
    if ronda.estado not in (EstadoRonda.APROBADA, EstadoRonda.CERRADA):
        raise ErrorDominio(f"Aprueba el draw de {ronda.etiqueta} antes de registrar resultados.")
    sala = ronda.sala(sala_id)
    resultado, validacion = leer_resultado(torneo, ronda, sala, entrada)
    if resultado is None or not validacion.valida:
        return Guardado(validacion=validacion, guardado=False)
    if validacion.avisos and not aceptar_avisos:
        return Guardado(validacion=validacion, guardado=False)
    corregido = sala.resultado is not None
    resultado.avisos = list(validacion.avisos)
    sala.resultado = resultado
    for aviso in validacion.avisos:
        ronda.motivos.append(motivos.nuevo(motivos.AVISO, f"{sala.nombre}: {aviso}", momento))
    accion = "corregido" if corregido else "guardado"
    ronda.motivos.append(
        motivos.nuevo(motivos.RESULTADO, f"Resultado de {sala.nombre} {accion}.", momento)
    )
    _cerrar_si_completa(torneo, ronda, momento)
    return Guardado(validacion=validacion, guardado=True)


def _cerrar_si_completa(torneo: Torneo, ronda: Ronda, momento: str) -> None:
    """APROBADA → CERRADA cuando todas las salas están completas (§6.1, C2)."""
    if ronda.estado is not EstadoRonda.APROBADA:
        return
    if not all(sala_completa(ronda, sala) for sala in ronda.salas):
        return
    ronda.estado = EstadoRonda.CERRADA
    if ronda.es_clasificatoria:
        _congelar_ausencias(torneo, ronda)
    ronda.motivos.append(motivos.nuevo(motivos.ESTADO, "Ronda cerrada.", momento))


def _congelar_ausencias(torneo: Torneo, ronda: Ronda) -> None:
    """Guarda los oradores de cada equipo real activo fuera del draw (§4.2, C2).

    Se congelan los de este momento para que una sustitución posterior no
    cambie quién recibió los puntos de ausencia.
    """
    en_draw = {e for sala in ronda.salas for e in sala.equipos()}
    ronda.ausentes.oradores = {
        equipo.id: list(equipo.oradores)
        for equipo in torneo.equipos_reales()
        if equipo.id not in en_draw
    }


def sala_completa(ronda: Ronda, sala: Sala) -> bool:
    """True si la sala tiene resultado completo (en la final basta el ganador)."""
    resultado = sala.resultado
    if resultado is None:
        return False
    equipos = sala.equipos()
    if not ronda.es_clasificatoria:
        return any(resultado.puestos.get(e) == 1 for e in equipos)
    puestos = sorted(resultado.puestos.get(e, 0) for e in equipos)
    oradores_completos = all(len(resultado.oradores.get(e, {})) == 2 for e in equipos)
    return puestos == PUESTOS_SALA and oradores_completos


def proyectable(ronda: Ronda) -> bool:
    """True si la ronda se puede proyectar: APROBADA o CERRADA (§9, decisión C18)."""
    return ronda.estado in (EstadoRonda.APROBADA, EstadoRonda.CERRADA)


def rondas_posteriores_con_draw(torneo: Torneo, clave: str) -> list[Ronda]:
    """Rondas posteriores a `clave` (orden de `torneo.rondas`) que ya tienen draw (§6.5)."""
    indice = torneo.rondas.index(torneo.ronda(clave))
    return [r for r in torneo.rondas[indice + 1 :] if r.estado is not EstadoRonda.SIN_DRAW]


def aviso_posterior(posterior: Ronda) -> str:
    """Aviso de §6.5 para una ronda posterior que ya tiene draw.

    Si sigue en borrador, invita a regenerarla.
    """
    texto = (
        f"El draw de {posterior.etiqueta} se generó con los resultados "
        "anteriores y no se rehace solo."
    )
    if posterior.estado is EstadoRonda.BORRADOR:
        texto += " Sigue en borrador: puedes regenerarlo."
    return texto


def avisos_posteriores(torneo: Torneo, clave: str) -> list[str]:
    """Avisos de §6.5 al corregir resultados de `clave`: uno por cada ronda
    posterior que ya tiene draw (`rondas_posteriores_con_draw`)."""
    return [aviso_posterior(r) for r in rondas_posteriores_con_draw(torneo, clave)]


def todas_clasificatorias_cerradas(torneo: Torneo) -> bool:
    """True si todas las clasificatorias están CERRADAS (§7 «Final»)."""
    return all(r.estado is EstadoRonda.CERRADA for r in torneo.rondas_clasificatorias())


# ── Final (§7, §6.4) ───────────────────────────────────────────────────────


def _ronda_final(torneo: Torneo) -> Ronda | None:
    """La ronda final, si el torneo la tiene."""
    return next((r for r in torneo.rondas if r.clave == CLAVE_FINAL), None)


def finalistas_marcados(torneo: Torneo) -> list[str]:
    """Finalistas a mostrar (§7 «Final»): los del draw de la final si ya existe;
    si no, `disponibilidad.equipos_esperados` de la final cuando todas las
    clasificatorias están cerradas; si no, lista vacía."""
    final = _ronda_final(torneo)
    if final is None:
        return []
    if final.salas:
        return _por_clasificacion(torneo, [e for s in final.salas for e in s.equipos()])
    if todas_clasificatorias_cerradas(torneo):
        return equipos_esperados(torneo, final)
    return []


def _por_clasificacion(torneo: Torneo, equipos: list[str]) -> list[str]:
    """Ordena equipos por su puesto en la clasificación; los que no figuran, al final."""
    puesto = {fila.equipo: fila.puesto for fila in clasificar_equipos(torneo)}
    sin_puesto = len(puesto) + 1
    return sorted(equipos, key=lambda e: puesto.get(e, sin_puesto))


def ganador_final(torneo: Torneo) -> str | None:
    """Equipo ganador de la final, si ya se registró (§6.4)."""
    final = _ronda_final(torneo)
    if final is None:
        return None
    for sala in final.salas:
        if sala.resultado is None:
            continue
        for equipo, puesto in sala.resultado.puestos.items():
            if puesto == 1:
                return equipo
    return None


# ── Siguiente paso (§11) ───────────────────────────────────────────────────


def siguiente_paso(torneo: Torneo) -> Paso:
    """Qué toca ahora según el estado del torneo (§11).

    P. ej. «Añade participantes», «Marca ausencias y genera el draw de la
    Ronda 2», «Revisa y aprueba el draw de la Ronda 1», «Faltan resultados de
    2 salas de la Ronda 1», «Genera el draw de la Final», «Registra el ganador
    de la Final», «Torneo terminado: consulta la clasificación».
    """
    if len(torneo.equipos_reales()) < 2:
        return Paso("Añade participantes (al menos 2 equipos)", "participantes")
    for ronda in torneo.rondas:
        if ronda.estado is not EstadoRonda.CERRADA:
            return Paso(_texto_paso(ronda), "ronda", ronda.clave)
    return Paso("Torneo terminado: consulta la clasificación", "clasificacion")


def _texto_paso(ronda: Ronda) -> str:
    """Texto del siguiente paso para una ronda aún no cerrada (§11)."""
    if ronda.estado is EstadoRonda.SIN_DRAW:
        if ronda.es_clasificatoria:
            return f"Marca ausencias y genera el draw de la {ronda.etiqueta}"
        return f"Genera el draw de la {ronda.etiqueta}"
    if ronda.estado is EstadoRonda.BORRADOR:
        return f"Revisa y aprueba el draw de la {ronda.etiqueta}"
    if not ronda.es_clasificatoria:
        return f"Registra el ganador de la {ronda.etiqueta}"
    faltan = sum(1 for sala in ronda.salas if not sala_completa(ronda, sala))
    if faltan == 1:
        return f"Falta el resultado de 1 sala de la {ronda.etiqueta}"
    return f"Faltan resultados de {faltan} salas de la {ronda.etiqueta}"
