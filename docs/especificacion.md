# Especificación funcional — Tabulador BP

**Este documento es la norma.** Si el código y este documento discrepan, se
corrige el código. Si hay que cambiar una regla, se cambia aquí primero, se
anota el porqué en `docs/decisiones.md` y se ajustan las pruebas en la misma
sesión.

Quien lo usa: una sola persona (el tabulador del torneo), en su ordenador con
Windows, **sin conexión a internet** y sin depender de ninguna IA durante el
torneo.

---

## 0. Glosario

| Término | Significado |
|---|---|
| **BP** | British Parliamentary. 4 equipos por sala, 2 oradores por equipo. |
| **Posiciones** | **AG** Alta de Gobierno · **AO** Alta de Oposición · **BG** Baja de Gobierno · **BO** Baja de Oposición. Siempre en este orden de columnas. |
| **Ronda clasificatoria** | Ronda del suizo. Cuenta para la clasificación de equipos y de oradores. |
| **Final** | Ronda eliminatoria con los 4 mejores equipos tras las clasificatorias. |
| **Draw** | Reparto de una ronda: qué equipo va a qué sala y posición, y qué jueces juzgan cada sala. |
| **Equipo real** | Equipo inscrito. Es el único que aparece en las clasificaciones. |
| **Swing** | Equipo de relleno para completar una sala. Nunca aparece en clasificaciones ni premios. |
| **Presidente / panelista** | Juez que preside la sala (en la proyección, «C» de *chair*) / juez adicional del tribunal. |
| **Iron** | Un orador hace los dos discursos de su equipo porque su compañero falta (§6.1). |
| **No presentado** | Equipo que estaba en un draw aprobado y no llega a debatir; lo sustituye un swing (§4.11). |
| **Valoración** | Nota de 0 a 10 que alguien pone a un juez tras una ronda (feedback). Opcional y esporádica. |
| **Nota efectiva** | Nota con la que se ordena a un juez (§5.1). |
| **Motivos** | Registro interno de por qué el draw o la clasificación quedaron así (cortes, desempates, sorteos, cambios manuales). **Nunca se proyecta.** |

## 1. Alcance

**Dentro:** un número configurable (≥ 1) de rondas clasificatorias, una final
de 4 equipos, swings variables por ronda, jueces con disponibilidad por ronda y
notas que se van actualizando, registro de resultados con validación,
clasificaciones de equipos y oradores, vista de proyección, guardado continuo,
reanudación, copias y exportación completa a Excel.

**Fuera (por ahora):** semifinales y cuartos (el formato de datos debe
permitir añadirlos sin rehacer nada: ver `arquitectura.md`), web pública de
resultados, conflictos juez-equipo, otros formatos de debate, varios usuarios a la vez.

## 2. Torneo

Se crea desde la pantalla de inicio (§11). Campos:

| Campo | Por defecto | Notas |
|---|---|---|
| Organizador | `Club de debate` | Sale en la cabecera y en la proyección. |
| Nombre | `I Torneo Interno` | |
| Fecha | hoy | Formato `AAAA-MM-DD`. |
| Rondas clasificatorias | 2 | Entero ≥ 1. |
| Horario por ronda | vacío | Texto libre opcional por ronda, p. ej. `14:00–16:00`. Sale en la proyección. Incluye la final. |
| Salas | `Sala 1` … `Sala N` | N = ⌈equipos/4⌉. Lista editable de nombres (p. ej. aulas reales). Si una ronda necesita más salas que nombres, se añaden `Sala N+1`… automáticamente. |
| Participantes | — | Un conjunto de `participantes/<conjunto>/` (§3.1), o empezar vacío y pegarlos. |
| Evitar repeticiones | activado | §4.5. |
| Equilibrar posiciones | activado | §4.6. |
| Puntos por puesto | 3 / 2 / 1 / 0 | |
| Rango de puntos de orador | 50–100, enteros | |
| Nº de premios de orador | 5 | §8. |
| Máximo de rondas en iron | 2 | Un equipo con más rondas en iron no puede ir a la final (§7). |

Al crear el torneo se asigna a cada equipo real un **número de sorteo**
aleatorio y único, que se guarda y no cambia (§7, criterio 4). Los equipos
añadidos después reciben uno nuevo.

## 3. Participantes

### 3.1 Importación

En `participantes/<conjunto>/` hay dos ficheros CSV (se aceptan `;` y `,` como
separador y se detecta solo; codificación UTF-8 con o sin BOM y, si falla,
Windows-1252, para que funcionen tal cual los CSV guardados desde Excel):

- `equipos.csv`: `equipo;orador_1;orador_2`
- `jueces.csv`: `juez;nota_inicial` (la nota es opcional, 0–10)

Además, en la pantalla de Participantes se puede **pegar** una tabla copiada
de Excel con esas mismas columnas (con o sin cabecera) para añadir equipos o
jueces. La importación muestra una vista previa y avisa de duplicados y filas
incompletas antes de confirmar.

### 3.2 Edición

- **Renombrar** equipo, orador o juez: cambia el nombre en todas partes,
  también en rondas pasadas (es una corrección, no un cambio de persona).
- **Sustituir orador**: crea un orador nuevo en el equipo. El antiguo conserva
  sus resultados pasados; el nuevo acumula desde ahí.
- **Añadir equipo**: posible en cualquier momento. Entra en la clasificación
  con 0 puntos en las rondas que no jugó (se trata como ausente en ellas, §4.2).
- **Añadir / retirar juez**: en cualquier momento.
- **Retirar** un equipo o juez lo **borra del todo** si no ha jugado: no está
  en ningún draw aprobado o cerrado (y, si es juez, no tiene valoraciones).
  Si estaba en un draw en **borrador**: el equipo hace que ese borrador se
  descarte (hay que generarlo de nuevo, porque cambian salas y swings); el
  juez simplemente sale de su sala (si presidía, preside su primer panelista).
- Si ya jugó, nada se borra: se **desactiva** (conserva sus resultados) y se
  lista aparte, plegado, como «Retirados». Se puede reactivar. Un equipo que
  no se presentó en un draw aprobado (§4.11) cuenta como que ya jugó (tiene
  su ausencia registrada). Si estaba en un borrador, también se descarta.

### 3.3 Disponibilidad por ronda

Antes de generar el draw de una ronda, en la propia pantalla de la ronda:

- **Equipos ausentes** en esa ronda (casillas).
- **Jueces no disponibles** en esa ronda (casillas).

Los cambios de disponibilidad se pueden hacer también con el draw en borrador;
el programa propone regenerarlo o ajustar a mano.

## 4. Draw de una ronda clasificatoria

### 4.1 Requisitos

- Ronda 1: haber participantes (≥ 2 equipos reales presentes).
- Ronda r ≥ 2: la ronda r−1 cerrada (resultados completos en todas sus salas).

### 4.2 Equipos y swings

- **Participantes** = equipos reales activos no marcados ausentes.
- **Salas** = ⌈participantes/4⌉. **Swings necesarios** = 4·salas − participantes (0 a 3).
- Los swings se crean cuando hacen falta con nombres `Swing A`, `Swing B`,
  `Swing C`… y se reutilizan en rondas siguientes. Sus oradores se llaman
  `Swing A · 1` y `Swing A · 2` y se pueden renombrar. Un equipo no
  presentado (§4.11) puede hacer que se cree uno más (`Swing D`…).
- **Equipo ausente en una clasificatoria**: obtiene 0 puntos de equipo y cada
  uno de sus dos oradores actuales recibe 50 puntos de orador en esa ronda. Se
  registra automáticamente al cerrar la ronda y aparece como «ausente» en
  resultados y exportación. No queda eliminado del torneo.

### 4.3 Ronda 1

Orden aleatorio de los participantes. Se cortan en bloques de 4. **La última
sala** recibe los equipos sobrantes y los swings.

### 4.4 Rondas siguientes (por fuerza)

1. Se ordenan los participantes con la **clasificación de equipos** (§7),
   calculada sobre todas las clasificatorias cerradas.
2. Se cortan en bloques de 4 desde arriba. Sala 1 = la más fuerte.
3. **La última sala** recibe los sobrantes y los swings.

### 4.5 Variabilidad: evitar repeticiones (si está activada)

Tras el corte, se cuenta cuántos pares de equipos reales de una misma sala ya
coincidieron en alguna sala de rondas anteriores («repeticiones»). Se buscan
intercambios de **un equipo de una sala con otro de una sala contigua que
tenga exactamente los mismos puntos de equipo**. Se aplica el intercambio que
más reduce las repeticiones (empates entre candidatos: al azar), y se repite
hasta que ninguno mejore. Nunca se mueve un equipo a una sala de otro nivel de
puntos. Los swings no se mueven. Cada intercambio queda en los motivos.

### 4.6 Posiciones

Las salas ya están formadas (§4.3–§4.5); aquí solo se decide quién va de AG,
AO, BG y BO dentro de cada una.

- **«Equilibrar posiciones» desactivado**, en la primera clasificatoria y en
  la final: permutación aleatoria pura de AG/AO/BG/BO.
- **Activado** (clasificatorias desde la segunda): se busca que cada equipo
  vaya pasando por todas las posiciones. Para cada uno de los 24 repartos
  posibles de la sala se suma, por cada equipo real, un **coste**:
  - **4** por cada vez que ese equipo ya hizo esa posición en las
    clasificatorias anteriores, y
  - **1** más si es la misma posición que hizo en su última ronda jugada.

  Se elige **al azar entre los repartos de menor coste** (suele haber varios,
  así que la posición no es predecible). Los swings no cuentan (no tienen
  historial). Un equipo ausente o no presentado no suma posición esa ronda.
- Efecto según el número de rondas: hasta 4 clasificatorias, nadie repite
  posición si la sala lo permite; con más, las posiciones se reparten lo más
  por igual posible (minimizar la suma equivale a minimizar la varianza) y,
  a igualdad, nadie repite la posición de la ronda anterior.
- **Nunca cambia a un equipo de sala**: agrupar por nivel (§4.4) y evitar
  repeticiones de emparejamientos (§4.5) mandan. Si en una sala no hay forma
  de no repetir (p. ej. cuatro equipos que fueron AG la ronda anterior), alguno
  repite.
- La pantalla del borrador muestra cuántos equipos repiten posición y
  cuáles («Equipo 3 (BO por 2.ª vez, Sala 2)»), esté o no activado el ajuste.

### 4.7 Nombres de sala

Las salas ordenadas (la más fuerte primero; en ronda 1 en el orden del
sorteo) reciben los nombres de la lista de salas en su orden.

### 4.8 Jueces

Según §5.2.

### 4.9 Motivos

Se registra, en lenguaje claro: el orden de clasificación usado para el
corte, qué criterio separó a cada par de equipos que estaban empatados a
puntos en una frontera de sala, intercambios de §4.5, cómo se equilibraron
las posiciones (§4.6: cuántos repartos igual de buenos había en cada sala y
quién repite posición), sorteos de jueces
empatados, avisos (p. ej. faltan jueces) y la semilla aleatoria usada (para
poder reproducir el draw).

Los motivos describen **solo el draw vigente**: al generar o regenerar el
draw se descartan los motivos anteriores de la ronda (de borradores ya
desechados) y la lista empieza de nuevo con la semilla y la disponibilidad
usada. A partir de ahí se van añadiendo los cambios manuales, la aprobación,
los resultados… El historial completo sigue en las copias (§10).

**Repeticiones** (§4.5): una repetición es un **par de equipos reales** que
comparte sala en esta ronda y ya había compartido sala en alguna
clasificatoria anterior (da igual en qué posiciones). Una sala con tres
equipos que ya se vieron cuenta tres pares. La pantalla del borrador muestra
cuántas hay y qué pares son.

### 4.10 Estados y operaciones manuales

```
(sin draw) ──Generar──▶ BORRADOR ──Aprobar──▶ APROBADA ──resultados completos──▶ CERRADA
                 ▲          │                     │
                 └─Regenerar┘◀──── Desbloquear ───┘ (pide confirmación)
```

En **borrador** se puede:

- **Regenerar** todo (nueva semilla).
- **Volver a sortear las posiciones** de una sala. Con «Equilibrar
  posiciones» activado, se sortea entre los otros repartos igual de
  equilibrados (§4.6); si no hay ninguno, se avisa y no cambia nada (siempre
  se puede intercambiar a mano).
- **Intercambiar dos equipos**: clic en uno y clic en otro (misma sala o
  distinta). Se intercambian sala y posición.
- **Intercambiar dos jueces**, **mover** un juez a otra sala, **quitarlo** del
  draw, **añadir** un juez libre a una sala, **cambiar el presidente** de una
  sala.
- **Cambiar el nombre de sala** de una fila (elegir otro de la lista;
  intercambia con la fila que lo tenía).

Toda operación manual queda en los motivos («cambio manual: …»).

**Aprobar** fija el draw y activa **Proyectar**. **Desbloquear** lo devuelve a
borrador. Si la ronda ya tiene algún resultado guardado, no se puede
desbloquear directamente: el programa ofrece «Borrar los resultados de esta
ronda y desbloquear» (queda una copia antes, §10). Así un draw y sus
resultados nunca quedan desalineados.

### 4.11 Equipo no presentado

A veces un equipo falta y no se sabe hasta que va a empezar el debate, con
el draw ya aprobado y proyectado. Para eso, en una clasificatoria **aprobada**
y en una sala **sin resultado guardado**, se puede marcar que un equipo de
esa sala **no se ha presentado**:

- Un swing ocupa su sitio (misma sala y posición) solo en esa ronda: el
  primer swing que no esté ya en el draw de la ronda, o uno nuevo si no hay.
  El swing se puntúa como cualquier swing (cualquier puesto y puntos).
- El equipo queda **ausente** en la ronda: 0 puntos de equipo y los puntos de
  ausencia a cada orador (§4.2), como si se hubiera marcado ausente antes.
- Se puede **deshacer** mientras la sala no tenga resultado: el equipo vuelve
  a su sitio y deja de estar ausente.
- Queda en los motivos. Si después se desbloquea o regenera el draw, el
  equipo sigue marcado como ausente y el swing ya es un swing más del draw.

Esto no sustituye a marcar ausencias antes de generar el draw (§3.3), que
sigue llevando los swings a la última sala. En la final no se usa: allí se
marca ausente y entra el siguiente de la clasificación.

## 5. Jueces

### 5.1 Nota efectiva

- Datos del juez = su **nota inicial** (si tiene) + **todas sus valoraciones**.
- **Nota efectiva = media de esos datos.** La nota inicial cuenta como un dato más.
- Si un juez no tiene ningún dato: su nota efectiva es la media de las notas
  efectivas de los jueces que sí tienen datos. Si nadie tiene datos: todos 5.
- No recibir valoraciones nunca impide generar un draw ni perjudica al juez.
- Se muestra la nota efectiva con su número de datos (p. ej. `8,3 (4)`).

**Valoraciones:** pantalla Jueces → ronda, juez, nota 0–10 (admite un
decimal) y origen opcional (texto libre: «Equipo 3», «organización»…). Cualquier
número por ronda, incluidas cero. Se pueden borrar (es la única entidad que se
borra, porque no hay nada que dependa de ella).

### 5.2 Reparto en clasificatorias

1. Jueces disponibles (activos y no marcados como no disponibles), ordenados
   por nota efectiva descendente; empates al azar.
2. Salas ordenadas por fuerza = suma de puntos de equipo de sus equipos reales
   antes de la ronda; empates por el orden del corte.
3. Un **presidente** por sala, de la más fuerte a la más débil.
4. Los jueces sobrantes van como **panelistas** en ronda (uno a cada sala
   empezando por la más fuerte, y vuelta a empezar).
5. Si hay menos jueces que salas: las salas más débiles quedan sin juez, con
   un aviso visible en el borrador y en los motivos.

### 5.3 Reparto en la final

Todos los jueces disponibles para la final. Presidente = mayor nota efectiva
(empates al azar). El resto, panelistas. Funciona con 1, 2, 3 o más jueces.

## 6. Resultados

### 6.1 Introducción

Por sala, para cada equipo: **puesto** (1.º a 4.º) y **puntos de cada uno de
sus dos oradores**. Los oradores aparecen ya puestos (los actuales del
equipo); se puede elegir otro del equipo si cambió alguien. Al elegir como
uno de los dos al orador que ya estaba en el otro desplegable, se
intercambian (el otro pasa al compañero): el mismo orador nunca hace los dos
turnos salvo en un iron, que tiene su propia casilla. Las salas con swings se
rellenan igual.

**Iron (orador ausente de un equipo presente).** Cada orador tiene una
casilla «ausente». Al marcarla:

- El ausente recibe automáticamente los **puntos de ausencia** (50).
- Su compañero hace los dos discursos: se abren **dos casillas** para él,
  una por discurso, las dos obligatorias y en el rango de §6.2.
- Para el **ranking de oradores** (§8), en esa ronda el compañero cuenta con
  el **mejor** de sus dos discursos, y el ausente con sus 50.
- Para el **equipo** (avisos de §6.3 y media de orador de §7.2) cuentan los
  **dos discursos que se dieron** en la sala.
- No se pueden marcar ausentes los dos oradores: eso es un equipo no
  presentado (§4.11).
- Un equipo puede hacer iron como mucho en **2 rondas** (ajuste «Máximo de
  rondas en iron», §2). Si lo supera, sigue en la clasificación pero **no
  puede ir a la final** (§7).

Se guarda **sala a sala** (guardado parcial permitido). La ronda pasa a
**cerrada** cuando todas sus salas están completas.

### 6.2 Validaciones que bloquean

- En cada sala, los puestos son exactamente {1, 2, 3, 4}, sin repetir.
- Cada punto de orador es un entero dentro del rango (50–100).
- No falta ningún dato en la sala que se guarda.

### 6.3 Aviso (no bloquea)

En cada sala, el orden de los puestos debe coincidir con el orden de la suma
de puntos de orador de cada equipo (en un iron, la suma de sus dos
discursos). Si un equipo queda por delante de otro
con **menos** suma, aviso «victoria con menos puntos de orador». Si dos
equipos tienen la **misma** suma, aviso «empate en puntos de orador». Se puede
guardar igualmente tras confirmar; el aviso queda en los motivos.

### 6.4 Final

Obligatorio: solo el **ganador**. Opcional: el resto de puestos y los puntos
de orador. Nada de la final cuenta para ninguna clasificación.

### 6.5 Corregir resultados ya guardados

Siempre se puede. Si ya existe el draw de una ronda posterior, se avisa: «el
draw de la ronda N se generó con los resultados anteriores y no se rehace
solo». Si esa ronda posterior sigue en borrador, se ofrece regenerarla.

## 7. Clasificación de equipos

Solo equipos reales, solo clasificatorias cerradas. Orden estricto por estos
criterios, en este orden:

1. **Puntos de equipo** (suma de 3/2/1/0).
2. **Media de puntos de orador del equipo**: media de todos los discursos del
   equipo en esas rondas (dos por ronda; los 50 de un equipo ausente cuentan;
   en un iron cuentan los dos discursos del orador presente). Está entre el
   mínimo y el máximo de orador (50–100).
3. **Fuerza de los oponentes**: media de los puntos de equipo *actuales* de
   todos los oponentes reales con los que ha compartido sala en esas rondas
   (cada encuentro cuenta una vez). Los swings no cuentan. Si no ha tenido
   ningún oponente real, se usa la media de puntos de todos los equipos reales.
   Está entre 0 y los puntos máximos posibles (3 × rondas cerradas): cuanto
   más alta, más fuertes fueron sus rivales.
4. **Sorteo**: el número de sorteo fijo del equipo (§2), menor primero.

La misma función ordena los cortes del draw (§4.4) y decide la final (§9).

**Transparencia interna** (pantalla Clasificación, nunca proyectada): junto a
cada equipo que esté empatado a puntos con el siguiente, se indica qué
criterio los separó y con qué valores (p. ej. «por delante de Equipo 7 por media
de orador: 74,25 vs 73,50»).

**Final:** cuando todas las clasificatorias están cerradas, los 4 primeros
quedan marcados como finalistas y se puede generar el draw de la final:
posiciones al azar y jueces según §5.3. Mismo flujo de borrador, aprobación y
proyección. Un equipo que hizo iron en más rondas que el máximo (§6.1) no
puede ser finalista: se salta y entra el siguiente (queda en los motivos y la
clasificación lo indica).

## 8. Clasificación de oradores

- Solo oradores de equipos reales, solo clasificatorias.
- Métrica: **media** de sus puntuaciones en las rondas en que figura como
  orador (los 50 de ausencia cuentan y penalizan; en un iron, el mejor de
  sus dos discursos, §6.1).
- Los oradores de los swings no entran, pero sus puntos se guardan y salen
  en la exportación (hoja «Oradores swing»).
- Se muestra también el número de rondas puntuadas, para detectar sustitutos
  con pocas rondas.
- **Puestos compartidos** en caso de empate exacto (1, 2, 2, 4…).
- **Premiados**: todos los que tengan puesto ≤ nº de premios (5). Si hay
  empate en el 5.º, todos los empatados son premiados.

## 9. Proyección

Solo para rondas **aprobadas**. Se abre en una pestaña aparte, pensada para
pantalla completa (botón «Pantalla completa»).

- Cabecera: **organizador** · nombre del torneo · «Ronda N» o
  «Final» · horario si lo hay. Logo si existe `marca/logo.png`.
- Tabla: **Sala · AG · AO · BG · BO · Jueces**. En Jueces, el presidente
  primero y marcado con «(C)» (*chair*); luego los panelistas.
- La tabla va centrada y con el mismo margen a izquierda y derecha: ningún
  nombre llega al borde de la pantalla.
- Los swings se ven con su nombre y un estilo discreto.
- **Nunca** muestra puntos, notas de jueces, motivos ni avisos.
- Legible desde el fondo de un aula: tema claro de alto contraste, letra
  grande, todas las salas en una sola pantalla sin scroll hasta 10 salas (la
  letra se ajusta sola); a partir de ahí, scroll.
- Queda bien en una captura de pantalla (es para eso).

## 10. Guardado, reanudación y copias

- **Cada acción que cambia datos se guarda en disco inmediatamente.** No hay
  botón «guardar todo» ni datos que vivan solo en el navegador.
- Si el ordenador se apaga, al volver a abrir el programa todo está como
  después de la última acción completada.
- Tras cada acción se guarda además una **copia** con fecha, hora y
  descripción en la carpeta del torneo (`copias/`). Desde la pantalla
  **Copias** se puede ver la lista y **restaurar** cualquiera (antes de
  restaurar se hace una copia del estado actual).
- Si `torneo.json` no se puede leer, el programa lo dice y ofrece abrir la
  copia válida más reciente.
- **Exportar a Excel**: un libro con todo el torneo (detalle en
  `arquitectura.md`). Se puede exportar en cualquier momento.
- El torneo es portable: copiar su carpeta a otro ordenador con el programa y
  abrirlo.
- El programa también: la **versión portátil** es una carpeta que se copia a
  otro Windows (p. ej. desde un USB) y funciona sin instalar nada ni internet
  (arquitectura §7).

## 11. Inicio y navegación

- **Un solo clic** (acceso directo del escritorio) abre el programa en el
  navegador. Si ya estaba abierto, solo abre la pestaña.
- **Inicio**: lista de torneos (el más reciente arriba, con botón
  «Continuar») y botón **Nuevo torneo** (formulario de §2). Crear un torneo
  crea su carpeta y todo lo necesario; el usuario nunca crea carpetas ni
  ficheros a mano.
- Dentro de un torneo, menú: **Resumen · Participantes · Rondas (una entrada
  por ronda y la final) · Jueces · Clasificación · Oradores · Copias · Exportar**.
- **Siguiente paso**: en Resumen y en la cabecera, un aviso que dice qué toca
  ahora según el estado («Marca ausencias y genera el draw de la Ronda 2»,
  «Faltan resultados de 2 salas de la Ronda 1»…), con enlace directo.
- Botón **Cerrar el tabulador** (apaga el programa limpiamente).
- Todos los textos de la interfaz, en español.
