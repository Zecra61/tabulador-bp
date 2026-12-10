"""Filtros y funciones de plantilla: cómo se escriben números, fechas y estados (§5.1, §7, §11).

Solo presentación. Los números usan la coma decimal de `dominio.motivos`.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from flask import Flask, current_app, url_for

from tabulador.dominio import motivos
from tabulador.dominio.jueces import NotaJuez
from tabulador.dominio.modelo import POSICIONES, EstadoRonda, Ronda
from tabulador.dominio.rondas import Paso

ESTADOS = {
    EstadoRonda.SIN_DRAW: "Sin draw",
    EstadoRonda.BORRADOR: "Borrador",
    EstadoRonda.APROBADA: "Aprobada",
    EstadoRonda.CERRADA: "Cerrada",
}

TIPOS_MOTIVO = {
    motivos.GENERACION: "Generación",
    motivos.CORTE: "Corte",
    motivos.DESEMPATE: "Desempate",
    motivos.REPETICIONES: "Repeticiones",
    motivos.POSICIONES: "Posiciones",
    motivos.JUECES: "Jueces",
    motivos.AVISO: "Aviso",
    motivos.MANUAL: "Cambio manual",
    motivos.ESTADO: "Estado",
    motivos.RESULTADO: "Resultado",
}

DESTINOS_PASO = {
    "participantes": "participantes.ver",
    "clasificacion": "torneo.clasificacion",
    "resumen": "torneo.resumen",
}


def numero(valor: float, decimales: int = 2) -> str:
    """Número con coma decimal (§7)."""
    return motivos.numero(valor, decimales)


def nota(valor: float) -> str:
    """Nota de juez con un decimal (§5.1)."""
    return motivos.nota(valor)


def nota_juez(valor: NotaJuez) -> str:
    """Nota efectiva con su número de datos, p. ej. «8,3 (4)» (§5.1)."""
    return f"{motivos.nota(valor.nota)} ({valor.datos})"


def fecha_hora(valor: str | datetime) -> str:
    """«20/11/2026 16:05» a partir de un momento ISO o un datetime."""
    if not valor:
        return ""
    if isinstance(valor, str):
        try:
            valor = datetime.fromisoformat(valor)
        except ValueError:
            return valor
    return valor.strftime("%d/%m/%Y %H:%M")


def fecha(valor: str) -> str:
    """«20/11/2026» a partir de «2026-11-20»."""
    try:
        return datetime.strptime(valor, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return valor


def estado(valor: EstadoRonda) -> str:
    """Nombre del estado de una ronda (§4.10)."""
    return ESTADOS.get(valor, str(valor))


def tipo_motivo(valor: str) -> str:
    """Nombre legible del tipo de un motivo (§4.9)."""
    return TIPOS_MOTIVO.get(valor, valor.capitalize())


def url_paso(paso: Paso, tid: str) -> str:
    """Enlace del aviso «siguiente paso» (§11)."""
    if paso.destino == "ronda" and paso.clave:
        return url_for("ronda.ver", tid=tid, clave=paso.clave)
    return url_for(DESTINOS_PASO.get(paso.destino, "torneo.resumen"), tid=tid)


def nombre_sala(ronda: Ronda, referencia: str | None) -> str:
    """Nombre de sala a partir de su id (o el propio texto si ya es un nombre)."""
    if not referencia:
        return ""
    for sala in ronda.salas:
        if sala.id == referencia:
            return sala.nombre
    return referencia


def hay_logo() -> bool:
    """True si existe `marca/logo.png` (§9)."""
    logo: Path = current_app.config["LOGO"]
    return logo.is_file()


def registrar(app: Flask) -> None:
    """Da de alta filtros y funciones en Jinja."""
    for funcion in (numero, nota, nota_juez, fecha_hora, fecha, estado, tipo_motivo):
        app.add_template_filter(funcion)
    app.add_template_global(url_paso)
    app.add_template_global(nombre_sala)
    app.add_template_global(hay_logo)
    app.add_template_global(POSICIONES, "posiciones")
