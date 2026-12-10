"""Versión portátil (decisión U9): se construye, arranca aislada y no borra lo ajeno."""

from __future__ import annotations

import pytest

from herramientas import construir_portatil as portatil


def test_construye_una_carpeta_que_funciona_sola(tmp_path):
    """La carpeta lleva Python, dependencias y programa; `comprobar` la arranca sin
    variables de entorno de Python y pide la página de inicio."""
    destino = portatil.construir(tmp_path / "Tabulador portátil")
    for parte in (
        "Tabulador.bat",
        "LEEME.txt",
        "MANUAL.md",
        "crear-acceso-directo.bat",
        "python/pythonw.exe",
        "python/Lib/site-packages/flask",
        "tabulador/__main__.py",
        "participantes/_plantilla/equipos.csv",
        "marca/icono.ico",
    ):
        assert (destino / parte).exists(), parte
    assert not (destino / "torneos").exists()
    assert not list(destino.rglob("__pycache__/*.pyc"))
    # Reconstruir encima de una construcción anterior está permitido.
    portatil.construir(destino)


def test_no_borra_una_carpeta_que_no_es_portatil(tmp_path):
    ajena = tmp_path / "ajena"
    ajena.mkdir()
    (ajena / "importante.txt").write_text("no tocar", encoding="utf-8")
    with pytest.raises(portatil.ErrorConstruccion, match="no la borro"):
        portatil.construir(ajena)
    assert (ajena / "importante.txt").read_text(encoding="utf-8") == "no tocar"
