"""Modelo de datos del torneo (especificación §0–§10, arquitectura §4).

Son dataclasses mutables que reflejan uno a uno `torneo.json`. Solo contienen
datos y búsquedas sencillas; las reglas viven en los demás módulos de
`dominio/`. Nada que se pueda calcular se guarda aquí (clasificaciones, notas
efectivas, puntos de equipo), salvo lo que depende del azar y los motivos.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

POSICIONES: tuple[str, ...] = ("AG", "AO", "BG", "BO")
"""Posiciones BP, siempre en este orden de columnas (§0)."""

CLAVE_FINAL = "F"
"""Clave de la ronda final en `rondas[].clave` (arquitectura §4)."""

EQUIPOS_FINAL = 4
"""Equipos que juegan la final (§1, §7 «Final»). Se guarda en `datos.eliminatorias`."""

FORMATO_ACTUAL = 3
"""Versión del formato de `torneo.json` (arquitectura §4)."""


class ErrorDominio(Exception):
    """Operación no permitida por las reglas. El mensaje es para la persona usuaria.

    Toda excepción esperable se convierte en un mensaje en español en la
    interfaz (arquitectura §8), así que el texto debe entenderse sin contexto.
    """


class EstadoRonda(str, Enum):
    """Estados de una ronda (§4.10)."""

    SIN_DRAW = "sin_draw"
    BORRADOR = "borrador"
    APROBADA = "aprobada"
    CERRADA = "cerrada"


class TipoRonda(str, Enum):
    """Tipo de ronda (arquitectura §4)."""

    CLASIFICATORIA = "clasificatoria"
    ELIMINATORIA = "eliminatoria"


@dataclass
class Config:
    """Ajustes de puntuación y draw (§2)."""

    puntos_por_puesto: list[int] = field(default_factory=lambda: [3, 2, 1, 0])
    orador_min: int = 50
    orador_max: int = 100
    puntos_ausencia: int = 50
    evitar_repeticiones: bool = True
    equilibrar_posiciones: bool = True
    premios_orador: int = 5
    max_iron: int = 2


@dataclass
class Eliminatoria:
    """Una ronda eliminatoria prevista (§1). Hoy solo existe la final."""

    clave: str
    etiqueta: str
    equipos: int


@dataclass
class DatosTorneo:
    """Datos generales del torneo (§2)."""

    organizador: str
    nombre: str
    fecha: str
    rondas_clasificatorias: int
    eliminatorias: list[Eliminatoria]
    salas: list[str]
    horarios: dict[str, str]
    creado: str
    modificado: str


@dataclass
class Equipo:
    """Equipo real o swing (§0, §4.2).

    `oradores` son los dos oradores actuales; los sustituidos siguen en
    `Torneo.oradores` con `equipo` apuntando aquí y `activo=False` (§3.2).
    `sorteo` es el número fijo de desempate (§2, §7.4); los swings no tienen.
    """

    id: str
    nombre: str
    oradores: list[str]
    swing: bool = False
    activo: bool = True
    sorteo: int | None = None


@dataclass
class Orador:
    """Orador de un equipo (§3.2). `activo=False` si fue sustituido."""

    id: str
    nombre: str
    equipo: str
    activo: bool = True


@dataclass
class Juez:
    """Juez (§5). `nota_inicial` es opcional (0–10)."""

    id: str
    nombre: str
    nota_inicial: float | None = None
    activo: bool = True


@dataclass
class Valoracion:
    """Nota de 0 a 10 que alguien pone a un juez tras una ronda (§5.1)."""

    id: str
    juez: str
    ronda: str
    nota: float
    origen: str
    registrada: str


@dataclass
class JuecesSala:
    """Tribunal de una sala: presidente y panelistas (§5.2)."""

    presidente: str | None = None
    panelistas: list[str] = field(default_factory=list)

    def todos(self) -> list[str]:
        """Presidente primero y después los panelistas."""
        return ([self.presidente] if self.presidente else []) + list(self.panelistas)


@dataclass
class Iron:
    """Un orador hizo los dos discursos de su equipo porque su compañero faltó (§6.1).

    `orador` es quien habló dos veces y `discursos` los puntos de cada
    discurso, en orden. El ausente es el otro orador del equipo en
    `ResultadoSala.oradores`, con los puntos de ausencia.
    """

    orador: str
    discursos: list[int]


@dataclass
class ResultadoSala:
    """Resultado de una sala (§6).

    `puestos`: equipo → 1..4. `oradores`: equipo → {orador → puntos}, en el
    orden en que hablaron; son los puntos del ranking de oradores (§8). En un
    iron, el presente figura con su mejor discurso y el ausente con los puntos
    de ausencia, y `iron[equipo]` guarda los dos discursos (§6.1). En la final
    puede ser parcial (§6.4): basta el ganador. `avisos`: avisos de §6.3
    aceptados al guardar.
    """

    puestos: dict[str, int] = field(default_factory=dict)
    oradores: dict[str, dict[str, int]] = field(default_factory=dict)
    iron: dict[str, Iron] = field(default_factory=dict)
    avisos: list[str] = field(default_factory=list)

    def discursos(self, equipo: str) -> list[int]:
        """Puntos de los discursos que dio el equipo en la sala (§6.1, §6.3, §7.2).

        En un iron, los dos discursos del orador presente; si no, los puntos
        de sus oradores. Vacía si no hay puntos del equipo.
        """
        if equipo in self.iron:
            return list(self.iron[equipo].discursos)
        return list(self.oradores.get(equipo, {}).values())


@dataclass
class Sala:
    """Una sala del draw (§4).

    `posiciones`: posición (AG, AO, BG, BO) → id de equipo. `orden` es la
    fuerza de la sala en el corte: 1 = la más fuerte (§4.4, §4.7).
    """

    id: str
    nombre: str
    orden: int
    posiciones: dict[str, str]
    jueces: JuecesSala = field(default_factory=JuecesSala)
    resultado: ResultadoSala | None = None

    def equipos(self) -> list[str]:
        """Equipos de la sala en orden AG, AO, BG, BO."""
        return [self.posiciones[p] for p in POSICIONES if p in self.posiciones]

    def posicion_de(self, equipo: str) -> str | None:
        """Posición del equipo en esta sala, o None si no está."""
        for posicion, eid in self.posiciones.items():
            if eid == equipo:
                return posicion
        return None


@dataclass
class Ausencias:
    """Disponibilidad de una ronda (§3.3, §4.2).

    `equipos` y `jueces` los marca el usuario antes del draw. `oradores` se
    rellena al cerrar la ronda: equipo ausente → los dos oradores que tenía en
    ese momento, que reciben los puntos de ausencia (§4.2). Se congela para que
    una sustitución posterior no cambie el pasado. `no_presentados`: equipo
    que no se presentó con el draw aprobado → swing que ocupa su sitio
    (§4.11); el equipo está además en `equipos`.
    """

    equipos: list[str] = field(default_factory=list)
    jueces: list[str] = field(default_factory=list)
    oradores: dict[str, list[str]] = field(default_factory=dict)
    no_presentados: dict[str, str] = field(default_factory=dict)


@dataclass
class Motivo:
    """Entrada del registro interno de motivos (§0, §4.9). Nunca se proyecta."""

    tipo: str
    texto: str
    momento: str


@dataclass
class Ronda:
    """Una ronda clasificatoria o eliminatoria (§4, §7, arquitectura §4).

    Existen todas desde que se crea el torneo, en estado `SIN_DRAW`, para
    poder marcar ausencias antes de generar el draw.
    """

    clave: str
    tipo: TipoRonda
    etiqueta: str
    estado: EstadoRonda = EstadoRonda.SIN_DRAW
    ausentes: Ausencias = field(default_factory=Ausencias)
    semilla: int | None = None
    salas: list[Sala] = field(default_factory=list)
    motivos: list[Motivo] = field(default_factory=list)

    @property
    def es_clasificatoria(self) -> bool:
        """True si cuenta para las clasificaciones (§7, §8)."""
        return self.tipo is TipoRonda.CLASIFICATORIA

    def sala(self, sala_id: str) -> Sala:
        """Sala por id; ErrorDominio si no existe."""
        for sala in self.salas:
            if sala.id == sala_id:
                return sala
        raise ErrorDominio(f"La sala {sala_id} no existe en {self.etiqueta}.")

    def sala_de_equipo(self, equipo: str) -> Sala | None:
        """Sala en la que juega el equipo, o None si no está en el draw."""
        for sala in self.salas:
            if equipo in sala.posiciones.values():
                return sala
        return None

    def sala_de_juez(self, juez: str) -> Sala | None:
        """Sala en la que está el juez, o None si no está en el draw."""
        for sala in self.salas:
            if juez in sala.jueces.todos():
                return sala
        return None


@dataclass
class Torneo:
    """El torneo completo: lo que se guarda en `torneo.json` (arquitectura §4).

    `contadores` guarda el último número usado por cada prefijo de id para
    que los ids nunca se reutilicen, aunque se borre algo.
    """

    datos: DatosTorneo
    config: Config
    equipos: list[Equipo] = field(default_factory=list)
    oradores: list[Orador] = field(default_factory=list)
    jueces: list[Juez] = field(default_factory=list)
    valoraciones: list[Valoracion] = field(default_factory=list)
    rondas: list[Ronda] = field(default_factory=list)
    contadores: dict[str, int] = field(default_factory=dict)
    formato: int = FORMATO_ACTUAL

    # ── Búsquedas ──────────────────────────────────────────────────────────

    def equipo(self, equipo_id: str) -> Equipo:
        """Equipo por id; ErrorDominio si no existe."""
        for equipo in self.equipos:
            if equipo.id == equipo_id:
                return equipo
        raise ErrorDominio(f"El equipo {equipo_id} no existe.")

    def orador(self, orador_id: str) -> Orador:
        """Orador por id; ErrorDominio si no existe."""
        for orador in self.oradores:
            if orador.id == orador_id:
                return orador
        raise ErrorDominio(f"El orador {orador_id} no existe.")

    def juez(self, juez_id: str) -> Juez:
        """Juez por id; ErrorDominio si no existe."""
        for juez in self.jueces:
            if juez.id == juez_id:
                return juez
        raise ErrorDominio(f"El juez {juez_id} no existe.")

    def ronda(self, clave: str) -> Ronda:
        """Ronda por clave ("1", "2"…, "F"); ErrorDominio si no existe."""
        for ronda in self.rondas:
            if ronda.clave == clave:
                return ronda
        raise ErrorDominio(f"La ronda {clave} no existe.")

    def equipos_eliminatoria(self, clave: str = CLAVE_FINAL) -> int:
        """Equipos de la eliminatoria según `datos.eliminatorias` (§1); si no
        la describe, `EQUIPOS_FINAL`."""
        for eliminatoria in self.datos.eliminatorias:
            if eliminatoria.clave == clave:
                return eliminatoria.equipos
        return EQUIPOS_FINAL

    def rondas_clasificatorias(self) -> list[Ronda]:
        """Rondas clasificatorias en orden."""
        return [r for r in self.rondas if r.es_clasificatoria]

    def equipos_reales(self, *, solo_activos: bool = True) -> list[Equipo]:
        """Equipos inscritos (no swings), en orden de alta."""
        return [e for e in self.equipos if not e.swing and (e.activo or not solo_activos)]

    def oradores_de(self, equipo_id: str) -> list[Orador]:
        """Todos los oradores que han pertenecido al equipo, actuales primero."""
        actuales = self.equipo(equipo_id).oradores
        todos = [o for o in self.oradores if o.equipo == equipo_id]
        return sorted(todos, key=lambda o: (o.id not in actuales, o.id))

    def nombre(self, entidad_id: str) -> str:
        """Nombre visible de un equipo, orador o juez a partir de su id."""
        for coleccion in (self.equipos, self.oradores, self.jueces):
            for entidad in coleccion:
                if entidad.id == entidad_id:
                    return entidad.nombre
        return entidad_id

    # ── Identificadores ────────────────────────────────────────────────────

    def nuevo_id(self, prefijo: str) -> str:
        """Siguiente id estable para el prefijo (E, O, J, V…); nunca se reutiliza."""
        siguiente = self.contadores.get(prefijo, 0) + 1
        self.contadores[prefijo] = siguiente
        cifras = 3 if prefijo == "V" else 2
        return f"{prefijo}{siguiente:0{cifras}d}"
