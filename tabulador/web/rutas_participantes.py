"""Participantes (§3) y jueces con sus valoraciones (§5.1)."""

from __future__ import annotations

from typing import Literal

from flask import Blueprint, render_template, request, url_for
from werkzeug.wrappers import Response

from tabulador.web.contexto import contexto_torneo, hecho, servicio
from tabulador.web.formularios import ErrorFormulario, decimal, decimal_opcional, texto

bp = Blueprint("participantes", __name__, url_prefix="/t/<tid>")


def _tipo_pegado() -> Literal["equipos", "jueces"]:
    tipo = request.form.get("tipo")
    if tipo not in ("equipos", "jueces"):
        raise ErrorFormulario("Elige si lo pegado son equipos o jueces.")
    return tipo


def _ir_a_participantes(tid: str) -> str:
    return url_for("participantes.ver", tid=tid)


@bp.get("/participantes")
def ver(tid: str) -> str:
    """Equipos (oradores actuales y sustituidos, swings aparte) y jueces (§3)."""
    return render_template("participantes.html", **contexto_torneo(tid))


@bp.post("/participantes/pegar")
def pegar(tid: str) -> str | Response:
    """Tabla pegada desde Excel: vista previa y, al confirmar, importación (§3.1)."""
    tipo = _tipo_pegado()
    contenido = request.form.get("texto", "")
    if request.form.get("accion") == "importar":
        cuantos = servicio().importar_pegado(tid, tipo, contenido)
        return hecho(f"Importados {cuantos} {tipo}.", _ir_a_participantes(tid))
    vista = servicio().previsualizar_pegado(tid, tipo, contenido)
    return render_template(
        "participantes.html", **contexto_torneo(tid), vista=vista, tipo=tipo, pegado=contenido
    )


@bp.post("/equipos")
def anadir_equipo(tid: str) -> Response:
    """Añade un equipo con sus dos oradores (§3.2)."""
    nombre = texto(request.form, "nombre")
    servicio().anadir_equipo(
        tid, nombre, texto(request.form, "orador_1"), texto(request.form, "orador_2")
    )
    return hecho(f"Equipo «{nombre}» añadido.", _ir_a_participantes(tid))


@bp.post("/jueces")
def anadir_juez(tid: str) -> Response:
    """Añade un juez con nota inicial opcional (§3.2, §5.1)."""
    nombre = texto(request.form, "nombre")
    nota = decimal_opcional(request.form.get("nota_inicial", ""), "Nota inicial")
    servicio().anadir_juez(tid, nombre, nota)
    return hecho(f"Juez «{nombre}» añadido.")


@bp.post("/renombrar")
def renombrar(tid: str) -> Response:
    """Corrige el nombre de un equipo, orador o juez en todas partes (§3.2)."""
    servicio().renombrar(tid, texto(request.form, "id"), texto(request.form, "nombre"))
    return hecho("Nombre corregido.")


@bp.post("/oradores/<oid>/sustituir")
def sustituir(tid: str, oid: str) -> Response:
    """Sustituye un orador por otro nuevo; el antiguo conserva lo suyo (§3.2)."""
    nombre = texto(request.form, "nombre")
    servicio().sustituir_orador(tid, oid, nombre)
    return hecho(f"Orador sustituido por «{nombre}».", _ir_a_participantes(tid))


@bp.post("/equipos/<eid>/retirar")
def retirar_equipo(tid: str, eid: str) -> Response:
    """Borra o desactiva un equipo (§3.2, decisión U6)."""
    nombre = servicio().cargar(tid).nombre(eid)
    retirada = servicio().retirar_equipo(tid, eid)
    if retirada.borrado:
        mensaje = f"{nombre} borrado del torneo."
    else:
        mensaje = f"{nombre} ya había jugado: queda como retirado y conserva sus resultados."
    if retirada.rondas:
        mensaje += (
            f" Se ha descartado el borrador del draw de: {', '.join(retirada.rondas)}. "
            "Genéralo de nuevo."
        )
    return hecho(mensaje)


@bp.post("/equipos/<eid>/reactivar")
def reactivar_equipo(tid: str, eid: str) -> Response:
    """Reactiva un equipo desactivado (§3.2)."""
    servicio().reactivar_equipo(tid, eid)
    return hecho("Equipo reactivado.")


@bp.post("/jueces/<jid>/retirar")
def retirar_juez(tid: str, jid: str) -> Response:
    """Borra o desactiva un juez (§3.2, decisión U6)."""
    nombre = servicio().cargar(tid).nombre(jid)
    retirada = servicio().retirar_juez(tid, jid)
    if not retirada.borrado:
        return hecho(f"{nombre} ya había juzgado: queda como retirado y conserva su historial.")
    mensaje = f"{nombre} borrado del torneo."
    if retirada.rondas:
        mensaje += f" Ha salido del borrador del draw de: {', '.join(retirada.rondas)}."
    return hecho(mensaje)


@bp.post("/jueces/<jid>/reactivar")
def reactivar_juez(tid: str, jid: str) -> Response:
    """Reactiva un juez desactivado (§3.2)."""
    servicio().reactivar_juez(tid, jid)
    return hecho("Juez reactivado.")


@bp.post("/jueces/<jid>/nota")
def nota_inicial(tid: str, jid: str) -> Response:
    """Cambia o quita la nota inicial de un juez (§5.1)."""
    nota = decimal_opcional(request.form.get("nota_inicial", ""), "Nota inicial")
    servicio().cambiar_nota_inicial(tid, jid, nota)
    return hecho("Nota inicial guardada.")


@bp.get("/jueces")
def jueces(tid: str) -> str:
    """Jueces con nota efectiva «8,3 (4)» y valoraciones (§5.1)."""
    return render_template(
        "jueces.html", **contexto_torneo(tid), notas=servicio().notas_jueces(tid)
    )


@bp.post("/valoraciones")
def anadir_valoracion(tid: str) -> Response:
    """Registra una valoración de un juez en una ronda (§5.1)."""
    nota = decimal(request.form.get("nota", ""), "Nota")
    servicio().registrar_valoracion(
        tid,
        texto(request.form, "juez"),
        texto(request.form, "ronda"),
        nota,
        texto(request.form, "origen"),
    )
    return hecho("Valoración registrada.", url_for("participantes.jueces", tid=tid))


@bp.post("/valoraciones/<vid>/borrar")
def borrar_valoracion(tid: str, vid: str) -> Response:
    """Borra una valoración (§5.1)."""
    servicio().borrar_valoracion(tid, vid)
    return hecho("Valoración borrada.", url_for("participantes.jueces", tid=tid))
