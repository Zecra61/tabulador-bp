"""Importación de participantes desde CSV y texto pegado de Excel (§3.1)."""

from pathlib import Path

import pytest

from tabulador.almacen import importar
from tabulador.almacen.importar import ErrorImportacion
from tabulador.dominio.modelo import ErrorDominio
from tabulador.dominio.torneo import AltaEquipo, AltaJuez

EQUIPOS = [
    AltaEquipo("Equipo 1", "Íñigo Ejemplo", "Saúl Ejemplo"),
    AltaEquipo("Equipo 2", "Ana Ejemplo", "Carmen Ejemplo"),
]


@pytest.mark.parametrize("separador", [";", ",", "\t"])
@pytest.mark.parametrize("cabecera", [True, False])
def test_equipos_separadores_y_cabecera(separador, cabecera):
    filas = ["Equipo 1;Íñigo Ejemplo;Saúl Ejemplo", "Equipo 2;Ana Ejemplo;Carmen Ejemplo"]
    if cabecera:
        filas.insert(0, "equipo;orador_1;orador_2")
    texto = "\n".join(f.replace(";", separador) for f in filas)
    vista = importar.analizar_equipos(texto)
    assert vista.filas == EQUIPOS
    assert vista.problemas == []


def test_equipos_vacias_espacios_y_columnas_vacias_sobrantes():
    texto = "\n\nEquipo\tOrador 1\tOrador 2\n  Equipo 1 \t Íñigo  Ejemplo\tSaúl Ejemplo\t\t\n\t\t\n"
    texto += "Equipo 2\tAna Ejemplo\tCarmen Ejemplo\r\n"
    assert importar.analizar_equipos(texto).filas == EQUIPOS


def test_equipos_incompletos_y_duplicados_con_numero_de_fila():
    texto = (
        "equipo;orador_1;orador_2\n"
        "Equipo 1;A;B\n"
        "Equipo 2;C\n"
        "\n"
        "equipo  1 ;D;E\n"
        "Equipo 3;F;G;H\n"
        "Existente;I;J\n"
        "Equipo 4;K;L\n"
    )
    vista = importar.analizar_equipos(texto, existentes=["EXISTENTE"])
    assert [e.nombre for e in vista.filas] == ["Equipo 1", "Equipo 4"]
    assert vista.problemas == [
        "Fila 3: incompleta (hacen falta el equipo y sus dos oradores).",
        "Fila 5: «equipo 1» está repetido (ya aparece en la fila 2).",
        "Fila 6: tiene más de tres columnas.",
        "Fila 7: ya existe un equipo llamado «Existente».",
    ]


def test_equipos_campos_entre_comillas():
    texto = 'equipo,orador_1,orador_2\n"Club, A","Ejemplo, Ana",Leo\n'
    assert importar.analizar_equipos(texto).filas == [AltaEquipo("Club, A", "Ejemplo, Ana", "Leo")]


def test_texto_vacio():
    assert importar.analizar_equipos("") == importar.VistaPreviaEquipos()
    assert importar.analizar_jueces("  \n") == importar.VistaPreviaJueces()


def test_jueces_notas():
    texto = (
        "juez;nota_inicial\n"
        "Abel;10\n"
        "Begoña;8,5\n"
        "Celia;7.25\n"
        "Sin nota;\n"
        "Solo nombre\n"
        "Alto;11\n"
        "Negativo;-1\n"
        "Texto;mucho\n"
        ";5\n"
        "abel;3\n"
    )
    vista = importar.analizar_jueces(texto)
    assert vista.filas == [
        AltaJuez("Abel", 10.0),
        AltaJuez("Begoña", 8.5),
        AltaJuez("Celia", 7.25),
        AltaJuez("Sin nota", None),
        AltaJuez("Solo nombre", None),
    ]
    assert vista.problemas == [
        "Fila 7: la nota de «Alto» («11») debe ser un número de 0 a 10.",
        "Fila 8: la nota de «Negativo» («-1») debe ser un número de 0 a 10.",
        "Fila 9: la nota de «Texto» («mucho») debe ser un número de 0 a 10.",
        "Fila 10: falta el nombre del juez.",
        "Fila 11: «abel» está repetido (ya aparece en la fila 2).",
    ]


def test_jueces_pegados_de_excel_contra_existentes():
    vista = importar.analizar_jueces("Abel\t9\nBegoña Prueba\t\n", existentes=["begoña  prueba"])
    assert vista.filas == [AltaJuez("Abel", 9.0)]
    assert vista.problemas == ["Fila 2: ya existe un juez llamado «Begoña Prueba»."]


def test_jueces_columnas_de_mas():
    vista = importar.analizar_jueces("Abel,8,5\n")
    assert vista.filas == []
    assert vista.problemas == ["Fila 1: tiene más de dos columnas."]


@pytest.mark.parametrize(
    ("contenido", "esperado"),
    [
        ("equipo;orador_1\nÑandú;Pérez\n".encode("utf-8-sig"), "equipo;orador_1\nÑandú;Pérez\n"),
        ("Ñandú;Pérez\n".encode(), "Ñandú;Pérez\n"),
        ("Ñandú;Pérez\n".encode("cp1252"), "Ñandú;Pérez\n"),
    ],
    ids=["utf8-bom", "utf8", "cp1252"],
)
def test_leer_texto_codificaciones(tmp_path, contenido, esperado):
    ruta = tmp_path / "equipos.csv"
    ruta.write_bytes(contenido)
    assert importar.leer_texto(ruta) == esperado


def _conjunto(raiz: Path, nombre: str, equipos: str | None, jueces: str | None = None) -> None:
    carpeta = raiz / nombre
    carpeta.mkdir()
    if equipos is not None:
        (carpeta / "equipos.csv").write_bytes(equipos.encode("utf-8-sig"))
    if jueces is not None:
        (carpeta / "jueces.csv").write_bytes(jueces.encode("cp1252"))


def test_listar_conjuntos(tmp_path):
    _conjunto(tmp_path, "b-torneo", "")
    _conjunto(tmp_path, "a-torneo", "")
    _conjunto(tmp_path, "_plantilla", "")
    _conjunto(tmp_path, "sin-equipos", None, "")
    (tmp_path / "suelto.csv").write_text("", encoding="utf-8")
    assert importar.listar_conjuntos(tmp_path) == ["a-torneo", "b-torneo"]


def test_leer_conjunto(tmp_path):
    _conjunto(
        tmp_path,
        "interno",
        "equipo;orador_1;orador_2\nEquipo 1;Íñigo Ejemplo;Saúl Ejemplo\n",
        "juez;nota_inicial\nAbel de la Prueba;10\nBegoña Prueba;\n",
    )
    equipos, jueces = importar.leer_conjunto(tmp_path, "interno")
    assert equipos.filas == [EQUIPOS[0]]
    assert jueces.filas == [AltaJuez("Abel de la Prueba", 10.0), AltaJuez("Begoña Prueba", None)]


def test_leer_conjunto_sin_jueces(tmp_path):
    _conjunto(tmp_path, "interno", "Equipo 1;A;B\n")
    _, jueces = importar.leer_conjunto(tmp_path, "interno")
    assert jueces == importar.VistaPreviaJueces()


@pytest.mark.parametrize("conjunto", ["no-existe", "sin-equipos", "..", "../fuera"])
def test_leer_conjunto_errores(tmp_path, conjunto):
    raiz = tmp_path / "participantes"
    raiz.mkdir()
    _conjunto(raiz, "sin-equipos", None, "Abel;10\n")
    _conjunto(tmp_path, "fuera", "Equipo 1;A;B\n")
    with pytest.raises(ErrorImportacion) as error:
        importar.leer_conjunto(raiz, conjunto)
    assert isinstance(error.value, ErrorDominio)
    assert "conjunto" in str(error.value)
