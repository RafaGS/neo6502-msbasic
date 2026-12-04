#!/usr/bin/env python3
"""Empaqueta una imagen binaria como ejecutable .neo (formato de
ref-neo/basic/scripts/makeexec.py): 03 'N' 'E' 'O', version minima 0.0,
direccion de ejecucion, y un bloque [control, load lo/hi, size lo/hi, nombre\0, datos].
Uso: make_neo.py imagen.bin salida.neo [load=0x0800] [exec=0x0800]
"""
import sys
src, dst = sys.argv[1], sys.argv[2]
load = int(sys.argv[3], 0) if len(sys.argv) > 3 else 0x0800
exe = int(sys.argv[4], 0) if len(sys.argv) > 4 else load
data = open(src, 'rb').read()
assert load + len(data) <= 0xFC00, 'la imagen pisaria el kernel ($FC00)'
code = bytearray([0x03, ord('N'), ord('E'), ord('O'), 0, 0, exe & 255, exe >> 8])
code += bytes([0, load & 255, load >> 8, len(data) & 255, len(data) >> 8])
code += b'M6502 BASIC\0' + data
open(dst, 'wb').write(code)
print('%s: %d bytes, load $%04X, exec $%04X' % (dst, len(code), load, exe))
