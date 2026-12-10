"""Casos de uso: la única puerta de entrada a los datos (arquitectura §3).

Cada acción del usuario es un método que carga el torneo del disco, aplica el
dominio, guarda de forma atómica, hace la copia con una descripción legible y
devuelve el resultado (§10). Las consultas leen siempre del disco: no hay
datos que vivan solo en memoria, así que un apagón no pierde nada.

Las reglas no están aquí: este módulo solo combina `dominio/` y `almacen/`.
Errores que puede lanzar hacia la web: `ErrorDominio` (operación no permitida,
mensaje para la persona usuaria; `ErrorImportacion` es un caso de este) y
`ErrorTorneoIlegible` (hay que ofrecer recuperar una copia).
"""

from __future__ import annotations

import random
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Literal, TypeVar

from tabulador.almacen import disco, exportar, importar
from tabulador.almacen.disco import Copia, ErrorTorneoIlegible, InfoTorneo
from tabulador.almacen.importar import VistaPreviaEquipos, VistaPreviaJueces
from tabulador.dominio import (
    clasificacion,
    emparejamiento,
    jueces,
    posiciones,
    rondas,
    validacion,
)
from tabulador.dominio import torneo as dominio_torneo
from tabulador.dominio.clasificacion import Actuacion, FilaEquipo, FilaOrador
from tabulador.dominio.jueces import NotaJuez
from tabulador.dominio.modelo import Config, ErrorDominio, EstadoRonda, Ronda, Torneo
from tabulador.dominio.rondas import Paso
from tabulador.dominio.torneo import Ajustes, AltaEquipo, AltaJuez, Retirada
from tabulador.dominio.validacion import EntradaResultado, Validacion

__all__ = [
    "Ajustes",
    "AvisoPosterior",
    "Copia",
    "EntradaResultado",
    "ErrorDominio",
    "ErrorTorneoIlegible",
    "FormularioTorneo",
    "InfoTorneo",
    "ResultadoGuardado",
    "Retirada",
    "Servicio",
]

T = TypeVar("T")
TipoParticipante = Literal["equipos", "jueces"]


@dataclass(frozen=True)
class FormularioTorneo:
    """Datos del formulario «Nuevo torneo» (§2).

    Participantes: un `conjunto` de `participantes/` o, si es None, el texto
    pegado (puede ir vacío para empezar sin participantes). `salas` vacía =
    `Sala 1` … `Sala N` según el número de equipos.
    """

    organizador: str = "Club de debate"
    nombre: str = "I Torneo Interno"
    fecha: str = ""
    rondas_clasificatorias: int = 2
    salas: list[str] = field(default_factory=list)
    horarios: dict[str, str] = field(default_factory=dict)
    config: Config = field(default_factory=Config)
    conjunto: str | None = None
    equipos_pegados: str = ""
    jueces_pegados: str = ""


@dataclass(frozen=True)
class AvisoPosterior:
    """Aviso de §6.5 sobre una ronda posterior con draw ya generado.

    `clave` es esa ronda (para enlazarla); `borrador` dice si aún se puede
    regenerar; `texto` es el aviso del dominio (`rondas.aviso_posterior`).
    """

    clave: str
    etiqueta: str
    borrador: bool
    texto: str


@dataclass(frozen=True)
class ResultadoGuardado:
    """Respuesta al guardar una sala (§6.2–§6.5).

    `guardado` es False si hubo errores o avisos sin aceptar (no se tocó nada).
    `posteriores` son avisos de §6.5 (rondas posteriores con draw ya generado).
    """

    validacion: Validacion
    guardado: bool
    posteriores: list[AvisoPosterior] = field(default_factory=list)


def _avisos_posteriores(torneo: Torneo, clave: str) -> list[AvisoPosterior]:
    """Un `AvisoPosterior` por cada ronda posterior con draw (§6.5); el texto es
    el del dominio (`rondas.aviso_posterior`)."""
    return [
        AvisoPosterior(
            clave=r.clave,
            etiqueta=r.etiqueta,
            borrador=r.estado is EstadoRonda.BORRADOR,
            texto=rondas.aviso_posterior(r),
        )
        for r in rondas.rondas_posteriores_con_draw(torneo, clave)
    ]


def _semilla_del_sistema() -> int:
    """Semilla nueva de 31 bits sacada del azar del sistema operativo."""
    return random.SystemRandom().randrange(2**31)


class Servicio:
    """Casos de uso del tabulador sobre una carpeta de torneos.

    `reloj` y `semillas` se inyectan para que las pruebas y la simulación sean
    reproducibles. Un cerrojo serializa las acciones: el servidor atiende
    peticiones en varios hilos y nunca deben escribir dos a la vez.
    """

    def __init__(
        self,
        raiz_torneos: Path,
        raiz_participantes: Path,
        *,
        reloj: Callable[[], datetime] = datetime.now,
        semillas: Callable[[], int] = _semilla_del_sistema,
    ) -> None:
        self.raiz_torneos = raiz_torneos
        self.raiz_participantes = raiz_participantes
        self._reloj = reloj
        self._semillas = semillas
        self._cerrojo = threading.RLock()

    # ── Infraestructura ────────────────────────────────────────────────────

    def cerrojo(self) -> threading.RLock:
        """El cerrojo de escritura, para apagar el programa sin cortar una acción."""
        return self._cerrojo

    def carpeta(self, tid: str) -> Path:
        """Carpeta del torneo. ErrorDominio si no existe o el id intenta salir de la raíz."""
        carpeta = (self.raiz_torneos / tid).resolve()
        if carpeta.parent != self.raiz_torneos.resolve() or not carpeta.is_dir():
            raise ErrorDominio("Ese torneo no existe.")
        return carpeta

    def _momento(self) -> tuple[datetime, str]:
        ahora = self._reloj()
        return ahora, ahora.isoformat(timespec="seconds")

    def _accion(self, tid: str, descripcion: str, cambio: Callable[[Torneo, str], T]) -> T:
        """Carga, aplica `cambio(torneo, momento)`, guarda y copia (§10).

        Si `cambio` lanza ErrorDominio no se guarda nada.
        """
        with self._cerrojo:
            carpeta = self.carpeta(tid)
            torneo = disco.cargar(carpeta)
            ahora, momento = self._momento()
            resultado = cambio(torneo, momento)
            torneo.datos.modificado = momento
            disco.guardar(carpeta, torneo, descripcion, ahora)
            return resultado

    def _accion_ronda(
        self, tid: str, clave: str, que: str, cambio: Callable[[Torneo, str], object]
    ) -> None:
        """`_accion` con descripción «<que> · <etiqueta de la ronda>»."""
        etiqueta = self.cargar(tid).ronda(clave).etiqueta
        self._accion(tid, f"{que} · {etiqueta}", cambio)

    # ── Inicio (§11) ───────────────────────────────────────────────────────

    def listar_torneos(self) -> list[InfoTorneo]:
        """Torneos existentes, el más reciente primero.

        Lee bajo el cerrojo para no ver un torneo a medio crear o guardar.
        """
        with self._cerrojo:
            self.raiz_torneos.mkdir(parents=True, exist_ok=True)
            return disco.listar_torneos(self.raiz_torneos)

    def listar_conjuntos(self) -> list[str]:
        """Conjuntos de participantes disponibles en `participantes/`."""
        if not self.raiz_participantes.is_dir():
            return []
        return importar.listar_conjuntos(self.raiz_participantes)

    def formulario_por_defecto(self) -> FormularioTorneo:
        """Formulario «Nuevo torneo» con los valores por defecto de §2."""
        conjuntos = self.listar_conjuntos()
        return FormularioTorneo(
            fecha=self._reloj().date().isoformat(),
            conjunto=conjuntos[0] if conjuntos else None,
        )

    def previsualizar_formulario(
        self, formulario: FormularioTorneo
    ) -> tuple[VistaPreviaEquipos, VistaPreviaJueces]:
        """Participantes que se importarían al crear el torneo (§3.1)."""
        if formulario.conjunto:
            return importar.leer_conjunto(self.raiz_participantes, formulario.conjunto)
        return (
            importar.analizar_equipos(formulario.equipos_pegados),
            importar.analizar_jueces(formulario.jueces_pegados),
        )

    def crear_torneo(self, formulario: FormularioTorneo) -> str:
        """Crea la carpeta y el torneo con sus participantes (§2, §11). Devuelve su id."""
        equipos, jueces_ = self.previsualizar_formulario(formulario)
        ajustes = Ajustes(
            organizador=formulario.organizador.strip(),
            nombre=formulario.nombre.strip(),
            fecha=formulario.fecha,
            rondas_clasificatorias=formulario.rondas_clasificatorias,
            salas=formulario.salas,
            horarios=formulario.horarios,
            config=formulario.config,
        )
        with self._cerrojo:
            ahora, momento = self._momento()
            rng = random.Random(self._semillas())
            torneo = dominio_torneo.crear_torneo(
                ajustes, equipos.filas, jueces_.filas, rng, momento
            )
            self.raiz_torneos.mkdir(parents=True, exist_ok=True)
            tid = disco.crear_carpeta_torneo(
                self.raiz_torneos, torneo.datos.fecha, torneo.datos.nombre
            )
            disco.guardar(self.raiz_torneos / tid, torneo, "Torneo creado", ahora)
            return tid

    # ── Lectura y recuperación (§10) ───────────────────────────────────────

    def cargar(self, tid: str) -> Torneo:
        """Torneo tal como está en disco. ErrorTorneoIlegible si no se puede leer."""
        with self._cerrojo:
            return disco.cargar(self.carpeta(tid))

    def copia_valida_mas_reciente(self, tid: str) -> Copia | None:
        """La copia más reciente que se puede abrir, para ofrecerla si falla `cargar`."""
        return disco.copia_valida_mas_reciente(self.carpeta(tid))

    def recuperar_copia_valida(self, tid: str) -> Copia:
        """Aparta el `torneo.json` ilegible y abre la copia válida más reciente (§10)."""
        with self._cerrojo:
            carpeta = self.carpeta(tid)
            copia = disco.copia_valida_mas_reciente(carpeta)
            if copia is None:
                raise ErrorDominio("No hay ninguna copia válida de este torneo.")
            torneo = disco.cargar_copia(carpeta, copia.nombre)
            ahora, _ = self._momento()
            disco.apartar_ilegible(carpeta, ahora)
            disco.guardar(carpeta, torneo, f"Recuperado desde la copia {copia.nombre}", ahora)
            return copia

    # ── Consultas ──────────────────────────────────────────────────────────

    def clasificacion_equipos(self, tid: str) -> list[FilaEquipo]:
        """Clasificación de equipos (§7)."""
        return clasificacion.clasificar_equipos(self.cargar(tid))

    def clasificacion_oradores(self, tid: str) -> list[FilaOrador]:
        """Clasificación de oradores (§8)."""
        return clasificacion.clasificar_oradores(self.cargar(tid))

    def notas_jueces(self, tid: str) -> dict[str, NotaJuez]:
        """Nota efectiva de cada juez (§5.1)."""
        return jueces.notas_efectivas(self.cargar(tid))

    def siguiente_paso(self, tid: str) -> Paso:
        """Qué toca hacer ahora (§11)."""
        return rondas.siguiente_paso(self.cargar(tid))

    def finalistas(self, tid: str) -> list[str]:
        """Finalistas marcados, o lista vacía si aún no se saben (§7 «Final»)."""
        return rondas.finalistas_marcados(self.cargar(tid))

    def ganador_final(self, tid: str) -> str | None:
        """Ganador de la final, si ya se registró (§6.4)."""
        return rondas.ganador_final(self.cargar(tid))

    def avisos_draw(self, tid: str, clave: str) -> list[str]:
        """Avisos vivos del draw de una ronda (§4.10, §5.2)."""
        torneo = self.cargar(tid)
        return validacion.avisos_draw(torneo, torneo.ronda(clave))

    def bloqueos_aprobacion(self, tid: str, clave: str) -> list[str]:
        """Lo que impide aprobar el draw ahora mismo (§3.3, §4.10)."""
        torneo = self.cargar(tid)
        return validacion.bloqueos_aprobacion(torneo, torneo.ronda(clave))

    def repeticiones(self, tid: str, clave: str) -> int:
        """Repeticiones de emparejamientos en el draw de la ronda (§4.5)."""
        return emparejamiento.repeticiones(self.cargar(tid), clave)

    def pares_repetidos(self, tid: str, clave: str) -> list[tuple[str, str, str]]:
        """Cada repetición del draw como (equipo, equipo, sala) (§4.5, §4.9)."""
        return emparejamiento.pares_repetidos(self.cargar(tid), clave)

    def posiciones_repetidas(self, tid: str, clave: str) -> list[tuple[str, str, int, str]]:
        """Equipos del draw que repiten una posición ya hecha: (equipo, posición,
        veces que ya la hizo, sala) (§4.6)."""
        torneo = self.cargar(tid)
        return posiciones.repetidas(torneo, torneo.ronda(clave))

    def jueces_libres(self, tid: str, clave: str) -> list[str]:
        """Jueces disponibles fuera del draw de la ronda (§4.10 «añadir»)."""
        torneo = self.cargar(tid)
        return jueces.jueces_libres(torneo, torneo.ronda(clave))

    def salas_completas(self, tid: str, clave: str) -> dict[str, bool]:
        """Sala → si tiene ya resultado completo (§6.1)."""
        ronda = self.cargar(tid).ronda(clave)
        return {s.id: rondas.sala_completa(ronda, s) for s in ronda.salas}

    def actuaciones_ronda(self, tid: str, clave: str) -> list[Actuacion]:
        """Actuaciones de una ronda, con los ausentes si está cerrada (§4.2, §6)."""
        return clasificacion.actuaciones(self.cargar(tid), [clave])

    def proyeccion(self, tid: str, clave: str) -> tuple[Torneo, Ronda]:
        """Torneo y ronda a proyectar. ErrorDominio si la ronda no se puede proyectar (§9)."""
        torneo = self.cargar(tid)
        ronda = torneo.ronda(clave)
        if not rondas.proyectable(ronda):
            raise ErrorDominio(f"El draw de {ronda.etiqueta} aún no está aprobado.")
        return torneo, ronda

    # ── Participantes (§3) ─────────────────────────────────────────────────

    def previsualizar_pegado(
        self, tid: str, tipo: TipoParticipante, texto: str
    ) -> VistaPreviaEquipos | VistaPreviaJueces:
        """Vista previa de una tabla pegada desde Excel (§3.1)."""
        torneo = self.cargar(tid)
        if tipo == "equipos":
            return importar.analizar_equipos(texto, [e.nombre for e in torneo.equipos])
        return importar.analizar_jueces(texto, [j.nombre for j in torneo.jueces])

    def importar_pegado(self, tid: str, tipo: TipoParticipante, texto: str) -> int:
        """Añade los equipos o jueces válidos del texto pegado. Devuelve cuántos."""
        vista = self.previsualizar_pegado(tid, tipo, texto)
        if not vista.filas:
            raise ErrorDominio("No hay ninguna fila válida que importar.")

        def cambio(torneo: Torneo, _momento: str) -> int:
            if isinstance(vista, VistaPreviaEquipos):
                rng = random.Random(self._semillas())
                return len(dominio_torneo.anadir_equipos(torneo, vista.filas, rng))
            return len(dominio_torneo.anadir_jueces(torneo, vista.filas))

        return self._accion(tid, f"Importados {len(vista.filas)} {tipo}", cambio)

    def anadir_equipo(self, tid: str, nombre: str, orador_1: str, orador_2: str) -> None:
        """Da de alta un equipo (§3.2)."""
        fila = AltaEquipo(nombre.strip(), orador_1.strip(), orador_2.strip())
        semilla = self._semillas()
        self._accion(
            tid,
            f"Equipo añadido: {fila.nombre}",
            lambda t, _m: dominio_torneo.anadir_equipos(t, [fila], random.Random(semilla)),
        )

    def anadir_juez(self, tid: str, nombre: str, nota_inicial: float | None) -> None:
        """Da de alta un juez (§3.2)."""
        fila = AltaJuez(nombre.strip(), nota_inicial)
        self._accion(
            tid,
            f"Juez añadido: {fila.nombre}",
            lambda t, _m: dominio_torneo.anadir_jueces(t, [fila]),
        )

    def renombrar(self, tid: str, entidad_id: str, nombre: str) -> None:
        """Corrige el nombre de un equipo, orador o juez en todas partes (§3.2)."""
        self._accion(
            tid,
            f"Nombre corregido: {nombre.strip()}",
            lambda t, _m: dominio_torneo.renombrar(t, entidad_id, nombre.strip()),
        )

    def sustituir_orador(self, tid: str, orador_id: str, nombre: str) -> None:
        """Sustituye a un orador por otro nuevo en su equipo (§3.2)."""
        self._accion(
            tid,
            f"Orador sustituido por {nombre.strip()}",
            lambda t, _m: dominio_torneo.sustituir_orador(t, orador_id, nombre.strip()),
        )

    def retirar_equipo(self, tid: str, equipo_id: str) -> Retirada:
        """Borra o desactiva un equipo (§3.2) y dice qué borradores se descartaron."""
        nombre = self.cargar(tid).nombre(equipo_id)
        return self._accion(
            tid,
            f"Equipo retirado: {nombre}",
            lambda t, m: dominio_torneo.retirar_equipo(t, equipo_id, m),
        )

    def reactivar_equipo(self, tid: str, equipo_id: str) -> None:
        """Reactiva un equipo desactivado (§3.2)."""
        nombre = self.cargar(tid).nombre(equipo_id)
        self._accion(
            tid,
            f"Equipo reactivado: {nombre}",
            lambda t, _m: dominio_torneo.reactivar_equipo(t, equipo_id),
        )

    def retirar_juez(self, tid: str, juez_id: str) -> Retirada:
        """Borra o desactiva un juez (§3.2) y dice de qué borradores salió."""
        nombre = self.cargar(tid).nombre(juez_id)
        return self._accion(
            tid,
            f"Juez retirado: {nombre}",
            lambda t, m: dominio_torneo.retirar_juez(t, juez_id, m),
        )

    def reactivar_juez(self, tid: str, juez_id: str) -> None:
        """Reactiva un juez desactivado (§3.2)."""
        nombre = self.cargar(tid).nombre(juez_id)
        self._accion(
            tid,
            f"Juez reactivado: {nombre}",
            lambda t, _m: dominio_torneo.reactivar_juez(t, juez_id),
        )

    def cambiar_nota_inicial(self, tid: str, juez_id: str, nota: float | None) -> None:
        """Cambia o quita la nota inicial de un juez (§5.1)."""
        nombre = self.cargar(tid).nombre(juez_id)
        self._accion(
            tid,
            f"Nota inicial de {nombre}",
            lambda t, _m: dominio_torneo.cambiar_nota_inicial(t, juez_id, nota),
        )

    # ── Ajustes (§2) ───────────────────────────────────────────────────────

    def actualizar_ajustes(self, tid: str, ajustes: Ajustes) -> None:
        """Cambia los datos y ajustes del torneo (§2, decisión C11)."""
        self._accion(
            tid,
            "Ajustes del torneo",
            lambda t, _m: dominio_torneo.actualizar_ajustes(t, ajustes),
        )

    # ── Draw (§3.3, §4, §5) ────────────────────────────────────────────────

    def marcar_ausencias(
        self, tid: str, clave: str, equipos: list[str], jueces_: list[str]
    ) -> None:
        """Fija equipos ausentes y jueces no disponibles de la ronda (§3.3)."""
        self._accion_ronda(
            tid,
            clave,
            "Ausencias",
            lambda t, m: rondas.marcar_ausencias(t, clave, equipos, jueces_, m),
        )

    def generar_draw(self, tid: str, clave: str) -> None:
        """Genera o regenera el draw con una semilla nueva (§4, §5)."""
        semilla = self._semillas()
        self._accion_ronda(
            tid,
            clave,
            "Draw generado",
            lambda t, m: emparejamiento.generar_draw(t, clave, semilla, m),
        )

    def resortear_posiciones(self, tid: str, clave: str, sala_id: str) -> None:
        """Vuelve a sortear las posiciones de una sala (§4.10)."""
        semilla = self._semillas()
        self._accion_ronda(
            tid,
            clave,
            "Posiciones resorteadas",
            lambda t, m: emparejamiento.resortear_posiciones(t, clave, sala_id, semilla, m),
        )

    def intercambiar_equipos(self, tid: str, clave: str, equipo_a: str, equipo_b: str) -> None:
        """Intercambia sala y posición de dos equipos (§4.10)."""
        self._accion_ronda(
            tid,
            clave,
            "Equipos intercambiados",
            lambda t, m: emparejamiento.intercambiar_equipos(t, clave, equipo_a, equipo_b, m),
        )

    def cambiar_nombre_sala(self, tid: str, clave: str, sala_id: str, nombre: str) -> None:
        """Cambia el nombre de sala de una fila del draw (§4.10)."""
        self._accion_ronda(
            tid,
            clave,
            "Nombre de sala",
            lambda t, m: emparejamiento.cambiar_nombre_sala(t, clave, sala_id, nombre, m),
        )

    def intercambiar_jueces(self, tid: str, clave: str, juez_a: str, juez_b: str) -> None:
        """Intercambia dos jueces del draw (§4.10)."""
        self._accion_ronda(
            tid,
            clave,
            "Jueces intercambiados",
            lambda t, m: jueces.intercambiar_jueces(t, clave, juez_a, juez_b, m),
        )

    def mover_juez(self, tid: str, clave: str, juez: str, sala_id: str) -> None:
        """Mueve un juez a otra sala (§4.10)."""
        self._accion_ronda(
            tid,
            clave,
            "Juez movido",
            lambda t, m: jueces.mover_juez(t, clave, juez, sala_id, m),
        )

    def quitar_juez(self, tid: str, clave: str, juez: str) -> None:
        """Quita un juez del draw (§4.10)."""
        self._accion_ronda(
            tid, clave, "Juez quitado", lambda t, m: jueces.quitar_juez(t, clave, juez, m)
        )

    def anadir_juez_a_sala(self, tid: str, clave: str, juez: str, sala_id: str) -> None:
        """Añade un juez libre a una sala (§4.10)."""
        self._accion_ronda(
            tid,
            clave,
            "Juez añadido a sala",
            lambda t, m: jueces.anadir_juez_a_sala(t, clave, juez, sala_id, m),
        )

    def cambiar_presidente(self, tid: str, clave: str, sala_id: str, juez: str) -> None:
        """Cambia el presidente de una sala (§4.10)."""
        self._accion_ronda(
            tid,
            clave,
            "Presidente cambiado",
            lambda t, m: jueces.cambiar_presidente(t, clave, sala_id, juez, m),
        )

    def aprobar_draw(self, tid: str, clave: str) -> None:
        """Aprueba el draw: queda fijo y se puede proyectar (§4.10)."""
        self._accion_ronda(tid, clave, "Draw aprobado", lambda t, m: rondas.aprobar(t, clave, m))

    def desbloquear_draw(self, tid: str, clave: str, *, borrar_resultados: bool = False) -> None:
        """Devuelve el draw a borrador (§4.10).

        Primero se comprueba con el dominio que se puede; si va a borrar
        resultados, se copia antes el fichero actual tal cual (R15).
        """
        with self._cerrojo:
            carpeta = self.carpeta(tid)
            torneo = disco.cargar(carpeta)
            ahora, momento = self._momento()
            etiqueta = torneo.ronda(clave).etiqueta
            rondas.desbloquear(torneo, clave, momento, borrar_resultados=borrar_resultados)
            if borrar_resultados:
                disco.copiar_actual(carpeta, f"Antes de borrar resultados · {etiqueta}", ahora)
            torneo.datos.modificado = momento
            disco.guardar(carpeta, torneo, f"Draw desbloqueado · {etiqueta}", ahora)

    def marcar_no_presentado(self, tid: str, clave: str, equipo_id: str) -> str:
        """Un swing sustituye a un equipo que no se presentó (§4.11). Devuelve el swing."""
        nombre = self.cargar(tid).nombre(equipo_id)
        etiqueta = self.cargar(tid).ronda(clave).etiqueta
        return self._accion(
            tid,
            f"No presentado: {nombre} · {etiqueta}",
            lambda t, m: emparejamiento.marcar_no_presentado(t, clave, equipo_id, m),
        )

    def deshacer_no_presentado(self, tid: str, clave: str, equipo_id: str) -> None:
        """Deshace un no presentado: el equipo vuelve a su sitio (§4.11)."""
        nombre = self.cargar(tid).nombre(equipo_id)
        self._accion_ronda(
            tid,
            clave,
            f"Sí se presentó: {nombre}",
            lambda t, m: emparejamiento.deshacer_no_presentado(t, clave, equipo_id, m),
        )

    # ── Resultados (§6) ────────────────────────────────────────────────────

    def guardar_resultados_sala(
        self,
        tid: str,
        clave: str,
        sala_id: str,
        entrada: EntradaResultado,
        *,
        aceptar_avisos: bool = False,
    ) -> ResultadoGuardado:
        """Valida y, si procede, guarda el resultado de una sala (§6).

        Si el dominio no lo guarda (errores, o avisos sin aceptar), no se toca
        el disco y se devuelve la validación para enseñarla.
        """
        with self._cerrojo:
            carpeta = self.carpeta(tid)
            torneo = disco.cargar(carpeta)
            ahora, momento = self._momento()
            hecho = rondas.guardar_resultado_sala(
                torneo, clave, sala_id, entrada, momento, aceptar_avisos=aceptar_avisos
            )
            if not hecho.guardado:
                return ResultadoGuardado(validacion=hecho.validacion, guardado=False)
            ronda = torneo.ronda(clave)
            torneo.datos.modificado = momento
            descripcion = f"Resultados · {ronda.etiqueta} · {ronda.sala(sala_id).nombre}"
            disco.guardar(carpeta, torneo, descripcion, ahora)
            return ResultadoGuardado(
                validacion=hecho.validacion,
                guardado=True,
                posteriores=_avisos_posteriores(torneo, clave),
            )

    def avisos_posteriores(self, tid: str, clave: str) -> list[AvisoPosterior]:
        """Avisos de §6.5: rondas posteriores a `clave` que ya tienen draw."""
        return _avisos_posteriores(self.cargar(tid), clave)

    # ── Valoraciones de jueces (§5.1) ──────────────────────────────────────

    def registrar_valoracion(
        self, tid: str, juez_id: str, clave: str, nota: float, origen: str
    ) -> None:
        """Registra una valoración de un juez en una ronda (§5.1)."""
        nombre = self.cargar(tid).nombre(juez_id)
        self._accion(
            tid,
            f"Valoración de {nombre}",
            lambda t, m: jueces.registrar_valoracion(t, juez_id, clave, nota, origen.strip(), m),
        )

    def borrar_valoracion(self, tid: str, valoracion_id: str) -> None:
        """Borra una valoración (§5.1)."""
        self._accion(
            tid, "Valoración borrada", lambda t, _m: jueces.borrar_valoracion(t, valoracion_id)
        )

    # ── Copias (§10) ───────────────────────────────────────────────────────

    def listar_copias(self, tid: str) -> list[Copia]:
        """Copias del torneo, la más reciente primero."""
        return disco.listar_copias(self.carpeta(tid))

    def restaurar_copia(self, tid: str, nombre: str) -> None:
        """Vuelve al estado de una copia; antes copia el estado actual tal cual (§10).

        Funciona aunque `torneo.json` esté dañado: la copia previa no lo lee.
        """
        with self._cerrojo:
            carpeta = self.carpeta(tid)
            restaurado = disco.cargar_copia(carpeta, nombre)
            ahora, _ = self._momento()
            disco.copiar_actual(carpeta, "Antes de restaurar una copia", ahora)
            disco.guardar(carpeta, restaurado, f"Copia restaurada: {nombre}", ahora)

    # ── Exportar (§10, arquitectura §6) ────────────────────────────────────

    def exportar_excel(self, tid: str) -> Path:
        """Exporta el torneo completo a `exportes/` y devuelve la ruta del libro."""
        with self._cerrojo:
            carpeta = self.carpeta(tid)
            torneo = disco.cargar(carpeta)
            claves = [r.clave for r in torneo.rondas if any(s.resultado for s in r.salas)]
            datos = exportar.DatosExportacion(
                actuaciones=clasificacion.actuaciones(torneo, claves),
                clasificacion_equipos=clasificacion.clasificar_equipos(torneo),
                clasificacion_oradores=clasificacion.clasificar_oradores(torneo),
                notas=jueces.notas_efectivas(torneo),
                oradores_swing=clasificacion.oradores_swing(torneo),
                posiciones=posiciones.conteo(torneo),
                finalistas=rondas.finalistas_marcados(torneo),
                ganador=rondas.ganador_final(torneo),
            )
            ruta = self._ruta_exportacion(carpeta, tid)
            try:
                exportar.exportar_excel(torneo, datos, ruta)
            except PermissionError as error:
                raise ErrorDominio(
                    "No se pudo escribir el Excel. ¿Está abierto otro con el mismo nombre?"
                ) from error
            return ruta

    def _ruta_exportacion(self, carpeta: Path, tid: str) -> Path:
        """`exportes/<id>_AAAAMMDD-HHMM.xlsx`, con sufijo -2, -3… si ya existe."""
        destino = carpeta / disco.CARPETA_EXPORTES
        destino.mkdir(exist_ok=True)
        base = f"{tid}_{self._reloj().strftime('%Y%m%d-%H%M')}"
        ruta = destino / f"{base}.xlsx"
        numero = 2
        while ruta.exists():
            ruta = destino / f"{base}-{numero}.xlsx"
            numero += 1
        return ruta
