"""Pantallas generales de un torneo: Resumen y ajustes, clasificaciones, copias,
exportar y recuperación (§2, §7, §8, §10, §11)."""

from __future__ import annotations

from flask import Blueprint, redirect, render_template, request, send_from_directory, url_for
from werkzeug.wrappers import Response

from tabulador.almacen.disco import CARPETA_EXPORTES
from tabulador.servicio import ErrorTorneoIlegible
from tabulador.web.contexto import contexto_torneo, hecho, servicio
from tabulador.web.errores import pagina_recuperacion
from tabulador.web.formularios import leer_ajustes, texto

bp = Blueprint("torneo", __name__, url_prefix="/t/<tid>")


@bp.get("/")
def resumen(tid: str) -> str:
    """Resumen: estado de cada ronda, finalistas, ganador y ajustes (§11, decisión C11)."""
    srv = servicio()
    return render_template(
        "resumen.html",
        **contexto_torneo(tid),
        finalistas=srv.finalistas(tid),
        ganador=srv.ganador_final(tid),
    )


@bp.post("/ajustes")
def ajustes(tid: str) -> Response:
    """Guarda los ajustes del torneo (§2, decisión C11)."""
    servicio().actualizar_ajustes(tid, leer_ajustes(request.form))
    return hecho("Ajustes guardados.", url_for("torneo.resumen", tid=tid))


@bp.get("/clasificacion")
def clasificacion(tid: str) -> str:
    """Clasificación de equipos con la transparencia de desempates (§7)."""
    srv = servicio()
    return render_template(
        "clasificacion.html",
        **contexto_torneo(tid),
        filas=srv.clasificacion_equipos(tid),
        finalistas=srv.finalistas(tid),
    )


@bp.get("/oradores")
def oradores(tid: str) -> str:
    """Clasificación de oradores con puestos compartidos y premiados (§8)."""
    return render_template(
        "oradores.html", **contexto_torneo(tid), filas=servicio().clasificacion_oradores(tid)
    )


@bp.get("/copias")
def copias(tid: str) -> str:
    """Lista de copias con «Restaurar» (§10)."""
    return render_template(
        "copias.html", **contexto_torneo(tid), copias=servicio().listar_copias(tid)
    )


@bp.post("/copias/restaurar")
def restaurar(tid: str) -> Response:
    """Restaura una copia; antes se copia el estado actual (§10)."""
    servicio().restaurar_copia(tid, texto(request.form, "nombre"))
    return hecho(
        "Copia restaurada. Se guardó antes una copia del estado anterior.",
        url_for("torneo.resumen", tid=tid),
    )


@bp.get("/exportar")
def exportar(tid: str) -> str:
    """Pantalla de exportación a Excel (§10, arquitectura §6)."""
    fichero = request.args.get("fichero", "")
    ruta = servicio().carpeta(tid) / CARPETA_EXPORTES / fichero if fichero else None
    return render_template("exportar.html", **contexto_torneo(tid), fichero=fichero, ruta=ruta)


@bp.post("/exportar")
def exportar_enviar(tid: str) -> Response:
    """Exporta el torneo a Excel y vuelve a la pantalla con el enlace de descarga (§10)."""
    ruta = servicio().exportar_excel(tid)
    return hecho(
        f"Excel exportado en {ruta}", url_for("torneo.exportar", tid=tid, fichero=ruta.name)
    )


@bp.get("/exportes/<fichero>")
def descargar(tid: str, fichero: str) -> Response:
    """Descarga un Excel ya exportado (solo de la carpeta `exportes/` del torneo)."""
    carpeta = servicio().carpeta(tid) / CARPETA_EXPORTES
    return send_from_directory(carpeta, fichero, as_attachment=True)


@bp.get("/recuperar")
def recuperar(tid: str) -> str | Response:
    """Página de recuperación si `torneo.json` no se puede leer (§10)."""
    try:
        servicio().cargar(tid)
    except ErrorTorneoIlegible as error:
        return pagina_recuperacion(tid, error)
    return redirect(url_for("torneo.resumen", tid=tid))


@bp.post("/recuperar")
def recuperar_enviar(tid: str) -> Response:
    """Abre la copia válida más reciente y aparta el fichero dañado (§10, decisión C14)."""
    copia = servicio().recuperar_copia_valida(tid)
    return hecho(
        f"Recuperado desde la copia «{copia.descripcion}».", url_for("torneo.resumen", tid=tid)
    )


@bp.post("/recuperar/copia")
def recuperar_copia(tid: str) -> Response:
    """Restaura una copia concreta desde la página de recuperación (§10)."""
    servicio().restaurar_copia(tid, texto(request.form, "nombre"))
    return hecho("Copia restaurada.", url_for("torneo.resumen", tid=tid))
