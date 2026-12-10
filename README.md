# Tabulador BP: an offline BP debate tabulation tool

A small, local-only web app for running **British Parliamentary (BP)**
debating tournaments: draws (rooms, positions and adjudicators), results,
team and speaker standings, a projector view and a full Excel export. It
runs on one Windows laptop with no internet connection. The interface is
in Spanish.

It was built for a debating society's internal tournament, which was two
days away, with no budget. Existing systems such as Tabbycat were too heavy
to install, configure and learn that close to the event for two rounds and
four adjudicators. The tabulator needed something it could trust on the
day: one person, one laptop, no internet, and nothing lost if the laptop
shut down mid-round.

## Screenshots

All data shown is made up (the bundled `ejemplo` set).

**Round draw** (adjudicators: ★ = chair; swing teams in italics), with the
results form below:

![Round 2 draw and results form](docs/img/draw.png)

**Projector view**, readable from the back of a room:

![Projector view of round 2](docs/img/proyeccion.png)

**Team standings** with the internal tie-break explanation:

![Team standings after round 1](docs/img/clasificacion.png)

## Features

- **Draws**: round 1 at random; later rounds power-paired in brackets of 4
  from the top; swing teams added and placed in the bottom room
  automatically; optional swaps between neighbouring rooms with the same
  points to **avoid repeat pairings**; optional **position balancing**
  across rounds (OG/OO/CG/CO, shown as AG/AO/BG/BO in the app). Every draw
  is reproducible from its stored seed, and the reasons behind it (cuts,
  tie-breaks, swaps, draws of lots) are logged internally. These reasons are
  never projected.
- **Manual edits** on a draft draw: click-to-swap teams or adjudicators,
  move or remove adjudicators, change the chair, rename rooms, re-draw the
  positions in one room. Approving locks the draw.
- **Adjudicators**: allocated by an effective score (initial score plus
  optional feedback, averaged). There is per-round availability and a
  full panel for the final.
- **Results**: validated room by room (ranks 1–4 and integer speaker points
  in range). There are warnings for "won with fewer speaker points" and for
  ties, iron-person speeches (one speaker gives both speeches) and teams
  that don't show up after the draw is approved (replaced by a swing).
- **Standings**: team points → average speaker score → opposition strength
  → a fixed draw number, with the deciding criterion shown internally.
  Speaker ranking with shared places and tied awards. The top 4 go to a
  final.
- **Projector view**: large, high-contrast and auto-fitting. It never shows
  scores or internal notes.
- **Safety**: every action is saved to disk immediately (atomic write), with
  a timestamped backup per action that can be restored. There is recovery
  if the file is damaged and single-instance protection.
- **Excel export** with 11 sheets (summary, teams, speakers, adjudicators,
  every performance, draws, standings, swing speakers, feedback, reasons).
- **Portable USB version** that runs on another Windows PC without
  installing anything.

## Quick start (Windows)

You need **Python 3.10+** from python.org, with "Add python.exe to PATH"
ticked. The bundled wheels install with no internet on **Python 3.11,
64-bit**. With other versions the launcher falls back to downloading
`markupsafe` from PyPI.

1. Clone or download this repository.
2. Double-click **`Tabulador.bat`**. The first run creates `.venv` and
   installs the dependencies from `vendor/wheels/` (about a minute). The app
   then opens in your browser at `http://127.0.0.1:8765/`.
3. Try the bundled example: **Nuevo torneo** → **Participantes**: «Un
   conjunto de la carpeta participantes/» → choose **`ejemplo`** →
   **Revisar participantes** → **Crear torneo**. It has 14 made-up teams
   (`Equipo Alfa` … `Equipo Xi`, speakers `Orador A1` …) and 5 adjudicators
   (`Juez A` … `Juez E`). That is enough for 4 rooms with 2 swings, two
   preliminary rounds and a final.
4. Follow the **Siguiente paso** ("next step") bar at the top of each page.
5. Optional: run `crear-acceso-directo.bat` once to add a desktop shortcut.

Without the `.bat` (for development):

```
python -m venv .venv
.venv\Scripts\python -m pip install --no-index --find-links vendor\wheels -r requirements.txt
.venv\Scripts\python -m tabulador
```

The user manual is in Spanish: **[MANUAL.md](MANUAL.md)**.

Your data goes to `torneos/<date>-<name>/`: `torneo.json`, plus `copias/`
(backups) and `exportes/` (Excel files). To use your own participants, copy
`participantes/_plantilla/` to a new folder and fill in the two CSV files,
or paste them from Excel inside the app. `torneos/` and every participant
folder except `_plantilla` and `ejemplo` are git-ignored, so real names don't
get committed by accident.

## Portable version (USB)

After the app has run once with `Tabulador.bat`, double-click
**`construir-portatil.bat`**. It builds `dist/TabuladorBP/` (about 45 MB),
which contains a copy of your installed Python, the dependencies, the app,
the manual and a `LEEME.txt`. It then starts the copy in isolation to check
that it works. Copy that folder to another Windows 10/11 PC, for example
from a USB stick, and double-click its `Tabulador.bat`. It needs no
installation and no internet. The build is not included in this
repository. Build it yourself, ideally from a python.org Python 3.11, which
is relocatable.

## Architecture

- **Rules core** (`tabulador/dominio/`): pure and deterministic. It does no
  I/O, reads no clock and uses no global randomness. It receives a seeded
  `random.Random` and the date as inputs, so every draw can be reproduced
  from its seed.
- **Storage** (`tabulador/almacen/`): JSON ⇄ model, atomic saves and
  backups, CSV import and Excel export.
- **Service** (`tabulador/servicio.py`): one method per user action (load →
  apply rules → save + backup). It is the only way in to the data.
- **Web** (`tabulador/web/`): thin Flask routes, Jinja templates and plain
  CSS/JS. It has no build step and loads no remote resources. It is served
  by `waitress` on `127.0.0.1`.
- **Data**: one readable `torneo.json` per tournament with a `formato`
  version (currently 3). Older files are migrated on load, one function per
  version step.
- Specification, decisions log and architecture notes (in Spanish) are in
  [`docs/`](docs/).

## Tests

```
.venv\Scripts\python -m pip install --no-index --find-links vendor\wheels -r requirements-dev.txt
.venv\Scripts\python -m pytest            # 417 tests, including the simulations
.venv\Scripts\python -m tests.simulacion  # simulations only, with readable reports
.venv\Scripts\ruff check . ; .venv\Scripts\ruff format --check .
```

The simulations play six whole tournaments through the service layer:
the real event's shape, a power cut mid-round, last-minute changes, a
41-team/5-round event, restoring a backup, and the dress rehearsal. They
check invariants on every round. [`docs/pruebas.md`](docs/pruebas.md)
describes what each test file covers.

## Real-world use

Used to run a real internal debate tournament in November 2026:
36 participants (32 speakers and 4 adjudicators), 2 preliminary rounds and a
final, with no incidents. A full dress rehearsal the day before produced 9
improvements, which were built in before the event.

## Known limitations

- The interface and the manual are in Spanish only.
- Single user, single machine, local only. There is no public results page.
- BP format only. Elimination rounds are limited to one 4-team final.
  Semi-finals and quarter-finals are not implemented, although the data
  format is ready for them.
- There are no adjudicator–team conflicts and no institution clashes.
- The launchers (`.bat`), the desktop shortcut and the portable build are
  Windows-only. The app itself is plain Python and runs elsewhere with
  `python -m tabulador`.
- The offline install covers Python 3.11 on 64-bit Windows only (the one
  compiled wheel, `markupsafe`).

## How this was built

**Luis Gómez Orzechowski did not write or review any of the code.** All of
the code, the tests and the technical documentation were written by
[Claude Code](https://claude.com/claude-code).

Luis had the idea and defined the tournament rules, the tie-breaks and the
edge cases. Luis also set the requirements: no internet, running on the
author's own laptop, and a portable version on a USB stick. Luis directed
the development: specification first, then building in phases, with
independent reviews. Before the tournament, Luis ran a full dress
rehearsal, which produced 9 improvements. It went from idea to real use in
about two days.

The process is visible in the repository. [`CLAUDE.md`](CLAUDE.md) holds
the project memory used to brief Claude Code. The specification is in
[`docs/especificacion.md`](docs/especificacion.md), and
[`docs/decisiones.md`](docs/decisiones.md) records every decision and who
made it.

## License

[MIT](LICENSE) © 2026 Luis Gómez Orzechowski. Third-party packages in
`vendor/wheels/` keep their own licences: see
[`vendor/THIRD-PARTY.md`](vendor/THIRD-PARTY.md).
