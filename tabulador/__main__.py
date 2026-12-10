"""Arranque: instancia única, puerto, servidor local y navegador (arquitectura §5, §7).

`python -m tabulador` (o `pythonw`, desde `Tabulador.bat`):
1. Si ya hay un tabulador abierto, solo abre una pestaña con él y termina.
2. Si no, arranca `waitress` en 127.0.0.1 (8765 o el siguiente libre) y abre
   el navegador. El botón «Cerrar el tabulador» lo apaga.
"""

from __future__ import annotations

import logging
import os
import socket
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from logging.handlers import RotatingFileHandler
from typing import IO

import waitress

from tabulador import config
from tabulador.servicio import Servicio
from tabulador.web.app import crear_app

registro = logging.getLogger("tabulador")


def configurar_registro() -> None:
    """Registro en `registro/tabulador.log` (errores y arranques)."""
    config.CARPETA_REGISTRO.mkdir(exist_ok=True)
    manejador = RotatingFileHandler(
        config.FICHERO_REGISTRO, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    manejador.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[manejador])


def _puertos() -> range:
    return range(config.PUERTO_INICIAL, config.PUERTO_INICIAL + config.PUERTOS_A_PROBAR)


def instancia_abierta() -> int | None:
    """Puerto de un tabulador ya abierto, preguntando a `/salud`, o None."""
    for puerto in _puertos():
        url = f"http://{config.HOST}:{puerto}/salud"
        try:
            with urllib.request.urlopen(url, timeout=0.5) as respuesta:
                if respuesta.read().decode("utf-8").strip() == config.IDENTIDAD_SALUD:
                    return puerto
        except (urllib.error.URLError, OSError, ValueError):
            continue
    return None


def puerto_libre() -> int:
    """Primer puerto libre de la lista. RuntimeError si están todos ocupados."""
    for puerto in _puertos():
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as prueba:
            try:
                prueba.bind((config.HOST, puerto))
            except OSError:
                continue
            return puerto
    raise RuntimeError("No hay ningún puerto libre entre 8765 y 8774.")


def tomar_cerrojo_de_instancia() -> IO[str] | None:
    """Cerrojo de fichero del sistema operativo: solo un proceso lo consigue.

    Cubre los dos clics rápidos: el segundo proceso no llega a tiempo de ver
    `/salud` del primero, pero sí ve el cerrojo tomado. El sistema lo suelta
    solo cuando el proceso termina, aunque sea por un apagón.
    """
    fichero = (config.CARPETA_REGISTRO / "tabulador.lock").open("a+", encoding="utf-8")
    try:
        if os.name == "nt":
            import msvcrt  # Solo existe en Windows: se importa aquí dentro

            fichero.seek(0)
            msvcrt.locking(fichero.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl  # Solo existe fuera de Windows

            fcntl.flock(fichero, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fichero.close()
        return None
    return fichero


def esperar_otra_instancia(segundos: float = 15) -> int | None:
    """Espera a que el otro proceso (que tiene el cerrojo) responda en `/salud`."""
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        puerto = instancia_abierta()
        if puerto is not None:
            return puerto
        time.sleep(0.3)
    return None


def abrir_navegador(puerto: int) -> None:
    """Abre la pantalla de inicio en el navegador predeterminado."""
    webbrowser.open(f"http://{config.HOST}:{puerto}/")


def main() -> None:
    """Punto de entrada. Si el arranque falla, queda en `registro/tabulador.log`
    (con `pythonw` no hay consola donde verlo)."""
    configurar_registro()
    try:
        _arrancar()
    except Exception:
        registro.exception("El tabulador no ha podido arrancar.")
        raise


def _arrancar() -> None:
    """Instancia única, puerto libre, servidor y navegador (arquitectura §5, §7)."""
    cerrojo_instancia = tomar_cerrojo_de_instancia()
    if cerrojo_instancia is None:
        abierta = esperar_otra_instancia()
        if abierta is not None:
            registro.info(
                "Ya había un tabulador en el puerto %s: solo se abre la pestaña.", abierta
            )
            abrir_navegador(abierta)
        else:
            registro.error("Hay otro tabulador arrancando pero no responde.")
        return

    puerto = puerto_libre()
    servicio = Servicio(config.CARPETA_TORNEOS, config.CARPETA_PARTICIPANTES)

    def apagar() -> None:
        # Se espera al cerrojo para no cortar una escritura a medias; el guardado
        # es atómico, pero así ni siquiera queda un .tmp. El retraso deja que
        # la página de despedida llegue al navegador.
        def salir() -> None:
            with servicio.cerrojo():
                registro.info("Tabulador cerrado desde la interfaz.")
                logging.shutdown()
                os._exit(0)

        threading.Timer(0.5, salir).start()

    app = crear_app(servicio, al_cerrar=apagar)
    servidor = waitress.create_server(app, host=config.HOST, port=puerto, threads=4)
    registro.info("Tabulador arrancado en http://%s:%s/", config.HOST, puerto)
    threading.Timer(0.3, abrir_navegador, args=(puerto,)).start()
    servidor.run()


if __name__ == "__main__":
    main()
