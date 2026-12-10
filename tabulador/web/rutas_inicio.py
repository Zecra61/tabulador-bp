"""Pantalla de inicio y «Nuevo torneo» (§2, §3.1, §11)."""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for
from werkzeug.wrappers import Response

from tabulador.servicio import ErrorDominio, FormularioTorneo
from tabulador.web.contexto import servicio
from tabulador.web.formularios import formulario_torneo_escrito, leer_formulario_torneo

bp = Blueprint("inicio", __name__)


@bp.get("/")
def portada() -> str:
    """Lista de torneos, el más reciente arriba con «Continuar» (§11)."""
    return render_template("inicio.html", torneos=servicio().listar_torneos())


def _pintar_nuevo(formulario: FormularioTorneo, origen: str, **extra: object) -> str:
    return render_template(
        "nuevo.html",
        f=formulario,
        origen=origen,
        conjuntos=servicio().listar_conjuntos(),
        **extra,
    )


@bp.get("/nuevo")
def nuevo() -> str:
    """Formulario «Nuevo torneo» con los valores por defecto (§2)."""
    formulario = servicio().formulario_por_defecto()
    return _pintar_nuevo(formulario, "conjunto" if formulario.conjunto else "pegar")


@bp.post("/nuevo")
def nuevo_enviar() -> str | Response:
    """Revisa los participantes (vista previa, §3.1) o crea el torneo (§2, §11).

    Si algo no cuadra se vuelve a pintar el formulario con lo escrito
    (nunca el formulario por defecto: no se pierde lo pegado).
    """
    origen = request.form.get("origen", "pegar")
    try:
        formulario = leer_formulario_torneo(request.form)
        if request.form.get("accion") == "crear":
            tid = servicio().crear_torneo(formulario)
            flash(f"Torneo «{formulario.nombre}» creado.", "ok")
            return redirect(url_for("torneo.resumen", tid=tid))
        equipos, jueces = servicio().previsualizar_formulario(formulario)
    except ErrorDominio as error:
        flash(str(error), "error")
        escrito = formulario_torneo_escrito(request.form, servicio().formulario_por_defecto())
        return _pintar_nuevo(escrito, origen)
    return _pintar_nuevo(formulario, origen, vista_equipos=equipos, vista_jueces=jueces)
