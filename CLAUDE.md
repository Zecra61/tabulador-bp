# Tabulador BP — memoria del proyecto

## Qué es

Programa de tabulación de torneos de debate en formato **BP**, hecho para el
torneo interno de la sociedad. Genera los draws (salas, posiciones y jueces),
registra resultados, clasifica equipos y oradores y proyecta el draw. Python
con interfaz en el navegador, **solo local y sin internet**. Lo usa una sola
persona (Luis) en su portátil con Windows.

Estado: **terminado y en uso**. Se estrenó en el **I Torneo Interno**
(20/11/2026: 15 equipos y un swing, 4 jueces, 2 clasificatorias + final) sin
incidencias. Esta es la **copia pública** del repositorio: sin datos reales
de participantes (ver «Copia pública» en `docs/decisiones.md`).

## Qué leer y cuándo

| Documento | Para qué | Cuándo |
|---|---|---|
| `docs/especificacion.md` | **La norma**: todas las reglas | Antes de tocar cualquier regla o pantalla |
| `docs/arquitectura.md` | Dónde vive cada cosa, formato de datos, calidad del código | Antes de escribir código |
| `docs/decisiones.md` | Qué se decidió y por qué | Antes de proponer un cambio de diseño |
| `docs/pruebas.md` | Qué prueba cada fichero, escenarios de simulación, comprobaciones antes de un torneo | Al cambiar algo o añadir pruebas |
| `MANUAL.md` | Cómo se usa (para el usuario) | Si cambia algo visible |

## Reglas para trabajar aquí

1. **Las reglas del torneo viven en `tabulador/dominio/`** y en ningún otro
   sitio: ni en las rutas web ni en JavaScript. El dominio es puro (sin disco,
   sin Flask, sin hora ni azar globales).
2. **Todo acceso a datos pasa por `tabulador/servicio.py`.**
3. **Cambiar una regla** = en la misma sesión: `especificacion.md` →
   entrada en `decisiones.md` → pruebas → código → `MANUAL.md` si se nota en
   el uso.
4. **Sin internet**: ningún recurso remoto en plantillas ni estáticos. Hay una
   prueba que lo vigila.
5. **Dependencias**: solo las de `arquitectura.md` §1. Para añadir otra, se
   pregunta al usuario y se guarda su rueda en `vendor/wheels/`.
6. **Código limpio**: español, tipado, docstrings que citan la sección de la
   especificación, funciones cortas, `ruff` sin errores, pruebas en verde.
7. **No se toca** `torneos/` (datos reales del usuario) salvo que lo pida. Las
   pruebas usan carpetas temporales.
8. Usa **subagentes** cuando ayuden (paralelizar, revisar, investigar, ahorrar
   contexto).

## Comandos

```
.venv\Scripts\python -m pytest            # pruebas
.venv\Scripts\python -m tests.simulacion  # simulación de torneos
.venv\Scripts\ruff check . ; .venv\Scripts\ruff format .
.venv\Scripts\python -m tabulador         # arrancar sin el .bat
```

## Mapa rápido del código

| Dónde | Qué |
|---|---|
| `tabulador/dominio/modelo.py` | Dataclasses = `torneo.json` uno a uno. `ErrorDominio` = mensaje para el usuario. |
| `dominio/disponibilidad.py` | Quién juega cada ronda (participantes, finalistas esperados, jueces disponibles). |
| `dominio/clasificacion.py` | Actuaciones, clasificación de equipos (§7) y oradores (§8), finalistas. |
| `dominio/emparejamiento.py` | Generar draw (§4), repeticiones (§4.5), no presentados (§4.11), cambios manuales de equipos/salas. |
| `dominio/posiciones.py` | Equilibrio de posiciones entre rondas (§4.6): coste, reparto óptimo al azar, posiciones repetidas. |
| `dominio/jueces.py` | Nota efectiva, reparto (§5), cambios manuales de jueces, valoraciones. |
| `dominio/validacion.py` | Lectura y validación de resultados en bruto (§6), avisos y bloqueos del draw. |
| `dominio/rondas.py` | Estados de ronda (§4.10), guardar resultados, siguiente paso (§11). |
| `dominio/torneo.py` | Crear torneo, ajustes (§2), participantes (§3). |
| `almacen/` | `formato.py` JSON⇄modelo · `disco.py` guardado atómico y copias · `importar.py` CSV/pegado · `exportar.py` Excel. |
| `servicio.py` | Un método por acción del usuario: carga → dominio → guarda + copia. |
| `web/` | `app.py` (fábrica), `rutas_*.py` finas, `formularios.py` (texto → tipos), `plantillas/`, `estaticos/` (`css/tema.css` = colores). |
| `__main__.py` | Instancia única (cerrojo de fichero + `/salud`), puerto 8765+, navegador, registro. |
| `tests/` | `fabrica.py` construye torneos a mano; `simulacion.py` juega torneos enteros (`docs/pruebas.md` §2); `datos/participantes/` = conjunto ficticio. |
| `herramientas/construir_portatil.py` | Versión portátil en `dist/TabuladorBP` (`construir-portatil.bat`): Python propio + `._pth`. |

Decisiones por series en `docs/decisiones.md`: D/R/J (diseño), C (construcción),
U/M (mejoras pedidas por el usuario y sus detalles), L (limpieza).

## Historia

- 18/11/2026: especificación cerrada. 19/11/2026: construido, probado,
  revisado y manual escrito; acceso directo del escritorio creado.
- 19/11/2026 (tarde): mejoras tras el ensayo del usuario (U1–U9: iron, no
  presentado, retirar, swings en el Excel, versión portátil…). Formato 2.
- 21/11/2026: tras el torneo, autocompletar el compañero en resultados (U10),
  ajuste «Equilibrar posiciones» (U11, formato 3) y limpieza del repositorio
  (L1–L5).

## Probar la interfaz a mano

Sin tocar `torneos/`: crea un `Servicio` sobre una carpeta temporal y sírvelo
con `waitress` (como `tests/test_web.py`, pero con
`waitress.serve(crear_app(servicio), port=…)`).
