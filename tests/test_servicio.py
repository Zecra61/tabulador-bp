"""Casos de uso de `servicio.py`: estados, copias, recuperación y avisos (§4.10, §6.5, §10)."""

from datetime import datetime, timedelta

import pytest

from tabulador.dominio.modelo import CLAVE_FINAL, EstadoRonda
from tabulador.servicio import (
    EntradaResultado,
    ErrorDominio,
    ErrorTorneoIlegible,
    FormularioTorneo,
    Servicio,
)


class RelojFalso:
    def __init__(self):
        self.ahora = datetime(2026, 11, 20, 14, 0, 0)

    def __call__(self):
        self.ahora += timedelta(seconds=1)
        return self.ahora


def semillas_fijas():
    contador = iter(range(1000, 100000))
    return lambda: next(contador)


@pytest.fixture
def servicio(tmp_path):
    return Servicio(
        tmp_path / "torneos",
        tmp_path / "participantes",
        reloj=RelojFalso(),
        semillas=semillas_fijas(),
    )


def crear(servicio, equipos=8, jueces=2):
    texto = "\n".join(f"Equipo {i};A{i};B{i}" for i in range(1, equipos + 1))
    texto_j = "\n".join(f"Juez {i};10" for i in range(1, jueces + 1))
    return servicio.crear_torneo(
        FormularioTorneo(fecha="2026-11-20", equipos_pegados=texto, jueces_pegados=texto_j)
    )


def entrada_coherente(servicio, tid, clave, sala_id):
    """1.º AG … 4.º BO con puntos decrecientes y sin avisos."""
    torneo = servicio.cargar(tid)
    sala = torneo.ronda(clave).sala(sala_id)
    puestos, oradores = {}, {}
    for i, equipo_id in enumerate(sala.equipos()):
        o1, o2 = torneo.equipo(equipo_id).oradores
        puestos[equipo_id] = str(i + 1)
        oradores[equipo_id] = [(o1, str(80 - 2 * i)), (o2, str(80 - 2 * i))]
    return EntradaResultado(puestos=puestos, oradores=oradores)


def cerrar_ronda(servicio, tid, clave):
    servicio.generar_draw(tid, clave)
    servicio.aprobar_draw(tid, clave)
    for sala in servicio.cargar(tid).ronda(clave).salas:
        hecho = servicio.guardar_resultados_sala(
            tid, clave, sala.id, entrada_coherente(servicio, tid, clave, sala.id)
        )
        assert hecho.guardado, hecho.validacion


def test_crear_torneo_crea_carpeta_y_copia(servicio):
    """§11: crear el torneo crea su carpeta, torneo.json y la primera copia."""
    tid = crear(servicio)
    assert tid == "2026-11-20-i-torneo-interno"
    assert (servicio.raiz_torneos / tid / "torneo.json").is_file()
    assert [c.descripcion for c in servicio.listar_copias(tid)] == ["Torneo creado"]
    assert servicio.listar_torneos()[0].id == tid


def test_transiciones_validas(servicio):
    """§4.10: sin draw → borrador → aprobada → cerrada."""
    tid = crear(servicio)
    assert servicio.cargar(tid).ronda("1").estado is EstadoRonda.SIN_DRAW
    servicio.generar_draw(tid, "1")
    assert servicio.cargar(tid).ronda("1").estado is EstadoRonda.BORRADOR
    servicio.aprobar_draw(tid, "1")
    assert servicio.cargar(tid).ronda("1").estado is EstadoRonda.APROBADA
    for sala in servicio.cargar(tid).ronda("1").salas:
        servicio.guardar_resultados_sala(
            tid, "1", sala.id, entrada_coherente(servicio, tid, "1", sala.id)
        )
    assert servicio.cargar(tid).ronda("1").estado is EstadoRonda.CERRADA


def test_transiciones_invalidas_no_tocan_el_disco(servicio):
    """§4.1, §4.10: operaciones no permitidas lanzan ErrorDominio y no dejan copia."""
    tid = crear(servicio)
    copias = len(servicio.listar_copias(tid))
    with pytest.raises(ErrorDominio):
        servicio.generar_draw(tid, "2")  # la ronda 1 no está cerrada
    with pytest.raises(ErrorDominio):
        servicio.aprobar_draw(tid, "1")  # no hay draw
    with pytest.raises(ErrorDominio):
        servicio.generar_draw(tid, CLAVE_FINAL)
    assert len(servicio.listar_copias(tid)) == copias
    servicio.generar_draw(tid, "1")
    servicio.aprobar_draw(tid, "1")
    with pytest.raises(ErrorDominio):
        servicio.generar_draw(tid, "1")  # aprobada: hay que desbloquear
    equipos = servicio.cargar(tid).ronda("1").salas[0].equipos()
    with pytest.raises(ErrorDominio):
        servicio.intercambiar_equipos(tid, "1", equipos[0], equipos[1])


def test_desbloquear_con_resultados_exige_borrarlos_y_copia_antes(servicio):
    """§4.10, R15: con resultados solo se desbloquea borrándolos, con copia previa."""
    tid = crear(servicio)
    servicio.generar_draw(tid, "1")
    servicio.aprobar_draw(tid, "1")
    sala = servicio.cargar(tid).ronda("1").salas[0]
    servicio.guardar_resultados_sala(
        tid, "1", sala.id, entrada_coherente(servicio, tid, "1", sala.id)
    )
    with pytest.raises(ErrorDominio):
        servicio.desbloquear_draw(tid, "1")
    servicio.desbloquear_draw(tid, "1", borrar_resultados=True)
    ronda = servicio.cargar(tid).ronda("1")
    assert ronda.estado is EstadoRonda.BORRADOR
    assert all(s.resultado is None for s in ronda.salas)
    descripciones = [c.descripcion for c in servicio.listar_copias(tid)]
    assert descripciones[0] == "Draw desbloqueado · Ronda 1"
    assert descripciones[1] == "Antes de borrar resultados · Ronda 1"


def test_resultado_con_errores_o_avisos_sin_aceptar_no_se_guarda(servicio):
    """§6.2, §6.3: con errores no se guarda; con avisos solo tras aceptar."""
    tid = crear(servicio)
    servicio.generar_draw(tid, "1")
    servicio.aprobar_draw(tid, "1")
    sala = servicio.cargar(tid).ronda("1").salas[0]
    copias = len(servicio.listar_copias(tid))
    mala = entrada_coherente(servicio, tid, "1", sala.id)
    mala.puestos[sala.equipos()[0]] = "2"  # puesto repetido
    hecho = servicio.guardar_resultados_sala(tid, "1", sala.id, mala)
    assert not hecho.guardado and hecho.validacion.errores
    # Aviso: el 1.º con menos puntos que el 2.º.
    con_aviso = entrada_coherente(servicio, tid, "1", sala.id)
    primero, segundo = sala.equipos()[:2]
    con_aviso.puestos[primero], con_aviso.puestos[segundo] = "2", "1"
    hecho = servicio.guardar_resultados_sala(tid, "1", sala.id, con_aviso)
    assert not hecho.guardado and hecho.validacion.avisos
    assert len(servicio.listar_copias(tid)) == copias
    hecho = servicio.guardar_resultados_sala(tid, "1", sala.id, con_aviso, aceptar_avisos=True)
    assert hecho.guardado
    assert servicio.cargar(tid).ronda("1").sala(sala.id).resultado.avisos


def test_corregir_con_draw_posterior_avisa(servicio):
    """§6.5: corregir la ronda 1 con el draw de la 2 ya hecho avisa (y ofrece regenerar)."""
    tid = crear(servicio)
    cerrar_ronda(servicio, tid, "1")
    servicio.generar_draw(tid, "2")
    sala = servicio.cargar(tid).ronda("1").salas[0]
    hecho = servicio.guardar_resultados_sala(
        tid, "1", sala.id, entrada_coherente(servicio, tid, "1", sala.id)
    )
    assert hecho.guardado
    assert len(hecho.posteriores) == 1
    aviso = hecho.posteriores[0]
    assert aviso.clave == "2" and aviso.borrador
    assert "Ronda 2" in aviso.texto and "regenerarlo" in aviso.texto


def test_restaurar_copia_con_torneo_danado(servicio):
    """§10: se puede restaurar una copia aunque torneo.json esté dañado; antes se copia."""
    tid = crear(servicio)
    servicio.generar_draw(tid, "1")
    ruta = servicio.raiz_torneos / tid / "torneo.json"
    ruta.write_text("{ roto", encoding="utf-8")
    with pytest.raises(ErrorTorneoIlegible):
        servicio.cargar(tid)
    primera = servicio.listar_copias(tid)[-1]
    servicio.restaurar_copia(tid, primera.nombre)
    assert servicio.cargar(tid).ronda("1").estado is EstadoRonda.SIN_DRAW
    assert servicio.listar_copias(tid)[1].descripcion == "Antes de restaurar una copia"


def test_recuperar_copia_valida_aparta_el_danado(servicio):
    """§10, C14: con torneo.json ilegible se abre la copia válida más reciente."""
    tid = crear(servicio)
    servicio.generar_draw(tid, "1")
    ruta = servicio.raiz_torneos / tid / "torneo.json"
    ruta.write_text("no es json", encoding="utf-8")
    copia = servicio.copia_valida_mas_reciente(tid)
    assert copia is not None
    servicio.recuperar_copia_valida(tid)
    assert servicio.cargar(tid).ronda("1").estado is EstadoRonda.BORRADOR
    assert list((servicio.raiz_torneos / tid / "ilegibles").iterdir())


def test_id_de_torneo_no_sale_de_la_raiz(servicio):
    """Seguridad: un id con «..» no da acceso a otras carpetas."""
    crear(servicio)
    with pytest.raises(ErrorDominio):
        servicio.cargar("../participantes")


def test_exportar_dos_veces_no_pisa(servicio):
    """Arquitectura §6: dos exportaciones seguidas dan dos ficheros."""
    tid = crear(servicio)
    primera = servicio.exportar_excel(tid)
    segunda = servicio.exportar_excel(tid)
    assert primera != segunda and primera.is_file() and segunda.is_file()


def test_siguiente_paso_avanza(servicio):
    """§11: el siguiente paso cambia según el estado y apunta a la ronda."""
    tid = crear(servicio)
    paso = servicio.siguiente_paso(tid)
    assert paso.destino == "ronda" and paso.clave == "1"
    cerrar_ronda(servicio, tid, "1")
    paso = servicio.siguiente_paso(tid)
    assert paso.clave == "2"
