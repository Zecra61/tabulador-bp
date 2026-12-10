"""Redacción de motivos y formato de números en español (§0, §4.9).

Los motivos son el registro interno de por qué el draw o la clasificación
quedaron así. Nunca se proyectan.
"""

from __future__ import annotations

from tabulador.dominio.modelo import Motivo

# Tipos de motivo (campo `Motivo.tipo`). La interfaz los agrupa por tipo.
GENERACION = "generacion"  # Draw generado: semilla y resumen.
CORTE = "corte"  # Orden de clasificación usado para cortar en salas (§4.4).
DESEMPATE = "desempate"  # Qué criterio separó a dos equipos en una frontera.
REPETICIONES = "repeticiones"  # Intercambios para evitar repeticiones (§4.5).
POSICIONES = "posiciones"  # Cómo se equilibraron las posiciones (§4.6).
JUECES = "jueces"  # Reparto de jueces y sorteos de empates (§5.2, §5.3).
AVISO = "aviso"  # Avisos (faltan jueces, victoria con menos puntos…).
MANUAL = "manual"  # Cambio manual en borrador (§4.10).
ESTADO = "estado"  # Aprobar, desbloquear, cerrar (§4.10).
RESULTADO = "resultado"  # Resultados guardados o corregidos (§6).


def nuevo(tipo: str, texto: str, momento: str) -> Motivo:
    """Crea un motivo con el momento (ISO, segundos) que pasa quien llama."""
    return Motivo(tipo=tipo, texto=texto, momento=momento)


def numero(valor: float, decimales: int = 2) -> str:
    """Número con coma decimal, p. ej. 74.25 → «74,25» (§7, transparencia)."""
    return f"{valor:.{decimales}f}".replace(".", ",")


def nota(valor: float) -> str:
    """Nota de juez con un decimal, p. ej. 8.333 → «8,3» (§5.1)."""
    return numero(valor, 1)
