"""Los escenarios de simulación de docs/pruebas.md §2 pasan (en carpetas temporales)."""

import pytest

from tests import simulacion


@pytest.mark.parametrize("nombre", list(simulacion.ESCENARIOS))
def test_escenario(nombre, tmp_path):
    """Cada escenario juega su torneo entero sin romper ningún invariante (§4)."""
    informe = simulacion.ESCENARIOS[nombre](tmp_path)
    assert len(informe.lineas) > 3
