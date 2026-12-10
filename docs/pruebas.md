# Pruebas y simulación — Tabulador BP

Qué se comprueba, dónde y cómo ejecutarlo. Toda regla nueva o cambiada lleva
sus pruebas en la misma sesión (`CLAUDE.md`, regla 3).

```
.venv\Scripts\python -m pytest            # todas las pruebas (incluye la simulación)
.venv\Scripts\python -m tests.simulacion  # la simulación sola, con informes legibles
.venv\Scripts\ruff check . ; .venv\Scripts\ruff format --check .
```

Reglas para las pruebas:

- Independientes entre sí, con carpetas temporales (`tmp_path`) y
  `random.Random(semilla)` fijo. **Nunca** tocan `torneos/` ni los conjuntos
  reales de `participantes/` (no están en git: tienen nombres de personas).
- Cada prueba cita la sección de la especificación que comprueba.
- `tests/fabrica.py` construye torneos a mano, sin el dominio, para que la
  prueba de un módulo no dependa de que otro funcione.
- `tests/datos/participantes/torneo-de-prueba/` es un conjunto ficticio con la
  forma del I Torneo Interno (14 equipos, 4 jueces con nota 10).

## 1. Pruebas automáticas (pytest)

| Fichero | Qué comprueba |
|---|---|
| `test_emparejamiento.py` | §4: cada presente una vez y los ausentes ninguna; ⌈n/4⌉ salas y 4·salas − n swings (n de 2 a 41), siempre en la última sala; ronda 1 reproducible con la semilla; desde la ronda 2, salas por clasificación salvo intercambios de §4.5 (solo contiguas y con los mismos puntos, nunca más repeticiones, desactivable); posiciones = permutación de AG/AO/BG/BO; nombres de sala y su ampliación; operaciones manuales en borrador. |
| `test_posiciones.py` | §4.6: coste por posición repetida y por repetir la de la ronda anterior; se elige un reparto de coste mínimo, al azar entre los igual de buenos; nunca cambia las salas; reduce mucho las repeticiones frente al azar; la final y la ronda 1 siguen al azar; «volver a sortear» busca otro reparto igual de bueno o avisa. |
| `test_clasificacion.py` | §7 y §8: un caso en que decide cada criterio (puntos, media, fuerza de oponentes, sorteo) y el texto del desempate; ausencias (0 y 50); swings fuera; puestos compartidos y premiados con empate; sustitutos por separado; la final no cuenta. |
| `test_jueces.py` | §5: nota efectiva en todos los casos de datos; presidentes de la sala más fuerte a la más débil; panelistas en ronda; menos jueces que salas; no disponibles; final con 1 a 4 jueces. |
| `test_validacion.py` | §6.2 y §6.3: lo que bloquea (puestos, rango, enteros, datos que faltan) y lo que avisa (victoria con menos puntos, empate de sumas); avisos y bloqueos del draw. |
| `test_iron.py` · `test_no_presentado.py` | §6.1 (iron, máximo de irons y final) y §4.11 (equipo no presentado, deshacer, retirar). |
| `test_disponibilidad.py` · `test_rondas.py` · `test_torneo.py` | Quién juega cada ronda; estados de ronda (§4.10), resultados y siguiente paso (§11); crear torneo, ajustes y participantes (§2, §3). |
| `test_formato.py` · `test_disco.py` | JSON ⇄ modelo sin pérdida y migraciones de formato; guardado atómico, copias, restaurar y recuperar un `torneo.json` dañado (§10). |
| `test_importar.py` · `test_exportar.py` | CSV con `;` o `,`, BOM, cabecera opcional, duplicados y filas incompletas, pegado desde Excel (§3.1); el Excel exportado (arquitectura §6). |
| `test_servicio.py` | Cada acción del usuario: carga → dominio → guarda + copia. |
| `test_web.py` | Todas las páginas responden en cada estado del torneo; formularios de cada pantalla; la proyección no muestra datos internos; **ningún recurso de internet** en plantillas ni estáticos; peticiones de otras webs rechazadas. |
| `test_portatil.py` | La versión portátil se construye, arranca aislada y no borra carpetas ajenas (arquitectura §7). |
| `test_simulacion.py` | Los escenarios de §2 pasan. |

## 2. Simulación

`tests/simulacion.py` juega torneos completos **a través de `servicio.py`**,
como lo haría la interfaz, con resultados aleatorios verosímiles (casi
siempre coherentes con los puestos y a veces no, para provocar avisos).
Comprueba en cada ronda los invariantes de §1 (presentes una vez, swings en
la última sala, salas por clasificación, jueces) y escribe un informe legible
por escenario en `tests/salida-simulacion/` (ignorado por git).

1. **Este torneo**: 14 equipos y 4 jueces con nota 10, 2 clasificatorias +
   final, exportación.
2. **Apagón y reanudación**: a mitad de la ronda 1 se descarta todo lo que
   hay en memoria y se sigue desde disco; con las mismas semillas, el final
   es idéntico al de una ejecución sin interrupción.
3. **Imprevistos**: equipo ausente (3 swings), orador ausente, juez no
   disponible, final con 2 jueces, orador sustituido, nombre corregido.
4. **Torneo grande**: 41 equipos, 5 clasificatorias, 12 jueces con
   valoraciones esporádicas. Compara, con los ajustes «Evitar repeticiones» y
   «Equilibrar posiciones» activados y desactivados, las repeticiones de
   emparejamientos y las posiciones repetidas por ronda.
5. **Volver atrás**: restaurar una copia de mitad de torneo y continuar.
6. **Ensayo del usuario**: equipo añadido y retirado con el borrador hecho,
   regenerar, iron en la ronda 1, equipo no presentado en la ronda 2, final y
   exportación con la hoja de swings.

Los escenarios 1, 3 y 6 comprueban además que el Excel exportado cuadra con
el JSON.

## 3. Antes de un torneo

- [ ] `pytest` en verde; `ruff check` y `ruff format --check` sin errores.
- [ ] Si cambió el código: `construir-portatil.bat` para rehacer la versión
      portátil (la de `dist/` no se actualiza sola).
- [ ] Los participantes en `participantes/<conjunto>/` (o pegados al crear el
      torneo) y el torneo creado desde **Inicio**.
- [ ] Borrando `.venv`, `Tabulador.bat` reinstala solo desde `vendor/wheels`
      (sin internet) y arranca; un segundo clic solo abre la pestaña.
