#!/usr/bin/env python3
"""Aplica el parche REALIO=6 (Olimex Neo6502) al fuente MACRO-10 original.

Entrada : src/m6502.orig.asm   (el fichero de Microsoft, sin tocar)
Salida  : src/m6502.neo.asm    (mismo fuente + bloques IFE REALIO-6,< ... >)

Cada edicion se hace con una regex tolerante a espacios/tabuladores y falla en
voz alta si no encuentra exactamente una coincidencia, para no parchear a ciegas.
"""
import re
import sys

src_path, dst_path = sys.argv[1], sys.argv[2]
text = open(src_path, newline="").read()
if "\r\n" in text:
    raise SystemExit("el fuente tiene CRLF; no soportado")


def sub_once(pattern, repl, text, what):
    rx = re.compile(pattern, re.S)
    found = rx.findall(text)
    if len(found) != 1:
        raise SystemExit(f"parche '{what}': {len(found)} coincidencias (se esperaba 1)")
    return rx.sub(lambda m: repl(m) if callable(repl) else repl, text, count=1)


# 1) INCHR: lectura bloqueante con eco (Neo6502) -----------------------------
text = sub_once(
    r"(IFE\s+REALIO-4,<\n\s*JSR\s+CQINCH[^\n]*\n\s*ANDI\s+127>\n)",
    lambda m: m.group(1)
    + "IFE\tREALIO-6,<\n\tJSR\tNEOCHR>\t\t;NEO6502: TECLADO (BLOQUEANTE, CON ECO).\n",
    text,
    "INCHR",
)

# 2) ISCNTC: ESC (bit 7 de $FF03) = ^C ---------------------------------------
text = sub_once(
    r"(ISCCAP:\s+JSR\s+INCHR\n\s*CMPI\s+\^O203>\n)",
    lambda m: m.group(1)
    + "IFE\tREALIO-6,<\n"
    + "ISCNTC: JSR\tNEOBRK\t\t;NEO6502: A=3 SI HAY ESC PENDIENTE, SI NO 0.\n"
    + "\tCMPI\t3\n"
    + "\tBNE\tISCRTS>\t\t;NO ES BREAK: RTS. SI LO ES, CAE EN STOP.\n",
    text,
    "ISCNTC",
)

# 3a) INIT: inicializar la capa Neo6502 justo tras fijar la pila -------------
text = sub_once(
    r"(IFN\s+STKEND-511,<\n\s*LDXI\s+STKEND-256>\n\s*TXS\n)",
    lambda m: m.group(1) + "IFE\tREALIO-6,<\n\tJSR\tNEOSET>\t;NEO6502: ANCHO DE CONSOLA, ESC, COLUMNA.\n",
    text,
    "INIT/NEOSET",
)

# 3b) INIT: no preguntar MEMORY SIZE; la RAM termina en MEMTOP ---------------
text = sub_once(
    r"(IFN\s+REALIO!LONGI,<\nIFN\s+REALIO-3,<\n\s*LDWDI\s+MEMORY\n)",
    lambda m: "IFE\tREALIO-6,<\n\tLDWDI\tMEMTOP>\t\t;NEO6502: LA RAM LIBRE TERMINA EN MEMTOP.\n"
    + "IFN\tREALIO-6,<\n"
    + m.group(1),
    text,
    "INIT/MEMORY SIZE",
)
text = sub_once(
    r"USEDEF:\s*>([ \t]*;[^\n]*)?\n",
    lambda m: "USEDEF: >>" + (m.group(1) or "") + "\n",
    text,
    "INIT/cierre MEMORY SIZE",
)

# 3c) INIT: el ancho de linea sale de la consola, no se pregunta -------------
text = sub_once(
    r"(TTYW:\nIFN\s+REALIO-3,<\nIFN\s+REALIO!LONGI,<\n)"
    r"(\s*LDWDI\s+TTYWID\n.*?\n\s*BCC\s+TTYW\n)"
    r"(\s*STA\s+LINWID)",
    lambda m: m.group(1)
    + "IFE\tREALIO-6,<\n\tJSR\tNEOWID>\t\t;NEO6502: A=ANCHO DE CONSOLA (>=16), C=1.\n"
    + "IFN\tREALIO-6,<\n"
    + m.group(2).rstrip("\n")
    + ">\n"
    + m.group(3),
    text,
    "INIT/TERMINAL WIDTH",
)

# 3d) Banner -----------------------------------------------------------------
text = sub_once(
    r"(IFE\s+REALIO-5,<DT\"STM BASIC V1\.1\">\n)",
    lambda m: m.group(1) + "IFE\tREALIO-6,<DT\"NEO6502 BASIC V1.1\">\n",
    text,
    "banner",
)

# 4a) INLIN: Backspace/DEL borran un caracter (REALIO=6) ----------------------
text = sub_once(
    r"(\tBEQ\s+FININ1[^\n]*\n)",
    lambda m: m.group(1)
    + "IFE\tREALIO-6,<\n\tCMPI\t8\t\t;NEO6502: BACKSPACE\n\tBEQ\tNEOBS\n"
    + "\tCMPI\t127\t\t;NEO6502: DEL\n\tBEQ\tNEOBS>\n",
    text,
    "INLIN/BS",
)
# 4b) INLIN: sin edicion con @ y _ (se necesitan como caracteres normales)
text = sub_once(
    r"(\tCMPI\s+\"@\"[^\n]*\n\s*BEQ\s+INLINN[^\n]*\n\s*CMPI\s+\"_\"[^\n]*\n\s*BEQ\s+LINLIN)>([^\n]*\n)",
    lambda m: "IFN\tREALIO-6,<\n" + m.group(1) + ">>" + m.group(2),
    text,
    "INLIN/@_",
)
# 4c) INLIN: eco del caracter aceptado (la consola no lo hace sola)
text = sub_once(
    r"(\tBCS\s+OUTBEL>\n)(\s*STA\s+BUF,X\n)",
    lambda m: m.group(1) + "IFE\tREALIO-6,<\n\tJSR\tOUTCH>\t\t;NEO6502: ECO\n" + m.group(2),
    text,
    "INLIN/eco",
)
# 4d) INLIN: rutina de borrado
text = sub_once(
    r"(\tBNE\s+INLINC>\s*;CYCLE ALWAYS\.\n)",
    lambda m: m.group(1)
    + "IFE\tREALIO-6,<\nNEOBS:\tTXA\n\tBEQ\tINLINC\n\tDEX\n\tLDAI\t8\n\tJSR\tOUTCH\n\tJMP\tINLINC>\n",
    text,
    "INLIN/NEOBS",
)

# 5) CRUNCH: minusculas -> mayusculas fuera de cadenas, REM y DATA ------------
text = sub_once(
    r"(\tBVS\s+STUFFH\s*;NO CRUNCH, JUST STORE\.\n)",
    lambda m: m.group(1) + "IFE\tREALIO-6,<\n\tJSR\tNEOUP>\n",
    text,
    "CRUNCH/1",
)
text = sub_once(
    r"(RESCON:\s+LDA\s+BUFOFS,X\n)",
    lambda m: m.group(1) + "IFE\tREALIO-6,<\n\tJSR\tNEOUP>\n",
    text,
    "CRUNCH/2",
)
text = sub_once(
    r"(\tLDA\s+BUFOFS,X\s*;YES, END OF TABLE\. GET 1ST CHR\.\n)",
    lambda m: m.group(1) + "IFE\tREALIO-6,<\n\tJSR\tNEOUP>\n",
    text,
    "CRUNCH/3",
)

# 6) capa Neo6502 (codigo 64tass) justo antes del ORG ROMLOC -----------------
text = sub_once(
    r"(\n)(\tORG\s+ROMLOC\n)",
    lambda m: m.group(1) + ';;64TASS\t.include "neo6502.inc"\n' + m.group(2),
    text,
    "include glue",
)

open(dst_path, "w", newline="").write(text)
print(f"ok: {dst_path}")
