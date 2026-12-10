"""Ida y vuelta JSON ⇄ modelo sin pérdida (arquitectura §4)."""

import json

import pytest

from tabulador.almacen.formato import ErrorFormato, dict_a_torneo, torneo_a_dict
from tabulador.dominio.modelo import (
    FORMATO_ACTUAL,
    Ausencias,
    Config,
    DatosTorneo,
    Eliminatoria,
    Equipo,
    EstadoRonda,
    Iron,
    JuecesSala,
    Juez,
    Motivo,
    Orador,
    ResultadoSala,
    Ronda,
    Sala,
    TipoRonda,
    Torneo,
    Valoracion,
)


def torneo_de_ejemplo() -> Torneo:
    sala = Sala(
        id="S1",
        nombre="Aula 3",
        orden=1,
        posiciones={"AG": "E01", "AO": "E02", "BG": "E03", "BO": "E04"},
        jueces=JuecesSala(presidente="J01", panelistas=["J02"]),
        resultado=ResultadoSala(
            puestos={"E01": 1, "E02": 2, "E03": 3, "E04": 4},
            oradores={"E01": {"O01": 78, "O02": 75}, "E02": {"O03": 80, "O04": 50}},
            iron={"E02": Iron("O03", [80, 77])},
            avisos=["victoria con menos puntos de orador"],
        ),
    )
    return Torneo(
        datos=DatosTorneo(
            organizador="Club de debate",
            nombre="I Torneo Interno",
            fecha="2026-11-20",
            rondas_clasificatorias=2,
            eliminatorias=[Eliminatoria("F", "Final", 4)],
            salas=["Aula 3", "Sala 2"],
            horarios={"1": "14:00–16:00", "F": "18:00–20:00"},
            creado="2026-11-19T10:00:00",
            modificado="2026-11-20T16:05:12",
        ),
        config=Config(evitar_repeticiones=False, max_iron=3),
        equipos=[Equipo("E01", "Equipo 1", ["O01", "O02"], sorteo=7)],
        oradores=[
            Orador("O01", "Ñandú Pérez", "E01"),
            Orador("O02", "B", "E01", False),
        ],
        jueces=[Juez("J01", "Abel", 10.0), Juez("J02", "Celia", None, False)],
        valoraciones=[Valoracion("V001", "J01", "1", 8.5, "Equipo 3", "2026-11-20T16:10:00")],
        rondas=[
            Ronda(
                clave="1",
                tipo=TipoRonda.CLASIFICATORIA,
                etiqueta="Ronda 1",
                estado=EstadoRonda.CERRADA,
                ausentes=Ausencias(
                    ["E05", "E06"], ["J03"], {"E05": ["O09", "O10"]}, {"E06": "E07"}
                ),
                semilla=123456789,
                salas=[sala],
                motivos=[Motivo("corte", "texto", "2026-11-20T15:58:00")],
            ),
            Ronda("F", TipoRonda.ELIMINATORIA, "Final"),
        ],
        contadores={"E": 5, "O": 10, "J": 3, "V": 1},
    )


def test_ida_y_vuelta_sin_perdida():
    original = torneo_de_ejemplo()
    texto = json.dumps(torneo_a_dict(original), ensure_ascii=False)
    assert dict_a_torneo(json.loads(texto)) == original


def test_rechaza_lo_que_no_es_un_torneo():
    with pytest.raises(ErrorFormato):
        dict_a_torneo({"hola": 1})
    with pytest.raises(ErrorFormato):
        dict_a_torneo({"formato": 1, "torneo": {}})


def test_rechaza_formato_mas_nuevo():
    datos = torneo_a_dict(torneo_de_ejemplo())
    datos["formato"] = 99
    with pytest.raises(ErrorFormato):
        dict_a_torneo(datos)


def test_migra_el_formato_1():
    """M5: un torneo.json de formato 1 se abre: «alas» pasa a «panelistas» y se
    añaden max_iron, iron y no_presentados con sus valores por defecto."""
    datos = torneo_a_dict(torneo_de_ejemplo())
    datos["formato"] = 1
    del datos["config"]["max_iron"]
    ronda = datos["rondas"][0]
    del ronda["ausentes"]["no_presentados"]
    sala = ronda["salas"][0]
    sala["jueces"] = {"presidente": "J01", "alas": ["J02"]}
    del sala["resultado"]["iron"]
    torneo = dict_a_torneo(datos)
    assert torneo.formato == FORMATO_ACTUAL
    assert torneo.config.max_iron == 2
    assert torneo.rondas[0].salas[0].jueces.panelistas == ["J02"]
    assert torneo.rondas[0].salas[0].resultado.iron == {}
    assert torneo.rondas[0].ausentes.no_presentados == {}


def test_migra_el_formato_2_sin_equilibrar_posiciones():
    """U11: un torneo de formato 2 se abre con «Equilibrar posiciones» desactivado
    (sus draws se hicieron al azar); uno nuevo lo tiene activado."""
    datos = torneo_a_dict(torneo_de_ejemplo())
    datos["formato"] = 2
    del datos["config"]["equilibrar_posiciones"]
    torneo = dict_a_torneo(datos)
    assert torneo.formato == FORMATO_ACTUAL
    assert torneo.config.equilibrar_posiciones is False
    assert Config().equilibrar_posiciones is True


def test_formato_1_incompleto_no_revienta():
    with pytest.raises(ErrorFormato):
        dict_a_torneo({"formato": 1, "config": {}, "rondas": [{"ausentes": None}]})
    with pytest.raises(ErrorFormato):
        dict_a_torneo({"formato": 0})


def test_migracion_deja_solo_los_motivos_vigentes():
    """M8: en un fichero antiguo, cada ronda conserva sus motivos desde la última generación."""
    datos = torneo_a_dict(torneo_de_ejemplo())
    datos["formato"] = 1
    ronda = datos["rondas"][0]
    ronda["motivos"] = [
        {"tipo": "generacion", "texto": "vieja", "momento": "x"},
        {"tipo": "manual", "texto": "cambio viejo", "momento": "x"},
        {"tipo": "generacion", "texto": "vigente", "momento": "y"},
        {"tipo": "estado", "texto": "Draw aprobado.", "momento": "y"},
    ]
    textos = [m.texto for m in dict_a_torneo(datos).rondas[0].motivos]
    assert textos == ["vigente", "Draw aprobado."]
