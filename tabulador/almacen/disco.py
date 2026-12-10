"""Guardado atómico, copias por acción, carga y recuperación (§10, arquitectura §5).

Estructura de un torneo: `<raiz>/<id>/torneo.json`, `copias/`, `exportes/`.
El id del torneo es el nombre de su carpeta (p. ej. `2026-11-20-i-torneo-interno`).

Copias: `copias/AAAAMMDD-HHMMSS-mmm[-N]_<slug>.json`. Si ya hay una copia en el
mismo milisegundo, el sello lleva `-2`, `-3`…, así el orden entre copias
simultáneas es el de creación. La descripción legible (con tildes y
mayúsculas) se anota en `copias/descripciones.jsonl`, una línea por copia;
si esa anotación se pierde, se reconstruye a partir del nombre del fichero.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import time
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from tabulador.almacen.formato import ErrorFormato, dict_a_torneo, torneo_a_dict
from tabulador.dominio.modelo import Torneo

FICHERO_TORNEO = "torneo.json"
CARPETA_COPIAS = "copias"
CARPETA_EXPORTES = "exportes"
CARPETA_ILEGIBLES = "ilegibles"
FICHERO_DESCRIPCIONES = "descripciones.jsonl"

_FORMATO_SELLO = "%Y%m%d-%H%M%S"
_LARGO_MAXIMO_SLUG = 60  # Nombres de fichero cortos: Windows limita la ruta completa
_PATRON_COPIA = re.compile(r"^(\d{8}-\d{6})-(\d{3})(?:-(\d+))?_([a-z0-9-]*)\.json$")
_INTENTOS_REEMPLAZO = 10  # Windows: un antivirus o el indexador pueden tener el fichero abierto
_ESPERA_REEMPLAZO = 0.1  # segundos entre intentos

_log = logging.getLogger(__name__)


class ErrorTorneoIlegible(Exception):
    """`torneo.json` no existe, no se puede leer o no valida (§10)."""


@dataclass(frozen=True)
class InfoTorneo:
    """Lo que la pantalla de inicio enseña de cada torneo (§11)."""

    id: str
    nombre: str
    fecha: str
    modificado: str  # ISO; "" si el fichero es ilegible
    legible: bool


@dataclass(frozen=True)
class Copia:
    """Una copia de `copias/` (§10). `nombre` es el nombre del fichero."""

    nombre: str
    momento: datetime
    descripcion: str


# ── Nombres ────────────────────────────────────────────────────────────────


def slug(texto: str) -> str:
    """Texto en minúsculas, sin tildes, con guiones: «Ronda 1 · Sala 2» → «ronda-1-sala-2»."""
    descompuesto = unicodedata.normalize("NFKD", texto)
    sin_tildes = "".join(c for c in descompuesto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", sin_tildes.lower()).strip("-")


def crear_carpeta_torneo(raiz: Path, fecha: str, nombre: str) -> str:
    """Crea `<raiz>/<fecha>-<slug(nombre)>` (con sufijo -2, -3… si existe) y sus
    subcarpetas. Devuelve el id (nombre de la carpeta)."""
    base = slug(f"{fecha} {nombre}") or "torneo"
    tid, numero = base, 2
    while (raiz / tid).exists():
        tid = f"{base}-{numero}"
        numero += 1
    carpeta = raiz / tid
    carpeta.mkdir(parents=True)
    (carpeta / CARPETA_COPIAS).mkdir()
    (carpeta / CARPETA_EXPORTES).mkdir()
    return tid


# ── Lectura ────────────────────────────────────────────────────────────────


def _leer_torneo(ruta: Path, que: str) -> Torneo:
    """Lee y valida un fichero de torneo; `que` lo nombra en el mensaje de error."""
    try:
        texto = ruta.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        raise ErrorTorneoIlegible(f"No se encuentra {que}.") from error
    except (OSError, UnicodeDecodeError) as error:
        raise ErrorTorneoIlegible(f"No se puede leer {que}: {error}") from error
    try:
        datos = json.loads(texto)
    except json.JSONDecodeError as error:
        raise ErrorTorneoIlegible(
            f"{que.capitalize()} está dañado (no es un JSON válido, línea {error.lineno})."
        ) from error
    try:
        return dict_a_torneo(datos)
    except ErrorFormato as error:
        raise ErrorTorneoIlegible(f"{que.capitalize()} no es válido: {error}") from error


def cargar(carpeta: Path) -> Torneo:
    """Lee y valida `torneo.json`. ErrorTorneoIlegible con mensaje en español si falla (§10)."""
    return _leer_torneo(carpeta / FICHERO_TORNEO, "el fichero del torneo (torneo.json)")


def listar_torneos(raiz: Path) -> list[InfoTorneo]:
    """Torneos de la raíz, el modificado más recientemente primero (§11).

    Un torneo con `torneo.json` ilegible aparece con `legible=False`.
    El orden lo da la fecha de modificación del fichero, que existe aunque
    el contenido esté dañado.
    """
    ficheros = [c / FICHERO_TORNEO for c in raiz.iterdir() if (c / FICHERO_TORNEO).is_file()]
    ficheros.sort(key=lambda f: f.stat().st_mtime, reverse=True)
    return [_info_torneo(f.parent) for f in ficheros]


def _info_torneo(carpeta: Path) -> InfoTorneo:
    """Ficha de un torneo para la pantalla de inicio (§11)."""
    try:
        datos = cargar(carpeta).datos
    except ErrorTorneoIlegible:
        return InfoTorneo(carpeta.name, carpeta.name, "", "", legible=False)
    return InfoTorneo(carpeta.name, datos.nombre, datos.fecha, datos.modificado, legible=True)


# ── Guardado ───────────────────────────────────────────────────────────────


def guardar(carpeta: Path, torneo: Torneo, descripcion: str, momento: datetime) -> Copia:
    """Guarda `torneo.json` de forma atómica y hace la copia de la acción (§10).

    Atómico: escribe `torneo.json.tmp`, flush + fsync y `os.replace`.
    Copia: `copias/AAAAMMDD-HHMMSS-mmm_<slug(descripcion)>.json` (sin pisar
    otra si coincide el milisegundo). La descripción legible se guarda también
    dentro de la copia o en el nombre, de forma que `listar_copias` la
    recupere con tildes y mayúsculas. No modifica `torneo.datos.modificado`
    (eso lo hace el servicio antes de llamar).
    Orden: primero `torneo.json` (atómico), después la copia. Si falla la
    copia, se registra en el log y no se lanza nada: el dato ya está a salvo
    (se devuelve igualmente la `Copia`, pero su fichero no existirá).
    """
    contenido = (json.dumps(torneo_a_dict(torneo), ensure_ascii=False, indent=2) + "\n").encode(
        "utf-8"
    )
    _escribir_atomico(carpeta / FICHERO_TORNEO, contenido)
    return _hacer_copia(carpeta, contenido, descripcion, momento)


def _escribir_atomico(destino: Path, contenido: bytes) -> None:
    """Escribe en `<destino>.tmp`, lo fuerza a disco y lo pone en su sitio (arquitectura §5).

    Si algo falla, `destino` queda como estaba y el temporal se borra.
    """
    temporal = destino.with_name(destino.name + ".tmp")
    try:
        with temporal.open("wb") as fichero:
            fichero.write(contenido)
            fichero.flush()
            os.fsync(fichero.fileno())
        _reemplazar(temporal, destino)
    except BaseException:
        temporal.unlink(missing_ok=True)
        raise


def _reemplazar(origen: Path, destino: Path) -> None:
    """`os.replace` con reintentos ante PermissionError (arquitectura §5).

    En Windows otro proceso (antivirus, indexador) puede tener `destino`
    abierto un instante; se reintenta unas veces antes de rendirse.
    """
    for intento in range(1, _INTENTOS_REEMPLAZO + 1):
        try:
            os.replace(origen, destino)
            return
        except PermissionError:
            if intento == _INTENTOS_REEMPLAZO:
                raise
            _log.info("%s ocupado; se reintenta (%s)", destino, intento)
            time.sleep(_ESPERA_REEMPLAZO)


def _hacer_copia(carpeta: Path, contenido: bytes, descripcion: str, momento: datetime) -> Copia:
    """Escribe `contenido` como copia nueva y anota su descripción; nunca lanza (§10)."""
    copias = carpeta / CARPETA_COPIAS
    nombre = ""
    try:
        copias.mkdir(exist_ok=True)
        nombre = _nombre_libre(copias, descripcion, momento)
        with (copias / nombre).open("xb") as fichero:
            fichero.write(contenido)
        _anotar_descripcion(copias, nombre, descripcion)
    except OSError:
        _log.warning("No se pudo hacer la copia «%s» en %s", descripcion, copias, exc_info=True)
    return Copia(nombre, _al_milisegundo(momento), descripcion)


def _al_milisegundo(momento: datetime) -> datetime:
    """El momento con la precisión del nombre de la copia (como lo lee `listar_copias`)."""
    return momento.replace(microsecond=momento.microsecond // 1000 * 1000)


def _nombre_libre(copias: Path, descripcion: str, momento: datetime) -> str:
    """Nombre de copia que no coincide en sello con ninguna existente (arquitectura §5)."""
    sello = f"{momento.strftime(_FORMATO_SELLO)}-{momento.microsecond // 1000:03d}"
    corto = slug(descripcion)[:_LARGO_MAXIMO_SLUG].strip("-") or "copia"
    usados = {f.name.split("_", 1)[0] for f in copias.glob(f"{sello}*_*.json")}
    candidato, numero = sello, 2
    while candidato in usados:
        candidato = f"{sello}-{numero}"
        numero += 1
    return f"{candidato}_{corto}.json"


def _anotar_descripcion(copias: Path, nombre: str, descripcion: str) -> None:
    """Añade una línea `{"copia", "descripcion"}` al índice de descripciones."""
    linea = json.dumps({"copia": nombre, "descripcion": descripcion}, ensure_ascii=False)
    with (copias / FICHERO_DESCRIPCIONES).open("a", encoding="utf-8") as fichero:
        fichero.write(linea + "\n")


def copiar_actual(carpeta: Path, descripcion: str, momento: datetime) -> Copia | None:
    """Copia los bytes de `torneo.json` tal cual a `copias/` sin leerlos ni validarlos
    (para «antes de restaurar», aunque el fichero esté dañado). None si no existe."""
    origen = carpeta / FICHERO_TORNEO
    if not origen.is_file():
        return None
    copias = carpeta / CARPETA_COPIAS
    copias.mkdir(exist_ok=True)
    nombre = _nombre_libre(copias, descripcion, momento)
    shutil.copyfile(origen, copias / nombre)
    try:
        _anotar_descripcion(copias, nombre, descripcion)
    except OSError:
        _log.warning("No se pudo anotar la descripción de %s", nombre, exc_info=True)
    return Copia(nombre, _al_milisegundo(momento), descripcion)


# ── Copias y recuperación ──────────────────────────────────────────────────


def listar_copias(carpeta: Path) -> list[Copia]:
    """Copias del torneo, la más reciente primero (§10)."""
    copias = carpeta / CARPETA_COPIAS
    if not copias.is_dir():
        return []
    descripciones = _leer_descripciones(copias)
    encontradas: list[tuple[datetime, int, Copia]] = []
    for fichero in copias.iterdir():
        coincidencia = _PATRON_COPIA.match(fichero.name)
        if coincidencia is None or not fichero.is_file():
            continue
        segundos, milis, numero, corto = coincidencia.groups()
        momento = datetime.strptime(segundos, _FORMATO_SELLO).replace(microsecond=int(milis) * 1000)
        descripcion = descripciones.get(fichero.name) or corto.replace("-", " ").capitalize()
        encontradas.append((momento, int(numero or 1), Copia(fichero.name, momento, descripcion)))
    encontradas.sort(key=lambda t: (t[0], t[1]), reverse=True)
    return [copia for _, _, copia in encontradas]


def _leer_descripciones(copias: Path) -> dict[str, str]:
    """Nombre de copia → descripción legible, saltando líneas dañadas del índice."""
    try:
        lineas = (copias / FICHERO_DESCRIPCIONES).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return {}
    descripciones: dict[str, str] = {}
    for linea in lineas:
        try:
            registro = json.loads(linea)
            descripciones[str(registro["copia"])] = str(registro["descripcion"])
        except (json.JSONDecodeError, KeyError, TypeError):
            continue
    return descripciones


def cargar_copia(carpeta: Path, nombre: str) -> Torneo:
    """Lee una copia concreta. ErrorTorneoIlegible si no existe o no vale
    (también si `nombre` intenta salir de `copias/`)."""
    if _PATRON_COPIA.match(nombre) is None:
        raise ErrorTorneoIlegible(f"«{nombre}» no es el nombre de una copia.")
    return _leer_torneo(carpeta / CARPETA_COPIAS / nombre, f"la copia {nombre}")


def copia_valida_mas_reciente(carpeta: Path) -> Copia | None:
    """La copia más reciente que se puede leer y valida, o None (§10)."""
    for copia in listar_copias(carpeta):
        try:
            cargar_copia(carpeta, copia.nombre)
        except ErrorTorneoIlegible:
            _log.info("La copia %s no vale; se prueba la anterior", copia.nombre)
            continue
        return copia
    return None


def apartar_ilegible(carpeta: Path, momento: datetime) -> Path | None:
    """Mueve un `torneo.json` ilegible a `<carpeta>/ilegibles/torneo-AAAAMMDD-HHMMSS.json`
    para no perderlo al recuperar desde una copia (decisión C14). Devuelve la ruta,
    o None si no había."""
    origen = carpeta / FICHERO_TORNEO
    if not origen.is_file():
        return None
    destino_carpeta = carpeta / CARPETA_ILEGIBLES
    destino_carpeta.mkdir(exist_ok=True)
    base = f"torneo-{momento.strftime(_FORMATO_SELLO)}"
    destino, numero = destino_carpeta / f"{base}.json", 2
    while destino.exists():
        destino = destino_carpeta / f"{base}-{numero}.json"
        numero += 1
    origen.replace(destino)
    _log.warning("torneo.json ilegible apartado a %s", destino)
    return destino
