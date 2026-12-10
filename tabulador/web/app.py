"""Aplicación Flask sobre un `Servicio`: rutas, filtros y errores (arquitectura §3).

Rutas generales aquí (`/salud`, `/cerrar`, logo); las de cada pantalla, en
`rutas_*.py`. Ninguna regla del torneo vive en la web.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable
from urllib.parse import urlsplit

from flask import Blueprint, Flask, abort, current_app, render_template, request, send_file
from werkzeug.wrappers import Response

from tabulador import config
from tabulador.servicio import Servicio
from tabulador.web import (
    errores,
    presentacion,
    rutas_inicio,
    rutas_participantes,
    rutas_ronda,
    rutas_torneo,
)
from tabulador.web.contexto import CLAVE_AL_CERRAR, CLAVE_SERVICIO

HOSTS_LOCALES = {"127.0.0.1", "localhost"}

general = Blueprint("general", __name__)


@general.get("/salud")
def salud() -> Response:
    """Identidad del programa para la instancia única (arquitectura §5)."""
    return Response(config.IDENTIDAD_SALUD, mimetype="text/plain")


@general.post("/cerrar")
def cerrar() -> str:
    """Botón «Cerrar el tabulador»: apaga el programa limpiamente (§11)."""
    al_cerrar: Callable[[], None] | None = current_app.extensions[CLAVE_AL_CERRAR]
    if al_cerrar is not None:
        al_cerrar()
    return render_template("cerrado.html")


@general.get("/marca/logo.png")
def logo() -> Response:
    """Logo opcional de `marca/logo.png` para la proyección (§9)."""
    ruta = current_app.config["LOGO"]
    if not ruta.is_file():
        abort(404)
    return send_file(ruta, mimetype="image/png")


def _solo_local() -> None:
    """Rechaza peticiones que no vengan del propio tabulador.

    El servidor solo escucha en 127.0.0.1, pero otra web abierta en el
    navegador podría enviar formularios aquí: se exige que el origen, si el
    navegador lo declara, sea esta misma dirección.
    """
    if urlsplit(f"//{request.host}").hostname not in HOSTS_LOCALES:
        abort(403)
    if request.method != "POST":
        return
    origen = request.headers.get("Origin")
    if origen and urlsplit(origen).netloc != request.host:
        abort(403)
    if request.headers.get("Sec-Fetch-Site") == "cross-site":
        abort(403)


def crear_app(servicio: Servicio, *, al_cerrar: Callable[[], None] | None = None) -> Flask:
    """Crea la aplicación web sobre `servicio`; `al_cerrar` apaga el programa (§11)."""
    app = Flask(
        __name__,
        template_folder="plantillas",
        static_folder="estaticos",
        static_url_path="/estaticos",
    )
    app.secret_key = secrets.token_hex(32)
    app.config["LOGO"] = config.LOGO
    app.extensions[CLAVE_SERVICIO] = servicio
    app.extensions[CLAVE_AL_CERRAR] = al_cerrar
    app.before_request(_solo_local)
    presentacion.registrar(app)
    errores.registrar(app)
    for modulo in (rutas_inicio, rutas_torneo, rutas_participantes, rutas_ronda):
        app.register_blueprint(modulo.bp)
    app.register_blueprint(general)
    return app
