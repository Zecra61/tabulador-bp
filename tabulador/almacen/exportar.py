"""Exportación del torneo completo a Excel (§10, arquitectura §6).

El almacén no conoce las reglas: el servicio calcula las clasificaciones con
el dominio y se las pasa ya hechas en `DatosExportacion`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypeVar

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from tabulador.dominio.clasificacion import Actuacion, FilaEquipo, FilaOrador
from tabulador.dominio.jueces import NotaJuez
from tabulador.dominio.modelo import POSICIONES, Ronda, Sala, Torneo

Celda = str | int | float | None
"""Lo que se escribe en una celda."""
T = TypeVar("T")

FORMATO_NOTA = "0.0"
"""Notas de jueces: un decimal."""
FORMATO_MEDIA = "0.00"
"""Medias de orador y fuerza de oponentes: dos decimales, como en los motivos (§7)."""

_ANCHO_MINIMO = 6
_ANCHO_MAXIMO = 60


@dataclass(frozen=True)
class DatosExportacion:
    """Todo lo calculado que necesita el libro de Excel."""

    actuaciones: list[Actuacion]  # De todas las rondas con resultados
    clasificacion_equipos: list[FilaEquipo]
    clasificacion_oradores: list[FilaOrador]
    notas: dict[str, NotaJuez]
    finalistas: list[str]
    ganador: str | None
    # Orador de swing → {clave de ronda → puntos} (decisión U7)
    oradores_swing: list[tuple[str, dict[str, int]]] = field(default_factory=list)
    # Equipo → {posición → veces} en clasificatorias cerradas (decisión U11)
    posiciones: dict[str, dict[str, int]] = field(default_factory=dict)


@dataclass(frozen=True)
class _Hoja:
    """Una hoja ya preparada: cabecera, filas y formato numérico por columna."""

    titulo: str
    cabecera: tuple[str, ...]
    filas: list[tuple[Celda, ...]]
    formatos: dict[str, str]  # Nombre de columna → formato numérico de Excel


def exportar_excel(torneo: Torneo, datos: DatosExportacion, ruta: Path) -> None:
    """Escribe el libro con las hojas de arquitectura §6, con nombres (no ids)
    donde se lee y los ids en su columna. Cabeceras en negrita, columnas con
    ancho razonable, primera fila inmovilizada."""
    libro = Workbook()
    libro.remove(libro.active)
    for hoja in _hojas(torneo, datos):
        _escribir_hoja(libro.create_sheet(hoja.titulo), hoja)
    libro.save(ruta)


def _hojas(torneo: Torneo, datos: DatosExportacion) -> list[_Hoja]:
    """Las hojas del libro, en el orden de arquitectura §6."""
    return [
        _hoja_resumen(torneo, datos),
        _hoja_equipos(torneo),
        _hoja_oradores(torneo),
        _hoja_jueces(torneo, datos.notas),
        _hoja_actuaciones(torneo, datos.actuaciones),
        _hoja_draws(torneo),
        _hoja_clasificacion_equipos(torneo, datos.clasificacion_equipos, datos.posiciones),
        _hoja_clasificacion_oradores(torneo, datos.clasificacion_oradores),
        _hoja_oradores_swing(torneo, datos.oradores_swing),
        _hoja_valoraciones(torneo),
        _hoja_motivos(torneo),
    ]


# ── Escritura ──────────────────────────────────────────────────────────────


def _escribir_hoja(hoja: Worksheet, datos: _Hoja) -> None:
    """Cabecera en negrita e inmovilizada, filas, formatos numéricos y anchos."""
    hoja.append(datos.cabecera)
    for celda in hoja[1]:
        celda.font = Font(bold=True)
    hoja.freeze_panes = "A2"
    for fila in datos.filas:
        hoja.append(fila)
    for indice, columna in enumerate(datos.cabecera, start=1):
        _ajustar_columna(hoja, indice, datos.formatos.get(columna))


def _ajustar_columna(hoja: Worksheet, indice: int, formato: str | None) -> None:
    """Fija el ancho según el texto más largo y aplica el formato numérico."""
    largo = _ANCHO_MINIMO
    for (celda,) in hoja.iter_rows(min_col=indice, max_col=indice):
        if isinstance(celda.value, str) and celda.value.startswith("="):
            celda.data_type = "s"  # Un nombre que empieza por «=» no es una fórmula
        if formato and celda.row > 1:
            celda.number_format = formato
        largo = max(largo, len(str(celda.value)) if celda.value is not None else 0)
    hoja.column_dimensions[get_column_letter(indice)].width = min(largo + 2, _ANCHO_MAXIMO)


# ── Ayudas ─────────────────────────────────────────────────────────────────


def _dos(valores: list[T]) -> list[T | None]:
    """Exactamente dos elementos (rellena con None): las columnas «Orador 1» y «Orador 2»."""
    return [*valores[:2], *[None] * (2 - len(valores))]


def _si_no(valor: bool) -> str:
    """«Sí» o «No», más legible que VERDADERO/FALSO."""
    return "Sí" if valor else "No"


def _nombres(torneo: Torneo, ids: Sequence[str]) -> str:
    """Nombres de varios equipos, oradores o jueces separados por comas."""
    return ", ".join(torneo.nombre(i) for i in ids)


def _ronda(torneo: Torneo, clave: str) -> Ronda | None:
    """Ronda por clave, o None si ya no existe."""
    return next((r for r in torneo.rondas if r.clave == clave), None)


def _etiqueta(torneo: Torneo, clave: str) -> str:
    """Etiqueta legible de una ronda («Ronda 1», «Final»)."""
    ronda = _ronda(torneo, clave)
    return ronda.etiqueta if ronda else clave


def _sala(torneo: Torneo, clave: str, sala: str | None) -> Sala | None:
    """Sala de una ronda por id o por nombre, o None."""
    ronda = _ronda(torneo, clave)
    if ronda is None or sala is None:
        return None
    return next((s for s in ronda.salas if sala in (s.id, s.nombre)), None)


def _tribunal(torneo: Torneo, sala: Sala | None) -> str:
    """Jueces de la sala, el presidente primero y marcado; luego los panelistas."""
    if sala is None:
        return ""
    nombres = [torneo.nombre(j) for j in sala.jueces.panelistas]
    if sala.jueces.presidente:
        nombres.insert(0, f"{torneo.nombre(sala.jueces.presidente)} (presidente)")
    return ", ".join(nombres)


# ── Hojas ──────────────────────────────────────────────────────────────────


def _hoja_resumen(torneo: Torneo, datos: DatosExportacion) -> _Hoja:
    """Datos generales, finalistas, ganador y oradores premiados."""
    d = torneo.datos
    filas: list[tuple[Celda, ...]] = [
        ("Organizador", d.organizador),
        ("Torneo", d.nombre),
        ("Fecha", d.fecha),
        ("Rondas clasificatorias", d.rondas_clasificatorias),
        ("Equipos", len(torneo.equipos_reales())),
        ("Jueces", sum(j.activo for j in torneo.jueces)),
        ("Finalistas", _nombres(torneo, datos.finalistas)),
        ("Ganador", torneo.nombre(datos.ganador) if datos.ganador else ""),
    ]
    filas += [
        (
            "Orador premiado",
            f"{f.puesto}.º {torneo.nombre(f.orador)} ({torneo.nombre(f.equipo)})",
        )
        for f in datos.clasificacion_oradores
        if f.premiado
    ]
    return _Hoja("Resumen", ("Dato", "Valor"), filas, {})


def _hoja_equipos(torneo: Torneo) -> _Hoja:
    """Un equipo por fila, con sus oradores actuales."""
    filas: list[tuple[Celda, ...]] = [
        (
            e.id,
            e.nombre,
            *_dos([torneo.nombre(o) for o in e.oradores]),
            _si_no(e.swing),
            _si_no(e.activo),
            e.sorteo,
        )
        for e in torneo.equipos
    ]
    cabecera = ("Id", "Equipo", "Orador 1", "Orador 2", "Swing", "Activo", "N.º sorteo")
    return _Hoja("Equipos", cabecera, filas, {})


def _hoja_oradores(torneo: Torneo) -> _Hoja:
    """Un orador por fila, también los sustituidos (activo = No)."""
    filas: list[tuple[Celda, ...]] = [
        (o.id, o.nombre, o.equipo, torneo.nombre(o.equipo), _si_no(o.activo))
        for o in torneo.oradores
    ]
    return _Hoja("Oradores", ("Id", "Orador", "Id equipo", "Equipo", "Activo"), filas, {})


def _hoja_jueces(torneo: Torneo, notas: dict[str, NotaJuez]) -> _Hoja:
    """Un juez por fila, con su nota inicial, valoraciones y nota efectiva (§5.1)."""
    filas: list[tuple[Celda, ...]] = []
    for j in torneo.jueces:
        valoraciones = sum(v.juez == j.id for v in torneo.valoraciones)
        nota = notas[j.id].nota if j.id in notas else None
        filas.append((j.id, j.nombre, j.nota_inicial, valoraciones, nota, _si_no(j.activo)))
    cabecera = ("Id", "Juez", "Nota inicial", "N.º valoraciones", "Nota efectiva", "Activo")
    formatos = {"Nota inicial": FORMATO_NOTA, "Nota efectiva": FORMATO_NOTA}
    return _Hoja("Jueces", cabecera, filas, formatos)


def _hoja_actuaciones(torneo: Torneo, actuaciones: list[Actuacion]) -> _Hoja:
    """Una fila por equipo y ronda con resultado (o ausencia)."""
    cabecera = (
        "Ronda",
        "Sala",
        "Posición",
        "Id equipo",
        "Equipo",
        "Puesto",
        "Puntos de equipo",
        "Orador 1",
        "Puntos orador 1",
        "Orador 2",
        "Puntos orador 2",
        "Suma oradores",
        "Iron",
        "Ausente",
        "Oponentes",
        "Jueces",
    )
    filas = [_fila_actuacion(torneo, a) for a in actuaciones]
    return _Hoja("Actuaciones", cabecera, filas, {})


def _fila_actuacion(torneo: Torneo, a: Actuacion) -> tuple[Celda, ...]:
    """Fila de la hoja Actuaciones."""
    sala = _sala(torneo, a.ronda, a.sala)
    oradores: list[Celda] = []
    for par in _dos(list(a.oradores)):
        oradores += [torneo.nombre(par[0]), par[1]] if par else ["", None]
    return (
        _etiqueta(torneo, a.ronda),
        sala.nombre if sala else (a.sala or ""),
        a.posicion or "",
        a.equipo,
        torneo.nombre(a.equipo),
        a.puesto,
        a.puntos,
        *oradores,
        sum(a.discursos),
        _texto_iron(torneo, a),
        _si_no(a.ausente),
        _nombres(torneo, a.oponentes),
        _tribunal(torneo, sala),
    )


def _texto_iron(torneo: Torneo, a: Actuacion) -> str:
    """«Ana: 75 y 72» si el equipo hizo iron (§6.1); vacío si no.

    En «Puntos orador» va su mejor discurso (el del ranking) y en «Suma
    oradores» la suma de los dos (la del equipo, decisión M1).
    """
    if a.iron is None:
        return ""
    return f"{torneo.nombre(a.iron)}: {' y '.join(str(p) for p in a.discursos)}"


def _hoja_draws(torneo: Torneo) -> _Hoja:
    """Una fila por sala y ronda con draw, en orden de ronda y de sala (§4)."""
    filas: list[tuple[Celda, ...]] = []
    for ronda in torneo.rondas:
        for sala in sorted(ronda.salas, key=lambda s: s.orden):
            equipos = [torneo.nombre(sala.posiciones.get(p, "")) for p in POSICIONES]
            presidente = sala.jueces.presidente
            filas.append(
                (
                    ronda.etiqueta,
                    sala.nombre,
                    *equipos,
                    torneo.nombre(presidente) if presidente else "",
                    _nombres(torneo, sala.jueces.panelistas),
                )
            )
    cabecera = ("Ronda", "Sala", *POSICIONES, "Presidente", "Panelistas")
    return _Hoja("Draws", cabecera, filas, {})


def _hoja_clasificacion_equipos(
    torneo: Torneo, filas_eq: list[FilaEquipo], posiciones: dict[str, dict[str, int]]
) -> _Hoja:
    """La clasificación de equipos tal como la calculó el dominio (§7), con las
    veces que cada equipo hizo cada posición (§4.6)."""
    vacio = dict.fromkeys(POSICIONES, 0)
    filas: list[tuple[Celda, ...]] = [
        (
            f.puesto,
            torneo.nombre(f.equipo),
            f.puntos,
            f.media_orador,
            f.fuerza_oponentes,
            f.rondas,
            f.sorteo,
            f.criterio or "",
            f.desempate or "",
            *(posiciones.get(f.equipo, vacio)[p] for p in POSICIONES),
        )
        for f in filas_eq
    ]
    cabecera = (
        "Puesto",
        "Equipo",
        "Puntos",
        "Media orador",
        "Fuerza oponentes",
        "Rondas",
        "N.º sorteo",
        "Criterio de desempate",
        "Desempate",
        *(f"Veces {p}" for p in POSICIONES),
    )
    formatos = {"Media orador": FORMATO_MEDIA, "Fuerza oponentes": FORMATO_MEDIA}
    return _Hoja("Clasificación equipos", cabecera, filas, formatos)


def _hoja_clasificacion_oradores(torneo: Torneo, filas_or: list[FilaOrador]) -> _Hoja:
    """La clasificación de oradores tal como la calculó el dominio (§8)."""
    filas: list[tuple[Celda, ...]] = [
        (
            f.puesto,
            torneo.nombre(f.orador),
            torneo.nombre(f.equipo),
            f.media,
            f.rondas,
            _si_no(f.premiado),
        )
        for f in filas_or
    ]
    cabecera = ("Puesto", "Orador", "Equipo", "Media", "Rondas", "Premiado")
    return _Hoja("Clasificación oradores", cabecera, filas, {"Media": FORMATO_MEDIA})


def _hoja_oradores_swing(torneo: Torneo, filas_sw: list[tuple[str, dict[str, int]]]) -> _Hoja:
    """Puntos de los oradores de swings por ronda y su media (§8, decisión U7).

    No clasifican: es un registro. Una columna por clasificatoria.
    """
    claves = [r.clave for r in torneo.rondas_clasificatorias()]
    filas: list[tuple[Celda, ...]] = []
    for orador, puntos in filas_sw:
        valores = list(puntos.values())
        filas.append(
            (
                torneo.nombre(orador),
                torneo.nombre(torneo.orador(orador).equipo),
                *[puntos.get(c) for c in claves],
                len(valores),
                sum(valores) / len(valores),
            )
        )
    etiquetas = tuple(_etiqueta(torneo, c) for c in claves)
    cabecera = ("Orador", "Swing", *etiquetas, "Rondas", "Media")
    return _Hoja("Oradores swing", cabecera, filas, {"Media": FORMATO_MEDIA})


def _hoja_valoraciones(torneo: Torneo) -> _Hoja:
    """Una fila por valoración de juez (§5.1)."""
    filas: list[tuple[Celda, ...]] = [
        (v.id, _etiqueta(torneo, v.ronda), torneo.nombre(v.juez), v.nota, v.origen, v.registrada)
        for v in torneo.valoraciones
    ]
    cabecera = ("Id", "Ronda", "Juez", "Nota", "Origen", "Registrada")
    return _Hoja("Valoraciones", cabecera, filas, {"Nota": FORMATO_NOTA})


def _hoja_motivos(torneo: Torneo) -> _Hoja:
    """Una fila por motivo del registro interno, ronda a ronda (§4.9)."""
    filas: list[tuple[Celda, ...]] = [
        (ronda.etiqueta, m.tipo, m.texto, m.momento)
        for ronda in torneo.rondas
        for m in ronda.motivos
    ]
    return _Hoja("Motivos", ("Ronda", "Tipo", "Texto", "Momento"), filas, {})
