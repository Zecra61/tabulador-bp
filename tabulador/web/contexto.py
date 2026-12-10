"""Utilidades comunes de las rutas: el servicio, el contexto de un torneo y redirecciones.

Las rutas son finas (arquitectura §3): leen el formulario, llaman al servicio
y pintan o redirigen. Este módulo evita repetir esa fontanería.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

from flask import current_app, flash, redirect, request, url_for
from werkzeug.wrappers import Response

from tabulador.servicio import Servicio

CLAVE_SERVICIO = "tabulador.servicio"
CLAVE_AL_CERRAR = "tabulador.al_cerrar"


def servicio() -> Servicio:
    """El servicio con el que se creó la aplicación."""
    return current_app.extensions[CLAVE_SERVICIO]


def contexto_torneo(tid: str) -> dict[str, Any]:
    """Lo que necesita la cabecera de cualquier pantalla de un torneo (§11).

    El torneo (para el nombre y el menú de rondas) y el «siguiente paso».
    """
    srv = servicio()
    return {"tid": tid, "torneo": srv.cargar(tid), "paso": srv.siguiente_paso(tid)}


def destino_por_defecto() -> str:
    """Pantalla a la que volver tras una acción, según la URL actual."""
    argumentos = request.view_args or {}
    tid = argumentos.get("tid")
    clave = argumentos.get("clave")
    if tid and clave:
        return url_for("ronda.ver", tid=tid, clave=clave)
    if tid:
        return url_for("torneo.resumen", tid=tid)
    return url_for("inicio.portada")


def volver() -> str:
    """La página desde la que se envió el formulario (si es de aquí) o la de por defecto."""
    origen = request.referrer
    if origen and urlsplit(origen).netloc == request.host and origen != request.url:
        return origen
    return destino_por_defecto()


def hecho(mensaje: str, destino: str | None = None) -> Response:
    """Patrón POST → redirect con un mensaje de confirmación."""
    flash(mensaje, "ok")
    return redirect(destino or volver())
