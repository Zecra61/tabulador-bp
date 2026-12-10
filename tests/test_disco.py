"""Guardado atómico, copias, carga y recuperación (§10, arquitectura §5)."""

import json
import os
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from tabulador.almacen import disco
from tabulador.almacen.disco import ErrorTorneoIlegible
from tabulador.almacen.formato import torneo_a_dict
from tabulador.dominio.modelo import FORMATO_ACTUAL
from tests.fabrica import jugar_ronda, torneo_base

MOMENTO = datetime(2026, 11, 20, 16, 5, 12, 34_567)


@pytest.fixture
def carpeta(tmp_path: Path) -> Path:
    tid = disco.crear_carpeta_torneo(tmp_path, "2026-11-20", "I Torneo Interno")
    return tmp_path / tid


def test_slug_quita_tildes_y_signos():
    assert disco.slug("Ronda 1 · Sala 2") == "ronda-1-sala-2"
    assert disco.slug("  Ñandú: Pérez  ") == "nandu-perez"
    assert disco.slug("···") == ""


def test_crear_carpeta_con_subcarpetas_y_sufijo(tmp_path):
    primero = disco.crear_carpeta_torneo(tmp_path, "2026-11-20", "I Torneo Interno")
    segundo = disco.crear_carpeta_torneo(tmp_path, "2026-11-20", "I Torneo Interno")
    assert primero == "2026-11-20-i-torneo-interno"
    assert segundo == "2026-11-20-i-torneo-interno-2"
    assert (tmp_path / primero / "copias").is_dir()
    assert (tmp_path / primero / "exportes").is_dir()


def test_guardar_y_cargar_ida_y_vuelta(carpeta):
    torneo = torneo_base()
    jugar_ronda(torneo, "1", [["E01", "E02", "E03", "E04"], ["E05", "E06", "E07", "E08"]])
    disco.guardar(carpeta, torneo, "Resultados", MOMENTO)
    assert torneo_a_dict(disco.cargar(carpeta)) == torneo_a_dict(torneo)


def test_json_legible_utf8_indentado(carpeta):
    torneo = torneo_base()
    torneo.datos.nombre = "Torneo Ñandú"
    disco.guardar(carpeta, torneo, "Creado", MOMENTO)
    texto = (carpeta / "torneo.json").read_text(encoding="utf-8")
    assert "Ñandú" in texto
    assert texto.startswith(f'{{\n  "formato": {FORMATO_ACTUAL},')
    assert not (carpeta / "torneo.json.tmp").exists()


@pytest.mark.parametrize("fallo", ["fsync", "replace"])
def test_guardado_atomico_si_se_interrumpe(carpeta, monkeypatch, fallo):
    """Arquitectura §5: una interrupción deja el fichero anterior, válido."""
    anterior = torneo_base()
    disco.guardar(carpeta, anterior, "Torneo creado", MOMENTO)
    nuevo = torneo_base()
    nuevo.datos.nombre = "Cambiado"

    def apagon(*_args):
        raise OSError("apagón")

    monkeypatch.setattr(os, fallo, apagon)
    with pytest.raises(OSError, match="apagón"):
        disco.guardar(carpeta, nuevo, "Cambio", MOMENTO + timedelta(seconds=1))
    monkeypatch.undo()
    assert disco.cargar(carpeta).datos.nombre == "Torneo de prueba"
    assert not (carpeta / "torneo.json.tmp").exists()
    assert len(disco.listar_copias(carpeta)) == 1


def test_copia_por_accion_con_nombre_y_descripcion(carpeta):
    copia = disco.guardar(carpeta, torneo_base(), "Resultados · Ronda 1 · Sala 2", MOMENTO)
    assert copia.nombre == "20261120-160512-034_resultados-ronda-1-sala-2.json"
    assert (carpeta / "copias" / copia.nombre).is_file()
    [listada] = disco.listar_copias(carpeta)
    assert listada == disco.Copia(
        copia.nombre, datetime(2026, 11, 20, 16, 5, 12, 34_000), "Resultados · Ronda 1 · Sala 2"
    )


def test_copias_mismo_milisegundo_no_se_pisan_y_se_ordenan(carpeta):
    for descripcion in ("Primera", "Segunda", "Primera"):
        disco.guardar(carpeta, torneo_base(), descripcion, MOMENTO)
    disco.guardar(carpeta, torneo_base(), "Antigua", MOMENTO - timedelta(minutes=1))
    copias = disco.listar_copias(carpeta)
    assert [c.descripcion for c in copias] == ["Primera", "Segunda", "Primera", "Antigua"]
    assert copias[0].nombre == "20261120-160512-034-3_primera.json"
    assert len({c.nombre for c in copias}) == 4


def test_descripcion_sin_indice_se_reconstruye_del_nombre(carpeta):
    disco.guardar(carpeta, torneo_base(), "Draw generado · Ronda 1", MOMENTO)
    (carpeta / "copias" / disco.FICHERO_DESCRIPCIONES).unlink()
    [copia] = disco.listar_copias(carpeta)
    assert copia.descripcion == "Draw generado ronda 1"


def test_si_falla_la_copia_no_se_lanza(carpeta, monkeypatch, caplog):
    def sin_sitio(*_args, **_kwargs):
        raise OSError("disco lleno")

    monkeypatch.setattr(disco, "_nombre_libre", sin_sitio)
    disco.guardar(carpeta, torneo_base(), "Algo", MOMENTO)
    assert disco.cargar(carpeta).datos.nombre == "Torneo de prueba"
    assert "No se pudo hacer la copia" in caplog.text


def test_cargar_errores_en_espanol(carpeta):
    with pytest.raises(ErrorTorneoIlegible, match="No se encuentra"):
        disco.cargar(carpeta)
    (carpeta / "torneo.json").write_text('{"formato": 1, "torn', encoding="utf-8")
    with pytest.raises(ErrorTorneoIlegible, match="dañado"):
        disco.cargar(carpeta)
    (carpeta / "torneo.json").write_text('{"formato": 1}', encoding="utf-8")
    with pytest.raises(ErrorTorneoIlegible, match="no es válido"):
        disco.cargar(carpeta)


def test_listar_torneos_recientes_primero_e_ilegibles(tmp_path):
    viejo = tmp_path / disco.crear_carpeta_torneo(tmp_path, "2026-01-01", "Viejo")
    disco.guardar(viejo, torneo_base(), "Creado", MOMENTO)
    roto = tmp_path / disco.crear_carpeta_torneo(tmp_path, "2026-02-01", "Roto")
    (roto / "torneo.json").write_text("no es json", encoding="utf-8")
    nuevo = tmp_path / disco.crear_carpeta_torneo(tmp_path, "2026-03-01", "Nuevo")
    disco.guardar(nuevo, torneo_base(), "Creado", MOMENTO)
    (tmp_path / "vacia").mkdir()
    for i, carpeta in enumerate((viejo, roto, nuevo)):
        os.utime(carpeta / "torneo.json", (1_000_000 + i, 1_000_000 + i))

    info = disco.listar_torneos(tmp_path)
    assert [t.id for t in info] == [nuevo.name, roto.name, viejo.name]
    assert info[0] == disco.InfoTorneo(
        nuevo.name, "Torneo de prueba", "2026-11-20", "2026-11-20T14:00:00", True
    )
    assert info[1] == disco.InfoTorneo(roto.name, roto.name, "", "", False)


def test_restaurar_copia_y_copiar_actual_antes(carpeta):
    """§10: restaurar una copia; antes se copia el estado actual tal cual."""
    original = torneo_base()
    copia = disco.guardar(carpeta, original, "Torneo creado", MOMENTO)
    (carpeta / "torneo.json").write_bytes(b"\x00 basura")

    previa = disco.copiar_actual(carpeta, "Antes de restaurar una copia", MOMENTO)
    assert previa is not None
    assert (carpeta / "copias" / previa.nombre).read_bytes() == b"\x00 basura"
    restaurado = disco.cargar_copia(carpeta, copia.nombre)
    disco.guardar(carpeta, restaurado, f"Copia restaurada: {copia.nombre}", MOMENTO)

    assert torneo_a_dict(disco.cargar(carpeta)) == torneo_a_dict(original)
    descripciones = [c.descripcion for c in disco.listar_copias(carpeta)]
    assert descripciones == [
        f"Copia restaurada: {copia.nombre}",
        "Antes de restaurar una copia",
        "Torneo creado",
    ]


def test_copiar_actual_sin_fichero(carpeta):
    assert disco.copiar_actual(carpeta, "Nada", MOMENTO) is None


@pytest.mark.parametrize("nombre", ["../torneo.json", "..\\x.json", "otra.json", "a/b.json"])
def test_cargar_copia_no_sale_de_copias(carpeta, nombre):
    with pytest.raises(ErrorTorneoIlegible):
        disco.cargar_copia(carpeta, nombre)


def test_cargar_copia_inexistente(carpeta):
    with pytest.raises(ErrorTorneoIlegible, match="No se encuentra"):
        disco.cargar_copia(carpeta, "20261120-160512-034_nada.json")


def test_corrupto_ofrece_la_copia_valida_mas_reciente(carpeta):
    """§10: si `torneo.json` no vale, se ofrece la copia válida más reciente."""
    buena = disco.guardar(carpeta, torneo_base(), "Buena", MOMENTO)
    disco.guardar(carpeta, torneo_base(), "Mala", MOMENTO + timedelta(seconds=1))
    [mala] = [c for c in disco.listar_copias(carpeta) if c.descripcion == "Mala"]
    (carpeta / "copias" / mala.nombre).write_text("{roto", encoding="utf-8")
    (carpeta / "torneo.json").write_text("{roto", encoding="utf-8")

    with pytest.raises(ErrorTorneoIlegible):
        disco.cargar(carpeta)
    assert disco.copia_valida_mas_reciente(carpeta) == buena


def test_sin_copias_validas(carpeta):
    assert disco.copia_valida_mas_reciente(carpeta) is None


def test_apartar_ilegible(carpeta):
    """Decisión C14: el fichero dañado se aparta, no se borra."""
    assert disco.apartar_ilegible(carpeta, MOMENTO) is None
    for contenido in ("roto 1", "roto 2"):
        (carpeta / "torneo.json").write_text(contenido, encoding="utf-8")
        disco.apartar_ilegible(carpeta, MOMENTO)
    assert not (carpeta / "torneo.json").exists()
    apartados = sorted((carpeta / "ilegibles").iterdir())
    assert [p.name for p in apartados] == [
        "torneo-20261120-160512-2.json",
        "torneo-20261120-160512.json",
    ]
    assert apartados[1].read_text(encoding="utf-8") == "roto 1"


def test_copia_contiene_el_mismo_torneo(carpeta):
    copia = disco.guardar(carpeta, torneo_base(), "Creado", MOMENTO)
    contenido = json.loads((carpeta / "copias" / copia.nombre).read_text(encoding="utf-8"))
    actual = json.loads((carpeta / "torneo.json").read_text(encoding="utf-8"))
    assert contenido == actual


def test_guardar_reintenta_si_el_fichero_esta_ocupado(carpeta, monkeypatch):
    """Arquitectura §5: en Windows otro proceso puede tener torneo.json abierto un instante."""
    reemplazar = os.replace
    fallos = []

    def ocupado_dos_veces(origen, destino):
        if len(fallos) < 2:
            fallos.append(destino)
            raise PermissionError("ocupado")
        reemplazar(origen, destino)

    monkeypatch.setattr(disco.os, "replace", ocupado_dos_veces)
    monkeypatch.setattr(disco.time, "sleep", lambda _segundos: None)
    disco.guardar(carpeta, torneo_base(), "Torneo creado", MOMENTO)
    assert len(fallos) == 2
    assert disco.cargar(carpeta).datos.nombre == "Torneo de prueba"


def test_guardar_se_rinde_si_sigue_ocupado(carpeta, monkeypatch):
    """Tras varios intentos el error llega a quien guarda y no queda el temporal."""
    intentos = []

    def siempre_ocupado(_origen, destino):
        intentos.append(destino)
        raise PermissionError("ocupado")

    monkeypatch.setattr(disco.os, "replace", siempre_ocupado)
    monkeypatch.setattr(disco.time, "sleep", lambda _segundos: None)
    with pytest.raises(PermissionError):
        disco.guardar(carpeta, torneo_base(), "Torneo creado", MOMENTO)
    assert len(intentos) == 10
    assert not (carpeta / "torneo.json.tmp").exists()
