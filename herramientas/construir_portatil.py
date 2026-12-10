"""Construye la versión portátil del tabulador (decisión U9, arquitectura §7).

Una carpeta que se copia tal cual (p. ej. en un USB) a otro Windows y funciona
sin instalar nada y sin internet: lleva su propio Python (una copia del
instalado aquí, que es reubicable), las dependencias ya instaladas desde
`vendor/wheels` y el programa. No incluye torneos ni participantes reales.

Uso (desde la carpeta del programa): `construir-portatil.bat`, o
`.venv\\Scripts\\python -m herramientas.construir_portatil [destino]`.
Por defecto el destino es `dist/TabuladorBP`.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
"""Carpeta del programa (la del repositorio)."""

DESTINO_POR_DEFECTO = RAIZ / "dist" / "TabuladorBP"
MARCA = "portatil.txt"
"""Fichero que identifica una carpeta construida aquí: solo esas se pueden borrar al reconstruir."""

ARCHIVOS_PYTHON = (
    "python.exe",
    "pythonw.exe",
    "python3.dll",
    f"python{sys.version_info.major}{sys.version_info.minor}.dll",
    "vcruntime140.dll",
    "vcruntime140_1.dll",
    "LICENSE.txt",
)
"""Ficheros de la raíz de Python necesarios para ejecutar (el runtime de C va incluido)."""

SOBRAN_EN_LIB = {"site-packages", "test", "idlelib", "tkinter", "turtledemo", "ensurepip"}
"""Partes de la biblioteca estándar que el tabulador no usa (ahorran espacio)."""

SOBRAN_EN_DLLS = ("_tkinter", "tcl", "tk", "_test", "_ctypes_test")
"""Prefijos de DLLs de Python que el tabulador no usa (interfaz Tk y pruebas)."""

IGNORAR = shutil.ignore_patterns("__pycache__", "*.pyc")

registro = logging.getLogger("portatil")


class ErrorConstruccion(Exception):
    """No se puede construir la versión portátil; el mensaje dice por qué."""


def construir(destino: Path = DESTINO_POR_DEFECTO) -> Path:
    """Construye la carpeta portátil en `destino` y la comprueba. Devuelve `destino`.

    Si `destino` ya existe, solo se sustituye si es una construcción anterior
    (lleva el fichero `portatil.txt`); si no, ErrorConstruccion.
    """
    base = _python_base()
    _preparar_destino(destino)
    _copiar_python(base, destino / "python")
    _instalar_dependencias(destino / "python")
    _escribir_pth(destino / "python")
    _copiar_programa(destino)
    comprobar(destino)
    registro.info("Versión portátil lista en %s", destino)
    return destino


def _python_base() -> Path:
    """Carpeta del Python instalado del que sale el entorno actual."""
    base = Path(sys.base_prefix)
    if not (base / "python.exe").is_file() or not (base / "Lib" / "os.py").is_file():
        raise ErrorConstruccion(
            f"No encuentro una instalación completa de Python en {base}. Hace falta el "
            "Python de python.org (no el de la Microsoft Store)."
        )
    return base


def _preparar_destino(destino: Path) -> None:
    """Deja `destino` vacío; solo borra una construcción anterior (con `portatil.txt`)."""
    if destino.exists():
        if not (destino / MARCA).is_file():
            raise ErrorConstruccion(
                f"{destino} ya existe y no es una versión portátil: no la borro."
            )
        shutil.rmtree(destino)
    destino.mkdir(parents=True)


def _copiar_python(base: Path, destino: Path) -> None:
    """Copia el intérprete, sus DLLs y la biblioteca estándar (sin lo que sobra)."""
    destino.mkdir()
    for nombre in ARCHIVOS_PYTHON:
        if (base / nombre).is_file():
            shutil.copy2(base / nombre, destino / nombre)
    (destino / "DLLs").mkdir()
    for fichero in (base / "DLLs").iterdir():
        if fichero.is_file() and not fichero.name.startswith(SOBRAN_EN_DLLS):
            shutil.copy2(fichero, destino / "DLLs" / fichero.name)

    def ignorar_lib(carpeta: str, nombres: list[str]) -> set[str]:
        sobran = set(IGNORAR(carpeta, nombres))
        if Path(carpeta) == base / "Lib":
            sobran |= SOBRAN_EN_LIB & set(nombres)
        return sobran

    shutil.copytree(base / "Lib", destino / "Lib", ignore=ignorar_lib)
    (destino / "Lib" / "site-packages").mkdir()


def _instalar_dependencias(python: Path) -> None:
    """Instala las dependencias de ejecución desde `vendor/wheels`, sin internet."""
    orden = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--no-index",
        "--find-links",
        str(RAIZ / "vendor" / "wheels"),
        "--target",
        str(python / "Lib" / "site-packages"),
        "--no-compile",
        "--disable-pip-version-check",
        "-r",
        str(RAIZ / "requirements.txt"),
    ]
    hecho = subprocess.run(orden, capture_output=True, text=True, check=False)
    if hecho.returncode != 0:
        raise ErrorConstruccion(f"pip no pudo instalar las dependencias:\n{hecho.stderr}")
    # Los lanzadores .exe de pip (flask.exe…) no hacen falta y no funcionan fuera de aquí.
    shutil.rmtree(python / "Lib" / "site-packages" / "bin", ignore_errors=True)


def _escribir_pth(python: Path) -> None:
    """`pythonXY._pth`: rutas fijas, relativas a la carpeta `python`.

    Con este fichero Python ignora PYTHONPATH, PYTHONHOME y cualquier otro
    Python instalado en el ordenador: solo usa lo de la carpeta portátil. `..`
    es la carpeta del programa (donde está el paquete `tabulador`).
    """
    nombre = f"python{sys.version_info.major}{sys.version_info.minor}._pth"
    lineas = ["Lib", "DLLs", "Lib\\site-packages", ".."]
    (python / nombre).write_text("\n".join(lineas) + "\n", encoding="utf-8")


def _copiar_programa(destino: Path) -> None:
    """El paquete `tabulador`, la marca, la plantilla de participantes y los lanzadores."""
    shutil.copytree(RAIZ / "tabulador", destino / "tabulador", ignore=IGNORAR)
    shutil.copytree(RAIZ / "marca", destino / "marca", ignore=IGNORAR)
    plantilla = Path("participantes") / "_plantilla"
    shutil.copytree(RAIZ / plantilla, destino / plantilla, ignore=IGNORAR)
    for nombre in ("MANUAL.md", "crear-acceso-directo.bat"):
        shutil.copy2(RAIZ / nombre, destino / nombre)
    shutil.copy2(RAIZ / "herramientas" / "Tabulador-portatil.bat", destino / "Tabulador.bat")
    shutil.copy2(RAIZ / "herramientas" / "LEEME-portatil.txt", destino / "LEEME.txt")
    (destino / MARCA).write_text(
        f"Tabulador BP portátil, Python {sys.version.split()[0]}.\n", encoding="utf-8"
    )


def comprobar(destino: Path) -> None:
    """Arranca el Python portátil aislado y comprueba que el programa funciona.

    Sin variables de entorno de Python y desde otra carpeta: importa el
    programa y sus dependencias, comprueba que no usa nada de fuera de la
    carpeta y pide la página de inicio con el cliente de pruebas de Flask
    sobre una carpeta de torneos temporal. ErrorConstruccion si algo falla.
    """
    entorno = {k: v for k, v in os.environ.items() if not k.upper().startswith("PYTHON")}
    hecho = subprocess.run(
        [str(destino / "python" / "python.exe"), "-B", "-c", _PRUEBA],
        capture_output=True,
        text=True,
        env=entorno,
        cwd=str(destino.parent),
        check=False,
    )
    if hecho.returncode != 0 or "PORTATIL-OK" not in hecho.stdout:
        raise ErrorConstruccion(f"La versión portátil no arranca:\n{hecho.stdout}{hecho.stderr}")


_PRUEBA = """
import sys, tempfile
from pathlib import Path
carpeta = Path(sys.executable).resolve().parent.parent
fuera = [p for p in sys.path if p and not Path(p).resolve().is_relative_to(carpeta)]
assert not fuera, f"Rutas de fuera de la carpeta portátil: {fuera}"
import flask, waitress, openpyxl
from tabulador import config
from tabulador.servicio import Servicio
from tabulador.web.app import crear_app
assert config.RAIZ == carpeta, config.RAIZ
with tempfile.TemporaryDirectory() as tmp:
    app = crear_app(Servicio(Path(tmp) / "torneos", config.CARPETA_PARTICIPANTES))
    respuesta = app.test_client().get("/")
    assert respuesta.status_code == 200, respuesta.status_code
print("PORTATIL-OK")
"""


def main() -> int:
    """Construye en el destino indicado (o el de por defecto) e informa."""
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    destino = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DESTINO_POR_DEFECTO
    try:
        construir(destino)
    except ErrorConstruccion as error:
        registro.error("No se pudo construir la versión portátil: %s", error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
