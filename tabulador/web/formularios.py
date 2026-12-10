"""Lectura de formularios del navegador → objetos que espera el servicio (arquitectura §3).

Aquí solo se traduce texto a tipos (entero, decimal con coma, listas). Las
reglas del torneo (rangos, obligatorios, coherencia) las comprueba el dominio.
"""

from __future__ import annotations

from werkzeug.datastructures import MultiDict

from tabulador.dominio.modelo import CLAVE_FINAL, Config, ErrorDominio, Sala, Torneo
from tabulador.dominio.torneo import Ajustes
from tabulador.dominio.validacion import EntradaResultado
from tabulador.servicio import FormularioTorneo

Formulario = MultiDict[str, str]
"""Lo que llega en `request.form`."""

_MAXIMO_RONDAS_A_PINTAR = 30
"""Tope de casillas de horario al repintar «Nuevo torneo» (el mismo que usa app.js)."""


class ErrorFormulario(ErrorDominio):
    """Un campo no se puede interpretar (p. ej. letras donde va un número)."""


# ── Tipos sencillos ────────────────────────────────────────────────────────


def texto(form: Formulario, campo: str) -> str:
    """Texto de un campo sin espacios alrededor ("" si no viene)."""
    return form.get(campo, "").strip()


def entero(form: Formulario, campo: str, etiqueta: str) -> int:
    """Número entero de un campo; ErrorFormulario si no lo es."""
    valor = texto(form, campo)
    try:
        return int(valor)
    except ValueError:
        raise ErrorFormulario(f"«{etiqueta}» debe ser un número entero.") from None


def decimal_opcional(valor: str, etiqueta: str) -> float | None:
    """Número con coma o punto decimal («8,5»), o None si está vacío."""
    valor = valor.strip().replace(",", ".")
    if not valor:
        return None
    try:
        return float(valor)
    except ValueError:
        raise ErrorFormulario(f"«{etiqueta}» debe ser un número (por ejemplo 8,5).") from None


def decimal(valor: str, etiqueta: str) -> float:
    """Como `decimal_opcional`, pero el campo es obligatorio."""
    numero = decimal_opcional(valor, etiqueta)
    if numero is None:
        raise ErrorFormulario(f"Falta «{etiqueta}».")
    return numero


def lineas(valor: str) -> list[str]:
    """Una entrada por línea, sin líneas vacías (lista de salas, §2)."""
    return [linea.strip() for linea in valor.splitlines() if linea.strip()]


# ── Torneo y ajustes (§2) ──────────────────────────────────────────────────


def leer_config(form: Formulario) -> Config:
    """Puntuación y opciones del draw (§2)."""
    puntos = [entero(form, f"puntos_{i}", f"Puntos del {i}.º") for i in range(1, 5)]
    return Config(
        puntos_por_puesto=puntos,
        orador_min=entero(form, "orador_min", "Mínimo de orador"),
        orador_max=entero(form, "orador_max", "Máximo de orador"),
        puntos_ausencia=entero(form, "puntos_ausencia", "Puntos de ausencia"),
        evitar_repeticiones=form.get("evitar_repeticiones") == "1",
        equilibrar_posiciones=form.get("equilibrar_posiciones") == "1",
        premios_orador=entero(form, "premios_orador", "Premios de orador"),
        # Campo añadido después (U4): si un formulario antiguo no lo envía, vale el de §2.
        max_iron=(
            entero(form, "max_iron", "Máximo de rondas en iron")
            if "max_iron" in form
            else Config().max_iron
        ),
    )


def leer_horarios(form: Formulario, rondas: int) -> dict[str, str]:
    """Horario por ronda, incluida la final (§2). Los vacíos no se guardan."""
    claves = [str(r) for r in range(1, rondas + 1)] + [CLAVE_FINAL]
    horarios = {clave: texto(form, f"horario_{clave}") for clave in claves}
    return {clave: valor for clave, valor in horarios.items() if valor}


def leer_ajustes(form: Formulario) -> Ajustes:
    """Campos editables del torneo en Resumen → Ajustes (§2, decisión C11)."""
    rondas = entero(form, "rondas_clasificatorias", "Rondas clasificatorias")
    return Ajustes(
        organizador=texto(form, "organizador"),
        nombre=texto(form, "nombre"),
        fecha=texto(form, "fecha"),
        rondas_clasificatorias=rondas,
        salas=lineas(form.get("salas", "")),
        horarios=leer_horarios(form, max(rondas, 0)),
        config=leer_config(form),
    )


def leer_formulario_torneo(form: Formulario) -> FormularioTorneo:
    """Formulario «Nuevo torneo» (§2): ajustes y origen de los participantes (§3.1)."""
    ajustes = leer_ajustes(form)
    usar_conjunto = form.get("origen") == "conjunto"
    return FormularioTorneo(
        organizador=ajustes.organizador,
        nombre=ajustes.nombre,
        fecha=ajustes.fecha,
        rondas_clasificatorias=ajustes.rondas_clasificatorias,
        salas=ajustes.salas,
        horarios=ajustes.horarios,
        config=ajustes.config,
        conjunto=(texto(form, "conjunto") or None) if usar_conjunto else None,
        # El texto pegado se conserva aunque se elija un conjunto (manda el
        # conjunto): así no se pierde si se vuelve a pintar el formulario.
        equipos_pegados=form.get("equipos_pegados", ""),
        jueces_pegados=form.get("jueces_pegados", ""),
    )


def formulario_torneo_escrito(form: Formulario, por_defecto: FormularioTorneo) -> FormularioTorneo:
    """Lo escrito en «Nuevo torneo», para volver a pintarlo tras un error (§2).

    No lanza nada: los textos se conservan tal cual (también lo pegado) y los
    números que no se entienden se sustituyen por los de `por_defecto`.
    """
    base = por_defecto.config
    rondas = _entero_o(form, "rondas_clasificatorias", por_defecto.rondas_clasificatorias)
    if not 1 <= rondas <= _MAXIMO_RONDAS_A_PINTAR:
        rondas = por_defecto.rondas_clasificatorias
    config = Config(
        puntos_por_puesto=[
            _entero_o(form, f"puntos_{i}", base.puntos_por_puesto[i - 1]) for i in range(1, 5)
        ],
        orador_min=_entero_o(form, "orador_min", base.orador_min),
        orador_max=_entero_o(form, "orador_max", base.orador_max),
        puntos_ausencia=_entero_o(form, "puntos_ausencia", base.puntos_ausencia),
        evitar_repeticiones=form.get("evitar_repeticiones") == "1",
        equilibrar_posiciones=form.get("equilibrar_posiciones") == "1",
        premios_orador=_entero_o(form, "premios_orador", base.premios_orador),
        max_iron=_entero_o(form, "max_iron", base.max_iron),
    )
    return FormularioTorneo(
        organizador=form.get("organizador", ""),
        nombre=form.get("nombre", ""),
        fecha=texto(form, "fecha"),
        rondas_clasificatorias=rondas,
        salas=lineas(form.get("salas", "")),
        horarios=leer_horarios(form, rondas),
        config=config,
        conjunto=texto(form, "conjunto") or por_defecto.conjunto,
        equipos_pegados=form.get("equipos_pegados", ""),
        jueces_pegados=form.get("jueces_pegados", ""),
    )


def _entero_o(form: Formulario, campo: str, defecto: int) -> int:
    """Entero del campo, o `defecto` si no se entiende."""
    try:
        return int(texto(form, campo))
    except ValueError:
        return defecto


# ── Ronda (§3.3, §6) ───────────────────────────────────────────────────────


def leer_ausencias(form: Formulario) -> tuple[list[str], list[str]]:
    """Casillas de equipos ausentes y jueces no disponibles (§3.3)."""
    return form.getlist("equipo"), form.getlist("juez")


def leer_entrada_resultado(form: Formulario, equipos: list[str]) -> EntradaResultado:
    """Formulario de resultados de una sala, tal cual se escribió (§6.1, decisión C20)."""
    puestos = {eid: texto(form, f"puesto_{eid}") for eid in equipos}
    oradores = {
        eid: [(texto(form, f"orador_{eid}_{i}"), texto(form, f"puntos_{eid}_{i}")) for i in (1, 2)]
        for eid in equipos
    }
    # Iron (§6.1): casilla «ausente» y 2.º discurso de cada fila.
    ausentes = {eid: [form.get(f"ausente_{eid}_{i}") == "1" for i in (1, 2)] for eid in equipos}
    segundos = {eid: [texto(form, f"segundo_{eid}_{i}") for i in (1, 2)] for eid in equipos}
    return EntradaResultado(
        puestos=puestos, oradores=oradores, ausentes=ausentes, segundos=segundos
    )


def valores_sala(torneo: Torneo, sala: Sala) -> EntradaResultado:
    """Valores con los que se rellena el formulario de una sala (§6.1).

    Lo ya guardado si lo hay; si no, los oradores actuales de cada equipo con
    los puntos en blanco. Siempre dos pares por equipo. En un iron guardado,
    la fila del presente lleva su 1.er discurso y su 2.º en `segundos`, y la
    del ausente va marcada.
    """
    resultado = sala.resultado
    puestos: dict[str, str] = {}
    oradores: dict[str, list[tuple[str, str]]] = {}
    ausentes: dict[str, list[bool]] = {}
    segundos: dict[str, list[str]] = {}
    for eid in sala.equipos():
        guardados = resultado.oradores.get(eid, {}) if resultado else {}
        iron = resultado.iron.get(eid) if resultado else None
        pares = [(oid, str(puntos)) for oid, puntos in guardados.items()]
        libres = [oid for oid in torneo.equipo(eid).oradores if oid not in guardados]
        pares += [(oid, "") for oid in libres]
        pares = [*pares, ("", ""), ("", "")][:2]
        ausentes[eid] = [False, False]
        segundos[eid] = ["", ""]
        if iron is not None:
            for i, (oid, _) in enumerate(pares):
                if oid == iron.orador:
                    pares[i] = (oid, str(iron.discursos[0]))
                    segundos[eid][i] = str(iron.discursos[1])
                else:
                    ausentes[eid][i] = True
        oradores[eid] = pares
        puesto = resultado.puestos.get(eid) if resultado else None
        puestos[eid] = str(puesto) if puesto is not None else ""
    return EntradaResultado(
        puestos=puestos, oradores=oradores, ausentes=ausentes, segundos=segundos
    )
