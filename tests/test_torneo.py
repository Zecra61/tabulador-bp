"""Pruebas de creación del torneo, ajustes y edición de participantes (§2, §3)."""

from __future__ import annotations

import random
from dataclasses import replace

import pytest

from tabulador.dominio import torneo as dominio
from tabulador.dominio.modelo import (
    CLAVE_FINAL,
    Config,
    ErrorDominio,
    EstadoRonda,
    JuecesSala,
    Motivo,
    TipoRonda,
    Valoracion,
)
from tabulador.dominio.torneo import Ajustes, AltaEquipo, AltaJuez, Retirada
from tests.fabrica import (
    MOMENTO,
    anadir_equipo,
    jugar_ronda,
    poner_draw,
    poner_resultado,
    torneo_base,
)


def _ajustes(**cambios) -> Ajustes:
    base = Ajustes(
        organizador="Club de debate",
        nombre="I Torneo Interno",
        fecha="2026-11-20",
        rondas_clasificatorias=2,
        salas=[],
        horarios={},
        config=Config(),
    )
    return replace(base, **cambios)


def _equipos(n: int) -> list[AltaEquipo]:
    return [AltaEquipo(f"Equipo {i}", f"A{i}", f"B{i}") for i in range(1, n + 1)]


def _crear(n_equipos: int = 14, semilla: int = 1, **cambios):
    jueces = [AltaJuez("Abel", 10), AltaJuez("Begoña", None)]
    return dominio.crear_torneo(
        _ajustes(**cambios), _equipos(n_equipos), jueces, random.Random(semilla), MOMENTO
    )


# ── Creación (§2) ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("equipos", "salas"), [(0, 1), (1, 1), (4, 1), (5, 2), (14, 4), (16, 4), (17, 5)]
)
def test_salas_por_defecto(equipos: int, salas: int):
    """§2: `Sala 1` … `Sala N` con N = ⌈equipos/4⌉, mínimo 1."""
    nombres = dominio.salas_por_defecto(equipos)
    assert nombres == [f"Sala {i}" for i in range(1, salas + 1)]


def test_crear_torneo_rondas_y_datos():
    """§2, decisión C1: rondas «1»…«N» y la final, todas sin draw."""
    torneo = _crear(rondas_clasificatorias=3, horarios={"1": "14:00–16:00", "F": " ", "9": "x"})
    assert [r.clave for r in torneo.rondas] == ["1", "2", "3", CLAVE_FINAL]
    assert [r.etiqueta for r in torneo.rondas] == ["Ronda 1", "Ronda 2", "Ronda 3", "Final"]
    assert [r.tipo for r in torneo.rondas] == [TipoRonda.CLASIFICATORIA] * 3 + [
        TipoRonda.ELIMINATORIA
    ]
    assert all(r.estado is EstadoRonda.SIN_DRAW for r in torneo.rondas)
    datos = torneo.datos
    assert (datos.nombre, datos.fecha, datos.rondas_clasificatorias) == (
        "I Torneo Interno",
        "2026-11-20",
        3,
    )
    assert [(e.clave, e.etiqueta, e.equipos) for e in datos.eliminatorias] == [("F", "Final", 4)]
    assert datos.salas == ["Sala 1", "Sala 2", "Sala 3", "Sala 4"]
    assert datos.horarios == {"1": "14:00–16:00"}
    assert datos.creado == datos.modificado == MOMENTO


def test_crear_torneo_participantes_e_ids():
    """§2, §3.1: equipos con dos oradores y jueces, con ids estables."""
    torneo = _crear(n_equipos=3)
    assert [e.id for e in torneo.equipos] == ["E01", "E02", "E03"]
    assert torneo.equipos[1].oradores == ["O03", "O04"]
    assert [torneo.nombre(o) for o in torneo.equipos[1].oradores] == ["A2", "B2"]
    assert [(j.id, j.nombre, j.nota_inicial) for j in torneo.jueces] == [
        ("J01", "Abel", 10),
        ("J02", "Begoña", None),
    ]


def test_sorteo_es_una_permutacion_reproducible():
    """§2: número de sorteo aleatorio y único (1..n); misma semilla, mismo sorteo."""
    sorteos = [e.sorteo for e in _crear(semilla=7).equipos]
    assert sorted(sorteos) == list(range(1, 15))
    assert sorteos == [e.sorteo for e in _crear(semilla=7).equipos]
    assert sorteos != [e.sorteo for e in _crear(semilla=8).equipos]


def test_salas_propias_y_config_copiada():
    """§2: lista de salas editable; el torneo no comparte la configuración de quien llama."""
    config = Config()
    torneo = _crear(salas=[" Aula 1 ", "", "Aula 2"], config=config)
    assert torneo.datos.salas == ["Aula 1", "Aula 2"]
    config.puntos_por_puesto.append(9)
    assert torneo.config.puntos_por_puesto == [3, 2, 1, 0]


@pytest.mark.parametrize(
    ("cambios", "mensaje"),
    [
        ({"nombre": " "}, "nombre"),
        ({"fecha": "20/11/2026"}, "AAAA-MM-DD"),
        ({"fecha": "2026-02-30"}, "AAAA-MM-DD"),
        ({"rondas_clasificatorias": 0}, "al menos una"),
        ({"salas": ["A", "A"]}, "repetidos"),
        ({"config": Config(puntos_por_puesto=[3, 2, 1])}, "cuatro"),
        ({"config": Config(orador_min=90, orador_max=80)}, "mínimo"),
    ],
)
def test_crear_torneo_ajustes_invalidos(cambios: dict, mensaje: str):
    """§2: los ajustes inválidos se rechazan con un mensaje claro."""
    with pytest.raises(ErrorDominio, match=mensaje):
        _crear(**cambios)


def test_crear_torneo_vacio():
    """§2: se puede empezar sin participantes y pegarlos después."""
    torneo = dominio.crear_torneo(_ajustes(), [], [], random.Random(1), MOMENTO)
    assert torneo.equipos == [] and torneo.jueces == []
    assert torneo.datos.salas == ["Sala 1"]


# ── Ajustes (§2, decisiones C11 y C19) ─────────────────────────────────────


def test_anadir_clasificatorias_antes_de_la_final():
    """C19: las clasificatorias nuevas se insertan antes de la final."""
    torneo = torneo_base(8)
    dominio.actualizar_ajustes(torneo, _ajustes(rondas_clasificatorias=4))
    assert [r.clave for r in torneo.rondas] == ["1", "2", "3", "4", CLAVE_FINAL]
    assert torneo.datos.rondas_clasificatorias == 4
    assert torneo.ronda("4").etiqueta == "Ronda 4"


def test_quitar_clasificatorias_sin_draw():
    """C11: se pueden quitar las clasificatorias que aún no tienen draw."""
    torneo = torneo_base(8, rondas=3)
    dominio.actualizar_ajustes(torneo, _ajustes(rondas_clasificatorias=1))
    assert [r.clave for r in torneo.rondas] == ["1", CLAVE_FINAL]


def test_no_se_quita_una_ronda_con_draw():
    """C11: una ronda con draw no se puede quitar."""
    torneo = torneo_base(4, rondas=2)
    poner_draw(torneo, "2", [["E01", "E02", "E03", "E04"]], estado=EstadoRonda.BORRADOR)
    with pytest.raises(ErrorDominio, match="Ronda 2 ya tiene draw"):
        dominio.actualizar_ajustes(torneo, _ajustes(rondas_clasificatorias=1))
    assert len(torneo.rondas) == 3


def test_no_se_anaden_rondas_con_la_final_generada():
    """C19: con la final generada no se añaden clasificatorias."""
    torneo = torneo_base(4, rondas=1)
    poner_draw(torneo, "F", [["E01", "E02", "E03", "E04"]], estado=EstadoRonda.BORRADOR)
    with pytest.raises(ErrorDominio, match="final"):
        dominio.actualizar_ajustes(torneo, _ajustes(rondas_clasificatorias=2))


def test_puntuacion_bloqueada_con_resultados():
    """C19: con resultados no cambian puntos por puesto, rango ni ausencia."""
    torneo = torneo_base(4)
    poner_draw(torneo, "1", [["E01", "E02", "E03", "E04"]])
    poner_resultado(torneo, "1", "S1", [1, 2, 3, 4], [(75, 75)] * 4)
    for config in (
        Config(puntos_por_puesto=[4, 2, 1, 0]),
        Config(orador_max=99),
        Config(puntos_ausencia=40),
    ):
        with pytest.raises(ErrorDominio, match="resultados"):
            dominio.actualizar_ajustes(torneo, _ajustes(config=config))
    # Lo demás sí se puede cambiar.
    dominio.actualizar_ajustes(
        torneo, _ajustes(nombre="Otro", config=Config(premios_orador=3, evitar_repeticiones=False))
    )
    assert torneo.datos.nombre == "Otro"
    assert torneo.config.premios_orador == 3 and not torneo.config.evitar_repeticiones


def test_ajustes_salas_vacias_por_defecto_y_horarios():
    """§2: sin salas, `Sala 1…N` según los equipos activos; horarios de rondas existentes."""
    torneo = torneo_base(9)
    dominio.actualizar_ajustes(torneo, _ajustes(salas=[], horarios={"F": "18:00", "7": "x"}))
    assert torneo.datos.salas == ["Sala 1", "Sala 2", "Sala 3"]
    assert torneo.datos.horarios == {"F": "18:00"}


# ── Altas (§3.1, §3.2, decisión C7) ────────────────────────────────────────


def test_anadir_equipos_con_sorteos_siguientes():
    """C7: los nuevos reciben máx+1…máx+k repartidos al azar."""
    torneo = torneo_base(4)
    filas = [AltaEquipo(f"Nuevo {i}", f"a{i}", f"b{i}") for i in range(1, 4)]
    nuevos = dominio.anadir_equipos(torneo, filas, random.Random(3))
    assert sorted(e.sorteo for e in nuevos) == [5, 6, 7]
    assert [e.id for e in nuevos] == ["E05", "E06", "E07"]
    assert torneo.orador(nuevos[0].oradores[0]).equipo == "E05"


def test_equipo_nuevo_ausente_en_rondas_cerradas():
    """§3.2, C2: un equipo añadido cuenta como ausente en las clasificatorias cerradas."""
    torneo = torneo_base(4)
    jugar_ronda(torneo, "1", [["E01", "E02", "E03", "E04"]])
    (nuevo,) = dominio.anadir_equipos(torneo, [AltaEquipo("Equipo 5", "a", "b")], random.Random(1))
    assert torneo.ronda("1").ausentes.oradores == {nuevo.id: nuevo.oradores}
    assert torneo.ronda("2").ausentes.oradores == {}


@pytest.mark.parametrize(
    ("fila", "mensaje"),
    [
        (AltaEquipo(" ", "a", "b"), "sin nombre"),
        (AltaEquipo("X", "a", " "), "dos oradores"),
        (AltaEquipo("equipo  1", "a", "b"), "Ya hay un equipo"),
        (AltaEquipo("Equipo1", "a", "b"), "Ya hay un equipo"),
    ],
)
def test_anadir_equipos_invalidos(fila: AltaEquipo, mensaje: str):
    """§3.1: nombres obligatorios y sin duplicados; nada se añade si algo falla."""
    torneo = torneo_base(2)
    with pytest.raises(ErrorDominio, match=mensaje):
        dominio.anadir_equipos(torneo, [AltaEquipo("Bien", "a", "b"), fila], random.Random(1))
    assert len(torneo.equipos) == 2


def test_clave_de_nombre_sin_mayusculas_ni_espacios():
    """§3.1: «Equipo1», «equipo 1» y « Equipo  1 » son el mismo nombre (también al importar)."""
    assert dominio.clave_de_nombre("Equipo1") == dominio.clave_de_nombre(" equipo  1 ")
    assert dominio.clave_de_nombre("Equipo 1") != dominio.clave_de_nombre("Equipo 11")


def test_anadir_equipos_duplicados_entre_si():
    """§3.1: dos filas con el mismo nombre se rechazan."""
    torneo = torneo_base(0)
    filas = [AltaEquipo("X", "a", "b"), AltaEquipo("x", "c", "d")]
    with pytest.raises(ErrorDominio, match="Ya hay un equipo"):
        dominio.anadir_equipos(torneo, filas, random.Random(1))


def test_anadir_jueces():
    """§3.2: jueces con nota 0–10 o sin nota; sin duplicados."""
    torneo = torneo_base(4, n_jueces=1)
    nuevos = dominio.anadir_jueces(torneo, [AltaJuez("Celia", 7.5), AltaJuez("Dafne")])
    assert [(j.id, j.nota_inicial) for j in nuevos] == [("J02", 7.5), ("J03", None)]
    with pytest.raises(ErrorDominio, match="entre 0 y 10"):
        dominio.anadir_jueces(torneo, [AltaJuez("Otro", 11)])
    with pytest.raises(ErrorDominio, match="Ya hay un juez"):
        dominio.anadir_jueces(torneo, [AltaJuez("celia")])
    assert len(torneo.jueces) == 3


# ── Edición (§3.2) ─────────────────────────────────────────────────────────


def test_renombrar_equipo_orador_y_juez():
    """§3.2: renombrar cambia el nombre en todas partes (el id no cambia)."""
    torneo = torneo_base(4)
    dominio.renombrar(torneo, "E01", " Complutense ")
    dominio.renombrar(torneo, "O03", "Ana")
    dominio.renombrar(torneo, "J01", "Abel de la Prueba")
    assert torneo.nombre("E01") == "Complutense"
    assert torneo.nombre("O03") == "Ana"
    assert torneo.nombre("J01") == "Abel de la Prueba"


def test_renombrar_invalido():
    """§3.2: ni vacío, ni repetido, ni de algo que no existe."""
    torneo = torneo_base(4)
    with pytest.raises(ErrorDominio, match="vacío"):
        dominio.renombrar(torneo, "E01", "  ")
    with pytest.raises(ErrorDominio, match="Ya hay un equipo"):
        dominio.renombrar(torneo, "E01", "Equipo 2")
    with pytest.raises(ErrorDominio):
        dominio.renombrar(torneo, "X99", "Nada")
    dominio.renombrar(torneo, "E01", "equipo 1")  # el propio nombre no choca


def test_sustituir_orador():
    """§3.2: el nuevo ocupa el puesto; el antiguo queda inactivo y conserva el pasado."""
    torneo = torneo_base(4)
    nuevo = dominio.sustituir_orador(torneo, "O02", "Sofía")
    assert torneo.equipo("E01").oradores == ["O01", nuevo.id]
    assert (nuevo.nombre, nuevo.equipo, nuevo.activo) == ("Sofía", "E01", True)
    assert torneo.orador("O02").activo is False
    assert torneo.orador("O02") in torneo.oradores
    with pytest.raises(ErrorDominio, match="ya fue sustituido"):
        dominio.sustituir_orador(torneo, "O02", "Otra")


def test_retirar_equipo_sin_draw_lo_borra():
    """§3.2: un equipo que nunca estuvo en un draw se borra con sus oradores."""
    torneo = torneo_base(5)
    torneo.ronda("1").ausentes.equipos = ["E05"]
    assert dominio.retirar_equipo(torneo, "E05", MOMENTO) == Retirada(borrado=True, rondas=[])
    assert "E05" not in {e.id for e in torneo.equipos}
    assert all(o.equipo != "E05" for o in torneo.oradores)
    assert torneo.ronda("1").ausentes.equipos == []


def test_retirar_equipo_de_un_borrador_lo_borra_y_descarta_el_borrador():
    """§3.2, U6, M4: estar en un borrador no es haber jugado; el borrador se descarta."""
    torneo = torneo_base(5)
    ronda = poner_draw(torneo, "1", [["E01", "E02", "E03", "E04"]], estado=EstadoRonda.BORRADOR)
    ronda.motivos = [Motivo("manual", "cambio manual: algo", MOMENTO)]
    retirada = dominio.retirar_equipo(torneo, "E01", MOMENTO)
    assert retirada == Retirada(borrado=True, rondas=["Ronda 1"])
    assert "E01" not in {e.id for e in torneo.equipos}
    assert (ronda.estado, ronda.salas, ronda.semilla) == (EstadoRonda.SIN_DRAW, [], None)
    assert len(ronda.motivos) == 1
    assert "Equipo 1" in ronda.motivos[0].texto


def test_retirar_equipo_que_ya_jugo_lo_desactiva():
    """§3.2, U6: nada se borra si estuvo en un draw aprobado."""
    torneo = torneo_base(5)
    poner_draw(torneo, "1", [["E01", "E02", "E03", "E04"]], estado=EstadoRonda.APROBADA)
    assert dominio.retirar_equipo(torneo, "E01", MOMENTO).borrado is False
    assert not torneo.equipo("E01").activo
    assert torneo.ronda("1").estado is EstadoRonda.APROBADA
    with pytest.raises(ErrorDominio, match="ya está retirado"):
        dominio.retirar_equipo(torneo, "E01", MOMENTO)
    dominio.reactivar_equipo(torneo, "E01")
    assert torneo.equipo("E01").activo
    with pytest.raises(ErrorDominio, match="ya está activo"):
        dominio.reactivar_equipo(torneo, "E01")


def test_retirar_equipo_anadido_tras_cerrar_ronda_lo_borra():
    """C8: añadido por error tras cerrar una ronda, tiene ausencias congeladas pero
    nunca estuvo en una sala: se borra y desaparece de las ausencias."""
    torneo = torneo_base(4)
    jugar_ronda(torneo, "1", [["E01", "E02", "E03", "E04"]])
    (nuevo,) = dominio.anadir_equipos(torneo, [AltaEquipo("Equipo 5", "a", "b")], random.Random(1))
    torneo.ronda("2").ausentes.equipos = [nuevo.id]
    assert dominio.retirar_equipo(torneo, nuevo.id, MOMENTO).borrado is True
    assert nuevo.id not in {e.id for e in torneo.equipos}
    assert all(o.equipo != nuevo.id for o in torneo.oradores)
    assert torneo.ronda("1").ausentes.oradores == {}
    assert torneo.ronda("2").ausentes.equipos == []


def test_swings_no_se_retiran():
    """§4.2: los swings no se retiran."""
    torneo = torneo_base(3)
    swing = anadir_equipo(torneo, swing="A")
    with pytest.raises(ErrorDominio, match="swings"):
        dominio.retirar_equipo(torneo, swing.id, MOMENTO)


def test_retirar_juez():
    """§3.2, U6: se borra si no ha juzgado (draw aprobado) ni tiene valoraciones."""
    torneo = torneo_base(4, n_jueces=3)
    ronda = poner_draw(torneo, "1", [["E01", "E02", "E03", "E04"]], estado=EstadoRonda.APROBADA)
    ronda.salas[0].jueces = JuecesSala("J01", [])
    torneo.valoraciones.append(Valoracion("V001", "J02", "1", 8, "", MOMENTO))
    torneo.ronda("2").ausentes.jueces = ["J03"]
    assert dominio.retirar_juez(torneo, "J01", MOMENTO).borrado is False
    assert dominio.retirar_juez(torneo, "J02", MOMENTO).borrado is False
    assert dominio.retirar_juez(torneo, "J03", MOMENTO) == Retirada(borrado=True, rondas=[])
    assert [(j.id, j.activo) for j in torneo.jueces] == [("J01", False), ("J02", False)]
    assert torneo.ronda("2").ausentes.jueces == []
    dominio.reactivar_juez(torneo, "J01")
    assert torneo.juez("J01").activo


def test_cambiar_nota_inicial():
    """§5.1: la nota inicial se cambia (0–10) o se quita."""
    torneo = torneo_base(4)
    dominio.cambiar_nota_inicial(torneo, "J01", 6.5)
    assert torneo.juez("J01").nota_inicial == 6.5
    dominio.cambiar_nota_inicial(torneo, "J01", None)
    assert torneo.juez("J01").nota_inicial is None
    with pytest.raises(ErrorDominio, match="entre 0 y 10"):
        dominio.cambiar_nota_inicial(torneo, "J01", -1)


def test_retirar_juez_de_un_borrador():
    """§3.2, U6: un juez en un borrador se borra y sale de su sala; preside su panelista."""
    torneo = torneo_base(4, n_jueces=3)
    ronda = poner_draw(torneo, "1", [["E01", "E02", "E03", "E04"]], estado=EstadoRonda.BORRADOR)
    ronda.salas[0].jueces = JuecesSala("J01", ["J02"])
    assert dominio.retirar_juez(torneo, "J01", MOMENTO) == Retirada(True, ["Ronda 1"])
    assert "J01" not in {j.id for j in torneo.jueces}
    assert ronda.salas[0].jueces == JuecesSala("J02", [])
    assert "J01" not in ronda.motivos[-1].texto
    assert "Juez 1 sale de Sala 1" in ronda.motivos[-1].texto


def test_maximo_de_irons_no_negativo():
    """§2: el máximo de rondas en iron es ≥ 0."""
    torneo = torneo_base(4)
    ajustes = _ajustes(config=Config(max_iron=-1))
    with pytest.raises(ErrorDominio, match="iron"):
        dominio.actualizar_ajustes(torneo, ajustes)
