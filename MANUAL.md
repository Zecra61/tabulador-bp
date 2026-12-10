# Manual del Tabulador BP

Qué hacer, dónde y pulsando qué. Los textos **en negrita** son botones o
campos tal como salen en pantalla. Arriba de cada pantalla del torneo, la
barra **Siguiente paso** dice qué toca ahora; **Ir** te lleva allí.

## 1. Abrir y cerrar

- **Abrir:** doble clic en el acceso directo **Tabulador BP** del
  escritorio (o en `Tabulador.bat`). Se abre en el navegador. Si no tienes el
  acceso directo, haz doble clic una vez en `crear-acceso-directo.bat`.
- **La primera vez** tarda un minuto: se instala solo, sin internet. Hace
  falta Python 3.10 o posterior; si falta, la ventana lo dice.
- **Cerrar:** botón **Cerrar el tabulador** (arriba a la derecha) → aceptar.
  Todo está guardado.
- Si cierras solo el navegador, el tabulador sigue abierto en segundo plano:
  el siguiente doble clic vuelve a abrir la pestaña, sin perder nada.

## 2. Crear el torneo

Inicio → **Nuevo torneo**. Los campos de **Datos del torneo** se explican en
la tabla del apartado 7 (todos se pueden cambiar después). En
**Participantes** elige:

- **Un conjunto de la carpeta participantes/** y escógelo en **Conjunto de
  participantes** (para probar el programa, el conjunto **ejemplo** trae 14
  equipos y 5 jueces inventados), o
- **Pegar desde Excel (o empezar vacío)**: pega las celdas de Excel en
  **Equipos** (equipo · orador 1 · orador 2) y **Jueces** (juez · nota
  inicial, opcional).

Pulsa **Revisar participantes**, comprueba la **Vista previa** (las filas con
problemas se listan y no se importan) y pulsa **Crear torneo**. Para volver a
un torneo: Inicio → **Continuar** (el más reciente) o **Abrir**.

Los participantes se editan en el menú **Participantes**: **Añadir equipo**,
**Añadir juez**, **Corregir** → **Corregir nombre** (cambia el nombre en todo
el torneo), **Editar** → **Sustituir orador** (el antiguo conserva sus
puntos), nota inicial → **Guardar**, y **Pegar desde Excel** → **Ver vista
previa** → **Importar**.

**Retirar** (un equipo que cancela, un juez que no viene más):

- Si **aún no ha jugado** (no está en ningún draw aprobado), se **borra del
  todo**. Si estaba en un draw en borrador: un equipo hace que ese borrador se
  descarte (vuelve a «Sin draw»: pulsa **Generar draw**); un juez solo sale de
  su sala.
- Si **ya jugó**, se queda como retirado con sus resultados, en el bloque
  plegado **Retirados que ya jugaron** (ahí está **Reactivar**).

## 3. Cada ronda, antes del debate

Menú → **Ronda N** (o **Final**).

1. **Ausencias:** marca **Equipos ausentes** y **Jueces no disponibles**
   (**Guardar ausencias** las guarda sin generar).
2. **Generar draw** (aplica también las casillas marcadas, aunque no hayas
   pulsado **Guardar ausencias**).
3. **Revisa** los recuadros: **No se puede aprobar todavía:** (hay que
   corregirlo) y **Avisos del draw:** (p. ej. una sala sin juez; no bloquea).
   El desplegable **Motivos de la ronda** explica cortes, desempates, sorteos
   y tus cambios a mano (es interno, nunca se proyecta). Solo recoge el draw
   que estás viendo: al **Regenerar** se empieza de cero.
   - **Repeticiones de emparejamientos: N** (desde la ronda 2): N pares de
     equipos que ya compartieron sala en una ronda anterior, da igual la
     posición; debajo se dice cuáles. Se evitan solo cambiando equipos con
     los mismos puntos entre salas contiguas, así que puede quedar alguna: no
     es un error.
   - **Posiciones repetidas: N** (desde la ronda 2): equipos que van a hacer
     una posición que ya hicieron; debajo se dice cuáles («Equipo 3 (BO por 2.ª
     vez, Sala 2)»). Con el ajuste **Equilibrar posiciones** el programa ya
     eligió, dentro de cada sala, el reparto que menos repite (sorteando entre
     los igual de buenos). Nunca cambia equipos de sala por esto: si queda
     alguna, es que en esa sala no había forma de evitarla.
4. **Ajustes a mano** (solo en borrador):
   - Intercambiar dos equipos o dos jueces: **clic en uno y clic en el
     otro** (misma sala o distinta). **Esc** cancela.
   - **Presidir** (hace presidente a un panelista; ★ = presidente), **Quitar**
     (saca al juez del draw), desplegable + **Añadir** (pone un juez libre en
     esa sala), **Mover juez** … **a la sala** … **Mover juez**.
   - **Resortear posiciones** de una sala (con **Equilibrar posiciones**,
     sortea entre los otros repartos igual de equilibrados; si no hay
     ninguno, lo dice y no cambia nada); cambiar el nombre de sala con el
     desplegable de la columna **Sala**.
   - **Regenerar** rehace todo el draw y pierde los cambios a mano.
5. **Aprobar.**
6. **Proyectar** (se abre en otra pestaña) → **Pantalla completa** → captura
   con **Win + Mayús + S**. Esc sale de la pantalla completa. La proyección
   solo muestra salas, equipos y jueces (C = *chair*, el presidente; el resto
   son panelistas); nunca puntos ni notas. Se puede volver a proyectar una
   ronda aprobada o cerrada.

## 4. Cada ronda, después del debate

En la misma pantalla, apartado **Resultados**, una tarjeta por sala:

1. Elige el **Puesto** (1.º–4.º) de cada equipo y escribe los **Puntos** de
   cada orador (los oradores ya vienen puestos; si habló otro del equipo,
   cámbialo en el desplegable). Si cambias quién habló primero, el otro
   desplegable pasa solo a su compañero.
2. **Orador que no vino (iron):** marca su casilla **ausente**. Recibe 50 solo
   y a su compañero se le abre **2.º discurso**: escribe los puntos de sus dos
   discursos. En el ranking de oradores cuenta su mejor discurso; para el
   equipo cuentan los dos. Un equipo puede hacer iron como mucho en 2 rondas
   (ajuste **Máximo de rondas en iron**); si lo supera, no puede ir a la final
   (la clasificación lo marca).
3. **Guardar Sala X** (con el nombre de la sala). La sala pasa de **Pendiente** a **Completa**. Puedes
   guardar sala a sala y en cualquier orden; con todas completas, la ronda
   queda **Cerrada**.

**Un equipo no llega a la sala** (draw ya aprobado y proyectado): en la
tarjeta de esa sala, **¿Un equipo no se presentó?** → elige el equipo → **No
se presentó**. Un swing ocupa su sitio (misma posición) y el equipo cuenta
como ausente (0 puntos y 50 por orador). Rellena la sala con el swing como
cualquier otra: puede quedar en cualquier puesto. Si fue un error y aún no
has guardado esa sala: **Deshacer**. (Si sabes antes de generar el draw que
un equipo falta, márcalo en **Equipos ausentes** como siempre.)

- Si tienes datos escritos en otra sala sin guardar, el navegador te avisa
  antes de perderlos: guarda primero esa sala.
- Recuadro rojo **No se ha guardado. Corrige esto:** → corrige y vuelve a
  guardar.
- Recuadro **Revisa estos avisos antes de guardar:** (victoria con menos
  puntos de orador, o empate en puntos) → corrige los datos y guarda, o, si
  son correctos, **Guardar igualmente**.
- Los equipos marcados ausentes reciben solos 0 puntos y 50 por orador; se
  ven como «ausente» en **Actuaciones de la ronda**.

**Valoraciones de jueces** (cuando lleguen; son opcionales): menú **Jueces** →
**Ronda**, **Juez**, **Nota (0–10)** (admite un decimal, p. ej. 8,5),
**Origen** opcional → **Registrar valoración**. Se borran con **Borrar**.
Cuentan en la nota efectiva para repartir jueces en los draws siguientes.

## 5. Final y premios

- Al cerrar la última clasificatoria, los 4 primeros quedan como finalistas:
  se ven en **Resumen** (tarjeta **Final**) y en **Clasificación** (etiqueta
  **Finalista**).
- **Final**: mismo flujo (ausencias → **Generar draw** → **Aprobar** →
  **Proyectar**). Van todos los jueces disponibles; preside el de mayor nota.
  Un finalista que no se presenta: **Desbloquear**, márcalo en **Equipos
  ausentes** y **Regenerar** (entra el siguiente de la clasificación).
- Resultado de la final: basta con poner **1.º** al ganador y **Guardar resultado de la Final**. El
  resto es opcional y no cuenta para nada. El ganador sale en **Resumen**.
- **Premios de orador:** menú **Oradores**; los premiados llevan la etiqueta
  **Premiado** (empates incluidos).
- Al terminar: **Exportar** → **Exportar a Excel** (se guarda en
  `exportes/`; también **Descargar**). La hoja **Oradores swing** guarda los
  puntos de los oradores de los swings ronda a ronda (no clasifican, pero así
  sabes cómo lo hicieron; pon sus nombres reales en **Participantes →
  Swings → Corregir**). La hoja **Clasificación equipos** dice además
  cuántas veces hizo cada equipo cada posición (**Veces AG** … **Veces BO**).

**Cómo leer la clasificación de equipos** (orden: puntos → media de orador →
fuerza de oponentes → sorteo):

- **Media orador**: media de todos los discursos del equipo (entre 50 y 100).
- **Fuerza oponentes**: la media de los puntos que tienen **ahora** los
  equipos reales con los que ha compartido sala (los swings no cuentan). Va
  de **0** a **3 × rondas cerradas** (con 2 rondas: de 0 a 6). Cuanto más
  alta, más duros fueron sus rivales. Ejemplo: tras 2 rondas, Equipo 3 se cruzó
  con equipos que hoy tienen 4, 3, 2, 3, 1 y 5 puntos → (4+3+2+3+1+5) / 6 =
  3,00. Si dos equipos empatan a puntos y a media de orador, va delante el de
  rivales más fuertes.
- **Iron**: rondas en las que el equipo hizo iron.

## 6. Si algo va mal

| Problema | Qué hacer |
|---|---|
| Se apagó el ordenador | Vuelve a abrirlo: todo está como tras la última acción guardada. Solo se pierde lo escrito sin pulsar **Guardar**. |
| Me equivoqué en un resultado | Abre la ronda (aunque esté cerrada), corrige la sala y **Guardar Sala X**. Si la ronda siguiente ya tiene draw, sale el recuadro **Rondas posteriores con draw** con un enlace a esa ronda: si está en borrador, **Ir a Ronda N y regenerarlo** → **Regenerar**; si está aprobada y sin resultados, **Desbloquear** → **Regenerar** → **Aprobar** → proyectar de nuevo. |
| Quiero volver atrás | Menú **Copias** → **Restaurar** en la fila del momento deseado. Antes se guarda una copia del estado actual, así que también se puede deshacer. |
| Un juez no viene | En la ronda: marca su casilla en **Jueces no disponibles** → **Guardar ausencias**. Si el draw está en borrador, **Quitar** al juez (y **Añadir** a otro o **Presidir**) o **Regenerar**. **Aprobar** no deja seguir hasta que el draw cuadre. |
| Un equipo no viene | Marca su casilla en **Equipos ausentes** → **Guardar ausencias**. Con el draw en borrador, **Regenerar** (cambian salas y swings). En la final entra el siguiente de la clasificación. Si llega tarde, desmarca y **Regenerar**. Si te enteras con el draw ya aprobado: **No se presentó** en su sala (apartado 4). |
| Hay que cambiar un draw ya aprobado | **Desbloquear** → ajusta → **Aprobar** → **Proyectar** de nuevo. Si ya tiene resultados: **Borrar los resultados de esta ronda y desbloquear** (guarda copia antes). No se puede si la ronda siguiente ya tiene draw: usa **Copias**. |
| Un equipo o juez se va del torneo | **Participantes** → **Retirar**. Si aún no ha jugado se borra del todo; si ya jugó, queda en **Retirados que ya jugaron** con sus resultados (**Reactivar** lo devuelve). |
| El programa no abre | Mira `registro\tabulador.log`. Si no se arregla, borra la carpeta `.venv` y vuelve a abrirlo: se reinstala solo, sin internet. |
| «No se puede leer» en Inicio (`torneo.json` dañado) | **Recuperar** → **Abrir la copia válida más reciente** (o **Restaurar otra copia**). El fichero dañado se guarda en `ilegibles/`. |

## 7. Ajustes

Al crear el torneo, o después en **Resumen** → **Ajustes del torneo** →
**Guardar ajustes**.

| Ajuste | Qué hace | Limitaciones |
|---|---|---|
| **Organizador** | Sale en la cabecera y en la proyección. | — |
| **Nombre del torneo** | Ídem. Obligatorio. | — |
| **Fecha** | Fecha del torneo. | — |
| **Rondas clasificatorias** | Número de rondas antes de la final (≥ 1). | Se pueden quitar solo las que no tienen draw; no se añaden si la final ya tiene draw. |
| **Horario por ronda** | Texto libre (p. ej. 14:00–16:00), incluida la **Final**. Sale en la proyección. | — |
| **Salas** | Nombres de las salas, uno por línea, de la más fuerte a la más débil. Vacío = Sala 1, Sala 2… | Si faltan nombres se añaden «Sala N+1»… Se aplica a los draws que se generen después. |
| **Evitar repeticiones de emparejamientos** | Desde la ronda 2, intercambia equipos con los mismos puntos entre salas contiguas para que no repitan rivales. | Nunca mueve un equipo a otro nivel de puntos, así que puede quedar alguna repetición. |
| **Equilibrar posiciones** | Desde la ronda 2, dentro de cada sala reparte AG/AO/BG/BO para que cada equipo vaya pasando por todas: evita repetir posición (y, con más de 4 rondas, repetir la de la ronda anterior), sorteando entre los repartos igual de buenos. La final sigue al azar. | Nunca cambia equipos de sala (el nivel manda), así que a veces alguien repite. Activado en torneos nuevos; desactivado en los creados antes de existir. |
| **Puntos 1.º … 4.º** | Puntos de equipo por puesto (3/2/1/0). | No se cambian con algún resultado guardado. |
| **Orador mínimo / máximo** | Rango válido de puntos de orador (50–100). | Ídem. |
| **Puntos por ausencia** | Puntos de cada orador ausente (50): equipo ausente o casilla **ausente** (iron). | Ídem. |
| **Nº de premios de orador** | Premiados: puesto ≤ este número, empates incluidos. | — |
| **Máximo de rondas en iron** | Un equipo con más rondas en iron no puede ir a la final (2). | — |

## 8. Dónde están mis datos

Todo en `C:\tabulador\torneos\<fecha>-<nombre>\`:

- `torneo.json`: el torneo entero, guardado tras cada acción.
- `copias\`: una copia por acción (las que lista **Copias**).
- `exportes\`: los Excel exportados.
- `ilegibles\`: solo aparece si se recuperó un `torneo.json` dañado.

Para llevar el torneo a otro ordenador con el tabulador, copia esa carpeta
dentro de su `torneos\`. Si existe `marca\logo.png`, sale en la proyección.

**Llevar el programa a otro ordenador** (sin instalar nada): doble clic en
`construir-portatil.bat`. Crea la carpeta `dist\TabuladorBP` (unos 45 MB),
con su propio Python dentro. Cópiala entera (p. ej. en un USB) al otro
Windows, pégala en el Escritorio o en Documentos y haz doble clic en su
`Tabulador.bat`. Lleva un `LEEME.txt` con estas instrucciones. No incluye
torneos ni participantes: cópialos aparte si los necesitas.

**Participantes de otro torneo:** copia `participantes\_plantilla\` con otro
nombre (p. ej. `participantes\ii-torneo-interno\`) y rellena con Excel:

- `equipos.csv`: columnas `equipo;orador_1;orador_2`.
- `jueces.csv`: columnas `juez;nota_inicial` (nota 0–10, opcional).

Vale el separador `;` o `,`, y el CSV tal como lo guarda Excel. Los nombres de
equipo y de juez no pueden repetirse. Luego elige ese conjunto en **Nuevo
torneo**. Alternativa: pegar las celdas desde Excel al crear el torneo o en
**Participantes** → **Pegar desde Excel**.
