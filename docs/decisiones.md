# Decisiones — Tabulador BP

Qué se decidió, por qué y con quién. Se añade una entrada nueva al final cada
vez que se decide algo; las antiguas no se borran (si una se revoca, se dice
en una entrada nueva). Fuente: conversación de diseño entre el usuario (Luis,
tabulador del torneo) y Claude, 18/11/2026.

## Contexto

- Torneo interno de la sociedad, 20/11/2026. Formato BP.
  14 equipos, 4 jueces. Ronda 1 14:00–16:00, Ronda 2 16:00–18:00, Final
  18:00–20:00.
- Lo usa **solo el usuario**, en su portátil con Windows y Python. No es para
  el secretario siguiente: este proyecto está **fuera** del repositorio de la
  secretaría a propósito.
- Debe servir para futuros torneos con más rondas y más jueces.

## Plataforma

| # | Decisión | Por qué |
|---|---|---|
| D1 | Programa Python con interfaz en el navegador, servidor solo local. | Guarda en disco tras cada acción (requisito: no perder nada si se apaga el ordenador) y permite una interfaz y una proyección cuidadas. |
| D2 | Descartado un HTML suelto. | Guardaría en el almacenamiento del navegador: frágil (caché, otro navegador) y sin escritura libre en disco. |
| D3 | Descartado Tabbycat / Calicotab. | Instalación y configuración pesadas para 2 rondas con swings y 4 jueces sin notas; aprenderlo a dos días del torneo es arriesgado. Se usa como inspiración. |
| D4 | Descartados Excel, Streamlit y Tkinter. | Excel: fórmulas frágiles ante cambios manuales. Streamlit: incómodo para intercambios por clic y para cuidar la proyección. Tkinter: proyección pobre. |
| D5 | Descartado `.exe` con PyInstaller. | Falsos positivos de antivirus, peso, y más difícil de modificar. Basta un `.bat` y un acceso directo. |
| D6 | Funciona **sin internet**, incluida la reinstalación (dependencias en `vendor/wheels`). | Requisito explícito del usuario. |
| D7 | Frontend sin frameworks ni npm. | Modificable en el futuro leyendo ficheros, sin herramientas de compilación. |
| D8 | Una carpeta por torneo con `torneo.json` como única verdad, copia por acción en `copias/` y exportación a Excel. | El usuario quiere reanudar desde los mismos ficheros que se guardan y conservar todo el torneo para publicar resultados otro día. Las copias no estorban: viven en su subcarpeta. |
| D9 | El usuario nunca crea carpetas ni ficheros a mano: el torneo se crea desde un formulario en la pantalla de inicio. | Petición expresa: «no quiero andar creando la estructura». Mejor un formulario en el navegador que preguntas en una consola. |
| D10 | Participantes desde `participantes/<conjunto>/equipos.csv` y `jueces.csv`, y también pegando desde Excel; editables dentro del programa. | Preparado para futuros torneos sin tocar código. Los nombres pueden cambiar a última hora. |
| D11 | Marca: el nombre de la sociedad (organizador) y el nombre del torneo («I Torneo Interno») en cabecera y proyección. | Petición del usuario: aspecto semiprofesional. |

## Reglas del torneo

| # | Decisión | Por qué / quién |
|---|---|---|
| R1 | Ronda 1 al azar; siguientes por fuerza, cortando en bloques de 4 desde arriba. | Usuario. |
| R2 | Posiciones: azar puro dentro de la sala, sin equilibrar entre rondas. | Usuario: «déjalo en azar puro por ahora». |
| R3 | Swings variables por ronda (0–3), siempre en la sala más baja; no aparecen en clasificaciones ni premios; los equipos reales de su sala puntúan normal. | Usuario. |
| R4 | Equipo ausente en una ronda: 0 puntos de equipo y 50 a cada orador. No se le expulsa. | Usuario. |
| R5 | Orador ausente: 50 (mínimo), que penaliza su media. | Usuario. |
| R6 | Un único criterio de orden para todo (cortes, clasificación, final): puntos → media de orador → fuerza de oponentes → número de sorteo fijo. | Usuario aprobó «puntos de orador» para los cortes y «media» para la final; se unifica en la media (con las mismas rondas, suma y media ordenan igual) y se añade fuerza de oponentes, que pidió el usuario. Un solo criterio es más fácil de entender y probar. |
| R7 | Fuerza de oponentes = **media** de puntos actuales de los oponentes reales, sin swings. | Usar la media evita que haber coincidido con un swing perjudique. |
| R8 | Último desempate: número de sorteo asignado a cada equipo al crear el torneo y guardado. | Un sorteo «en el momento» cambiaría el orden cada vez que se recalcula; uno fijo es estable y explicable. |
| R9 | Evitar repeticiones: solo intercambios entre salas contiguas y entre equipos con **los mismos puntos**. Activado por defecto y desactivable. | Usuario: no es grave repetir, pero quiere algo de variabilidad sin romper la fuerza. |
| R10 | Los motivos de cortes y desempates se ven solo internamente, nunca en la proyección. | Usuario. |
| R11 | Oradores: media de clasificatorias (sin la final); puestos compartidos; premiados todos los que tengan puesto ≤ 5, aunque sean más de cinco. | Usuario. |
| R12 | Aviso (no bloqueo) si en una sala el orden de puestos no coincide con el de la suma de puntos de orador por equipo. | Usuario: «ningún equipo debe ganar con menos puntos; pon un aviso». |
| R13 | Validaciones que bloquean: puestos 1–4 sin repetir y puntos enteros en 50–100. | Usuario. |
| R14 | Final: 4 primeros; posiciones al azar; tribunal con todos los jueces disponibles, preside el de mayor nota; funciona con 2 o 3. Solo es obligatorio registrar el ganador. | Usuario. |
| R15 | Un draw con resultados no se desbloquea sin borrar antes esos resultados (con copia). | Evita draws y resultados desalineados. |

## Jueces

| # | Decisión | Por qué / quién |
|---|---|---|
| J1 | Nota efectiva = media de {nota inicial} ∪ {valoraciones}. Sin datos: media de los demás; nadie con datos: todos 5. | Usuario: las valoraciones llegan tarde, incompletas o nunca; no tenerlas no debe bloquear ni perjudicar. |
| J2 | Mejor juez a la sala más fuerte; sobrantes como alas empezando por arriba; si faltan, se quedan sin juez las salas más bajas, con aviso. | Usuario (fuerza de juez). |
| J3 | Disponibilidad por ronda (incluida la final) y edición manual completa del reparto. | Usuario: algunos jueces faltan a rondas o a la final. |
| J4 | En esta edición todos con nota inicial 10 → reparto aleatorio. | Usuario. |

## Fuera de alcance (por ahora)

Semifinales y cuartos (formato preparado), web de resultados para
participantes (los datos quedan guardados para hacerla otro día), conflictos
juez-equipo, varios usuarios. (El equilibrio de posiciones salió de esta
lista con U11.)

## Construcción (19/11/2026)

Decisiones menores tomadas al construir, con la lectura más simple coherente
con la especificación. Las tomó Claude; se informan al usuario al terminar.

| # | Decisión | Por qué |
|---|---|---|
| C1 | Todas las rondas (clasificatorias y final) existen desde que se crea el torneo, en estado `sin_draw`. | Así se pueden marcar ausencias antes de generar el draw (§3.3) sin casos especiales. |
| C2 | Al **cerrar** una clasificatoria se congelan en `ausentes.oradores` los dos oradores que tenía cada equipo ausente; un equipo añadido después cuenta como ausente en las clasificatorias ya cerradas con sus oradores de ese momento. | §4.2 dice «sus dos oradores actuales»: si después se sustituye a alguien, el pasado no debe cambiar. Amplía el formato 1 (`ausentes.oradores`). |
| C3 | Un equipo **desactivado** (retirado) sale de las clasificaciones de equipos y de oradores y no puede ser finalista; sus puntos sí cuentan como fuerza de oponente de quien jugó contra él. | «Equipo real activo» es quien sigue en el torneo; la fuerza de oponentes habla de los oponentes que hubo. |
| C4 | **Aprobar** se bloquea si el draw no cuadra con la disponibilidad: un equipo ausente o inactivo dentro, un participante fuera, o un juez no disponible o inactivo dentro. Las salas sin juez solo avisan. | §3.3 permite cambiar la disponibilidad con el draw en borrador; así nunca se aprueba un draw desactualizado. |
| C5 | No se puede desbloquear una ronda si una ronda posterior ya tiene draw; para volver tan atrás se usa **Copias**. | Evita draws posteriores generados con resultados que ya no existen (mismo espíritu que R15). |
| C6 | Si un finalista se marca ausente en la final, entra el siguiente de la clasificación (queda en los motivos). | La especificación no lo cubre; es lo habitual y no bloquea el torneo. |
| C7 | Los equipos añadidos después de crear el torneo reciben los siguientes números de sorteo (máx+1…), repartidos al azar entre los que se añaden a la vez. | Únicos y estables sin renumerar a nadie (§2). |
| C8 | «Retirar» un equipo o juez lo **borra** si nunca ha estado en un draw (ni tiene valoraciones, si es juez); si no, lo **desactiva**. Se puede reactivar. | §3.2: «nada se borra si tiene resultados; se desactiva». |
| C9 | El formato 1 añade `contadores` (último número de id por prefijo), `clave` en cada eliminatoria y `etiqueta` en cada ronda. | Ids que nunca se reutilizan aunque se borre algo; preparado para semifinales. |
| C10 | El dominio tiene dos módulos más que los de `arquitectura.md` §3: `rondas.py` (estados, resultados, siguiente paso) y `torneo.py` (creación, ajustes, participantes). | La máquina de estados y la edición de participantes son reglas: deben vivir en `dominio/`. |
| C11 | Los ajustes del torneo (§2) se editan después de crearlo en **Resumen → Ajustes**. Se pueden añadir clasificatorias o quitar las que aún no tienen draw. | §2 los define pero el menú de §11 no tiene pantalla propia. |
| C12 | En un resultado, los dos oradores de un equipo deben ser distintos y del propio equipo. | Evita errores de tecleo; un orador ausente se registra con 50 (§6.1). |
| C13 | Los motivos de una ronda se acumulan (son un registro histórico); cada generación del draw empieza con un motivo «generación» con la semilla, y la pantalla destaca los del draw vigente. | §4.9 y arquitectura §4 («registro histórico»). |
| C14 | Al recuperar desde una copia, el `torneo.json` ilegible se aparta a `ilegibles/` en vez de borrarse. | Nunca se pierde nada, aunque esté dañado. |
| C15 | Instancia única: el arranque busca un tabulador ya abierto preguntando a `/salud` en los puertos 8765–8774, y solo abre la pestaña si lo encuentra. | Arquitectura §5 y §7 (si 8765 está ocupado por otro programa se usa el siguiente). |
| C16 | `ruff` con líneas de 100 columnas e ignorando N818 (excepciones `ErrorX` en español). | Docstrings en español legibles; nombres en español (arquitectura §8). |
| C17 | La rueda de `markupsafe` en `vendor/wheels/` es para Python 3.11 (la versión instalada). Si se cambia de versión de Python, hay que descargar su rueda. | Es la única dependencia con código compilado. |
| C18 | Se puede proyectar una ronda **aprobada o cerrada** (no en borrador). | §9 dice «solo aprobadas»; una ronda cerrada ya pasó por la aprobación y proyectarla de nuevo (o hacer otra captura) no tiene riesgo. |
| C19 | Con algún resultado ya guardado no se pueden cambiar los puntos por puesto, el rango de orador ni los puntos de ausencia; con la final generada no se añaden clasificatorias. Las clasificatorias nuevas se insertan antes de la final. | Cambiarlos a mitad cambiaría resultados y draws ya hechos sin avisar. |
| C20 | Los resultados llegan del formulario como texto (`EntradaResultado`) y el dominio los interpreta: «entero», «en rango» y «falta un dato» se comprueban en `dominio/validacion.py`. | Regla 1 de `CLAUDE.md`: ninguna regla en la web. |
| C21 | Instancia única reforzada con un cerrojo de fichero del sistema (`registro/tabulador.lock`) además de `/salud`. | Con dos clics rápidos el segundo proceso aún no ve `/salud` del primero; el cerrojo lo impide (lo detectó la revisión del contrato). |
| C22 | La descripción legible de cada copia se guarda en `copias/descripciones.jsonl`; si se pierde, se rehace desde el nombre del fichero (sin tildes). Copias en el mismo milisegundo llevan sufijo en el sello (`…-mmm-2_…`) para conservar el orden. | Sirve también para la copia «en bruto» de un fichero dañado. |
| C23 | Importar: se aceptan columnas vacías de más (Excel las añade); los duplicados se detectan sin distinguir mayúsculas ni espacios («Equipo1» = «Equipo 1»). | CSV guardados desde Excel tal cual (§3.1). |
| C24 | Excel: medias con dos decimales, notas con uno; un nombre que empiece por «=» se guarda como texto. | Legibilidad y evitar fórmulas accidentales. |
| C25 | Medias y fuerza de oponentes se comparan como fracciones exactas (un empate lo es de verdad); si dos valores coinciden a dos decimales, el texto de desempate muestra hasta cuatro. | Evita que el redondeo de `float` decida un desempate (§7). |
| C26 | Nombres de equipo y de juez únicos (sin distinguir mayúsculas ni espacios); de orador pueden repetirse. Nombres de sala sin repetir. | Evita confusiones en draws y resultados. |
| C27 | Ajustes validados: nombre obligatorio, fecha AAAA-MM-DD real, ≥ 1 ronda, 4 puntos por puesto, mínimo de orador ≤ máximo, premios y puntos de ausencia ≥ 0. | Errores para humanos (arquitectura §8). |
| C28 | Un equipo con una ausencia congelada (cuenta como resultado) se desactiva en vez de borrarse; al borrar un equipo o juez se quita también de las ausencias marcadas. | §3.2. |
| C29 | En la final se ignoran las casillas de orador sin puntos; los avisos de §6.3 en la final solo comparan equipos con puesto y los dos oradores puntuados. | §6.4: todo salvo el ganador es opcional. |
| C30 | `avisos_draw` distingue «sala sin juez» de «sala sin presidente» y avisa de un equipo que no debería jugar (p. ej. no finalista en la final). | Más claro para corregir a mano. |
| C31 | Toda clasificatoria (no solo la 1) exige al menos 2 equipos presentes para generar el draw. | Con menos no hay debate posible. |
| C32 | Marcar ausencias, aprobar, desbloquear y cerrar dejan un motivo de tipo «estado». | Registro completo de por qué el draw quedó así (§4.9). |
| C33 | §4.5 (evitar repeticiones) se aplica desde la ronda 2; en la final las ausencias no se congelan. | En la ronda 1 no hay rondas anteriores; la final no cuenta para nada (§6.4). |
| C34 | «Añadir juez a sala» acepta a un juez activo marcado no disponible, pero entonces Aprobar queda bloqueado (C4) hasta corregirlo. | El usuario ve el problema y decide; nunca se aprueba un draw incoherente. |
| C35 | Los empates de nota entre jueces se sortean con el azar del draw y cada grupo sorteado queda en los motivos. | §5.2.1 y §4.9 (reproducible con la semilla). |
| C36 | La web rechaza (403) peticiones POST cuyo `Origin` no sea el propio tabulador y peticiones a un host distinto de 127.0.0.1/localhost. | Otra página abierta en el navegador no puede enviar formularios al tabulador. |
| C37 | Un error de dominio al abrir una página se muestra como página de aviso; en un formulario, como mensaje al volver. La página de recuperación permite también restaurar cualquier otra copia. | Errores para humanos (arquitectura §8). |
| C38 | En la proyección, el presidente va primero con «(P)» y las alas a continuación en la misma celda. | Que quepan 10 salas sin scroll (§9). |

### Tras la revisión independiente (F5, 19/11/2026)

| # | Decisión | Por qué |
|---|---|---|
| C39 | «Generar draw» y «Regenerar» envían también las casillas de ausencias y las guardan antes de generar. | Marcar ausentes y pulsar Generar sin «Guardar ausencias» generaba un draw con los ausentes (§3.3, §10). |
| C40 | El guardado reintenta `os.replace` unas décimas de segundo si Windows lo bloquea (antivirus, indexador). | Que una acción no falle en pleno torneo por un bloqueo momentáneo. |
| C41 | `Tabulador.bat` reutiliza un `.venv` que ya funciona (crea la marca `instalado.ok`) en vez de borrarlo. | El primer clic no debe reinstalar ni quitar las herramientas de desarrollo. |
| C42 | Una sola normalización de nombres (sin mayúsculas ni espacios) en el dominio, usada también al importar. | La comprobación de duplicados era distinta al añadir y al pegar. |
| C43 | Los avisos de disponibilidad del draw solo se calculan en borrador; un equipo que nunca estuvo en un draw se puede borrar aunque tenga ausencias congeladas. | Evita avisos falsos en rondas ya cerradas y poder deshacer un alta por error. |
| C44 | El aviso de §6.5 («el draw de la ronda N se generó con los resultados anteriores») se redacta en el dominio y la pantalla enlaza a esa ronda para regenerarla. | §6.5 «se ofrece regenerarla»; regla 1 de `CLAUDE.md`. |
| C45 | La pantalla avisa antes de perder datos escritos y no guardados (otra sala, salir de la página); «Nuevo torneo» conserva lo enviado si hay un error. | §10: ningún dato debe perderse por accidente. |

## Mejoras tras el ensayo del usuario (19/11/2026)

El usuario probó el programa completo con un torneo de ensayo y pidió estos
cambios (U = pedido por el usuario; M = detalle decidido por Claude al
construirlo, para revisar con el usuario si no encaja).

| # | Decisión | Por qué / quién |
|---|---|---|
| U1 | Al generar o regenerar un draw se **descartan los motivos anteriores** de la ronda; la lista empieza con la semilla y la disponibilidad usadas. Revoca C13 (acumular). | Usuario: tras regenerar, los motivos de borradores descartados no proceden y la lista crecía sin fin. El historial sigue en `copias/`. |
| U2 | Proyección: el presidente se marca con «(C)» de *chair*; la tabla va centrada con margen igual a ambos lados (el ajuste de letra comprueba que la tabla cabe dentro de su margen). Modifica C38. | Usuario: la columna de jueces tocaba el borde derecho. |
| U3 | Los jueces que no presiden se llaman **panelistas** (no «alas») en toda la interfaz, la exportación y el formato (`jueces.panelistas`). | Usuario. |
| U4 | **Iron**: casilla «ausente» por orador; el ausente recibe los puntos de ausencia y su compañero puntúa sus dos discursos. Ranking de oradores: el mejor de los dos. Máximo 2 rondas en iron por equipo (ajuste); quien lo supere no puede ir a la final. | Usuario. |
| U5 | **Equipo no presentado** con el draw aprobado: lo sustituye un swing en su sitio para esa ronda y el equipo cuenta como ausente (0 y 50 por orador). Se puede deshacer mientras la sala no tenga resultado. | Usuario: a veces un equipo no llega a la sala y se entera en el momento. |
| U6 | **Retirar** borra del todo a quien no ha jugado (no está en ningún draw aprobado o cerrado). Antes bastaba con haber estado en un borrador para quedar «retirado» (C8). Los retirados que sí jugaron se listan aparte, plegados. | Usuario: un equipo que cancela no debe quedar colgando en la lista. |
| U7 | La exportación a Excel incluye la hoja **«Oradores swing»** con los puntos de los oradores de los swings por ronda. | Usuario: llevar la cuenta de los swings cuando son siempre las mismas personas. |
| U8 | La pantalla del draw explica qué es una repetición y lista los pares repetidos; el manual explica cómo leer la fuerza de oponentes. | Usuario: no estaba claro qué significaba «Repeticiones: 1». |
| U9 | Versión portátil: una carpeta con su propio Python dentro que se copia a otro Windows y funciona sin instalar nada (ni internet). Revisa D5: sigue sin `.exe` de PyInstaller. | Usuario: llevarlo en un USB al ordenador de otra persona. |
| M1 | En un iron, para el **equipo** (aviso de §6.3 y media de orador de §7.2) cuentan los **dos discursos dados**, no «50 + mejor». En `resultado.oradores` se guardan el mejor discurso del presente y los 50 del ausente (lo que usa el ranking de oradores), y los dos discursos en `resultado.iron`. | Los jueces ordenan la sala por los discursos que oyeron: con «50 + mejor» casi todo iron daría un falso aviso de «victoria con menos puntos». El castigo al equipo es el límite de irons. Guardar el mejor discurso en `oradores` hace que todo lo que ya lee esos puntos (ranking, exportación) siga igual. |
| M2 | «No puede clasificar» se interpreta como **no puede ir a la final**; sigue apareciendo en la clasificación con una etiqueta. Los irons se cuentan solo en clasificatorias cerradas. | Es el sentido habitual de «clasificar» en debate; sacarlo de la tabla rompería la fuerza de oponentes de los demás. |
| M3 | Un equipo no presentado solo se marca en una clasificatoria **aprobada** y en una sala **sin resultado**. Si la sala ya tiene resultado, se usa una copia (Copias) para volver atrás. Desbloquear o regenerar olvida la sustitución (el equipo sigue ausente). En la final no existe. | Es el momento en que ocurre (antes de debatir); así nunca hay un resultado que hable de un equipo que ya no está en la sala. |
| M4 | Retirar a un equipo que está en un **borrador** descarta ese borrador (la ronda vuelve a «sin draw» y hay que generarlo). A un juez solo se le saca de su sala. | Quitar un equipo cambia salas y swings: un borrador con un hueco no sirve. Un juez menos solo deja una sala con un juez menos. |
| M5 | Formato de `torneo.json` **2**: `config.max_iron`, `jueces.panelistas` (antes `alas`), `resultado.iron` y `ausentes.no_presentados`. Los ficheros de formato 1 se migran solos al abrirlos. | Arquitectura §4: una función de migración por salto de versión. |

### Tras la revisión independiente de las mejoras (19/11/2026)

| # | Decisión | Por qué |
|---|---|---|
| M6 | Un equipo **no presentado** en un draw aprobado cuenta como que **ya jugó** al retirarlo (se desactiva y conserva su ausencia). Un equipo que se desactiva también descarta los borradores en los que estaba. | El no presentado estaba en un draw aprobado y tiene resultado (0 y 50/50); un borrador con un retirado dentro no se puede aprobar. |
| M7 | «Deshacer» un no presentado exige que el equipo siga activo. | No meter en una sala a un equipo retirado. |
| M8 | La migración 1→2 deja en cada ronda solo los motivos desde su última generación (U1 para ficheros antiguos). El motivo de la final «no puede ir por irons» solo se escribe para quien habría entrado por su puesto. | Coherencia con U1; motivos que no aportan sobran. |

## Tras el I Torneo Interno (21/11/2026)

El torneo se jugó el 20/11/2026 sin incidencias. El usuario pidió dos mejoras
y una limpieza del repositorio.

| # | Decisión | Por qué / quién |
|---|---|---|
| U10 | En resultados, al elegir en un desplegable al orador que ya estaba en el otro, se **intercambian** (el otro recibe el que había antes; si estaba vacío, el primer orador activo del equipo que quede libre). Solo es comodidad de la interfaz (`app.js`); C12 sigue comprobándose en el servidor. | Usuario: al cambiar quién habló primero había que cambiar también el otro a mano; el mismo orador solo hace los dos turnos en un iron, que ya tiene su casilla. Intercambiar (y no «poner el otro orador») funciona también con sustitutos en el equipo. |
| U11 | Ajuste **«Equilibrar posiciones»** (§4.6), activado por defecto en torneos nuevos. Revoca R2 (azar puro). Dentro de cada sala ya formada se elige al azar entre los repartos de menor coste: 4 por cada vez que el equipo ya hizo esa posición + 1 si es la de su última ronda. | Usuario: que los equipos vayan pasando por todas las posiciones (p. ej. no hacer varias BO seguidas), con algo de azar y siempre por detrás de agrupar por nivel. |
| M9 | Equilibrar **nunca mueve equipos entre salas**: solo ordena dentro de la sala. | El usuario puso el nivel por delante. Mover equipos entre salas para equilibrar chocaría con §4.4 y §4.5; dentro de la sala no hay ningún conflicto. Con 24 repartos por sala casi siempre se puede no repetir. |
| M10 | Coste = **veces que ya hizo la posición** (suma lineal: equivale a minimizar la varianza de sus posiciones) y **+1 si es la misma que la ronda anterior**. Sin términos de «lado» (gobierno/oposición) ni de «alta/baja». | Se adapta solo al número de rondas: con ≤ 4 nadie repite si se puede; con más, reparto igualado y sin repetir seguidas. Añadir lado o alta/baja haría el óptimo casi único en la ronda 2 (todos a la posición «opuesta») y la posición sería predecible; tras dos rondas, las posiciones que faltan ya equilibran lado y alta/baja solas. |
| M11 | **Azar entre los repartos óptimos** (no entre «casi óptimos»). En la ronda 2 suele haber hasta 9 repartos sin repetir por sala; el motivo dice cuántos había en cada sala. | Da la imprevisibilidad pedida sin aceptar repeticiones evitables, y es fácil de explicar. |
| M12 | Solo en clasificatorias desde la segunda; la final sigue al azar. Swings sin historial; un equipo ausente o no presentado no suma posición esa ronda. | La final no cuenta para nada (§6.4) y es tradición sortearla. Un swing es relleno. |
| M13 | «Volver a sortear» con el ajuste activado sortea entre los **otros** repartos igual de equilibrados; si no hay, aviso y nada cambia. | Si volviera al azar puro, el botón desharía el equilibrio; si pudiera devolver el mismo reparto, parecería que no hace nada. |
| M14 | Formato de `torneo.json` **3**: `config.equilibrar_posiciones`. Un fichero de formato 2 se migra con el ajuste **desactivado**. | Sus draws se hicieron al azar y el torneo sigue como se creó; se puede activar en Ajustes. |
| M15 | La pantalla del borrador muestra «Posiciones repetidas: N» con la lista, y la hoja «Clasificación equipos» del Excel añade cuántas veces hizo cada equipo cada posición. | Transparencia, como con las repeticiones de emparejamientos (U8). |

### Limpieza del repositorio (21/11/2026)

El usuario pidió dejar el repositorio como si el proyecto estuviera en su
estado final, con solo lo de la última versión.

| # | Decisión | Por qué |
|---|---|---|
| L1 | Se retira `docs/prompt-de-arranque.md` y `docs/plan-y-pruebas.md` pasa a ser `docs/pruebas.md`: qué prueba cada fichero, la simulación y qué comprobar antes de un torneo, sin las fases de construcción F0–F6. | Eran instrucciones para construir el programa, ya cumplidas. Siguen en el historial de git. |
| L2 | La simulación usa un conjunto **ficticio** (`tests/datos/participantes/torneo-de-prueba/`, 14 equipos y 4 jueces con nota 10) en vez del conjunto real `i-torneo-interno-2026`. | El real no está en git (nombres de personas): con un clon limpio, la simulación fallaba. |
| L3 | Escenarios de simulación numerados 1–6; la exportación es una comprobación dentro de los escenarios 1, 3 y 6, no un escenario aparte. | El hueco (no había escenario 6 propio y el ensayo era el 7) confundía. |
| L4 | `CLAUDE.md` y `arquitectura.md` describen los módulos que existen de verdad (`disponibilidad`, `rondas`, `torneo`, `posiciones`, `rutas_*`…) y el estado del proyecto, no el diario de construcción. Versión 1.1.0. | Que una sesión nueva entienda el proyecto leyendo lo que hay. |
| L5 | `dist/TabuladorBP` (fuera de git) se reconstruye con esta versión. No se tocan `torneos/` ni los conjuntos reales de `participantes/`. | La versión portátil anterior era de antes de estos cambios. |


## Copia pública (10/12/2026)

| # | Decisión | Por qué |
|---|---|---|
| P1 | Se publica una copia del repositorio con historial nuevo. Sin `torneos/`, sin conjuntos reales de `participantes/` y sin la versión portátil construida. Los nombres de personas reales que había en pruebas y documentos se sustituyen por nombres ficticios; la lógica no cambia. | Los datos de los participantes no son públicos. |
| P2 | Se añade un torneo de ejemplo con datos inventados en `participantes/ejemplo/` (14 equipos «Equipo Alfa»…, oradores «Orador A1»…, 5 jueces «Juez A»… con notas distintas) y el README en inglés. | Probar el programa de principio a fin sin datos reales. |
| P3 | Sin vínculo con la sociedad: el programa se llama **«Tabulador BP»** (web, cabeceras, `.bat`, acceso directo, carpeta portátil `dist/TabuladorBP`); organizador por defecto «Club de debate»; equipos de las pruebas «Equipo 1…»; la respuesta de `/salud` pasa a `tabulador-bp`. Solo cambian textos y nombres. | La copia pública no representa a la sociedad. |
