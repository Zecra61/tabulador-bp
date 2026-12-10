"""Errores para humanos (arquitectura §8, especificación §10).

- `ErrorDominio`: mensaje en español; tras un POST se vuelve a la página con el
  mensaje, en un GET se enseña una página con él.
- `ErrorTorneoIlegible`: página de recuperación con la copia válida más reciente.
- Errores HTTP (404, 405, 413…): página en español con el código.
- Cualquier otro error: página amable y el detalle al registro, nunca una traza.
"""

from __future__ import annotations

import logging

from flask import Flask, flash, redirect, render_template, request, url_for
from werkzeug.exceptions import HTTPException
from werkzeug.wrappers import Response

from tabulador.servicio import ErrorDominio, ErrorTorneoIlegible
from tabulador.web.contexto import servicio, volver

registro = logging.getLogger("tabulador.web")

MENSAJES_HTTP = {
    403: "Esta petición no viene del propio tabulador y se ha rechazado.",
    404: "Esa página no existe.",
    405: "Esa acción no se puede hacer así.",
}


def pagina_mensaje(titulo: str, mensaje: str, codigo: int) -> tuple[str, int]:
    """Página sencilla con un mensaje y un enlace de vuelta."""
    return render_template("mensaje.html", titulo=titulo, mensaje=mensaje, volver=volver()), codigo


def pagina_recuperacion(tid: str, error: Exception | None = None) -> str:
    """Página que ofrece abrir la copia válida más reciente (§10)."""
    srv = servicio()
    try:
        copia = srv.copia_valida_mas_reciente(tid)
        copias = srv.listar_copias(tid)
    except Exception:
        registro.exception("No se pudieron listar las copias de %s", tid)
        copia, copias = None, []
    return render_template(
        "recuperar.html", tid=tid, error=str(error or ""), copia=copia, copias=copias
    )


def _error_dominio(error: ErrorDominio) -> Response | tuple[str, int]:
    if request.method == "POST":
        flash(str(error), "error")
        return redirect(volver())
    return pagina_mensaje("No se puede hacer", str(error), 400)


def _torneo_ilegible(error: ErrorTorneoIlegible) -> str | tuple[str, int]:
    tid = (request.view_args or {}).get("tid")
    if not tid:
        return pagina_mensaje("Torneo ilegible", str(error), 500)
    return pagina_recuperacion(tid, error)


def _error_http(error: HTTPException) -> tuple[str, int]:
    """Cualquier error HTTP (404, 413…) con una página en español, nunca la de Werkzeug."""
    codigo = error.code or 500
    mensaje = MENSAJES_HTTP.get(
        codigo, f"No se ha podido atender esta petición (error {codigo}). Vuelve atrás."
    )
    return pagina_mensaje("Aviso", mensaje, codigo)


def _inesperado(error: Exception) -> tuple[str, int]:
    if isinstance(error, HTTPException):
        return _error_http(error)
    registro.exception("Error inesperado en %s %s", request.method, request.path)
    texto = (
        "Ha ocurrido un error inesperado. Lo último que se guardó está a salvo en disco. "
        "Vuelve atrás e inténtalo de nuevo; el detalle queda en registro/tabulador.log."
    )
    return render_template(
        "mensaje.html", titulo="Algo ha fallado", mensaje=texto, volver=url_for("inicio.portada")
    ), 500


def registrar(app: Flask) -> None:
    """Da de alta los manejadores de errores."""
    app.register_error_handler(ErrorDominio, _error_dominio)
    app.register_error_handler(ErrorTorneoIlegible, _torneo_ilegible)
    app.register_error_handler(HTTPException, _error_http)
    app.register_error_handler(Exception, _inesperado)
