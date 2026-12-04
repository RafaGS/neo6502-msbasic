# M6502 BASIC (Microsoft 1978, v1.1) on Olimex Neo6502

**[English Version](https://www.google.com/search?q=%23english-version)** **| [Versión en Español](https://www.google.com/search?q=%23versi%C3%B3n-en-espa%C3%B1ol)**

## English Version

More information at [Minibots](https://minibots.wordpress.com/).

This project is a direct port of Microsoft's 1978 M6502 BASIC v1.1 (`m6502.asm`, written in MACRO-10 dialect) to the Olimex Neo6502 platform. Python build scripts inject `IFE REALIO-6` blocks (`REALIO=6` = Neo6502) and translate the source to `64tass` syntax.

### Architectural and Platform Changes

- **Automated MACRO-10 to 64tass Pipeline:** `make_neo_asm.py` adds `IFE REALIO-6` conditional blocks to `m6502.asm`, and `m6502_to_64tass.py` converts the assembly source for `64tass`. Platform definitions live in `neo6502.inc`.

- **NMOS 6502 Assembly Enforcement:** Assembled in default NMOS 6502 mode rather than `--mw65c02`, preventing conflicts between `clr` and 65C02 mnemonics while guaranteeing strict NMOS 6502 opcode compatibility.

- **Automated Test Suite:** `make test` runs 72 tests against an emulated API across NMOS 6502 and 65C02 targets alongside `tests/fp_check.py`.

### Memory Map and Storage

- **Memory Layout:** The Neo6502 layer occupies `$0800–$0936`, BASIC resides at `$0A00–$29C6`, and BASIC programs start at `$29C7` up to `$FBFF`. The Neo kernel starts at `$FC00+` with the API at `$FF00`.

- **Build Artifacts & Execution:** `make` produces `build/m6502_neo.neo` (header loads at `$0800` and jumps to `$0800`). Run via `neo build/m6502_neo.neo` or `neo build/neo.bin@800 cold`.

### Console, Keyboard, and Interpreter Decisions

- **Console Width and Line Endings:** Console width is queried via API `2,9` using `max(P0, P1)` (defaulting to 53) due to discrepancies between documentation and `console.cpp`. Because firmware CR already performs LF, BASIC's LF is swallowed; since firmware wraps on the last column, `OUTCH` tracks the column and discards trailing CRs.

- **Keyboard and Editing:** Uses API `2,1` with a `Ctrl-X` cursor. Lowercase input is converted to uppercase outside `REM`, `DATA`, and string literals. `BS`/`DEL` delete characters, while `@` and `_` no longer perform line editing.

- **BREAK, GET, and Formatting:** `Esc` maps to `BREAK` (`$FF03` bit 7, cleared on read). `GET` is non-blocking. Comma zones use `CLMWID=10`, and `FRE(0)` preserves original signed output above 32767 free bytes.

### Current Status and Limitations

- **Unimplemented Features:** `LOAD`, `SAVE`, and `DISKO` are not included in the source (`DISKO=0`).

### Quick Start Guide

- **Build & Test:** Run `make` to build `build/m6502_neo.neo`, or run `make test` to execute the 72 emulation tests and `tests/fp_check.py`.

- **Run:** Execute `neo build/m6502_neo.neo` or `neo build/neo.bin@800 cold` in your runtime environment.

### Requirements

- **Hardware:** Olimex Neo6502 (for target deployment/hardware verification).

- **Software/Tools:** `64tass` (in default NMOS 6502 mode), Python 3, `make`, and `py65` (for running the test suite).

### License

Original Microsoft 1978 M6502 BASIC v1.1 source code is under the **MIT License**; other project components are licensed under the **GNU General Public License v3.0** where applicable. See the `LICENSE` file for more details.

## Versión en Español

Más información en [Minibots](https://minibots.wordpress.com/) y en la [línea temporal](https://sites.google.com/view/minibotsmuseum/timeline) de nuestro [Museo de la Retroinformática](https://sites.google.com/view/minibotsmuseum).

Este proyecto es un port directo del `m6502.asm` original de Microsoft BASIC (1978, v1.1, dialecto MACRO-10) para la plataforma Olimex Neo6502. Un pipeline en Python inyecta bloques `IFE REALIO-6` (`REALIO=6` = Neo6502) y traduce el código fuente a `64tass`.

### Cambios de Arquitectura y Plataforma

- **Pipeline MACRO-10 a 64tass:** `make_neo_asm.py` añade bloques `IFE REALIO-6` a `m6502.asm` y `m6502_to_64tass.py` convierte el ensamblador a sintaxis de `64tass`. La definición de plataforma se encuentra en `neo6502.inc`.

- **Modo NMOS 6502 Estricto:** Se ensambla en modo NMOS 6502 (por defecto en `64tass`) y no con `--mw65c02`, evitando colisiones de `clr` con mnemónicos 65C02 y asegurando que no haya opcodes de 65C02.

- **Batería de Pruebas:** `make test` ejecuta 72 pruebas sobre una API emulada (NMOS 6502 y 65C02) junto con `tests/fp_check.py`.

### Mapa de Memoria y Ejecución

- **Mapa de Memoria:** La capa Neo6502 ocupa `$0800–$0936`, BASIC se sitúa en `$0A00–$29C6` y el programa BASIC va desde `$29C7` hasta `$FBFF` (el kernel de la Neo ocupa `$FC00+` con la API en `$FF00`).

- **Compilación y Arranque:** `make` genera `build/m6502_neo.neo` (cabecera `.neo`: carga en `$0800` y ejecuta en `$0800`). Se lanza mediante `neo build/m6502_neo.neo` o `neo build/neo.bin@800 cold`.

### Decisiones de Consola, Teclado e Intérprete

- **Consola y Saltos de Línea:** El ancho se lee con la API `2,9` usando `max(P0, P1)` (por defecto 53) ante la discrepancia entre documentación y `console.cpp`. Como el CR del firmware ya hace LF, se traga el LF de BASIC; como el firmware salta al llenar la última columna, `OUTCH` controla la columna y descarta el CR sobrante.

- **Teclado y Edición:** Usa la API `2,1` con cursor (`Ctrl-X`). Se acepta minúscula y se convierte a mayúscula fuera de cadenas, `REM` y `DATA`. `BS`/`DEL` borran, y `@` y `_` ya no realizan edición de línea.

- **BREAK, GET y Formato:** `Esc` actúa como `BREAK` (`$FF03` bit 7, limpiado al leerlo). `GET` no bloquea. Se usa `CLMWID=10` para campos de coma y `FRE(0)` mantiene la salida con signo si hay más de 32767 bytes libres (comportamiento original).

### Pendientes y Limitaciones

- **Sin Implementar:** `LOAD`, `SAVE` y `DISKO` no están incluidos en el código fuente original (`DISKO=0`).

### Guía Rápida de Uso

- **Compilación y Pruebas:** Ejecuta `make` para generar `build/m6502_neo.neo`, o `make test` para correr las 72 pruebas de emulación y `tests/fp_check.py`.

- **Ejecución:** Lanza `neo build/m6502_neo.neo` o `neo build/neo.bin@800 cold` según tu entorno de ejecución.

### Requisitos

- **Hardware:** Olimex Neo6502 (para pruebas en hardware o entorno objetivo).

- **Software:** `64tass` (en modo NMOS 6502 por defecto), Python 3, `make` y `py65` (para la batería de pruebas).

### Licencia

El código original de Microsoft 1978 M6502 BASIC v1.1 está bajo licencia **MIT**; el resto de componentes aplicables del proyecto se distribuyen bajo **GNU General Public License v3.0**. Consulta el archivo `LICENSE` para más detalles.
