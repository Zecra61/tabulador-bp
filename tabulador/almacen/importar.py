"""Importación de participantes desde CSV y desde texto pegado de Excel (§3.1)."""

from __future__ import annotations

import csv
import io
from collections.abc import Collection, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from tabulador.dominio.modelo import ErrorDominio
from tabulador.dominio.torneo import AltaEquipo, AltaJuez, clave_de_nombre

FICHERO_EQUIPOS = "equipos.csv"
FICHERO_JUECES = "jueces.csv"

_SEPARADORES = ("\t", ";", ",")  # Por prioridad: pegado de Excel, CSV español, CSV inglés


class ErrorImportacion(ErrorDominio):
    """CSV o texto que no se puede interpretar. Mensaje en español."""


@dataclass(frozen=True)
class VistaPreviaEquipos:
    """Resultado de analizar equipos antes de confirmar (§3.1).

    `filas`: las que se importarían. `problemas`: avisos legibles (fila
    incompleta, duplicado dentro del texto o con un equipo ya existente);
    las filas con problema no están en `filas`.
    """

    filas: list[AltaEquipo] = field(default_factory=list)
    problemas: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class VistaPreviaJueces:
    """Como `VistaPreviaEquipos`, para jueces (nota vacía o 0–10)."""

    filas: list[AltaJuez] = field(default_factory=list)
    problemas: list[str] = field(default_factory=list)


# ── Ficheros ───────────────────────────────────────────────────────────────


def listar_conjuntos(raiz: Path) -> list[str]:
    """Subcarpetas de `participantes/` con `equipos.csv`, sin las que empiezan por «_» (§3.1)."""
    return sorted(
        c.name
        for c in raiz.iterdir()
        if not c.name.startswith(("_", ".")) and (c / FICHERO_EQUIPOS).is_file()
    )


def leer_texto(ruta: Path) -> str:
    """Lee un CSV en UTF-8 (con o sin BOM) y, si falla, en Windows-1252 (§3.1)."""
    try:
        contenido = ruta.read_bytes()
    except OSError as error:
        raise ErrorImportacion(f"No se puede leer el fichero {ruta.name}: {error}") from error
    try:
        return contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        # Excel en español guarda los CSV en Windows-1252.
        return contenido.decode("cp1252", errors="replace")


def leer_conjunto(raiz: Path, conjunto: str) -> tuple[VistaPreviaEquipos, VistaPreviaJueces]:
    """Lee `participantes/<conjunto>/equipos.csv` y `jueces.csv` (este, opcional) (§3.1)."""
    carpeta = raiz / conjunto
    if carpeta.resolve().parent != raiz.resolve() or not carpeta.is_dir():
        raise ErrorImportacion(f"No existe el conjunto de participantes «{conjunto}».")
    if not (carpeta / FICHERO_EQUIPOS).is_file():
        raise ErrorImportacion(f"El conjunto «{conjunto}» no tiene el fichero {FICHERO_EQUIPOS}.")
    equipos = analizar_equipos(leer_texto(carpeta / FICHERO_EQUIPOS))
    ruta_jueces = carpeta / FICHERO_JUECES
    jueces = analizar_jueces(leer_texto(ruta_jueces)) if ruta_jueces.is_file() else None
    return equipos, jueces or VistaPreviaJueces()


# ── Análisis ───────────────────────────────────────────────────────────────


def analizar_equipos(texto: str, existentes: Collection[str] = ()) -> VistaPreviaEquipos:
    """Interpreta `equipo;orador_1;orador_2` (§3.1).

    Separador detectado solo: tabulador (pegado de Excel), `;` o `,`. Con o sin
    cabecera (se reconoce si la primera fila dice «equipo»). Ignora filas
    vacías. Duplicados por nombre sin distinguir mayúsculas ni espacios.
    """
    vista = VistaPreviaEquipos()
    vistos = _Nombres(existentes, "equipo")
    for numero, campos in _filas(texto, "equipo"):
        (nombre, orador_1, orador_2), sobrantes = _columnas(campos, 3)
        if sobrantes:
            vista.problemas.append(f"Fila {numero}: tiene más de tres columnas.")
        elif not (nombre and orador_1 and orador_2):
            vista.problemas.append(
                f"Fila {numero}: incompleta (hacen falta el equipo y sus dos oradores)."
            )
        elif problema := vistos.registrar(nombre, numero):
            vista.problemas.append(problema)
        else:
            vista.filas.append(AltaEquipo(nombre, orador_1, orador_2))
    return vista


def analizar_jueces(texto: str, existentes: Collection[str] = ()) -> VistaPreviaJueces:
    """Interpreta `juez;nota_inicial` (nota opcional, 0–10, admite coma decimal) (§3.1)."""
    vista = VistaPreviaJueces()
    vistos = _Nombres(existentes, "juez")
    for numero, campos in _filas(texto, "juez"):
        (nombre, texto_nota), sobrantes = _columnas(campos, 2)
        valida, nota = _leer_nota(texto_nota)
        if sobrantes:
            vista.problemas.append(f"Fila {numero}: tiene más de dos columnas.")
        elif not nombre:
            vista.problemas.append(f"Fila {numero}: falta el nombre del juez.")
        elif not valida:
            vista.problemas.append(
                f"Fila {numero}: la nota de «{nombre}» («{texto_nota}») "
                "debe ser un número de 0 a 10."
            )
        elif problema := vistos.registrar(nombre, numero):
            vista.problemas.append(problema)
        else:
            vista.filas.append(AltaJuez(nombre, nota))
    return vista


def _leer_nota(texto: str) -> tuple[bool, float | None]:
    """(¿válida?, nota): vacía → (True, None); «8,5» u «8.5» → (True, 8.5) (§3.1, §5.1)."""
    if not texto:
        return True, None
    try:
        nota = float(texto.replace(",", "."))
    except ValueError:
        return False, None
    if not 0 <= nota <= 10:  # También descarta «nan»
        return False, None
    return True, nota


def _columnas(campos: list[str], esperadas: int) -> tuple[list[str], bool]:
    """Las `esperadas` primeras columnas (rellenas con "") y si sobra alguna con texto.

    Las columnas vacías de más se toleran: Excel las añade al copiar o guardar.
    """
    relleno = campos + [""] * (esperadas - len(campos))
    return relleno[:esperadas], any(relleno[esperadas:])


def _filas(texto: str, cabecera: str) -> Iterator[tuple[int, list[str]]]:
    """(número de fila, campos limpios) de cada fila no vacía, sin la cabecera.

    El número es el de la línea en el texto (contando cabecera y vacías), para
    que la persona usuaria la encuentre en su hoja.
    """
    texto = texto.lstrip("﻿")
    lector = csv.reader(io.StringIO(texto), delimiter=_detectar_separador(texto))
    primera = True
    for campos in lector:
        limpios = [_limpiar(c) for c in campos]
        if not any(limpios):
            continue
        if primera and limpios[0].casefold() == cabecera:
            primera = False
            continue
        primera = False
        yield lector.line_num, limpios


def _detectar_separador(texto: str) -> str:
    """Separador según la primera línea no vacía: tabulador, `;` o `,` (§3.1)."""
    primera = next((linea for linea in texto.splitlines() if linea.strip()), "")
    return next((s for s in _SEPARADORES if s in primera), ";")


def _limpiar(campo: str) -> str:
    """Quita espacios sobrantes (también los repetidos por dentro)."""
    return " ".join(campo.split())


class _Nombres:
    """Nombres ya vistos, para detectar duplicados con `dominio.torneo.clave_de_nombre`."""

    def __init__(self, existentes: Collection[str], que: str) -> None:
        self._existentes = {clave_de_nombre(n) for n in existentes}
        self._en_texto: dict[str, int] = {}
        self._que = que

    def registrar(self, nombre: str, numero: int) -> str | None:
        """Anota `nombre`; devuelve el problema si está repetido, o None."""
        clave = clave_de_nombre(nombre)
        if clave in self._existentes:
            return f"Fila {numero}: ya existe un {self._que} llamado «{nombre}»."
        if clave in self._en_texto:
            anterior = self._en_texto[clave]
            return f"Fila {numero}: «{nombre}» está repetido (ya aparece en la fila {anterior})."
        self._en_texto[clave] = numero
        return None
