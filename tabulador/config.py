"""Rutas, puerto y constantes del programa (arquitectura §2, §7). Nada más."""

from __future__ import annotations

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
"""Carpeta del programa (C:\\tabulador)."""

CARPETA_TORNEOS = RAIZ / "torneos"
CARPETA_PARTICIPANTES = RAIZ / "participantes"
CARPETA_MARCA = RAIZ / "marca"
CARPETA_REGISTRO = RAIZ / "registro"
FICHERO_REGISTRO = CARPETA_REGISTRO / "tabulador.log"
LOGO = CARPETA_MARCA / "logo.png"

HOST = "127.0.0.1"
PUERTO_INICIAL = 8765
PUERTOS_A_PROBAR = 10
"""Si 8765 está ocupado por otro programa se prueban los siguientes (arquitectura §7)."""

IDENTIDAD_SALUD = "tabulador-bp"
"""Lo que responde `/salud`, para reconocer una instancia ya abierta (arquitectura §5)."""
