"""Rutas web con el cliente de pruebas de Flask y un Servicio real (docs/pruebas.md §1).

Se recorre un torneo completo por la interfaz (14 equipos pegados, 4 jueces) y
en cada estado se piden todas las páginas. Además: sin recursos de internet,
proyección sin datos internos, /salud, errores para humanos y recuperación.
"""

from __future__ import annotations

import itertools
import re
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from tabulador import config
from tabulador.dominio.modelo import Sala, Torneo
from tabulador.servicio import Servicio
from tabulador.web.app import crear_app

RAIZ_WEB = Path(__file__).resolve().parent.parent / "tabulador" / "web"

EQUIPOS = "\n".join(f"Equipo {i}\tOradora {i}A\tOrador {i}B" for i in range(1, 15))
JUECES = "juez\tnota_inicial\nAbel de la Prueba\t10\nBegoña Prueba\t9\nCelia\t8\nDafne\t7"


# ── Preparación ────────────────────────────────────────────────────────────


def reloj_que_avanza():
    """Reloj fijo que avanza un segundo por llamada (copias ordenadas y reproducibles)."""
    segundos = itertools.count()
    inicio = datetime(2026, 11, 20, 14, 0, 0)
    return lambda: inicio + timedelta(seconds=next(segundos))


@pytest.fixture
def servicio(tmp_path):
    return Servicio(
        tmp_path / "torneos",
        tmp_path / "participantes",
        reloj=reloj_que_avanza(),
        semillas=itertools.count(1).__next__,
    )


@pytest.fixture
def cerrados():
    return []


@pytest.fixture
def cliente(servicio, cerrados):
    app = crear_app(servicio, al_cerrar=lambda: cerrados.append(True))
    app.testing = True
    return app.test_client()


def formulario_nuevo(equipos: str = EQUIPOS, jueces: str = JUECES, accion: str = "crear"):
    return {
        "organizador": "Club de debate",
        "nombre": "Torneo de prueba",
        "fecha": "2026-11-20",
        "rondas_clasificatorias": "2",
        "salas": "",
        "horario_1": "14:00–16:00",
        "horario_2": "16:00–18:00",
        "horario_F": "18:00–20:00",
        "puntos_1": "3",
        "puntos_2": "2",
        "puntos_3": "1",
        "puntos_4": "0",
        "orador_min": "50",
        "orador_max": "100",
        "puntos_ausencia": "50",
        "evitar_repeticiones": "1",
        "equilibrar_posiciones": "1",
        "premios_orador": "5",
        "origen": "pegar",
        "equipos_pegados": equipos,
        "jueces_pegados": jueces,
        "accion": accion,
    }


def crear_torneo(cliente, **campos) -> str:
    respuesta = cliente.post("/nuevo", data=formulario_nuevo(**campos))
    assert respuesta.status_code == 302, respuesta.get_data(as_text=True)[:500]
    return re.search(r"/t/([^/]+)/", respuesta.headers["Location"]).group(1)


def url_ronda(tid: str, clave: str, accion: str = "") -> str:
    return f"/t/{tid}/ronda/{clave}/{accion}"


def post_ok(cliente, url: str, datos: dict | None = None) -> None:
    """POST que debe acabar en redirección sin mensaje de error."""
    respuesta = cliente.post(url, data=datos or {})
    assert respuesta.status_code == 302, (url, respuesta.get_data(as_text=True)[:800])
    siguiente = cliente.get(respuesta.headers["Location"])
    assert "mensaje-error" not in siguiente.get_data(as_text=True), url


def datos_sala(torneo: Torneo, sala: Sala, *, solo_ganador: bool = False) -> dict[str, str]:
    """Formulario de una sala tal como lo enviaría la interfaz (AG 1.º … BO 4.º)."""
    datos: dict[str, str] = {}
    for i, eid in enumerate(sala.equipos()):
        o1, o2 = torneo.equipo(eid).oradores
        ganador = i == 0
        datos[f"puesto_{eid}"] = str(i + 1) if ganador or not solo_ganador else ""
        datos[f"orador_{eid}_1"] = o1
        datos[f"orador_{eid}_2"] = o2
        puntos = "" if solo_ganador else str(80 - i)
        datos[f"puntos_{eid}_1"] = puntos
        datos[f"puntos_{eid}_2"] = puntos
    return datos


def guardar_sala(cliente, servicio, tid: str, clave: str, sala: Sala, **opciones) -> None:
    torneo = servicio.cargar(tid)
    post_ok(
        cliente,
        url_ronda(tid, clave, f"resultados/{sala.id}"),
        datos_sala(torneo, sala, **opciones),
    )


def comprobar_paginas(cliente, servicio, tid: str) -> None:
    """GET de todas las páginas del torneo en su estado actual → 200."""
    torneo = servicio.cargar(tid)
    urls = ["/", "/nuevo"] + [
        f"/t/{tid}/{pagina}"
        for pagina in (
            "",
            "participantes",
            "jueces",
            "clasificacion",
            "oradores",
            "copias",
            "exportar",
        )
    ]
    for ronda in torneo.rondas:
        urls.append(url_ronda(tid, ronda.clave))
        if ronda.estado.value in ("aprobada", "cerrada"):
            urls.append(url_ronda(tid, ronda.clave, "proyectar"))
    for url in urls:
        respuesta = cliente.get(url)
        texto = respuesta.get_data(as_text=True)
        assert respuesta.status_code == 200, (url, respuesta.status_code, texto[:800])
        assert "Traceback" not in texto


def jugar_ronda_clasificatoria(cliente, servicio, tid: str, clave: str) -> None:
    post_ok(cliente, url_ronda(tid, clave, "generar"))
    post_ok(cliente, url_ronda(tid, clave, "aprobar"))
    for sala in servicio.cargar(tid).ronda(clave).salas:
        guardar_sala(cliente, servicio, tid, clave, sala)


# ── Recorrido completo ─────────────────────────────────────────────────────


def test_torneo_sin_participantes(cliente, servicio):
    tid = crear_torneo(cliente, equipos="", jueces="")
    comprobar_paginas(cliente, servicio, tid)
    assert "Añade participantes" in cliente.get(f"/t/{tid}/").get_data(as_text=True)


def test_recorrido_completo_por_estados(cliente, servicio):
    vista = cliente.post("/nuevo", data=formulario_nuevo(accion="previsualizar"))
    assert vista.status_code == 200
    assert "14</strong> equipos" in vista.get_data(as_text=True)

    tid = crear_torneo(cliente)
    comprobar_paginas(cliente, servicio, tid)  # recién creado

    torneo = servicio.cargar(tid)
    ausente = torneo.equipos_reales()[0].id
    juez_fuera = torneo.jueces[-1].id
    post_ok(cliente, url_ronda(tid, "1", "ausencias"), {"equipo": ausente, "juez": juez_fuera})
    comprobar_paginas(cliente, servicio, tid)  # con ausencias

    post_ok(cliente, url_ronda(tid, "1", "generar"))
    comprobar_paginas(cliente, servicio, tid)  # borrador
    pagina = cliente.get(url_ronda(tid, "1")).get_data(as_text=True)
    assert 'data-intercambio="equipos"' in pagina
    assert "Swing" in pagina  # 13 presentes → swings

    ronda = servicio.cargar(tid).ronda("1")
    a, b = ronda.salas[0].equipos()[0], ronda.salas[1].equipos()[0]
    post_ok(cliente, url_ronda(tid, "1", "intercambiar-equipos"), {"a": a, "b": b})
    assert servicio.cargar(tid).ronda("1").sala_de_equipo(a).id == ronda.salas[1].id
    post_ok(cliente, url_ronda(tid, "1", "resortear"), {"sala": ronda.salas[0].id})

    post_ok(cliente, url_ronda(tid, "1", "aprobar"))
    comprobar_paginas(cliente, servicio, tid)  # aprobada

    salas = servicio.cargar(tid).ronda("1").salas
    guardar_sala(cliente, servicio, tid, "1", salas[0])
    comprobar_paginas(cliente, servicio, tid)  # resultados parciales
    assert "Borrar los resultados de esta ronda" in cliente.get(url_ronda(tid, "1")).get_data(
        as_text=True
    )

    for sala in salas[1:]:
        guardar_sala(cliente, servicio, tid, "1", sala)
    assert servicio.cargar(tid).ronda("1").estado.value == "cerrada"
    comprobar_paginas(cliente, servicio, tid)  # ronda cerrada
    assert "ausente" in cliente.get(url_ronda(tid, "1")).get_data(as_text=True)

    post_ok(cliente, url_ronda(tid, "2", "generar"))
    comprobar_paginas(cliente, servicio, tid)  # siguiente ronda en borrador
    assert "Posiciones repetidas:" in cliente.get(url_ronda(tid, "2")).get_data(as_text=True)
    post_ok(cliente, url_ronda(tid, "2", "aprobar"))
    for sala in servicio.cargar(tid).ronda("2").salas:
        guardar_sala(cliente, servicio, tid, "2", sala)
    comprobar_paginas(cliente, servicio, tid)  # clasificatorias cerradas

    post_ok(cliente, url_ronda(tid, "F", "generar"))
    comprobar_paginas(cliente, servicio, tid)  # final generada
    post_ok(cliente, url_ronda(tid, "F", "aprobar"))
    comprobar_paginas(cliente, servicio, tid)  # final aprobada

    final = servicio.cargar(tid).ronda("F").salas[0]
    guardar_sala(cliente, servicio, tid, "F", final, solo_ganador=True)
    assert servicio.ganador_final(tid) == final.equipos()[0]
    comprobar_paginas(cliente, servicio, tid)  # final con ganador
    assert "Ganador" in cliente.get(f"/t/{tid}/").get_data(as_text=True)


def test_generar_aplica_las_ausencias_sin_guardar(cliente, servicio):
    """§3.3: «Generar draw» envía también las casillas de ausencias: un solo POST basta."""
    tid = crear_torneo(cliente)
    pagina = cliente.get(url_ronda(tid, "1")).get_data(as_text=True)
    assert 'form="form-ausencias"' in pagina and 'id="form-ausencias"' in pagina
    torneo = servicio.cargar(tid)
    ausente = torneo.equipos_reales()[0].id
    post_ok(cliente, url_ronda(tid, "1", "generar"), {"con_ausencias": "1", "equipo": ausente})
    ronda = servicio.cargar(tid).ronda("1")
    assert ronda.ausentes.equipos == [ausente]
    assert ronda.sala_de_equipo(ausente) is None
    assert ronda.estado.value == "borrador"

    # «Regenerar» en borrador: desmarcar la casilla vuelve a meter al equipo.
    pagina = cliente.get(url_ronda(tid, "1")).get_data(as_text=True)
    assert "data-confirmar=" in pagina and ">Regenerar</button>" in pagina
    post_ok(cliente, url_ronda(tid, "1", "generar"), {"con_ausencias": "1"})
    ronda = servicio.cargar(tid).ronda("1")
    assert ronda.ausentes.equipos == []
    assert ronda.sala_de_equipo(ausente) is not None


def test_operaciones_de_jueces_en_borrador(cliente, servicio):
    tid = crear_torneo(cliente)
    post_ok(cliente, url_ronda(tid, "1", "generar"))
    ronda = servicio.cargar(tid).ronda("1")
    j1, j2 = ronda.salas[0].jueces.presidente, ronda.salas[1].jueces.presidente
    post_ok(cliente, url_ronda(tid, "1", "intercambiar-jueces"), {"a": j1, "b": j2})
    assert servicio.cargar(tid).ronda("1").salas[0].jueces.presidente == j2
    post_ok(cliente, url_ronda(tid, "1", "quitar-juez"), {"juez": j1})
    assert j1 in servicio.jueces_libres(tid, "1")
    post_ok(cliente, url_ronda(tid, "1", "anadir-juez"), {"juez": j1, "sala": ronda.salas[0].id})
    post_ok(cliente, url_ronda(tid, "1", "presidente"), {"sala": ronda.salas[0].id, "juez": j1})
    assert servicio.cargar(tid).ronda("1").salas[0].jueces.presidente == j1
    post_ok(cliente, url_ronda(tid, "1", "mover-juez"), {"juez": j1, "sala": ronda.salas[2].id})
    otro_nombre = servicio.cargar(tid).datos.salas[1]
    post_ok(
        cliente,
        url_ronda(tid, "1", "nombre-sala"),
        {"sala": ronda.salas[0].id, "nombre": otro_nombre},
    )
    assert servicio.cargar(tid).ronda("1").salas[0].nombre == otro_nombre


def test_resultados_con_errores_y_avisos(cliente, servicio):
    tid = crear_torneo(cliente)
    post_ok(cliente, url_ronda(tid, "1", "generar"))
    post_ok(cliente, url_ronda(tid, "1", "aprobar"))
    torneo = servicio.cargar(tid)
    sala = torneo.ronda("1").salas[0]
    url = url_ronda(tid, "1", f"resultados/{sala.id}")

    datos = datos_sala(torneo, sala)
    datos[f"puesto_{sala.equipos()[1]}"] = "1"  # puesto repetido
    datos[f"puntos_{sala.equipos()[0]}_1"] = "77"
    respuesta = cliente.post(url, data=datos)
    texto = respuesta.get_data(as_text=True)
    assert respuesta.status_code == 200
    assert "mensaje-error" in texto
    assert 'value="77"' in texto  # se conserva lo escrito
    assert servicio.cargar(tid).ronda("1").salas[0].resultado is None

    datos = datos_sala(torneo, sala)
    ultimo = sala.equipos()[-1]
    datos[f"puntos_{ultimo}_1"] = datos[f"puntos_{ultimo}_2"] = "99"  # 4.º con más puntos
    respuesta = cliente.post(url, data=datos)
    assert "Guardar igualmente" in respuesta.get_data(as_text=True)
    assert servicio.cargar(tid).ronda("1").salas[0].resultado is None
    post_ok(cliente, url, {**datos, "aceptar_avisos": "1"})
    assert servicio.cargar(tid).ronda("1").salas[0].resultado is not None


def test_corregir_con_draw_posterior_enlaza_la_ronda(cliente, servicio):
    """§6.5: tras corregir la ronda 1 con el draw de la 2 hecho, se enlaza la 2."""
    tid = crear_torneo(cliente)
    jugar_ronda_clasificatoria(cliente, servicio, tid, "1")
    post_ok(cliente, url_ronda(tid, "2", "generar"))
    sala = servicio.cargar(tid).ronda("1").salas[0]
    respuesta = cliente.post(
        url_ronda(tid, "1", f"resultados/{sala.id}"),
        data=datos_sala(servicio.cargar(tid), sala),
    )
    assert respuesta.status_code == 302
    assert "posteriores=1" in respuesta.headers["Location"]
    texto = cliente.get(respuesta.headers["Location"]).get_data(as_text=True)
    assert "Ronda 2 se generó con los resultados anteriores" in texto
    assert f'href="{url_ronda(tid, "2")}"' in texto
    assert "Ir a Ronda 2 y regenerarlo" in texto


def test_resultados_avisan_de_cambios_sin_guardar(cliente, servicio):
    """Los formularios de sala llevan data-avisar-cambios (aviso JS al salir u otra sala)."""
    tid = crear_torneo(cliente)
    post_ok(cliente, url_ronda(tid, "1", "generar"))
    post_ok(cliente, url_ronda(tid, "1", "aprobar"))
    texto = cliente.get(url_ronda(tid, "1")).get_data(as_text=True)
    salas = servicio.cargar(tid).ronda("1").salas
    assert texto.count("data-avisar-cambios") >= len(salas)


def test_nuevo_torneo_con_error_conserva_lo_escrito(cliente):
    """§2: si algo falla, el formulario vuelve con lo enviado (también lo pegado)."""
    datos = formulario_nuevo(accion="previsualizar")
    datos.update({"nombre": "Mi torneo", "puntos_1": "tres", "salas": "Aula A\nAula B"})
    respuesta = cliente.post("/nuevo", data=datos)
    texto = respuesta.get_data(as_text=True)
    assert respuesta.status_code == 200
    assert "mensaje-error" in texto
    assert 'value="Mi torneo"' in texto
    assert "Oradora 14A" in texto  # el texto pegado sigue ahí
    assert "Aula A\nAula B" in texto
    assert "16:00–18:00" in texto

    datos = formulario_nuevo(accion="crear")
    datos["nombre"] = "  "
    texto = cliente.post("/nuevo", data=datos).get_data(as_text=True)
    assert "mensaje-error" in texto and "Oradora 14A" in texto


def test_participantes_y_jueces(cliente, servicio):
    tid = crear_torneo(cliente, equipos="", jueces="")
    vista = cliente.post(
        f"/t/{tid}/participantes/pegar",
        data={"tipo": "equipos", "texto": EQUIPOS, "accion": "previsualizar"},
    )
    assert "Importar 14 equipos" in vista.get_data(as_text=True)
    post_ok(
        cliente,
        f"/t/{tid}/participantes/pegar",
        {"tipo": "equipos", "texto": EQUIPOS, "accion": "importar"},
    )
    post_ok(cliente, f"/t/{tid}/jueces", {"nombre": "Celia", "nota_inicial": "8,5"})
    torneo = servicio.cargar(tid)
    juez = torneo.jueces[0].id
    equipo = torneo.equipos_reales()[0]
    post_ok(cliente, f"/t/{tid}/renombrar", {"id": equipo.id, "nombre": "Equipo Uno"})
    post_ok(cliente, f"/t/{tid}/oradores/{equipo.oradores[0]}/sustituir", {"nombre": "Nueva"})
    post_ok(cliente, f"/t/{tid}/equipos", {"nombre": "Equipo 15", "orador_1": "X", "orador_2": "Y"})
    post_ok(cliente, f"/t/{tid}/jueces/{juez}/nota", {"nota_inicial": "9"})
    post_ok(cliente, f"/t/{tid}/valoraciones", {"juez": juez, "ronda": "1", "nota": "8"})
    texto = cliente.get(f"/t/{tid}/jueces").get_data(as_text=True)
    assert "8,5 (2)" in texto
    vid = servicio.cargar(tid).valoraciones[0].id
    post_ok(cliente, f"/t/{tid}/valoraciones/{vid}/borrar")
    assert "Nueva" in cliente.get(f"/t/{tid}/participantes").get_data(as_text=True)
    post_ok(cliente, f"/t/{tid}/equipos/{equipo.id}/retirar")  # nunca jugó: se borra (C8)
    post_ok(cliente, f"/t/{tid}/jueces/{juez}/retirar")
    assert "Nueva" not in cliente.get(f"/t/{tid}/participantes").get_data(as_text=True)
    comprobar_paginas(cliente, servicio, tid)


def test_ajustes_copias_y_exportar(cliente, servicio):
    tid = crear_torneo(cliente)
    datos = formulario_nuevo()
    datos.update(
        {"nombre": "Torneo renombrado", "rondas_clasificatorias": "3", "salas": "Aula 1\nAula 2"}
    )
    post_ok(cliente, f"/t/{tid}/ajustes", datos)
    torneo = servicio.cargar(tid)
    assert torneo.datos.nombre == "Torneo renombrado"
    assert len(torneo.rondas_clasificatorias()) == 3

    copia = servicio.listar_copias(tid)[-1]
    post_ok(cliente, f"/t/{tid}/copias/restaurar", {"nombre": copia.nombre})
    assert servicio.cargar(tid).datos.nombre == "Torneo de prueba"

    respuesta = cliente.post(f"/t/{tid}/exportar")
    assert respuesta.status_code == 302
    pagina = cliente.get(respuesta.headers["Location"]).get_data(as_text=True)
    assert ".xlsx" in pagina
    fichero = re.search(r"/t/[^/]+/exportes/([^\"]+\.xlsx)", pagina).group(1)
    descarga = cliente.get(f"/t/{tid}/exportes/{fichero}")
    assert descarga.status_code == 200
    assert descarga.data[:2] == b"PK"


# ── Proyección (§9) ────────────────────────────────────────────────────────


def test_proyeccion_sin_datos_internos(cliente, servicio):
    tid = crear_torneo(cliente)
    jugar_ronda_clasificatoria(cliente, servicio, tid, "1")
    post_ok(cliente, url_ronda(tid, "2", "generar"))
    post_ok(cliente, url_ronda(tid, "2", "aprobar"))
    for clave in ("1", "2"):
        texto = cliente.get(url_ronda(tid, clave, "proyectar")).get_data(as_text=True)
        minusculas = texto.lower()
        for palabra in ("puntos", "nota", "motivo", "aviso"):
            assert palabra not in minusculas, (clave, palabra)
        for motivo in servicio.cargar(tid).ronda(clave).motivos:
            assert motivo.texto not in texto
        assert "Pantalla completa" in texto
        assert "16:00–18:00" in texto or clave == "1"


def test_proyeccion_de_borrador_es_un_mensaje(cliente):
    tid = crear_torneo(cliente)
    post_ok(cliente, url_ronda(tid, "1", "generar"))
    respuesta = cliente.get(url_ronda(tid, "1", "proyectar"))
    assert respuesta.status_code == 400
    assert "aún no está aprobado" in respuesta.get_data(as_text=True)


# ── Errores, salud, cierre e internet ──────────────────────────────────────


def test_error_de_dominio_es_un_mensaje(cliente):
    tid = crear_torneo(cliente)
    respuesta = cliente.post(url_ronda(tid, "2", "generar"), follow_redirects=True)
    assert respuesta.status_code == 200
    assert "mensaje-error" in respuesta.get_data(as_text=True)
    respuesta = cliente.get("/t/no-existe/")
    assert respuesta.status_code == 400
    assert "Ese torneo no existe" in respuesta.get_data(as_text=True)


def test_errores_http_en_espanol(cliente):
    """Cualquier error HTTP, no solo 403/404/405, sale en español (arquitectura §8)."""
    from werkzeug.exceptions import RequestEntityTooLarge

    def demasiado_grande():
        raise RequestEntityTooLarge()

    cliente.application.add_url_rule("/prueba-413", "prueba_413", demasiado_grande)
    respuesta = cliente.get("/prueba-413")
    texto = respuesta.get_data(as_text=True)
    assert respuesta.status_code == 413
    assert "error 413" in texto
    assert "Request Entity Too Large" not in texto
    assert "Esa página no existe" in cliente.get("/no-hay-tal-pagina").get_data(as_text=True)


def test_error_inesperado_sin_traza(cliente, servicio, monkeypatch):
    def romper():
        raise RuntimeError("fallo interno")

    monkeypatch.setattr(servicio, "listar_torneos", romper)
    respuesta = cliente.get("/")
    texto = respuesta.get_data(as_text=True)
    assert respuesta.status_code == 500
    assert "error inesperado" in texto
    assert "fallo interno" not in texto and "Traceback" not in texto


def test_torneo_corrupto_ofrece_recuperar(cliente, servicio):
    tid = crear_torneo(cliente)
    post_ok(cliente, url_ronda(tid, "1", "generar"))
    (servicio.raiz_torneos / tid / "torneo.json").write_text("{ roto", encoding="utf-8")
    respuesta = cliente.get(f"/t/{tid}/")
    texto = respuesta.get_data(as_text=True)
    assert respuesta.status_code == 200
    assert "Abrir la copia válida más reciente" in texto
    assert "No se puede leer" in cliente.get("/").get_data(as_text=True)
    post_ok(cliente, f"/t/{tid}/recuperar")
    assert servicio.cargar(tid).ronda("1").estado.value == "borrador"


def test_salud_cerrar_y_logo(cliente, cerrados, tmp_path):
    respuesta = cliente.get("/salud")
    assert respuesta.get_data(as_text=True) == config.IDENTIDAD_SALUD
    assert respuesta.mimetype == "text/plain"

    respuesta = cliente.post("/cerrar")
    assert "Tabulador cerrado, ya puedes cerrar esta pestaña" in respuesta.get_data(as_text=True)
    assert cerrados == [True]

    cliente.application.config["LOGO"] = tmp_path / "no-hay-logo.png"
    assert cliente.get("/marca/logo.png").status_code == 404
    logo = tmp_path / "logo.png"
    logo.write_bytes(b"\x89PNG\r\n\x1a\n")
    cliente.application.config["LOGO"] = logo
    assert cliente.get("/marca/logo.png").status_code == 200


def test_rechaza_formularios_de_otras_webs(cliente):
    respuesta = cliente.post("/cerrar", headers={"Origin": "http://otra-web.example"})
    assert respuesta.status_code == 403


def test_sin_recursos_de_internet():
    ficheros = [
        f for carpeta in ("plantillas", "estaticos") for f in (RAIZ_WEB / carpeta).rglob("*")
    ]
    assert ficheros
    for fichero in ficheros:
        if not fichero.is_file():
            continue
        texto = fichero.read_text(encoding="utf-8")
        enlaces = re.findall(r"https?://[^\s\"'<>)]*", texto)
        externos = [e for e in enlaces if not e.startswith("http://127.0.0.1")]
        assert not externos, (fichero, externos)


# ── Mejoras tras el ensayo (U1–U8) ─────────────────────────────────────────


def _aprobar_ronda_1(cliente, tid: str) -> None:
    post_ok(cliente, url_ronda(tid, "1", "generar"))
    post_ok(cliente, url_ronda(tid, "1", "aprobar"))


def test_iron_por_la_web(cliente, servicio):
    """§6.1, U4: la casilla «ausente» y el 2.º discurso llegan al dominio y vuelven
    a pintarse marcados al abrir la ronda."""
    tid = crear_torneo(cliente)
    _aprobar_ronda_1(cliente, tid)
    torneo = servicio.cargar(tid)
    sala = torneo.ronda("1").salas[0]
    eid = sala.equipos()[1]
    o1, o2 = torneo.equipo(eid).oradores
    datos = datos_sala(torneo, sala)
    url = url_ronda(tid, "1", f"resultados/{sala.id}")

    sin_segundo = {**datos, f"ausente_{eid}_2": "1"}
    respuesta = cliente.post(url, data=sin_segundo)
    texto = respuesta.get_data(as_text=True)
    assert respuesta.status_code == 200
    assert "Faltan los puntos del 2.º discurso" in texto
    assert f'name="ausente_{eid}_2" value="1" id="ausente-{sala.id}-{eid}-2" ' in texto
    assert servicio.cargar(tid).ronda("1").salas[0].resultado is None

    post_ok(cliente, url, {**sin_segundo, f"segundo_{eid}_1": "78"})  # 79 + 78 > 78 + 78
    resultado = servicio.cargar(tid).ronda("1").salas[0].resultado
    assert resultado.iron[eid].discursos == [79, 78]
    assert resultado.oradores[eid] == {o1: 79, o2: 50}
    texto = cliente.get(url_ronda(tid, "1")).get_data(as_text=True)
    assert 'data-fila="2" checked' in texto
    assert f'name="segundo_{eid}_1" value="78"' in texto
    assert f'id="segundo-{sala.id}-{eid}-1" >' in texto  # visible: sin «hidden»


def test_no_presentado_por_la_web(cliente, servicio):
    """§4.11, U5: marcar, deshacer, volver a marcar y cerrar la ronda con el swing."""
    tid = crear_torneo(cliente)
    _aprobar_ronda_1(cliente, tid)
    sala = servicio.cargar(tid).ronda("1").salas[0]
    equipo = sala.equipos()[0]
    pagina = cliente.get(url_ronda(tid, "1")).get_data(as_text=True)
    assert "¿Un equipo no se presentó?" in pagina

    post_ok(cliente, url_ronda(tid, "1", "no-presentado"), {"equipo": equipo})
    ronda = servicio.cargar(tid).ronda("1")
    swing = ronda.ausentes.no_presentados[equipo]
    assert ronda.sala(sala.id).posiciones == {
        **sala.posiciones,
        sala.posicion_de(equipo): swing,
    }
    pagina = cliente.get(url_ronda(tid, "1")).get_data(as_text=True)
    assert "no se presentó: en su sitio juega" in pagina and ">Deshacer</button>" in pagina

    post_ok(cliente, url_ronda(tid, "1", "deshacer-no-presentado"), {"equipo": equipo})
    assert servicio.cargar(tid).ronda("1").sala(sala.id).posiciones == sala.posiciones

    post_ok(cliente, url_ronda(tid, "1", "no-presentado"), {"equipo": equipo})
    for s in servicio.cargar(tid).ronda("1").salas:
        guardar_sala(cliente, servicio, tid, "1", s)
    assert servicio.cargar(tid).ronda("1").estado.value == "cerrada"
    pagina = cliente.get(url_ronda(tid, "1")).get_data(as_text=True)
    assert "no se presentó" in pagina
    acts = {a.equipo: a for a in servicio.actuaciones_ronda(tid, "1")}
    assert acts[equipo].ausente and acts[equipo].puntos == 0
    comprobar_paginas(cliente, servicio, tid)

    # Con la sala ya guardada no se puede: mensaje para humanos.
    respuesta = cliente.post(
        url_ronda(tid, "1", "no-presentado"),
        data={"equipo": sala.equipos()[1]},
        follow_redirects=True,
    )
    assert "mensaje-error" in respuesta.get_data(as_text=True)


def test_retirar_equipo_de_un_borrador_lo_borra(cliente, servicio):
    """U6, M4: un equipo en un borrador se borra y el borrador se descarta."""
    tid = crear_torneo(cliente)
    post_ok(cliente, url_ronda(tid, "1", "generar"))
    equipo = servicio.cargar(tid).equipos_reales()[0]
    respuesta = cliente.post(f"/t/{tid}/equipos/{equipo.id}/retirar", follow_redirects=True)
    texto = respuesta.get_data(as_text=True)
    assert f"{equipo.nombre} borrado del torneo" in texto
    assert "Se ha descartado el borrador del draw de: Ronda 1" in texto
    torneo = servicio.cargar(tid)
    assert equipo.id not in {e.id for e in torneo.equipos}
    assert torneo.ronda("1").estado.value == "sin_draw"
    pagina = cliente.get(f"/t/{tid}/participantes").get_data(as_text=True)
    assert f"<strong>{equipo.nombre}</strong>" not in pagina
    assert "Retirados" not in pagina
    comprobar_paginas(cliente, servicio, tid)


def test_retirados_que_jugaron_van_plegados(cliente, servicio):
    """§3.2, U6: quien ya jugó queda retirado, en un bloque aparte y plegado."""
    tid = crear_torneo(cliente)
    jugar_ronda_clasificatoria(cliente, servicio, tid, "1")
    torneo = servicio.cargar(tid)
    equipo = torneo.equipos_reales()[0]
    juez = torneo.jueces[0]
    respuesta = cliente.post(f"/t/{tid}/equipos/{equipo.id}/retirar", follow_redirects=True)
    assert "ya había jugado" in respuesta.get_data(as_text=True)
    respuesta = cliente.post(f"/t/{tid}/jueces/{juez.id}/retirar", follow_redirects=True)
    assert "ya había juzgado" in respuesta.get_data(as_text=True)
    pagina = cliente.get(f"/t/{tid}/participantes").get_data(as_text=True)
    assert "Retirados que ya jugaron (1)" in pagina
    assert "Retirados que ya juzgaron (1)" in pagina
    comprobar_paginas(cliente, servicio, tid)


def test_proyeccion_marca_al_chair(cliente, servicio):
    """§9, U2: el presidente lleva «(C)»; la tabla va centrada con margen."""
    tid = crear_torneo(cliente)
    _aprobar_ronda_1(cliente, tid)
    texto = cliente.get(url_ronda(tid, "1", "proyectar")).get_data(as_text=True)
    assert "(C)</span>" in texto and "(P)" not in texto
    css = (RAIZ_WEB / "estaticos" / "css" / "proyeccion.css").read_text(encoding="utf-8")
    js = (RAIZ_WEB / "estaticos" / "js" / "proyeccion.js").read_text(encoding="utf-8")
    assert "width: 94vw;" in css and "margin: 0.8em auto;" in css
    assert "ANCHO_TABLA = 0.94" in js


def test_regenerar_deja_solo_los_motivos_vigentes(cliente, servicio):
    """§4.9, U1: tras regenerar, la pantalla solo lista los motivos del draw actual."""
    tid = crear_torneo(cliente)
    post_ok(cliente, url_ronda(tid, "1", "generar"))
    ronda = servicio.cargar(tid).ronda("1")
    a, b = ronda.salas[0].equipos()[0], ronda.salas[1].equipos()[0]
    post_ok(cliente, url_ronda(tid, "1", "intercambiar-equipos"), {"a": a, "b": b})
    post_ok(cliente, url_ronda(tid, "1", "generar"), {"con_ausencias": "1"})
    motivos_ronda = servicio.cargar(tid).ronda("1").motivos
    assert [m.tipo for m in motivos_ronda].count("generacion") == 1
    assert not any("intercambiados" in m.texto for m in motivos_ronda)
    pagina = cliente.get(url_ronda(tid, "1")).get_data(as_text=True)
    assert pagina.count("Generación</span>") == 1


def test_ajustes_maximo_de_irons(cliente, servicio):
    """§2, U4: el máximo de rondas en iron se edita en Ajustes y no admite negativos."""
    tid = crear_torneo(cliente)
    assert 'name="max_iron"' in cliente.get(f"/t/{tid}/").get_data(as_text=True)
    post_ok(cliente, f"/t/{tid}/ajustes", {**formulario_nuevo(), "max_iron": "1"})
    assert servicio.cargar(tid).config.max_iron == 1
    respuesta = cliente.post(
        f"/t/{tid}/ajustes", data={**formulario_nuevo(), "max_iron": "-1"}, follow_redirects=True
    )
    assert "no puede ser negativo" in respuesta.get_data(as_text=True)
    assert servicio.cargar(tid).config.max_iron == 1


def test_ajustes_equilibrar_posiciones(cliente, servicio):
    """§2, U11: «Equilibrar posiciones» se elige al crear el torneo y en Ajustes."""
    tid = crear_torneo(cliente)
    assert servicio.cargar(tid).config.equilibrar_posiciones
    assert 'name="equilibrar_posiciones"' in cliente.get(f"/t/{tid}/").get_data(as_text=True)
    datos = {k: v for k, v in formulario_nuevo().items() if k != "equilibrar_posiciones"}
    post_ok(cliente, f"/t/{tid}/ajustes", datos)
    assert not servicio.cargar(tid).config.equilibrar_posiciones


def test_resultados_emparejan_los_desplegables_de_oradores(cliente, servicio):
    """U10: los dos desplegables de oradores de un equipo van marcados para que
    app.js ponga al compañero en el otro al elegir uno."""
    tid = crear_torneo(cliente)
    post_ok(cliente, url_ronda(tid, "1", "generar"))
    post_ok(cliente, url_ronda(tid, "1", "aprobar"))
    pagina = cliente.get(url_ronda(tid, "1")).get_data(as_text=True)
    sala = servicio.cargar(tid).ronda("1").salas[0]
    grupo = f"{sala.id}-{sala.equipos()[0]}"
    assert f'data-orador-de="{grupo}" data-orden="1"' in pagina
    assert f'data-orador-de="{grupo}" data-orden="2"' in pagina
