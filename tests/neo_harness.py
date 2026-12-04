"""Arnes de pruebas: emula la API de mensajes de la Neo6502 sobre py65.

Modelo de consola copiado de firmware/common/sources/interface/console.cpp
(CONWrite): CR = col 0 + LF, ajuste inmediato al llenar xCSize (isExtLine),
BS al inicio de linea extendida vuelve a la anterior, LF con scroll.
Funciones de API emuladas (grupo 2): 1 leer tecla, 2 estado, 6 escribir,
9 tamano (P0=ancho, P1=alto, como hace el codigo; swap=True invierte).
"""
from py65.devices.mpu6502 import MPU as MPU6502
from py65.devices.mpu65c02 import MPU as MPU65C02


class Console:
    def __init__(self, w=53, h=30):
        self.w, self.h = w, h
        self.cells = [[' '] * w for _ in range(h)]
        self.ext = [0] * h
        self.x = self.y = 0
        self.log = []                         # todo lo escrito (bytes)

    def _lf(self):
        self.y += 1
        if self.y == self.h:
            self.y -= 1
            self.cells.pop(0); self.cells.append([' '] * self.w)
            self.ext.pop(0); self.ext.append(0)

    def write(self, c):
        self.log.append(c)
        if c == 8:
            if self.x == 0:
                if self.y == 0 or not self.ext[self.y - 1]:
                    return
                self.x = self.w - 1; self.y -= 1
            else:
                self.x -= 1
            self.cells[self.y][self.x] = ' '
        elif c == 9:
            while True:
                self.x = (self.x + 1) % self.w
                if self.x % 8 == 0:
                    break
            if self.x == 0:
                self.y = min(self.y + 1, self.h - 1)
        elif c == 10:
            self._lf()
        elif c == 12:
            self.__init__(self.w, self.h)
        elif c == 13:
            self.ext[self.y] = 0; self.x = 0; self._lf()
        elif (32 <= c < 127) or c >= 192:
            self.cells[self.y][self.x] = chr(c)
            self.x += 1
            if self.x == self.w:
                self.ext[self.y] = 1; self.x = 0; self._lf()

    def lines(self):
        out = [''.join(r).rstrip() for r in self.cells]
        while out and not out[-1]:
            out.pop()
        return out


class Mem:
    def __init__(self, neo):
        self.m = bytearray(65536)
        self.neo = neo

    def __getitem__(self, a):
        return self.m[a]

    def __setitem__(self, a, v):
        self.m[a] = v
        if a == 0xFF00 and v:
            self.neo.command(v)


class Neo:
    def __init__(self, image, cpu='6502', w=53, h=30, swap=False, nosize=False):
        self.con = Console(w, h)
        self.mem = Mem(self)
        self.swap, self.nosize, self.w, self.h = swap, nosize, w, h
        base = 0x0800
        self.mem.m[base:base + len(image)] = image
        cls = MPU65C02 if cpu == '65c02' else MPU6502
        self.cpu = cls(memory=self.mem, pc=base)
        self.cpu.sp = 0xFF
        self.keys = []
        self.script = []
        self.idle = 0
        self.esc_countdown = None
        self.api_calls = 0
        self.max_cmd_seen = set()

    def command(self, cmd):
        m = self.mem.m
        fn = m[0xFF01]
        self.max_cmd_seen.add((cmd, fn))
        if cmd == 2 and fn in (0, 6):
            self.con.write(m[0xFF04])
        elif cmd == 2 and fn == 1:
            if not self.keys and self.script:
                item = self.script.pop(0)
                if isinstance(item, tuple):        # ('esc', pasos)
                    self.esc_countdown = item[1]
                    m[0xFF04] = 0
                    m[0xFF00] = 0
                    return
                self.keys.extend(ord(c) for c in item)
            if self.keys:
                m[0xFF04] = self.keys.pop(0); self.idle = 0
            else:
                m[0xFF04] = 0; self.idle += 1
        elif cmd == 2 and fn == 2:
            m[0xFF04] = 0xFF if self.keys else 0
        elif cmd == 2 and fn == 9:
            if self.nosize:
                m[0xFF04] = m[0xFF05] = 0
            elif self.swap:
                m[0xFF04], m[0xFF05] = 30, self.w
            else:
                m[0xFF04], m[0xFF05] = self.w, 30
        else:
            raise RuntimeError('API no emulada: cmd=%d fn=%d' % (cmd, fn))
        m[0xFF00] = 0

    def run(self, script, max_steps=3_000_000):
        """script: lista de lineas tecleadas (se anade CR) o ('esc', pasos)."""
        self.script = [s + '\r' if isinstance(s, str) else s for s in script]
        steps = 0
        cpu = self.cpu
        while steps < max_steps:
            cpu.step()
            steps += 1
            if self.esc_countdown is not None:
                self.esc_countdown -= 1
                if self.esc_countdown <= 0:
                    self.mem.m[0xFF03] |= 0x80
                    self.esc_countdown = None
            if self.idle >= 3 and not self.script and not self.keys:
                return steps, 'idle'
        return steps, 'timeout'

    def text(self):
        return self.con.lines()


def load(path='../build/neo.bin'):
    return open(path, 'rb').read()
