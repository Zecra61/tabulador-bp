"""Exportación a Excel: se abre y cada hoja tiene las filas esperadas (arquitectura §6)."""

from dataclasses import replace
from pathlib import Path

import pytest
from openpyxl import load_workbook

from tabulador.almacen.exportar import DatosExportacion, exportar_excel
from tabulador.dominio.clasificacion import Actuacion, FilaEquipo, FilaOrador
from tabulador.dominio.jueces import NotaJuez
from tabulador.dominio.modelo import Motivo, Torneo, Valoracion
from tests.fabrica import jugar_ronda, poner_draw, torneo_base

HOJAS = [
    "Resumen",
    "Equipos",
    "Oradores",
    "Jueces",
    "Actuaciones",
    "Draws",
    "Clasificación equipos",
    "Clasificación oradores",
    "Oradores swing",
    "Valoraciones",
    "Motivos",
]


def _torneo() -> Torneo:
    """8 equipos, ronda 1 jugada, ronda 2 en borrador; una valoración y dos motivos."""
    torneo = torneo_base(n_equipos=8, n_jueces=2)
    salas = [["E01", "E02", "E03", "E04"], ["E05", "E06", "E07", "E08"]]
    ronda = jugar_ronda(torneo, "1", salas)
    ronda.salas[0].jueces.presidente = "J01"
    ronda.salas[0].jueces.panelistas = ["J02"]
    ronda.motivos = [Motivo("corte", "Ronda 1 por sorteo.", "2026-11-20T14:00:00")]
    poner_draw(torneo, "2", [["E08", "E07", "E06", "E05"], ["E04", "E03", "E02", "E01"]])
    torneo.ronda("2").motivos = [Motivo("corte", "Por puntos.", "2026-11-20T16:00:00")]
    torneo.valoraciones = [Valoracion("V001", "J01", "1", 8.5, "Equipo 3", "2026-11-20T16:10:00")]
    torneo.equipos[0].nombre = "=SUMA(1)"  # No debe convertirse en fórmula
    return torneo


def _datos(torneo: Torneo) -> DatosExportacion:
    actuaciones = []
    for sala in torneo.ronda("1").salas:
        for puesto, (posicion, equipo) in enumerate(sala.posiciones.items(), start=1):
            o1, o2 = torneo.equipo(equipo).oradores
            actuaciones.append(
                Actuacion(
                    ronda="1",
                    equipo=equipo,
                    sala=sala.id,
                    posicion=posicion,
                    puesto=puesto,
                    puntos=4 - puesto,
                    oradores=((o1, 79 - puesto), (o2, 79 - puesto)),
                    ausente=False,
                    oponentes=tuple(e for e in sala.equipos() if e != equipo),
                    discursos=(79 - puesto, 79 - puesto),
                )
            )
    equipos = [FilaEquipo(f"E{i:02d}", i, 3 - (i - 1) // 2, 76.5, 1.25, i, 1) for i in range(1, 9)]
    equipos[0] = FilaEquipo("E01", 1, 3, 78.0, 1.5, 1, 1, "sorteo", "por delante de Equipo 5")
    oradores = [
        FilaOrador(f"O{i:02d}", f"E{(i + 1) // 2:02d}", i, 78.0 - i / 4, 1, i <= 5)
        for i in range(1, 17)
    ]
    return DatosExportacion(
        actuaciones=actuaciones,
        clasificacion_equipos=equipos,
        clasificacion_oradores=oradores,
        notas={"J01": NotaJuez("J01", 9.25, 2), "J02": NotaJuez("J02", 10.0, 1)},
        finalistas=["E01", "E05", "E02", "E06"],
        ganador="E05",
        oradores_swing=[("O01", {"1": 70}), ("O02", {"1": 72, "2": 75})],
    )


@pytest.fixture
def libro(tmp_path: Path):
    ruta = tmp_path / "exportes" / "torneo.xlsx"
    ruta.parent.mkdir()
    exportar_excel(_torneo(), _datos(_torneo()), ruta)
    return load_workbook(ruta)


def _filas(libro, hoja: str) -> list[tuple]:
    return list(libro[hoja].iter_rows(values_only=True))


def test_hojas_en_orden(libro):
    assert libro.sheetnames == HOJAS


@pytest.mark.parametrize(
    ("hoja", "filas"),
    [
        ("Equipos", 8),
        ("Oradores", 16),
        ("Jueces", 2),
        ("Actuaciones", 8),
        ("Draws", 4),
        ("Clasificación equipos", 8),
        ("Clasificación oradores", 16),
        ("Oradores swing", 2),
        ("Valoraciones", 1),
        ("Motivos", 2),
    ],
)
def test_filas_por_hoja(libro, hoja, filas):
    assert len(_filas(libro, hoja)) == filas + 1  # + cabecera


def test_cabecera_negrita_e_inmovilizada(libro):
    for nombre in HOJAS:
        hoja = libro[nombre]
        assert hoja.freeze_panes == "A2"
        assert all(celda.font.bold for celda in hoja[1])
        assert hoja.column_dimensions["A"].width >= 6


def test_resumen(libro):
    resumen = dict(_filas(libro, "Resumen")[1:9])
    assert resumen["Torneo"] == "Torneo de prueba"
    assert resumen["Finalistas"] == "=SUMA(1), Equipo 5, Equipo 2, Equipo 6"
    assert resumen["Ganador"] == "Equipo 5"
    premiados = [v for k, v in _filas(libro, "Resumen") if k == "Orador premiado"]
    assert len(premiados) == 5
    assert premiados[0] == "1.º Equipo 1 · 1 (=SUMA(1))"


def test_nombre_con_igual_no_es_formula(libro):
    celda = libro["Equipos"]["B2"]
    assert celda.value == "=SUMA(1)"
    assert celda.data_type == "s"


def test_draws_con_nombres_y_jueces(libro):
    filas = _filas(libro, "Draws")
    assert filas[0] == ("Ronda", "Sala", "AG", "AO", "BG", "BO", "Presidente", "Panelistas")
    assert filas[1] == (
        "Ronda 1",
        "Sala 1",
        "=SUMA(1)",
        "Equipo 2",
        "Equipo 3",
        "Equipo 4",
        "Juez 1",
        "Juez 2",
    )
    assert filas[3][:3] == ("Ronda 2", "Sala 1", "Equipo 8")


def test_actuaciones(libro):
    cabecera, primera = _filas(libro, "Actuaciones")[:2]
    fila = dict(zip(cabecera, primera, strict=True))
    assert fila["Ronda"] == "Ronda 1"
    assert fila["Sala"] == "Sala 1"
    assert fila["Equipo"] == "=SUMA(1)"
    assert fila["Puesto"] == 1
    assert fila["Puntos orador 1"] == 78
    assert fila["Suma oradores"] == 156
    assert fila["Iron"] is None  # Celda vacía
    assert fila["Ausente"] == "No"
    assert fila["Oponentes"] == "Equipo 2, Equipo 3, Equipo 4"
    assert fila["Jueces"] == "Juez 1 (presidente), Juez 2"


def test_actuacion_iron(tmp_path):
    """U4, M1: en un iron, «Puntos orador» lleva el mejor discurso (ranking) y la
    suma son los dos discursos; la columna Iron los detalla."""
    torneo = _torneo()
    datos = _datos(torneo)
    primera = datos.actuaciones[0]
    o1, o2 = torneo.equipo(primera.equipo).oradores
    datos.actuaciones[0] = replace(
        primera, oradores=((o1, 80), (o2, 50)), discursos=(80, 74), iron=o1
    )
    ruta = tmp_path / "iron.xlsx"
    exportar_excel(torneo, datos, ruta)
    cabecera, fila = _filas(load_workbook(ruta), "Actuaciones")[:2]
    valores = dict(zip(cabecera, fila, strict=True))
    assert (valores["Puntos orador 1"], valores["Puntos orador 2"]) == (80, 50)
    assert valores["Suma oradores"] == 154
    assert valores["Iron"] == f"{torneo.nombre(o1)}: 80 y 74"


def test_oradores_swing(libro):
    """U7: los puntos de los oradores de swings, por ronda, con su media."""
    cabecera, primera, segunda = _filas(libro, "Oradores swing")
    assert cabecera == ("Orador", "Swing", "Ronda 1", "Ronda 2", "Rondas", "Media")
    assert primera[2:5] == (70, None, 1)
    assert segunda[2:] == (72, 75, 2, 73.5)


def test_notas_con_un_decimal(libro):
    jueces = libro["Jueces"]
    cabecera = [c.value for c in jueces[1]]
    columna = cabecera.index("Nota efectiva") + 1
    assert jueces.cell(2, columna).value == 9.25
    assert jueces.cell(2, columna).number_format == "0.0"
    assert libro["Valoraciones"]["D2"].number_format == "0.0"


def test_clasificaciones(libro):
    equipos = _filas(libro, "Clasificación equipos")
    assert equipos[1][:3] == (1, "=SUMA(1)", 3)
    assert equipos[1][7:9] == ("sorteo", "por delante de Equipo 5")
    assert equipos[0][-4:] == ("Veces AG", "Veces AO", "Veces BG", "Veces BO")
    oradores = _filas(libro, "Clasificación oradores")
    assert oradores[5][-1] == "Sí"
    assert oradores[6][-1] == "No"
