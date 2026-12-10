"""Pantalla de una ronda: ausencias, draw, operaciones manuales, resultados y
proyección (§3.3, §4.10, §5, §6, §9)."""

from __future__ import annotations

from typing import Any

from flask import Blueprint, render_template, request, url_for
from werkzeug.wrappers import Response

from tabulador.dominio.modelo import EstadoRonda, Ronda
from tabulador.dominio.validacion import EntradaResultado, Validacion
from tabulador.web.contexto import contexto_torneo, hecho, servicio
from tabulador.web.formularios import (
    leer_ausencias,
    leer_entrada_resultado,
    texto,
    valores_sala,
)

bp = Blueprint("ronda", __name__, url_prefix="/t/<tid>/ronda/<clave>")


def _url_ronda(tid: str, clave: str, ancla: str | None = None, **argumentos: str) -> str:
    return url_for("ronda.ver", tid=tid, clave=clave, _anchor=ancla, **argumentos)


def _datos_draw(tid: str, clave: str, ronda: Ronda) -> dict[str, Any]:
    """Avisos, bloqueos, repeticiones, posiciones repetidas y jueces libres (§4.6, §4.10)."""
    srv = servicio()
    borrador = ronda.estado is EstadoRonda.BORRADOR
    return {
        "borrador": borrador,
        "avisos": srv.avisos_draw(tid, clave) if ronda.salas else [],
        "bloqueos": srv.bloqueos_aprobacion(tid, clave) if borrador else [],
        "repeticiones": srv.repeticiones(tid, clave) if borrador and ronda.salas else None,
        "pares_repetidos": srv.pares_repetidos(tid, clave) if borrador and ronda.salas else [],
        "posiciones_repetidas": (
            srv.posiciones_repetidas(tid, clave) if borrador and ronda.salas else None
        ),
        "libres": srv.jueces_libres(tid, clave) if borrador else [],
    }


def _datos_resultados(
    tid: str, clave: str, ronda: Ronda, contexto: dict[str, Any], entradas: dict[str, Any]
) -> dict[str, Any]:
    """Valores de cada formulario de sala y actuaciones si la ronda está cerrada (§6)."""
    srv = servicio()
    con_resultados = ronda.estado in (EstadoRonda.APROBADA, EstadoRonda.CERRADA)
    valores = {s.id: valores_sala(contexto["torneo"], s) for s in ronda.salas}
    valores.update(entradas)
    return {
        "con_resultados": con_resultados,
        "valores": valores,
        "completas": srv.salas_completas(tid, clave) if con_resultados else {},
        "actuaciones": (
            srv.actuaciones_ronda(tid, clave) if ronda.estado is EstadoRonda.CERRADA else []
        ),
        "tiene_resultados": any(s.resultado for s in ronda.salas),
    }


def _pintar(
    tid: str,
    clave: str,
    validaciones: dict[str, Validacion] | None = None,
    entradas: dict[str, EntradaResultado] | None = None,
) -> str:
    contexto = contexto_torneo(tid)
    ronda = contexto["torneo"].ronda(clave)
    # Tras guardar resultados se pide ver las rondas posteriores con draw (§6.5).
    con_posteriores = request.args.get("posteriores") == "1"
    return render_template(
        "ronda.html",
        **contexto,
        ronda=ronda,
        posteriores=servicio().avisos_posteriores(tid, clave) if con_posteriores else [],
        horario=contexto["torneo"].datos.horarios.get(clave, ""),
        validaciones=validaciones or {},
        **_datos_draw(tid, clave, ronda),
        **_datos_resultados(tid, clave, ronda, contexto, entradas or {}),
    )


@bp.get("/")
def ver(tid: str, clave: str) -> str:
    """La pantalla principal de una ronda (§3.3, §4.10, §6)."""
    return _pintar(tid, clave)


# ── Disponibilidad y ciclo del draw (§3.3, §4.10) ──────────────────────────


@bp.post("/ausencias")
def ausencias(tid: str, clave: str) -> Response:
    """Equipos ausentes y jueces no disponibles de la ronda (§3.3)."""
    equipos, jueces = leer_ausencias(request.form)
    servicio().marcar_ausencias(tid, clave, equipos, jueces)
    return hecho("Ausencias guardadas.", _url_ronda(tid, clave))


@bp.post("/generar")
def generar(tid: str, clave: str) -> Response:
    """Genera o regenera el draw con una semilla nueva (§4, §5).

    «Generar draw» y «Regenerar» envían también las casillas de ausencias
    (`con_ausencias`): si difieren de las guardadas, se guardan antes (§3.3).
    """
    if request.form.get("con_ausencias") == "1":
        _guardar_ausencias_si_cambian(tid, clave)
    servicio().generar_draw(tid, clave)
    return hecho("Draw generado. Revísalo y apruébalo.", _url_ronda(tid, clave))


def _guardar_ausencias_si_cambian(tid: str, clave: str) -> None:
    """Guarda las casillas de ausencias del formulario si no son las de la ronda."""
    equipos, jueces = leer_ausencias(request.form)
    ausentes = servicio().cargar(tid).ronda(clave).ausentes
    if set(equipos) != set(ausentes.equipos) or set(jueces) != set(ausentes.jueces):
        servicio().marcar_ausencias(tid, clave, equipos, jueces)


@bp.post("/aprobar")
def aprobar(tid: str, clave: str) -> Response:
    """Aprueba el draw: queda fijo y se puede proyectar (§4.10)."""
    servicio().aprobar_draw(tid, clave)
    return hecho("Draw aprobado. Ya se puede proyectar.", _url_ronda(tid, clave))


@bp.post("/desbloquear")
def desbloquear(tid: str, clave: str) -> Response:
    """Devuelve el draw a borrador, borrando resultados si se pide (§4.10, R15)."""
    borrar = request.form.get("borrar_resultados") == "1"
    servicio().desbloquear_draw(tid, clave, borrar_resultados=borrar)
    mensaje = "Resultados borrados y draw desbloqueado." if borrar else "Draw desbloqueado."
    return hecho(mensaje, _url_ronda(tid, clave))


# ── Operaciones manuales en borrador (§4.10) ───────────────────────────────


@bp.post("/intercambiar-equipos")
def intercambiar_equipos(tid: str, clave: str) -> Response:
    """Intercambia sala y posición de dos equipos (clic en uno y en otro, §4.10)."""
    servicio().intercambiar_equipos(tid, clave, texto(request.form, "a"), texto(request.form, "b"))
    return hecho("Equipos intercambiados.", _url_ronda(tid, clave, "draw"))


@bp.post("/intercambiar-jueces")
def intercambiar_jueces(tid: str, clave: str) -> Response:
    """Intercambia dos jueces del draw (§4.10)."""
    servicio().intercambiar_jueces(tid, clave, texto(request.form, "a"), texto(request.form, "b"))
    return hecho("Jueces intercambiados.", _url_ronda(tid, clave, "draw"))


@bp.post("/mover-juez")
def mover_juez(tid: str, clave: str) -> Response:
    """Mueve un juez a otra sala (§4.10)."""
    servicio().mover_juez(tid, clave, texto(request.form, "juez"), texto(request.form, "sala"))
    return hecho("Juez movido.", _url_ronda(tid, clave, "draw"))


@bp.post("/quitar-juez")
def quitar_juez(tid: str, clave: str) -> Response:
    """Quita un juez del draw (§4.10)."""
    servicio().quitar_juez(tid, clave, texto(request.form, "juez"))
    return hecho("Juez quitado del draw.", _url_ronda(tid, clave, "draw"))


@bp.post("/anadir-juez")
def anadir_juez(tid: str, clave: str) -> Response:
    """Añade un juez libre a una sala (§4.10)."""
    servicio().anadir_juez_a_sala(
        tid, clave, texto(request.form, "juez"), texto(request.form, "sala")
    )
    return hecho("Juez añadido a la sala.", _url_ronda(tid, clave, "draw"))


@bp.post("/presidente")
def presidente(tid: str, clave: str) -> Response:
    """Cambia el presidente de una sala (§4.10)."""
    servicio().cambiar_presidente(
        tid, clave, texto(request.form, "sala"), texto(request.form, "juez")
    )
    return hecho("Presidente cambiado.", _url_ronda(tid, clave, "draw"))


@bp.post("/resortear")
def resortear(tid: str, clave: str) -> Response:
    """Vuelve a sortear las posiciones de una sala (§4.10)."""
    servicio().resortear_posiciones(tid, clave, texto(request.form, "sala"))
    return hecho("Posiciones resorteadas.", _url_ronda(tid, clave, "draw"))


@bp.post("/nombre-sala")
def nombre_sala(tid: str, clave: str) -> Response:
    """Cambia el nombre de sala de una fila; intercambia con la que lo tenía (§4.10)."""
    servicio().cambiar_nombre_sala(
        tid, clave, texto(request.form, "sala"), texto(request.form, "nombre")
    )
    return hecho("Nombre de sala cambiado.", _url_ronda(tid, clave, "draw"))


# ── Equipo no presentado (§4.11) ───────────────────────────────────────────


@bp.post("/no-presentado")
def no_presentado(tid: str, clave: str) -> Response:
    """Un swing ocupa el sitio de un equipo que no se presentó (§4.11)."""
    equipo = texto(request.form, "equipo")
    swing = servicio().marcar_no_presentado(tid, clave, equipo)
    torneo = servicio().cargar(tid)
    sala = torneo.ronda(clave).sala_de_equipo(swing)
    mensaje = (
        f"{torneo.nombre(equipo)} no se presentó: {torneo.nombre(swing)} ocupa su sitio. "
        "Registra el resultado de la sala con el swing."
    )
    return hecho(mensaje, _url_ronda(tid, clave, f"r-{sala.id}" if sala else None))


@bp.post("/deshacer-no-presentado")
def deshacer_no_presentado(tid: str, clave: str) -> Response:
    """El equipo vuelve a su sitio y deja de estar ausente (§4.11)."""
    equipo = texto(request.form, "equipo")
    servicio().deshacer_no_presentado(tid, clave, equipo)
    torneo = servicio().cargar(tid)
    sala = torneo.ronda(clave).sala_de_equipo(equipo)
    mensaje = f"Deshecho: {torneo.nombre(equipo)} vuelve a su sitio."
    return hecho(mensaje, _url_ronda(tid, clave, f"r-{sala.id}" if sala else None))


# ── Resultados (§6) ────────────────────────────────────────────────────────


@bp.post("/resultados/<sala_id>")
def resultados(tid: str, clave: str, sala_id: str) -> str | Response:
    """Guarda el resultado de una sala (§6.1–§6.5).

    Con errores, o avisos sin aceptar, se vuelve a pintar la ronda con lo
    escrito y los mensajes; los avisos ofrecen «Guardar igualmente».
    """
    sala = servicio().cargar(tid).ronda(clave).sala(sala_id)
    entrada = leer_entrada_resultado(request.form, sala.equipos())
    aceptar = request.form.get("aceptar_avisos") == "1"
    guardado = servicio().guardar_resultados_sala(
        tid, clave, sala_id, entrada, aceptar_avisos=aceptar
    )
    if not guardado.guardado:
        return _pintar(tid, clave, {sala_id: guardado.validacion}, {sala_id: entrada})
    mensaje = f"Resultados de {sala.nombre} guardados."
    if guardado.posteriores:
        # Recuadro con enlace a cada ronda posterior con draw (§6.5).
        return hecho(mensaje, _url_ronda(tid, clave, posteriores="1"))
    return hecho(mensaje, _url_ronda(tid, clave, f"r-{sala_id}"))


# ── Proyección (§9) ────────────────────────────────────────────────────────


@bp.get("/proyectar")
def proyectar(tid: str, clave: str) -> str:
    """Vista de proyección: solo el draw, sin puntos, notas, motivos ni avisos (§9)."""
    torneo, ronda = servicio().proyeccion(tid, clave)
    return render_template(
        "proyeccion.html",
        torneo=torneo,
        ronda=ronda,
        horario=torneo.datos.horarios.get(clave, ""),
    )
