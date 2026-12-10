# Arquitectura — Tabulador BP

Cómo está construido y por qué. Las reglas de negocio están en
`especificacion.md`; aquí solo se decide **dónde vive cada cosa**.

## 1. Forma general

Un programa en **Python** que levanta un pequeño servidor web **solo en el
propio ordenador** (`127.0.0.1`) y se maneja desde el navegador. Sin internet,
sin cuentas, sin nada externo.

```
 Acceso directo ─▶ Tabulador.bat ─▶ Python (.venv) ─▶ servidor local ─▶ navegador
                                         │
                                         ▼
                         torneos/<torneo>/torneo.json  (+ copias/, exportes/)
```

### Restricciones duras

- **Cero recursos de internet en tiempo de uso**: nada de CDN, Google Fonts,
  scripts remotos ni llamadas de red. Fuentes del sistema (`Segoe UI` en
  Windows) o ficheros incluidos en el repo. Ninguna petición sale de
  `127.0.0.1`.
- **Instalación también sin internet**: las dependencias se guardan como
  ficheros `.whl` en `vendor/wheels/` y se instalan desde ahí
  (`pip install --no-index --find-links vendor/wheels`). Solo si eso falla se
  intenta por internet.
- **Dependencias de ejecución mínimas**: `Flask` (web), `waitress` (servidor
  estable en Windows), `openpyxl` (exportar a Excel). De desarrollo: `pytest`
  y `ruff`. Ninguna más sin preguntar al usuario.
- **Sin paso de compilación en el frontend**: HTML con plantillas Jinja, un
  CSS y JavaScript sencillo sin frameworks ni npm. Cualquier cambio futuro se
  hace editando ficheros legibles.
- **Windows** es la plataforma objetivo. El código no debe depender de Windows
  salvo en el lanzador y el acceso directo (el resto debe correr en cualquier
  sistema para poder probarlo).

## 2. Estructura de carpetas

```
C:\tabulador\
├── Tabulador.bat              # Arranque con doble clic (y primera instalación)
├── crear-acceso-directo.bat   # Crea el acceso directo del escritorio (una vez)
├── MANUAL.md                  # Manual de uso (corto, para el usuario)
├── README.md                  # Qué es esto, en diez líneas
├── CLAUDE.md                  # Memoria para sesiones de Claude Code
├── requirements.txt           # Dependencias de ejecución, con versión fijada
├── requirements-dev.txt       # pytest, ruff
├── pyproject.toml             # Configuración de ruff y pytest
├── docs/                      # especificacion, arquitectura, decisiones, pruebas
├── marca/                     # icono.ico, logo.png (opcional)
├── participantes/
│   ├── _plantilla/            # equipos.csv y jueces.csv vacíos de ejemplo
│   └── <conjunto>/            # p. ej. i-torneo-interno-2026/
├── torneos/                   # Lo crea el programa. Una carpeta por torneo
│   └── 2026-11-20-i-torneo-interno/
│       ├── torneo.json        # LA verdad del torneo
│       ├── copias/            # Una copia por acción
│       └── exportes/          # Excel exportados
├── registro/                  # tabulador.log (errores, arranques)
├── vendor/wheels/             # Dependencias para instalar sin internet
├── tabulador/                 # Código de la aplicación (paquete Python)
├── tests/                     # Pruebas y simulación (datos/: participantes ficticios)
├── construir-portatil.bat     # Construye la versión portátil (§7)
├── herramientas/              # construir_portatil.py y los ficheros de la versión portátil
└── dist/TabuladorBP/          # La versión portátil construida (no va a git)
```

## 3. Capas del código

```
tabulador/
├── __main__.py        # Arranque: instancia única, puerto, abrir navegador
├── config.py          # Rutas, puerto, constantes. Nada más
├── dominio/           # ── REGLAS PURAS ──
│   ├── modelo.py          # dataclasses = torneo.json: Torneo, Equipo, Orador, Juez,
│   │                      #   Valoracion, Ronda, Sala, ResultadoSala, Motivo…
│   ├── disponibilidad.py  # Quién juega cada ronda (participantes, finalistas, jueces)
│   ├── clasificacion.py   # §7 equipos y §8 oradores, actuaciones, finalistas
│   ├── emparejamiento.py  # §4.2–4.7, §4.11: participantes, swings, cortes,
│   │                      #   repeticiones, nombres de sala, no presentados; §7 final
│   ├── posiciones.py      # §4.6: equilibrio de posiciones entre rondas
│   ├── jueces.py          # §5: nota efectiva, reparto y cambios manuales
│   ├── validacion.py      # §6.2–6.3: errores que bloquean y avisos; avisos del draw
│   ├── rondas.py          # §4.10 estados, guardar resultados, §11 siguiente paso
│   ├── torneo.py          # §2 crear torneo y ajustes, §3 participantes
│   └── motivos.py         # Cómo se redactan los motivos
├── almacen/           # ── DISCO ──
│   ├── formato.py         # JSON ⇄ modelo, versión de formato y migraciones
│   ├── disco.py           # Guardado atómico, copias, carga, recuperación
│   ├── importar.py        # CSV y texto pegado → participantes
│   └── exportar.py        # Excel
├── servicio.py        # ── CASOS DE USO ── única puerta de entrada a los datos
└── web/               # ── INTERFAZ ──
    ├── app.py             # Fábrica de la aplicación Flask, /salud, /cerrar, seguridad
    ├── rutas_*.py         # Rutas finas: leen el formulario, llaman al servicio,
    │                      #   pintan la plantilla. Sin reglas
    ├── formularios.py     # Texto del formulario → tipos (sin reglas del torneo)
    ├── presentacion.py    # Filtros de plantilla (números, fechas, estados)
    ├── contexto.py        # Fontanería común de las rutas (servicio, redirecciones)
    ├── errores.py         # Errores en español (dominio, fichero ilegible, HTTP)
    ├── plantillas/        # Jinja
    └── estaticos/         # css/ (tema.css = colores), js/
```

**Reglas de dependencia (obligatorias):**

- `dominio/` no importa nada de `almacen/`, `servicio`, `web/` ni Flask. No
  lee ni escribe disco, no usa la hora del sistema, no usa `random` global:
  recibe un `random.Random` y la fecha como parámetros. Así todo es
  reproducible y probable.
- `almacen/` conoce el modelo, no las reglas.
- `servicio.py` es lo único que combina dominio y almacén. **Cada acción del
  usuario es una función del servicio** (`generar_draw`, `intercambiar_equipos`,
  `aprobar_draw`, `guardar_resultados_sala`, `registrar_valoracion`,
  `restaurar_copia`…) que: carga el torneo, aplica el dominio, guarda,
  hace la copia con una descripción legible y devuelve el resultado.
- `web/` solo llama al servicio. Si una regla aparece en una ruta o en
  JavaScript, está en el sitio equivocado. El JavaScript solo gestiona clics
  (selección para intercambiar, confirmaciones) y envía peticiones.

## 4. Formato de `torneo.json`

Un único fichero JSON legible (UTF-8, indentado, claves en español). Los
identificadores son estables (`E01`, `O01`, `J01`, `S1`…) y **nunca se
reutilizan**; los nombres se pueden cambiar sin romper nada.

```json
{
  "formato": 3,
  "torneo": {
    "organizador": "Club de debate",
    "nombre": "I Torneo Interno",
    "fecha": "2026-11-20",
    "rondas_clasificatorias": 2,
    "eliminatorias": [{"etiqueta": "Final", "equipos": 4}],
    "salas": ["Sala 1", "Sala 2", "Sala 3", "Sala 4"],
    "horarios": {"1": "14:00–16:00", "2": "16:00–18:00", "F": "18:00–20:00"},
    "creado": "2026-11-19T10:00:00",
    "modificado": "2026-11-20T16:05:12"
  },
  "config": {
    "puntos_por_puesto": [3, 2, 1, 0],
    "orador_min": 50, "orador_max": 100, "puntos_ausencia": 50,
    "evitar_repeticiones": true,
    "equilibrar_posiciones": true,
    "premios_orador": 5,
    "max_iron": 2
  },
  "equipos": [
    {"id": "E01", "nombre": "Equipo 1", "oradores": ["O01", "O02"],
     "swing": false, "activo": true, "sorteo": 7}
  ],
  "oradores": [
    {"id": "O01", "nombre": "…", "equipo": "E01", "activo": true}
  ],
  "jueces": [
    {"id": "J01", "nombre": "Juez A", "nota_inicial": 10, "activo": true}
  ],
  "valoraciones": [
    {"id": "V001", "juez": "J01", "ronda": "1", "nota": 8.5, "origen": "Equipo 3",
     "registrada": "2026-11-20T16:10:00"}
  ],
  "rondas": [
    {
      "clave": "1",
      "tipo": "clasificatoria",
      "estado": "cerrada",
      "ausentes": {"equipos": ["E05"], "jueces": [], "oradores": {"E05": ["O09", "O10"]},
                   "no_presentados": {"E05": "E15"}},
      "semilla": 123456789,
      "salas": [
        {
          "id": "S1",
          "nombre": "Sala 1",
          "orden": 1,
          "posiciones": {"AG": "E03", "AO": "E11", "BG": "E07", "BO": "E01"},
          "jueces": {"presidente": "J02", "panelistas": []},
          "resultado": {
            "puestos": {"E03": 1, "E11": 3, "E07": 2, "E01": 4},
            "oradores": {"E03": {"O05": 78, "O06": 75}, "E11": {"O21": 79, "O22": 50}, "…": {}},
            "iron": {"E11": {"orador": "O21", "discursos": [76, 79]}},
            "avisos": []
          }
        }
      ],
      "motivos": [
        {"tipo": "corte", "texto": "…", "momento": "2026-11-20T15:58:00"}
      ]
    }
  ]
}
```

Notas:

- `rondas[].clave`: `"1"`, `"2"`… para clasificatorias y `"F"` para la final.
  `tipo` es `clasificatoria` o `eliminatoria`. Unas futuras semifinales serían
  otra ronda `eliminatoria` con `etiqueta` propia, sin cambiar el formato.
- Las ausencias de equipos se guardan en `ausentes.equipos`; sus 50 puntos se
  **calculan** al clasificar, no se duplican en el fichero.
  `ausentes.no_presentados` dice qué swing sustituyó a un equipo que no se
  presentó con el draw aprobado (§4.11).
- Iron (§6.1): en `resultado.oradores` el presente figura con su mejor
  discurso (lo que usa el ranking de oradores) y el ausente con los puntos de
  ausencia; `resultado.iron` guarda los dos discursos (lo que cuenta para el
  equipo).
- Formato 2 (19/11/2026): añade `max_iron`, `iron`, `no_presentados` y
  renombra `alas` a `panelistas`. Un fichero de formato 1 se migra solo al
  abrirlo (`almacen/formato.py`, `_migrar_1_a_2`). Igual con los
  puntos de equipo: se guardan los puestos y los puntos se derivan de
  `config.puntos_por_puesto`.
- Formato 3 (21/11/2026): añade `config.equilibrar_posiciones` (§4.6). Un
  fichero de formato 2 se migra con el ajuste desactivado (`_migrar_2_a_3`).
- **Nada que se pueda calcular se guarda** (clasificaciones, notas efectivas,
  repeticiones), salvo lo que depende del azar (semillas, número de sorteo,
  el draw resultante) y los motivos, que son un registro histórico.
- `formato` permite migrar ficheros antiguos: `almacen/formato.py` tiene una
  función por salto de versión.

## 5. Guardado y copias

- **Guardado atómico**: escribir en `torneo.json.tmp`, `flush` + `fsync`, y
  `os.replace` sobre `torneo.json`. Un apagón deja el fichero anterior o el
  nuevo, nunca uno a medias.
- **Copia por acción** en `copias/` con nombre
  `AAAAMMDD-HHMMSS-mmm_descripcion-corta.json` (p. ej.
  `20261120-160512-034_resultados-ronda-1-sala-2.json`). Se conservan todas:
  son pocos KB y un torneo hace unos cientos de acciones. No se ven fuera de
  esa carpeta.
- **Recuperación**: si `torneo.json` no se puede leer o no valida, se ofrece la
  copia válida más reciente.
- **Instancia única**: al arrancar, el programa comprueba si ya hay uno
  corriendo (petición a `/salud` en el puerto). Si lo hay, solo abre el
  navegador. Así nunca hay dos procesos escribiendo el mismo fichero.

## 6. Exportación a Excel

`torneos/<torneo>/exportes/<torneo>_AAAAMMDD-HHMM.xlsx`, con hojas:

| Hoja | Una fila por… | Columnas principales |
|---|---|---|
| Resumen | — | Organizador, torneo, fecha, rondas, finalistas, ganador, premiados |
| Equipos | equipo | id, nombre, oradores, swing, nº sorteo |
| Oradores | orador | id, nombre, equipo, activo |
| Jueces | juez | id, nombre, nota inicial, nº valoraciones, nota efectiva |
| Actuaciones | equipo y ronda | ronda, sala, posición, equipo, puesto, puntos de equipo, orador 1 y puntos, orador 2 y puntos, suma (de los discursos), iron, ausente, oponentes, jueces |
| Draws | sala y ronda | ronda, sala, AG, AO, BG, BO, presidente, panelistas |
| Clasificación equipos | equipo | puesto, puntos, media orador, fuerza oponentes, sorteo, criterio de desempate, veces en AG/AO/BG/BO |
| Clasificación oradores | orador | puesto (compartido), media, rondas, premiado |
| Oradores swing | orador de swing | swing, puntos en cada clasificatoria, rondas, media |
| Valoraciones | valoración | ronda, juez, nota, origen |
| Motivos | motivo | ronda, tipo, texto, momento |

El `torneo.json` es el registro completo y reproducible; el Excel es su
lectura cómoda.

## 7. Arranque

- **`Tabulador.bat`** (lo que abre el acceso directo):
  1. Se sitúa en su propia carpeta.
  2. Si no existe `.venv`: busca Python ≥ 3.10 (`py -3`, después `python`),
     crea el entorno e instala desde `vendor/wheels`. Mensajes claros en
     español si algo falla.
  3. Lanza `.venv\Scripts\pythonw.exe -m tabulador` (sin ventana negra) y
     termina.
- **`python -m tabulador`**: comprueba la instancia única; si no hay otra,
  arranca `waitress` en `127.0.0.1:8765` (si el puerto lo ocupa otro
  programa, prueba los siguientes), abre el navegador en la página de inicio
  y registra en `registro/tabulador.log`. El botón **Cerrar el tabulador** lo
  apaga. Si el usuario solo cierra el navegador, el programa sigue en segundo
  plano sin molestar y el siguiente clic reabre la pestaña.
- **`crear-acceso-directo.bat`**: crea en el escritorio «Tabulador BP»
  apuntando a `Tabulador.bat` (ventana minimizada) con `marca/icono.ico`.

Se descarta empaquetar un `.exe` (PyInstaller): los antivirus lo marcan a
menudo, pesa mucho y complica modificar el programa.

**Versión portátil** (decisión U9): `construir-portatil.bat` (o
`python -m herramientas.construir_portatil`) crea `dist/TabuladorBP/`, una
carpeta que se copia a otro Windows y funciona sin instalar nada ni internet:

- `python/`: copia del Python instalado aquí (el de python.org es
  reubicable y trae su runtime de C), sin lo que no se usa (Tk, pruebas), con
  las dependencias instaladas desde `vendor/wheels` en `python/Lib/site-packages`.
- `python/python311._pth`: fija `sys.path` a esa carpeta y a `..` (el
  programa). Así ignora `PYTHONPATH`, `PYTHONHOME` y cualquier otro Python
  del ordenador.
- `Tabulador.bat` (lanzador portátil: `python\pythonw.exe -m tabulador`),
  `crear-acceso-directo.bat`, `MANUAL.md`, `LEEME.txt`, `tabulador/`,
  `marca/` y `participantes/_plantilla/`. Sin torneos ni participantes reales.
- Al terminar, la construcción arranca el Python portátil sin variables de
  entorno, comprueba que no usa nada de fuera de la carpeta y pide la página
  de inicio (`tests/test_portatil.py` lo prueba). Solo sobrescribe una
  carpeta que sea una construcción anterior (lleva `portatil.txt`).

## 8. Calidad del código (obligatorio)

- **Legible antes que ingenioso.** Funciones cortas con una sola
  responsabilidad, nombres descriptivos.
- **En español**: identificadores del dominio (`equipo`, `sala`, `ronda`,
  `juez`), comentarios, docstrings, mensajes de interfaz y de error.
- **Docstring en cada módulo y en cada función pública**, que cite la sección
  de la especificación que implementa (p. ej. `"""Corta en salas por fuerza
  (§4.4)."""`). Comentarios para explicar el *porqué*, no el *qué*.
- **Tipado** en todas las firmas. `dataclasses` para el modelo.
- **Sin estado global**; sin `print` (se usa `logging`).
- **Formato y lint** con `ruff` (configurado en `pyproject.toml`); el código
  entregado pasa `ruff check` y `ruff format --check` sin errores.
- **Pruebas** con `pytest` (ver `pruebas.md`). El dominio, cubierto por
  completo.
- **Sin código muerto** ni funciones «por si acaso».
- **Errores para humanos**: toda excepción esperable (fichero ilegible, CSV mal
  formado, datos inválidos) se convierte en un mensaje en español en la
  interfaz; nunca una traza en pantalla.
- **Documentación viva**: si se cambia una regla, se actualizan en la misma
  sesión `especificacion.md`, `decisiones.md`, las pruebas y, si afecta al
  uso, `MANUAL.md`.

## 9. Estilo visual

Semiprofesional y sobrio: cabecera azul marino con el organizador y el
nombre del torneo, fondo claro, tablas limpias, botones con verbo claro
(«Generar draw», «Aprobar», «Proyectar»). Colores y tipografías definidos como
variables CSS en un solo sitio (`estaticos/css/tema.css`) para poder cambiar
la marca sin tocar nada más. La proyección usa su propia hoja, optimizada
para leerse en un proyector.
