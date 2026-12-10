"""Conversión `torneo.json` ⇄ modelo, con versión de formato (arquitectura §4).

Claves en español y orden estable para que el fichero se pueda leer a mano.
Si en el futuro cambia el formato, se sube `FORMATO_ACTUAL` y se añade aquí una
función `_migrar_N_a_N1` por cada salto de versión.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tabulador.dominio.modelo import (
    FORMATO_ACTUAL,
    Ausencias,
    Config,
    DatosTorneo,
    Eliminatoria,
    Equipo,
    EstadoRonda,
    Iron,
    JuecesSala,
    Juez,
    Motivo,
    Orador,
    ResultadoSala,
    Ronda,
    Sala,
    TipoRonda,
    Torneo,
    Valoracion,
)


class ErrorFormato(Exception):
    """El contenido no es un torneo válido (fichero dañado o ajeno)."""


# ── Modelo → dict ──────────────────────────────────────────────────────────


def torneo_a_dict(torneo: Torneo) -> dict[str, Any]:
    """Convierte el torneo en el dict que se guarda como JSON (arquitectura §4)."""
    d = torneo.datos
    return {
        "formato": torneo.formato,
        "torneo": {
            "organizador": d.organizador,
            "nombre": d.nombre,
            "fecha": d.fecha,
            "rondas_clasificatorias": d.rondas_clasificatorias,
            "eliminatorias": [
                {"clave": e.clave, "etiqueta": e.etiqueta, "equipos": e.equipos}
                for e in d.eliminatorias
            ],
            "salas": list(d.salas),
            "horarios": dict(d.horarios),
            "creado": d.creado,
            "modificado": d.modificado,
        },
        "config": _config_a_dict(torneo.config),
        "equipos": [_equipo_a_dict(e) for e in torneo.equipos],
        "oradores": [
            {"id": o.id, "nombre": o.nombre, "equipo": o.equipo, "activo": o.activo}
            for o in torneo.oradores
        ],
        "jueces": [
            {
                "id": j.id,
                "nombre": j.nombre,
                "nota_inicial": j.nota_inicial,
                "activo": j.activo,
            }
            for j in torneo.jueces
        ],
        "valoraciones": [
            {
                "id": v.id,
                "juez": v.juez,
                "ronda": v.ronda,
                "nota": v.nota,
                "origen": v.origen,
                "registrada": v.registrada,
            }
            for v in torneo.valoraciones
        ],
        "rondas": [_ronda_a_dict(r) for r in torneo.rondas],
        "contadores": dict(torneo.contadores),
    }


def _config_a_dict(c: Config) -> dict[str, Any]:
    return {
        "puntos_por_puesto": list(c.puntos_por_puesto),
        "orador_min": c.orador_min,
        "orador_max": c.orador_max,
        "puntos_ausencia": c.puntos_ausencia,
        "evitar_repeticiones": c.evitar_repeticiones,
        "equilibrar_posiciones": c.equilibrar_posiciones,
        "premios_orador": c.premios_orador,
        "max_iron": c.max_iron,
    }


def _equipo_a_dict(e: Equipo) -> dict[str, Any]:
    return {
        "id": e.id,
        "nombre": e.nombre,
        "oradores": list(e.oradores),
        "swing": e.swing,
        "activo": e.activo,
        "sorteo": e.sorteo,
    }


def _ronda_a_dict(r: Ronda) -> dict[str, Any]:
    return {
        "clave": r.clave,
        "tipo": r.tipo.value,
        "etiqueta": r.etiqueta,
        "estado": r.estado.value,
        "ausentes": {
            "equipos": list(r.ausentes.equipos),
            "jueces": list(r.ausentes.jueces),
            "oradores": {k: list(v) for k, v in r.ausentes.oradores.items()},
            "no_presentados": dict(r.ausentes.no_presentados),
        },
        "semilla": r.semilla,
        "salas": [_sala_a_dict(s) for s in r.salas],
        "motivos": [{"tipo": m.tipo, "texto": m.texto, "momento": m.momento} for m in r.motivos],
    }


def _sala_a_dict(s: Sala) -> dict[str, Any]:
    resultado = None
    if s.resultado is not None:
        resultado = {
            "puestos": dict(s.resultado.puestos),
            "oradores": {k: dict(v) for k, v in s.resultado.oradores.items()},
            "iron": {
                k: {"orador": v.orador, "discursos": list(v.discursos)}
                for k, v in s.resultado.iron.items()
            },
            "avisos": list(s.resultado.avisos),
        }
    return {
        "id": s.id,
        "nombre": s.nombre,
        "orden": s.orden,
        "posiciones": dict(s.posiciones),
        "jueces": {"presidente": s.jueces.presidente, "panelistas": list(s.jueces.panelistas)},
        "resultado": resultado,
    }


# ── dict → modelo ──────────────────────────────────────────────────────────


def dict_a_torneo(datos: dict[str, Any]) -> Torneo:
    """Reconstruye el torneo desde el dict leído del JSON, migrándolo si es antiguo.

    Lanza ErrorFormato si falta algo imprescindible o los tipos no cuadran.
    """
    if not isinstance(datos, dict) or "formato" not in datos:
        raise ErrorFormato("El fichero no es un torneo del tabulador.")
    datos = _migrar(datos)
    try:
        return _construir(datos)
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise ErrorFormato(f"El fichero del torneo está incompleto: {error}") from error


def _migrar_1_a_2(datos: dict[str, Any]) -> dict[str, Any]:
    """Formato 1 → 2 (decisión M5).

    Añade `config.max_iron` (2), `ausentes.no_presentados` ({}) y
    `resultado.iron` ({}), renombra `jueces.alas` a `jueces.panelistas` y deja
    en cada ronda solo los motivos desde su última generación del draw.
    """
    datos["config"].setdefault("max_iron", 2)
    for ronda in datos["rondas"]:
        ronda["ausentes"].setdefault("no_presentados", {})
        # Solo los motivos del draw vigente (decisión U1): desde la última generación.
        generaciones = [i for i, m in enumerate(ronda["motivos"]) if m["tipo"] == "generacion"]
        if generaciones:
            ronda["motivos"] = ronda["motivos"][generaciones[-1] :]
        for sala in ronda["salas"]:
            jueces = sala["jueces"]
            jueces["panelistas"] = jueces.pop("alas", jueces.get("panelistas", []))
            if sala["resultado"] is not None:
                sala["resultado"].setdefault("iron", {})
    datos["formato"] = 2
    return datos


def _migrar_2_a_3(datos: dict[str, Any]) -> dict[str, Any]:
    """Formato 2 → 3 (decisión U11): añade `config.equilibrar_posiciones`.

    Un torneo antiguo lo recibe desactivado: sus draws se hicieron con
    posiciones al azar y así siguen las rondas que le queden.
    """
    datos["config"].setdefault("equilibrar_posiciones", False)
    datos["formato"] = 3
    return datos


_MIGRACIONES: dict[int, Callable[[dict[str, Any]], dict[str, Any]]] = {
    1: _migrar_1_a_2,
    2: _migrar_2_a_3,
}
"""Versión de origen → función que la lleva a la siguiente."""


def _migrar(datos: dict[str, Any]) -> dict[str, Any]:
    version = datos["formato"]
    if not isinstance(version, int) or version < 1:
        raise ErrorFormato("El fichero no es un torneo del tabulador.")
    if version > FORMATO_ACTUAL:
        raise ErrorFormato("El torneo se guardó con una versión más nueva del tabulador.")
    try:
        while version < FORMATO_ACTUAL:
            datos = _MIGRACIONES[version](datos)
            version = datos["formato"]
    except (KeyError, TypeError, AttributeError) as error:
        raise ErrorFormato(f"El fichero del torneo está incompleto: {error}") from error
    return datos


def _construir(datos: dict[str, Any]) -> Torneo:
    t = datos["torneo"]
    return Torneo(
        formato=datos["formato"],
        datos=DatosTorneo(
            organizador=str(t["organizador"]),
            nombre=str(t["nombre"]),
            fecha=str(t["fecha"]),
            rondas_clasificatorias=int(t["rondas_clasificatorias"]),
            eliminatorias=[
                Eliminatoria(
                    clave=str(e["clave"]),
                    etiqueta=str(e["etiqueta"]),
                    equipos=int(e["equipos"]),
                )
                for e in t["eliminatorias"]
            ],
            salas=[str(s) for s in t["salas"]],
            horarios={str(k): str(v) for k, v in t["horarios"].items()},
            creado=str(t["creado"]),
            modificado=str(t["modificado"]),
        ),
        config=Config(**datos["config"]),
        equipos=[Equipo(**e) for e in datos["equipos"]],
        oradores=[Orador(**o) for o in datos["oradores"]],
        jueces=[Juez(**j) for j in datos["jueces"]],
        valoraciones=[Valoracion(**v) for v in datos["valoraciones"]],
        rondas=[_ronda_desde_dict(r) for r in datos["rondas"]],
        contadores={str(k): int(v) for k, v in datos["contadores"].items()},
    )


def _ronda_desde_dict(r: dict[str, Any]) -> Ronda:
    a = r["ausentes"]
    return Ronda(
        clave=str(r["clave"]),
        tipo=TipoRonda(r["tipo"]),
        etiqueta=str(r["etiqueta"]),
        estado=EstadoRonda(r["estado"]),
        ausentes=Ausencias(
            equipos=list(a["equipos"]),
            jueces=list(a["jueces"]),
            oradores={k: list(v) for k, v in a["oradores"].items()},
            no_presentados={str(k): str(v) for k, v in a["no_presentados"].items()},
        ),
        semilla=r["semilla"],
        salas=[_sala_desde_dict(s) for s in r["salas"]],
        motivos=[Motivo(**m) for m in r["motivos"]],
    )


def _sala_desde_dict(s: dict[str, Any]) -> Sala:
    res = s["resultado"]
    resultado = None
    if res is not None:
        resultado = ResultadoSala(
            puestos={k: int(v) for k, v in res["puestos"].items()},
            oradores={
                eq: {o: int(p) for o, p in ors.items()} for eq, ors in res["oradores"].items()
            },
            iron={
                eq: Iron(orador=str(i["orador"]), discursos=[int(p) for p in i["discursos"]])
                for eq, i in res["iron"].items()
            },
            avisos=list(res["avisos"]),
        )
    return Sala(
        id=str(s["id"]),
        nombre=str(s["nombre"]),
        orden=int(s["orden"]),
        posiciones=dict(s["posiciones"]),
        jueces=JuecesSala(
            presidente=s["jueces"]["presidente"], panelistas=list(s["jueces"]["panelistas"])
        ),
        resultado=resultado,
    )
