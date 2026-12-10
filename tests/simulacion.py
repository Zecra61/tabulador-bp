"""Simulación de torneos completos a través de `servicio.py` (docs/pruebas.md §2).

Ejecutar con `python -m tests.simulacion`. Juega los escenarios como lo haría
la interfaz, comprueba los invariantes en cada
ronda y escribe un informe legible por escenario en `tests/salida-simulacion/`
(ignorado por git). Los torneos se guardan en esa misma carpeta, nunca en
`torneos/`. Sale con código 1 si algún escenario falla.
"""

from __future__ import annotations

import itertools
import json
import logging
import math
import random
import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path

import openpyxl

from tabulador.almacen import formato
from tabulador.dominio.modelo import CLAVE_FINAL, POSICIONES, EstadoRonda, Ronda, Torneo
from tabulador.servicio import EntradaResultado, FormularioTorneo, Servicio

registro = logging.getLogger("simulacion")

SALIDA = Path(__file__).resolve().parent / "salida-simulacion"
PARTICIPANTES = Path(__file__).resolve().parent / "datos" / "participantes"
CONJUNTO = "torneo-de-prueba"
"""Conjunto ficticio con la forma del I Torneo Interno: 14 equipos y 4 jueces con nota 10."""


# ── Mundo simulado: reloj, semillas y dados, compartidos entre «reinicios» ──


class Reloj:
    """Reloj que avanza un segundo en cada consulta: reproducible y sin colisiones."""

    def __init__(self) -> None:
        self.ahora = datetime(2026, 11, 20, 14, 0, 0)

    def __call__(self) -> datetime:
        self.ahora += timedelta(seconds=1)
        return self.ahora


@dataclass
class Mundo:
    """Lo que no es del tabulador: el tiempo, las semillas y el azar de los debates.

    Sobrevive a un «apagón» (escenario 2): solo se descarta el servicio.
    """

    semilla: int
    reloj: Reloj = field(default_factory=Reloj)
    dados: random.Random = field(init=False)
    fuente_semillas: random.Random = field(init=False)
    habilidad: dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.dados = random.Random(self.semilla)
        self.fuente_semillas = random.Random(self.semilla * 7919 + 1)

    def semillas(self) -> int:
        """Fuente de semillas que se inyecta en el servicio."""
        return self.fuente_semillas.randrange(2**31)

    def servicio(self, carpeta: Path) -> Servicio:
        """Servicio nuevo (sin memoria) sobre la carpeta del escenario."""
        return Servicio(
            carpeta / "torneos",
            PARTICIPANTES,
            reloj=self.reloj,
            semillas=self.semillas,
        )


class FalloInvariante(AssertionError):
    """Un invariante de docs/pruebas.md §1 no se cumple."""


def comprobar(condicion: bool, mensaje: str) -> None:
    """Como assert, pero sin desactivarse con -O y con mensaje en español."""
    if not condicion:
        raise FalloInvariante(mensaje)


# ── Informe ────────────────────────────────────────────────────────────────


class Informe:
    """Informe legible en Markdown de un escenario."""

    def __init__(self, titulo: str) -> None:
        self.lineas: list[str] = [f"# {titulo}", ""]

    def titulo(self, texto: str) -> None:
        self.lineas += ["", f"## {texto}", ""]

    def linea(self, texto: str = "") -> None:
        self.lineas.append(texto)

    def tabla(self, cabecera: list[str], filas: list[list[str]]) -> None:
        self.lineas.append("| " + " | ".join(cabecera) + " |")
        self.lineas.append("|" + "---|" * len(cabecera))
        for fila in filas:
            self.lineas.append("| " + " | ".join(fila) + " |")
        self.lineas.append("")

    def draw(self, torneo: Torneo, ronda: Ronda) -> None:
        self.titulo(f"Draw · {ronda.etiqueta} ({ronda.estado.value})")
        filas = []
        for sala in ronda.salas:
            jueces = [torneo.nombre(j) for j in sala.jueces.todos()]
            if jueces and sala.jueces.presidente:
                jueces[0] = f"**{jueces[0]}**"
            fila = [sala.nombre] + [torneo.nombre(sala.posiciones[p]) for p in POSICIONES]
            filas.append([*fila, ", ".join(jueces) or "—"])
        self.tabla(["Sala", *POSICIONES, "Jueces"], filas)
        self.linea("Motivos:")
        for motivo in ronda.motivos:
            self.linea(f"- [{motivo.tipo}] {motivo.texto}")

    def clasificaciones(self, servicio: Servicio, tid: str) -> None:
        torneo = servicio.cargar(tid)
        self.titulo("Clasificación de equipos")
        self.tabla(
            ["#", "Equipo", "Puntos", "Media orador", "Oponentes", "Sorteo", "Desempate"],
            [
                [
                    str(f.puesto),
                    torneo.nombre(f.equipo),
                    str(f.puntos),
                    f"{f.media_orador:.2f}",
                    f"{f.fuerza_oponentes:.2f}",
                    str(f.sorteo),
                    f.desempate or "",
                ]
                for f in servicio.clasificacion_equipos(tid)
            ],
        )
        self.titulo("Clasificación de oradores")
        self.tabla(
            ["#", "Orador", "Equipo", "Media", "Rondas", "Premio"],
            [
                [
                    str(f.puesto),
                    torneo.nombre(f.orador),
                    torneo.nombre(f.equipo),
                    f"{f.media:.2f}",
                    str(f.rondas),
                    "★" if f.premiado else "",
                ]
                for f in servicio.clasificacion_oradores(tid)
            ],
        )

    def guardar(self, nombre: str) -> Path:
        ruta = SALIDA / f"{nombre}.md"
        ruta.write_text("\n".join(self.lineas) + "\n", encoding="utf-8")
        return ruta


# ── Participantes de prueba ────────────────────────────────────────────────


def texto_equipos(n: int) -> str:
    """Tabla de equipos inventados como si se pegara de Excel."""
    return "\n".join(f"Equipo {i}\tOrador {i}A\tOrador {i}B" for i in range(1, n + 1))


def texto_jueces(n: int, nota: float | None = None) -> str:
    """Tabla de jueces inventados (nota inicial opcional)."""
    sufijo = "" if nota is None else str(nota)
    return "\n".join(f"Juez {i}\t{sufijo}" for i in range(1, n + 1))


# ── Resultados verosímiles ─────────────────────────────────────────────────


def entrada_sala(
    mundo: Mundo,
    torneo: Torneo,
    ronda: Ronda,
    sala_id: str,
    *,
    incoherente: bool = False,
    orador_ausente: str | None = None,
) -> EntradaResultado:
    """Resultado inventado para una sala.

    Los puntos de orador salen de la habilidad oculta de cada equipo más ruido.
    Normalmente los puestos siguen la suma de puntos (sin empates); con
    `incoherente` los puestos salen de la habilidad aunque contradigan la suma
    (para provocar avisos de §6.3). `orador_ausente` recibe 50.
    """
    sala = ronda.sala(sala_id)
    puntos: dict[str, list[tuple[str, int]]] = {}
    for equipo_id in sala.equipos():
        base = mundo.habilidad.setdefault(equipo_id, mundo.dados.gauss(75, 4))
        oradores = torneo.equipo(equipo_id).oradores
        puntos[equipo_id] = [
            (o, 50 if o == orador_ausente else _acotar(round(mundo.dados.gauss(base, 3))))
            for o in oradores
        ]
    if incoherente:
        orden = sorted(sala.equipos(), key=lambda e: -mundo.habilidad[e])
    else:
        _deshacer_empates(puntos)
        orden = sorted(sala.equipos(), key=lambda e: -sum(p for _, p in puntos[e]))
    return EntradaResultado(
        puestos={e: str(orden.index(e) + 1) for e in sala.equipos()},
        oradores={e: [(o, str(p)) for o, p in pares] for e, pares in puntos.items()},
    )


def _acotar(puntos: int) -> int:
    return max(51, min(99, puntos))


def _deshacer_empates(puntos: dict[str, list[tuple[str, int]]]) -> None:
    """Sube un punto a un orador mientras haya dos equipos con la misma suma."""
    vistos: set[int] = set()
    for equipo_id, pares in puntos.items():
        while sum(p for _, p in pares) in vistos:
            orador, valor = pares[0]
            pares[0] = (orador, valor + 1)
        puntos[equipo_id] = pares
        vistos.add(sum(p for _, p in pares))


def entrada_final(
    torneo: Torneo, ronda: Ronda, mundo: Mundo, *, completa: bool
) -> EntradaResultado:
    """Resultado de la final: solo el ganador o, si `completa`, todo."""
    sala = ronda.salas[0]
    if completa:
        return entrada_sala(mundo, torneo, ronda, sala.id)
    ganador = max(sala.equipos(), key=lambda e: mundo.habilidad.get(e, 0))
    return EntradaResultado(puestos={ganador: "1"}, oradores={})


# ── Invariantes de docs/pruebas.md §1 ───────────────────────────────────────


def comprobar_draw(servicio: Servicio, tid: str, clave: str) -> None:
    """Invariantes del draw de una clasificatoria (§4.2–§4.6)."""
    torneo = servicio.cargar(tid)
    ronda = torneo.ronda(clave)
    presentes = {e.id for e in torneo.equipos_reales() if e.id not in ronda.ausentes.equipos}
    en_draw = [e for s in ronda.salas for e in s.equipos()]
    reales = [e for e in en_draw if not torneo.equipo(e).swing]
    comprobar(len(reales) == len(set(reales)), f"{clave}: un equipo aparece dos veces")
    comprobar(set(reales) == presentes, f"{clave}: el draw no tiene a los presentes")
    salas = math.ceil(len(presentes) / 4)
    comprobar(len(ronda.salas) == salas, f"{clave}: {len(ronda.salas)} salas, esperaba {salas}")
    swings = [e for e in en_draw if torneo.equipo(e).swing]
    comprobar(len(swings) == 4 * salas - len(presentes), f"{clave}: nº de swings incorrecto")
    ultima = max(ronda.salas, key=lambda s: s.orden)
    comprobar(all(s in ultima.equipos() for s in swings), f"{clave}: swing fuera de la última sala")
    for sala in ronda.salas:
        comprobar(sorted(sala.posiciones) == sorted(POSICIONES), f"{clave}: posiciones mal")
    if clave != "1":
        _comprobar_fuerza(servicio, tid, ronda, torneo)


def _comprobar_fuerza(servicio: Servicio, tid: str, ronda: Ronda, torneo: Torneo) -> None:
    """Sala k nunca peor que k+1, salvo intercambios entre equipos con iguales puntos."""
    clasif = {f.equipo: f for f in servicio.clasificacion_equipos(tid)}
    salas = sorted(ronda.salas, key=lambda s: s.orden)
    for arriba, abajo in itertools.pairwise(salas):
        reales_arriba = [e for e in arriba.equipos() if e in clasif]
        reales_abajo = [e for e in abajo.equipos() if e in clasif]
        if not reales_arriba or not reales_abajo:
            continue
        peor_arriba = min(clasif[e].puntos for e in reales_arriba)
        mejor_abajo = max(clasif[e].puntos for e in reales_abajo)
        comprobar(
            peor_arriba >= mejor_abajo,
            f"{ronda.etiqueta}: {arriba.nombre} tiene un equipo con menos puntos que "
            f"{abajo.nombre}",
        )


# ── Pasos del torneo ───────────────────────────────────────────────────────


def jugar_draw(servicio: Servicio, tid: str, clave: str) -> None:
    """Genera, comprueba y aprueba el draw de una ronda."""
    servicio.generar_draw(tid, clave)
    if clave != CLAVE_FINAL:
        comprobar_draw(servicio, tid, clave)
    comprobar(not servicio.bloqueos_aprobacion(tid, clave), f"{clave}: bloqueada")
    servicio.aprobar_draw(tid, clave)


def jugar_resultados(
    mundo: Mundo,
    servicio: Servicio,
    tid: str,
    clave: str,
    *,
    salas: slice = slice(None),
    prob_incoherente: float = 0.1,
    orador_ausente: str | None = None,
) -> list[str]:
    """Mete resultados de las salas indicadas; acepta los avisos. Devuelve los avisos."""
    torneo = servicio.cargar(tid)
    ronda = torneo.ronda(clave)
    avisos: list[str] = []
    for sala in ronda.salas[salas]:
        incoherente = mundo.dados.random() < prob_incoherente
        ausente = (
            orador_ausente if orador_ausente in _oradores_sala(torneo, sala.id, ronda) else None
        )
        entrada = entrada_sala(
            mundo, torneo, ronda, sala.id, incoherente=incoherente, orador_ausente=ausente
        )
        primero = servicio.guardar_resultados_sala(tid, clave, sala.id, entrada)
        comprobar(primero.validacion.valida, f"{sala.nombre}: {primero.validacion.errores}")
        if not primero.guardado:
            avisos += primero.validacion.avisos
            segundo = servicio.guardar_resultados_sala(
                tid, clave, sala.id, entrada, aceptar_avisos=True
            )
            comprobar(segundo.guardado, f"{sala.nombre}: no se guardó con avisos aceptados")
    return avisos


def _oradores_sala(torneo: Torneo, sala_id: str, ronda: Ronda) -> list[str]:
    return [o for e in ronda.sala(sala_id).equipos() for o in torneo.equipo(e).oradores]


def jugar_final(mundo: Mundo, servicio: Servicio, tid: str, *, completa: bool = True) -> str:
    """Genera, aprueba y registra la final. Devuelve el id del ganador."""
    jugar_draw(servicio, tid, CLAVE_FINAL)
    torneo = servicio.cargar(tid)
    ronda = torneo.ronda(CLAVE_FINAL)
    finalistas = set(ronda.salas[0].equipos())
    esperados = set(servicio.clasificacion_equipos(tid)[i].equipo for i in range(4))
    ausentes = set(ronda.ausentes.equipos)
    if not ausentes:
        comprobar(finalistas == esperados, "La final no tiene a los 4 primeros")
    entrada = entrada_final(torneo, ronda, mundo, completa=completa)
    hecho = servicio.guardar_resultados_sala(
        tid, CLAVE_FINAL, ronda.salas[0].id, entrada, aceptar_avisos=True
    )
    comprobar(hecho.guardado, f"Final no guardada: {hecho.validacion.errores}")
    ganador = servicio.ganador_final(tid)
    comprobar(ganador is not None, "No hay ganador de la final")
    return ganador or ""


def ronda_cerrada(servicio: Servicio, tid: str, clave: str) -> bool:
    return servicio.cargar(tid).ronda(clave).estado is EstadoRonda.CERRADA


def crear(servicio: Servicio, formulario: FormularioTorneo) -> str:
    tid = servicio.crear_torneo(formulario)
    comprobar(bool(servicio.cargar(tid).equipos), "Torneo creado sin equipos")
    return tid


def huella(servicio: Servicio, tid: str) -> str:
    """El torneo sin marcas de tiempo, para comparar dos ejecuciones."""
    datos = formato.torneo_a_dict(servicio.cargar(tid))

    def limpiar(valor: object) -> object:
        if isinstance(valor, dict):
            return {
                k: limpiar(v)
                for k, v in valor.items()
                if k not in {"momento", "registrada", "creado", "modificado"}
            }
        if isinstance(valor, list):
            return [limpiar(v) for v in valor]
        return valor

    return json.dumps(limpiar(datos), ensure_ascii=False, sort_keys=True)


# ── Escenarios ─────────────────────────────────────────────────────────────


def torneo_completo(
    mundo: Mundo,
    servicio: Servicio,
    tid: str,
    informe: Informe,
    rondas: int,
    *,
    corte: Callable[[Servicio], Servicio] | None = None,
) -> Servicio:
    """Juega todas las clasificatorias y la final. `corte` simula un apagón en la R1."""
    for r in range(1, rondas + 1):
        clave = str(r)
        jugar_draw(servicio, tid, clave)
        if r == 1 and corte is not None:
            jugar_resultados(mundo, servicio, tid, clave, salas=slice(0, 2))
            servicio = corte(servicio)
            jugar_resultados(mundo, servicio, tid, clave, salas=slice(2, None))
        else:
            avisos = jugar_resultados(mundo, servicio, tid, clave)
            for aviso in avisos:
                informe.linea(f"- Aviso aceptado en {clave}: {aviso}")
        comprobar(ronda_cerrada(servicio, tid, clave), f"La ronda {clave} no quedó cerrada")
        torneo = servicio.cargar(tid)
        informe.draw(torneo, torneo.ronda(clave))
    ganador = jugar_final(mundo, servicio, tid)
    torneo = servicio.cargar(tid)
    informe.draw(torneo, torneo.ronda(CLAVE_FINAL))
    informe.linea(f"\n**Ganador de la final:** {torneo.nombre(ganador)}")
    informe.clasificaciones(servicio, tid)
    return servicio


def escenario_1_este_torneo(carpeta: Path) -> Informe:
    """Como el I Torneo Interno: 14 equipos, 2 clasificatorias + final, 4 jueces con nota 10."""
    informe = Informe("Escenario 1 · Este torneo")
    mundo = Mundo(semilla=2026)
    servicio = mundo.servicio(carpeta)
    tid = crear(
        servicio,
        FormularioTorneo(
            fecha="2026-11-20",
            conjunto=CONJUNTO,
            horarios={"1": "14:00–16:00", "2": "16:00–18:00", "F": "18:00–20:00"},
        ),
    )
    torneo = servicio.cargar(tid)
    comprobar(len(torneo.equipos_reales()) == 14, "No se importaron 14 equipos")
    comprobar(len(torneo.jueces) == 4, "No se importaron 4 jueces")
    torneo_completo(mundo, servicio, tid, informe, rondas=2)
    comprobar_exportacion(servicio, tid, informe)
    return informe


def escenario_2_apagon(carpeta: Path) -> Informe:
    """Apagón a mitad de la R1: recargar desde disco da el mismo torneo final."""
    informe = Informe("Escenario 2 · Apagón y reanudación")
    huellas = []
    for variante in ("seguida", "con-apagon"):
        mundo = Mundo(semilla=77)
        servicio = mundo.servicio(carpeta / variante)
        tid = crear(
            servicio,
            FormularioTorneo(
                fecha="2026-11-20",
                equipos_pegados=texto_equipos(14),
                jueces_pegados=texto_jueces(4, 10),
            ),
        )

        def apagon(_viejo: Servicio, mundo: Mundo = mundo, variante: str = variante) -> Servicio:
            # Se descarta el servicio (toda la memoria del tabulador); el mundo sigue.
            return mundo.servicio(carpeta / variante)

        corte = apagon if variante == "con-apagon" else None
        servicio = torneo_completo(mundo, servicio, tid, Informe(variante), 2, corte=corte)
        huellas.append(huella(servicio, tid))
    comprobar(huellas[0] == huellas[1], "Con apagón el torneo final no es idéntico")
    informe.linea("Con las mismas semillas, el torneo con apagón a mitad de la Ronda 1")
    informe.linea("(2 de 4 salas con resultado) es idéntico al jugado sin interrupción. ✔")
    return informe


def escenario_3_imprevistos(carpeta: Path) -> Informe:
    """Ausente en R2, orador ausente, juez no disponible, final con 2 jueces,
    orador sustituido y nombre corregido."""
    informe = Informe("Escenario 3 · Imprevistos")
    mundo = Mundo(semilla=33)
    servicio = mundo.servicio(carpeta)
    tid = crear(
        servicio,
        FormularioTorneo(
            fecha="2026-11-20",
            equipos_pegados=texto_equipos(14),
            jueces_pegados=texto_jueces(4, 10),
        ),
    )
    torneo = servicio.cargar(tid)
    equipos = torneo.equipos_reales()
    jueces = torneo.jueces
    # Ronda 1 con un orador ausente (50).
    ausente_r1 = equipos[0].oradores[1]
    jugar_draw(servicio, tid, "1")
    jugar_resultados(mundo, servicio, tid, "1", orador_ausente=ausente_r1)
    # Entre rondas: sustitución y corrección de nombre.
    sustituido = equipos[1].oradores[0]
    servicio.sustituir_orador(tid, sustituido, "Sustituta Nueva")
    servicio.renombrar(tid, equipos[2].id, "Equipo Corregido")
    # Ronda 2: un equipo ausente (13 ⇒ 3 swings) y un juez no disponible.
    ausente_r2 = equipos[3].id
    servicio.marcar_ausencias(tid, "2", [ausente_r2], [jueces[0].id])
    jugar_draw(servicio, tid, "2")
    torneo = servicio.cargar(tid)
    swings = [e for s in torneo.ronda("2").salas for e in s.equipos() if torneo.equipo(e).swing]
    comprobar(len(swings) == 3, f"Esperaba 3 swings con 13 presentes, hay {len(swings)}")
    comprobar(torneo.ronda("2").sala_de_juez(jueces[0].id) is None, "El juez no disponible juzga")
    jugar_resultados(mundo, servicio, tid, "2")
    informe.draw(torneo, servicio.cargar(tid).ronda("2"))
    # Final con solo 2 jueces y solo el ganador.
    servicio.marcar_ausencias(tid, CLAVE_FINAL, [], [jueces[0].id, jueces[1].id])
    ganador = jugar_final(mundo, servicio, tid, completa=False)
    torneo = servicio.cargar(tid)
    final = torneo.ronda(CLAVE_FINAL).salas[0]
    comprobar(len(final.jueces.todos()) == 2, "La final no tiene 2 jueces")
    informe.draw(torneo, torneo.ronda(CLAVE_FINAL))
    informe.linea(f"\n**Ganador:** {torneo.nombre(ganador)}")
    _comprobar_imprevistos(servicio, tid, ausente_r1, sustituido, ausente_r2, equipos[2].id)
    informe.clasificaciones(servicio, tid)
    comprobar_exportacion(servicio, tid, informe)
    return informe


def _comprobar_imprevistos(
    servicio: Servicio,
    tid: str,
    orador_ausente: str,
    sustituido: str,
    equipo_ausente: str,
    renombrado: str,
) -> None:
    torneo = servicio.cargar(tid)
    actuaciones = servicio.actuaciones_ronda(tid, "2")
    del_ausente = [a for a in actuaciones if a.equipo == equipo_ausente]
    comprobar(len(del_ausente) == 1 and del_ausente[0].ausente, "El ausente no figura como tal")
    comprobar(del_ausente[0].puntos == 0, "El ausente tiene puntos de equipo")
    comprobar(
        all(p == torneo.config.puntos_ausencia for _, p in del_ausente[0].oradores),
        "Los oradores del ausente no tienen 50",
    )
    r1 = servicio.actuaciones_ronda(tid, "1")
    comprobar(
        any(o == orador_ausente and p == 50 for a in r1 for o, p in a.oradores),
        "El orador ausente no tiene 50",
    )
    oradores = {f.orador: f for f in servicio.clasificacion_oradores(tid)}
    comprobar(oradores[sustituido].rondas == 1, "El sustituido no conserva solo su ronda")
    nuevo = torneo.equipo(torneo.orador(sustituido).equipo).oradores[0]
    comprobar(oradores[nuevo].rondas == 1, "El sustituto no acumula desde su entrada")
    comprobar(torneo.nombre(renombrado) == "Equipo Corregido", "El nombre no se corrigió")


def escenario_4_grande(carpeta: Path) -> Informe:
    """41 equipos, 5 clasificatorias, 12 jueces con valoraciones esporádicas;
    repeticiones (§4.5) y posiciones repetidas (§4.6) con los dos ajustes
    activados y desactivados."""
    informe = Informe("Escenario 4 · Torneo grande")
    totales: dict[str, list[int]] = {}
    posiciones: dict[str, list[int]] = {}
    resumen_posiciones: dict[str, list[str]] = {}
    for activado in (True, False):
        nombre = "activados" if activado else "desactivados"
        mundo = Mundo(semilla=4141)
        servicio = mundo.servicio(carpeta / nombre)
        formulario = FormularioTorneo(
            fecha="2026-11-20",
            rondas_clasificatorias=5,
            equipos_pegados=texto_equipos(41),
            jueces_pegados="\n".join(
                f"Juez {i}\t{'' if i % 3 == 0 else 5 + i % 5}" for i in range(1, 13)
            ),
        )
        formulario.config.evitar_repeticiones = activado
        formulario.config.equilibrar_posiciones = activado
        tid = crear(servicio, formulario)
        totales[nombre], posiciones[nombre] = [], []
        for r in range(1, 6):
            clave = str(r)
            jugar_draw(servicio, tid, clave)
            totales[nombre].append(servicio.repeticiones(tid, clave))
            posiciones[nombre].append(len(servicio.posiciones_repetidas(tid, clave)))
            jugar_resultados(mundo, servicio, tid, clave)
            _valoraciones_esporadicas(mundo, servicio, tid, clave)
            comprobar(ronda_cerrada(servicio, tid, clave), f"R{clave} sin cerrar")
        jugar_final(mundo, servicio, tid)
        resumen_posiciones[nombre] = _resumen_posiciones(servicio.cargar(tid))
        if activado:
            torneo = servicio.cargar(tid)
            informe.draw(torneo, torneo.ronda("5"))
            informe.clasificaciones(servicio, tid)
            notas = servicio.notas_jueces(tid)
            informe.titulo("Notas efectivas de los jueces")
            informe.tabla(
                ["Juez", "Nota", "Datos"],
                [[torneo.nombre(j), f"{n.nota:.1f}", str(n.datos)] for j, n in notas.items()],
            )
    # Hasta la ronda 4 se puede no repetir; en la 5 repite casi todo el mundo.
    comprobar(
        sum(posiciones["activados"][:4]) < sum(posiciones["desactivados"][:4]) / 2,
        "Equilibrar posiciones no redujo las posiciones repetidas",
    )
    cabecera = ["Ajustes", *[f"R{r}" for r in range(1, 6)], "Total"]
    informe.titulo("Repeticiones de emparejamientos por ronda (§4.5)")
    informe.tabla(cabecera, [[k, *map(str, v), str(sum(v))] for k, v in totales.items()])
    informe.titulo("Equipos que repiten posición por ronda (§4.6)")
    informe.tabla(cabecera, [[k, *map(str, v), str(sum(v))] for k, v in posiciones.items()])
    informe.linea("\nEn la R5, quien ya hizo las cuatro posiciones repite por fuerza.")
    informe.titulo("Posiciones tras las 5 clasificatorias (§4.6)")
    informe.tabla(
        ["Ajustes", "Pasaron por las 4", "Alguna 3 veces o más"],
        [[k, *v] for k, v in resumen_posiciones.items()],
    )
    return informe


def _resumen_posiciones(torneo: Torneo) -> list[str]:
    """Equipos reales que hicieron las 4 posiciones y los que repitieron una 3+ veces."""
    veces: dict[str, list[str]] = {}
    for ronda in torneo.rondas_clasificatorias():
        for sala in ronda.salas:
            for posicion, equipo in sala.posiciones.items():
                if not torneo.equipo(equipo).swing:
                    veces.setdefault(equipo, []).append(posicion)
    todas = sum(1 for lista in veces.values() if set(lista) == set(POSICIONES))
    muchas = sum(1 for lista in veces.values() if max(map(lista.count, POSICIONES)) >= 3)
    return [f"{todas} de {len(veces)}", str(muchas)]


def _valoraciones_esporadicas(mundo: Mundo, servicio: Servicio, tid: str, clave: str) -> None:
    """Algunas valoraciones sueltas; ciertos jueces nunca reciben ninguna."""
    torneo = servicio.cargar(tid)
    for juez in torneo.jueces[:8]:
        if mundo.dados.random() < 0.3:
            nota = round(mundo.dados.uniform(4, 10), 1)
            servicio.registrar_valoracion(tid, juez.id, clave, nota, "simulación")


def escenario_5_volver_atras(carpeta: Path) -> Informe:
    """Restaurar una copia de mitad de torneo y continuar hasta el final."""
    informe = Informe("Escenario 5 · Volver atrás")
    mundo = Mundo(semilla=55)
    servicio = mundo.servicio(carpeta)
    tid = crear(
        servicio,
        FormularioTorneo(
            fecha="2026-11-20", equipos_pegados=texto_equipos(10), jueces_pegados=texto_jueces(3)
        ),
    )
    jugar_draw(servicio, tid, "1")
    jugar_resultados(mundo, servicio, tid, "1")
    copia_r1 = servicio.listar_copias(tid)[0]
    jugar_draw(servicio, tid, "2")
    jugar_resultados(mundo, servicio, tid, "2", salas=slice(0, 1))
    servicio.restaurar_copia(tid, copia_r1.nombre)
    torneo = servicio.cargar(tid)
    comprobar(torneo.ronda("2").estado is EstadoRonda.SIN_DRAW, "La restauración no volvió atrás")
    comprobar(
        servicio.listar_copias(tid)[1].descripcion.startswith("Antes de restaurar"),
        "No se hizo copia antes de restaurar",
    )
    informe.linea(f"Restaurada la copia «{copia_r1.descripcion}» y continuado el torneo.")
    jugar_draw(servicio, tid, "2")
    jugar_resultados(mundo, servicio, tid, "2")
    ganador = jugar_final(mundo, servicio, tid)
    informe.linea(f"Ganador tras volver atrás: {servicio.cargar(tid).nombre(ganador)} ✔")
    informe.clasificaciones(servicio, tid)
    return informe


def comprobar_exportacion(servicio: Servicio, tid: str, informe: Informe) -> None:
    """Exporta y comprueba que el Excel cuadra con el JSON (arquitectura §6)."""
    ruta = servicio.exportar_excel(tid)
    libro = openpyxl.load_workbook(ruta, read_only=True)
    torneo = servicio.cargar(tid)
    esperadas = {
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
    }
    comprobar(
        esperadas <= set(libro.sheetnames), f"Faltan hojas: {esperadas - set(libro.sheetnames)}"
    )

    def filas(hoja: str) -> int:
        return sum(1 for fila in libro[hoja].iter_rows(values_only=True) if any(fila)) - 1

    salas = sum(len(r.salas) for r in torneo.rondas)
    motivos = sum(len(r.motivos) for r in torneo.rondas)
    clasif = servicio.clasificacion_equipos(tid)
    cuentas = {
        "Equipos": len(torneo.equipos),
        "Oradores": len(torneo.oradores),
        "Jueces": len(torneo.jueces),
        "Draws": salas,
        "Clasificación equipos": len(clasif),
        "Clasificación oradores": len(servicio.clasificacion_oradores(tid)),
        "Valoraciones": len(torneo.valoraciones),
        "Motivos": motivos,
    }
    for hoja, esperado in cuentas.items():
        comprobar(
            filas(hoja) == esperado, f"Excel «{hoja}»: {filas(hoja)} filas, esperaba {esperado}"
        )
    nombres = [
        fila[1] for fila in libro["Clasificación equipos"].iter_rows(min_row=2, values_only=True)
    ]
    comprobar(
        nombres[: len(clasif)] == [torneo.nombre(f.equipo) for f in clasif],
        "El orden de la clasificación en el Excel no cuadra",
    )
    libro.close()
    informe.titulo("Exportación")
    informe.linea(f"Excel `{ruta.name}`: hojas y filas cuadran con el JSON. ✔")


def escenario_6_ensayo(carpeta: Path) -> Informe:
    """Lo que pidió el usuario tras su ensayo (U1–U8) en un torneo como el real:
    alta y retirada de un equipo con el borrador hecho, regenerar, iron en la R1,
    un equipo que no se presenta en la R2 y exportación con los swings."""
    informe = Informe("Escenario 6 · Ensayo del usuario")
    mundo = Mundo(semilla=1911)
    servicio = mundo.servicio(carpeta)
    tid = crear(servicio, FormularioTorneo(fecha="2026-11-20", conjunto=CONJUNTO))
    # U6: un equipo de última hora entra en el borrador y luego cancela: se borra.
    servicio.generar_draw(tid, "1")
    servicio.anadir_equipo(tid, "Equipo 15", "Persona A", "Persona B")
    nuevo = servicio.cargar(tid).equipos_reales()[-1].id
    servicio.generar_draw(tid, "1")
    retirada = servicio.retirar_equipo(tid, nuevo)
    torneo = servicio.cargar(tid)
    comprobar(retirada.borrado and retirada.rondas == ["Ronda 1"], "Equipo 15 no se borró")
    comprobar(torneo.ronda("1").estado is EstadoRonda.SIN_DRAW, "El borrador no se descartó")
    comprobar(len(torneo.equipos_reales(solo_activos=False)) == 14, "Queda rastro de Equipo 15")
    # U1: tras regenerar, solo los motivos del draw vigente.
    jugar_draw(servicio, tid, "1")
    motivos_r1 = servicio.cargar(tid).ronda("1").motivos
    comprobar([m.tipo for m in motivos_r1].count("generacion") == 1, "Motivos de borradores viejos")
    # U4: iron en la primera sala de la R1.
    torneo = servicio.cargar(tid)
    ronda = torneo.ronda("1")
    primera = ronda.salas[0]
    equipo_iron = primera.equipos()[0]
    entrada = entrada_sala(mundo, torneo, ronda, primera.id)
    presente, _ = entrada.oradores[equipo_iron]
    entrada = replace(
        entrada,
        ausentes={equipo_iron: [False, True]},
        segundos={equipo_iron: [presente[1], ""]},
    )
    hecho = servicio.guardar_resultados_sala(tid, "1", primera.id, entrada, aceptar_avisos=True)
    comprobar(hecho.guardado, f"Iron no guardado: {hecho.validacion.errores}")
    jugar_resultados(mundo, servicio, tid, "1", salas=slice(1, None))
    comprobar(ronda_cerrada(servicio, tid, "1"), "La ronda 1 no quedó cerrada")
    fila = next(f for f in servicio.clasificacion_equipos(tid) if f.equipo == equipo_iron)
    comprobar(fila.irons == 1 and fila.elegible, "El iron no se cuenta bien")
    # U5: en la R2 un equipo no llega a la sala con el draw aprobado.
    jugar_draw(servicio, tid, "2")
    torneo = servicio.cargar(tid)
    falta = torneo.ronda("2").salas[0].equipos()[2]
    swing = servicio.marcar_no_presentado(tid, "2", falta)
    jugar_resultados(mundo, servicio, tid, "2")
    comprobar(ronda_cerrada(servicio, tid, "2"), "La ronda 2 no quedó cerrada")
    actuacion = next(a for a in servicio.actuaciones_ronda(tid, "2") if a.equipo == falta)
    comprobar(actuacion.ausente and actuacion.puntos == 0, "El no presentado no está ausente")
    torneo = servicio.cargar(tid)
    informe.draw(torneo, torneo.ronda("2"))
    informe.linea(f"\n{torneo.nombre(falta)} no se presentó; jugó {torneo.nombre(swing)}. ✔")
    ganador = jugar_final(mundo, servicio, tid)
    informe.linea(f"**Ganador:** {servicio.cargar(tid).nombre(ganador)}")
    informe.clasificaciones(servicio, tid)
    comprobar_exportacion(servicio, tid, informe)
    return informe


ESCENARIOS: dict[str, Callable[[Path], Informe]] = {
    "1-este-torneo": escenario_1_este_torneo,
    "2-apagon": escenario_2_apagon,
    "3-imprevistos": escenario_3_imprevistos,
    "4-torneo-grande": escenario_4_grande,
    "5-volver-atras": escenario_5_volver_atras,
    "6-ensayo": escenario_6_ensayo,
}


def ejecutar(nombre: str) -> bool:
    """Ejecuta un escenario en una carpeta limpia y guarda su informe. True si pasa."""
    carpeta = SALIDA / nombre
    shutil.rmtree(carpeta, ignore_errors=True)
    carpeta.mkdir(parents=True)
    try:
        informe = ESCENARIOS[nombre](carpeta)
    except Exception as error:  # Se informa y se sigue con los demás
        registro.exception("✘ %s", nombre)
        Informe(f"{nombre} · FALLA").guardar(nombre).write_text(
            f"# {nombre} · FALLA\n\n{type(error).__name__}: {error}\n", encoding="utf-8"
        )
        return False
    informe.guardar(nombre)
    registro.info("✔ %s", nombre)
    return True


def main() -> int:
    """Ejecuta todos los escenarios (el 6, exportación, va dentro del 1 y del 3)."""
    # La consola de Windows usa cp1252 por defecto y no sabe escribir ✔ ni ✘.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    SALIDA.mkdir(exist_ok=True)
    resultados = [ejecutar(nombre) for nombre in ESCENARIOS]
    registro.info("Informes en %s", SALIDA)
    return 0 if all(resultados) else 1


if __name__ == "__main__":
    sys.exit(main())
