"""Pruebas del ciclo de vida de las rondas, resultados y siguiente paso
(especificación §4.1, §4.10, §6, §7 «Final», §9, §11; decisiones C2, C4, C5, C18)."""

from __future__ import annotations

import pytest

from tabulador.dominio import motivos
from tabulador.dominio.emparejamiento import generar_draw
from tabulador.dominio.modelo import ErrorDominio, EstadoRonda, ResultadoSala, Torneo
from tabulador.dominio.rondas import (
    aprobar,
    avisos_posteriores,
    desbloquear,
    exigir_borrador,
    exigir_puede_generar,
    finalistas_marcados,
    ganador_final,
    guardar_resultado_sala,
    marcar_ausencias,
    proyectable,
    rondas_posteriores_con_draw,
    sala_completa,
    siguiente_paso,
    todas_clasificatorias_cerradas,
)
from tabulador.dominio.validacion import EntradaResultado
from tests.fabrica import (
    MOMENTO,
    entrada_sala,
    jugar_ronda,
    poner_draw,
    poner_resultado,
    torneo_base,
)

SALAS_8 = [["E01", "E02", "E03", "E04"], ["E05", "E06", "E07", "E08"]]
COHERENTES = [(78, 78), (77, 77), (76, 76), (75, 75)]


def _aprobada(n: int = 8) -> Torneo:
    """Ronda 1 aprobada con 2 salas (Equipo 1–8); con n > 8 el resto queda ausente."""
    torneo = torneo_base(n)
    torneo.ronda("1").ausentes.equipos = [f"E{i:02d}" for i in range(9, n + 1)]
    poner_draw(torneo, "1", SALAS_8)
    return torneo


def _guardar(torneo: Torneo, sala_id: str, puntos=COHERENTES, *, aceptar: bool = False):
    entrada = entrada_sala(torneo, "1", sala_id, [1, 2, 3, 4], list(puntos))
    return guardar_resultado_sala(torneo, "1", sala_id, entrada, MOMENTO, aceptar_avisos=aceptar)


def _textos(torneo: Torneo, clave: str, tipo: str) -> list[str]:
    return [m.texto for m in torneo.ronda(clave).motivos if m.tipo == tipo]


# ── Requisitos y borrador (§4.1, §4.10) ────────────────────────────────────


def test_exigir_borrador() -> None:
    """§4.10: las operaciones manuales solo valen en borrador."""
    torneo = torneo_base(8)
    with pytest.raises(ErrorDominio):
        exigir_borrador(torneo.ronda("1"))
    torneo.ronda("1").estado = EstadoRonda.BORRADOR
    exigir_borrador(torneo.ronda("1"))


def test_exigir_puede_generar() -> None:
    """§4.1, §7: ronda 1 con participantes; ronda 2 tras cerrar la 1; final al final."""
    torneo = torneo_base(8)
    exigir_puede_generar(torneo, "1")
    with pytest.raises(ErrorDominio):
        exigir_puede_generar(torneo, "2")
    with pytest.raises(ErrorDominio):
        exigir_puede_generar(torneo, "F")
    jugar_ronda(torneo, "1", SALAS_8)
    exigir_puede_generar(torneo, "2")
    with pytest.raises(ErrorDominio):
        exigir_puede_generar(torneo, "1")  # Ya cerrada.
    jugar_ronda(torneo, "2", SALAS_8)
    exigir_puede_generar(torneo, "F")


def test_final_exige_cuatro_equipos_esperados() -> None:
    """§7: sin 4 equipos disponibles no hay final."""
    torneo = torneo_base(4, rondas=1)
    jugar_ronda(torneo, "1", [["E01", "E02", "E03", "E04"]])
    torneo.ronda("F").ausentes.equipos = ["E02"]
    with pytest.raises(ErrorDominio):
        exigir_puede_generar(torneo, "F")


# ── Ausencias (§3.3) ───────────────────────────────────────────────────────


def test_marcar_ausencias() -> None:
    """§3.3: sustituye las listas, sin duplicados, y lo anota."""
    torneo = torneo_base(8)
    marcar_ausencias(torneo, "1", ["E02", "E02"], ["J01"], MOMENTO)
    marcar_ausencias(torneo, "1", ["E03"], [], MOMENTO)
    assert torneo.ronda("1").ausentes.equipos == ["E03"]
    assert torneo.ronda("1").ausentes.jueces == []
    assert "Equipo 3" in _textos(torneo, "1", motivos.ESTADO)[-1]


def test_marcar_ausencias_errores() -> None:
    """§3.3: ni swings ni ids inexistentes; no con el draw aprobado."""
    torneo = _aprobada()
    with pytest.raises(ErrorDominio):
        marcar_ausencias(torneo, "1", ["E01"], [], MOMENTO)
    torneo.ronda("1").estado = EstadoRonda.BORRADOR
    with pytest.raises(ErrorDominio):
        marcar_ausencias(torneo, "1", ["E99"], [], MOMENTO)
    with pytest.raises(ErrorDominio):
        marcar_ausencias(torneo, "1", [], ["J99"], MOMENTO)


# ── Aprobar y desbloquear (§4.10, C4, C5, R15) ─────────────────────────────


def test_generar_y_aprobar() -> None:
    """§4.10: generar deja BORRADOR y aprobar pasa a APROBADA (proyectable)."""
    torneo = torneo_base(8)
    generar_draw(torneo, "1", 1, MOMENTO)
    assert not proyectable(torneo.ronda("1"))
    aprobar(torneo, "1", MOMENTO)
    assert torneo.ronda("1").estado is EstadoRonda.APROBADA
    assert proyectable(torneo.ronda("1"))


def test_aprobar_solo_desde_borrador() -> None:
    """§4.10: sin draw o ya aprobada no se aprueba."""
    torneo = torneo_base(8)
    with pytest.raises(ErrorDominio):
        aprobar(torneo, "1", MOMENTO)
    generar_draw(torneo, "1", 1, MOMENTO)
    aprobar(torneo, "1", MOMENTO)
    with pytest.raises(ErrorDominio):
        aprobar(torneo, "1", MOMENTO)


def test_aprobar_bloqueado_si_no_cuadra_con_ausencias() -> None:
    """C4: un equipo marcado ausente dentro del draw impide aprobar."""
    torneo = torneo_base(8)
    generar_draw(torneo, "1", 1, MOMENTO)
    marcar_ausencias(torneo, "1", ["E01"], [], MOMENTO)
    with pytest.raises(ErrorDominio):
        aprobar(torneo, "1", MOMENTO)
    assert torneo.ronda("1").estado is EstadoRonda.BORRADOR


def test_desbloquear_sin_resultados() -> None:
    """§4.10: APROBADA → BORRADOR."""
    torneo = _aprobada()
    desbloquear(torneo, "1", MOMENTO)
    assert torneo.ronda("1").estado is EstadoRonda.BORRADOR
    with pytest.raises(ErrorDominio):
        desbloquear(torneo, "1", MOMENTO)


def test_desbloquear_con_resultados_exige_borrarlos() -> None:
    """§4.10, R15: con resultados solo se desbloquea borrándolos (también ausencias congeladas)."""
    torneo = _aprobada(9)
    _guardar(torneo, "S1")
    _guardar(torneo, "S2")
    ronda = torneo.ronda("1")
    assert ronda.estado is EstadoRonda.CERRADA
    with pytest.raises(ErrorDominio):
        desbloquear(torneo, "1", MOMENTO)
    assert ronda.sala("S1").resultado is not None
    desbloquear(torneo, "1", MOMENTO, borrar_resultados=True)
    assert ronda.estado is EstadoRonda.BORRADOR
    assert all(s.resultado is None for s in ronda.salas)
    assert ronda.ausentes.oradores == {}


def test_no_desbloquear_si_la_siguiente_tiene_draw() -> None:
    """C5: con draw en una ronda posterior no se desbloquea."""
    torneo = torneo_base(8)
    jugar_ronda(torneo, "1", SALAS_8)
    generar_draw(torneo, "2", 1, MOMENTO)
    assert rondas_posteriores_con_draw(torneo, "1") == [torneo.ronda("2")]
    assert avisos_posteriores(torneo, "1") == [
        "El draw de Ronda 2 se generó con los resultados anteriores y no se rehace solo. "
        "Sigue en borrador: puedes regenerarlo."
    ]
    assert avisos_posteriores(torneo, "2") == []
    with pytest.raises(ErrorDominio):
        desbloquear(torneo, "1", MOMENTO, borrar_resultados=True)
    assert torneo.ronda("1").estado is EstadoRonda.CERRADA


# ── Resultados (§6) ────────────────────────────────────────────────────────


def test_guardar_sala_y_cerrar_al_completar() -> None:
    """§6.1: se guarda sala a sala; con todas completas la ronda pasa a CERRADA."""
    torneo = _aprobada()
    hecho = _guardar(torneo, "S1")
    assert hecho.guardado
    assert torneo.ronda("1").estado is EstadoRonda.APROBADA
    assert _textos(torneo, "1", motivos.RESULTADO)[-1].endswith("guardado.")
    _guardar(torneo, "S2")
    assert torneo.ronda("1").estado is EstadoRonda.CERRADA


def test_errores_no_guardan() -> None:
    """§6.2: con errores no se guarda nada."""
    torneo = _aprobada()
    entrada = entrada_sala(torneo, "1", "S1", [1, 1, 3, 4], COHERENTES)
    hecho = guardar_resultado_sala(torneo, "1", "S1", entrada, MOMENTO, aceptar_avisos=True)
    assert not hecho.guardado
    assert hecho.validacion.errores
    assert torneo.ronda("1").sala("S1").resultado is None


def test_avisos_piden_confirmacion() -> None:
    """§6.3: con avisos solo se guarda al aceptarlos; quedan en el resultado y en motivos."""
    torneo = _aprobada()
    incoherentes = [(75, 75), (77, 77), (76, 76), (78, 78)]
    hecho = _guardar(torneo, "S1", incoherentes)
    assert not hecho.guardado and hecho.validacion.avisos
    assert torneo.ronda("1").sala("S1").resultado is None
    hecho = _guardar(torneo, "S1", incoherentes, aceptar=True)
    assert hecho.guardado
    assert torneo.ronda("1").sala("S1").resultado.avisos == hecho.validacion.avisos
    assert _textos(torneo, "1", motivos.AVISO)


def test_guardar_exige_draw_aprobado() -> None:
    """§6: no se meten resultados en un borrador."""
    torneo = _aprobada()
    torneo.ronda("1").estado = EstadoRonda.BORRADOR
    with pytest.raises(ErrorDominio):
        _guardar(torneo, "S1")


def test_corregir_ronda_cerrada() -> None:
    """§6.5: una ronda cerrada admite correcciones y sigue cerrada."""
    torneo = _aprobada()
    _guardar(torneo, "S1")
    _guardar(torneo, "S2")
    hecho = _guardar(torneo, "S1", [(80, 80), (77, 77), (76, 76), (75, 75)])
    assert hecho.guardado
    assert torneo.ronda("1").estado is EstadoRonda.CERRADA
    assert _textos(torneo, "1", motivos.RESULTADO)[-1].endswith("corregido.")


def test_cierre_congela_oradores_de_ausentes() -> None:
    """§4.2, C2: al cerrar se congelan los oradores de cada equipo ausente."""
    torneo = _aprobada(9)
    _guardar(torneo, "S1")
    _guardar(torneo, "S2")
    assert torneo.ronda("1").ausentes.oradores == {"E09": ["O17", "O18"]}


def test_sala_completa_clasificatoria_y_final() -> None:
    """§6.1, §6.4: completa con 4 puestos y 8 puntos; en la final basta el ganador."""
    torneo = _aprobada()
    ronda = torneo.ronda("1")
    sala = ronda.sala("S1")
    assert not sala_completa(ronda, sala)
    sala.resultado = ResultadoSala(puestos={"E01": 1, "E02": 2, "E03": 3, "E04": 4})
    assert not sala_completa(ronda, sala)
    poner_resultado(torneo, "1", "S1", [1, 2, 3, 4], COHERENTES)
    assert sala_completa(ronda, sala)
    final = poner_draw(torneo, "F", [["E01", "E02", "E03", "E04"]])
    final.salas[0].resultado = ResultadoSala(puestos={"E03": 1})
    assert sala_completa(final, final.salas[0])


# ── Final y siguiente paso (§7, §6.4, §11) ─────────────────────────────────


def test_finalistas_y_ganador() -> None:
    """§7, §6.4: finalistas al cerrar las clasificatorias; ganador cuando se registra."""
    torneo = torneo_base(8, rondas=1)
    assert finalistas_marcados(torneo) == []
    assert not todas_clasificatorias_cerradas(torneo)
    jugar_ronda(torneo, "1", SALAS_8)
    assert todas_clasificatorias_cerradas(torneo)
    assert len(finalistas_marcados(torneo)) == 4
    generar_draw(torneo, "F", 3, MOMENTO)
    assert set(finalistas_marcados(torneo)) == set(torneo.ronda("F").salas[0].equipos())
    assert ganador_final(torneo) is None
    aprobar(torneo, "F", MOMENTO)
    ganador = torneo.ronda("F").salas[0].posiciones["BG"]
    entrada = EntradaResultado(puestos={ganador: "1"})
    hecho = guardar_resultado_sala(torneo, "F", "S1", entrada, MOMENTO, aceptar_avisos=False)
    assert hecho.guardado
    assert ganador_final(torneo) == ganador
    assert torneo.ronda("F").estado is EstadoRonda.CERRADA


def test_proyectable_aprobada_o_cerrada() -> None:
    """§9, C18: se proyecta aprobada o cerrada, nunca en borrador ni sin draw."""
    torneo = torneo_base(8)
    ronda = torneo.ronda("1")
    estados = {}
    for estado in EstadoRonda:
        ronda.estado = estado
        estados[estado] = proyectable(ronda)
    assert estados == {
        EstadoRonda.SIN_DRAW: False,
        EstadoRonda.BORRADOR: False,
        EstadoRonda.APROBADA: True,
        EstadoRonda.CERRADA: True,
    }


def test_siguiente_paso_a_lo_largo_del_torneo() -> None:
    """§11: el aviso de siguiente paso sigue el estado del torneo."""
    vacio = torneo_base(0)
    assert siguiente_paso(vacio).destino == "participantes"
    torneo = torneo_base(8, rondas=1)
    paso = siguiente_paso(torneo)
    assert (paso.texto, paso.clave) == ("Marca ausencias y genera el draw de la Ronda 1", "1")
    generar_draw(torneo, "1", 1, MOMENTO)
    assert siguiente_paso(torneo).texto == "Revisa y aprueba el draw de la Ronda 1"
    aprobar(torneo, "1", MOMENTO)
    assert siguiente_paso(torneo).texto == "Faltan resultados de 2 salas de la Ronda 1"
    _guardar(torneo, "S1")
    assert siguiente_paso(torneo).texto == "Falta el resultado de 1 sala de la Ronda 1"
    _guardar(torneo, "S2")
    assert siguiente_paso(torneo).texto == "Genera el draw de la Final"
    generar_draw(torneo, "F", 1, MOMENTO)
    aprobar(torneo, "F", MOMENTO)
    assert siguiente_paso(torneo).texto == "Registra el ganador de la Final"
    ganador = torneo.ronda("F").salas[0].posiciones["AG"]
    entrada = EntradaResultado(puestos={ganador: "1"})
    guardar_resultado_sala(torneo, "F", "S1", entrada, MOMENTO, aceptar_avisos=False)
    paso = siguiente_paso(torneo)
    assert (paso.texto, paso.destino) == (
        "Torneo terminado: consulta la clasificación",
        "clasificacion",
    )
