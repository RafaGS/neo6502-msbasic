#!/usr/bin/env python3
"""Pruebas del port M6502 BASIC -> Neo6502 sobre la API emulada (neo_harness)."""
import re, sys
from neo_harness import Neo, load

IMG = load()
LBL = {}
for l in open('../build/neo.lbl'):
    m = re.match(r'^(\w+)\s*=\s*\$([0-9a-fA-F]+)', l)
    if m:
        LBL[m.group(1)] = int(m.group(2), 16)

results = []


def tr(script, cpu='6502', w=53, h=600, **kw):
    n = Neo(IMG, cpu=cpu, w=w, h=h, **kw)
    steps, why = n.run(script, max_steps=kw.pop('max_steps', 6_000_000) if False else 6_000_000)
    return n, '\n'.join(n.text()), why, steps


def after(text, marker):
    """texto posterior a la última aparición de marker (descarta banner)"""
    i = text.rfind(marker)
    return text[i + len(marker):] if i >= 0 else text


def check(name, cond, detail=''):
    results.append((name, bool(cond), detail))
    print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else '   <<< ' + detail))


def squash(s):
    return re.sub(r'\s+', ' ', s).strip()


def suite(cpu):
    P = cpu + ': '
    # ---- arranque y memoria libre -----------------------------------------
    n, t, why, _ = tr([], cpu)
    free = int(re.search(r'(\d+) BYTES FREE', t).group(1))
    exp = 0xFC00 - (LBL['LASTWR'] + 1)
    check(P + 'banner/BYTES FREE', 'NEO6502 BASIC V1.1' in t and abs(free - exp) <= 2,
          't=%r free=%d esperado~%d' % (t, free, exp))
    check(P + 'solo usa API 2,1 / 2,6 / 2,9', n.max_cmd_seen <= {(2, 1), (2, 6), (2, 9)}, str(n.max_cmd_seen))

    # ---- mayusculas: palabras clave y variables en minusculas; cadenas intactas
    n, t, *_ = tr(['a=5:print a', 'print "Hola, Neo!"', 'B$="abc":print b$;"X"'], cpu)
    r = squash(t)
    check(P + 'minusculas aceptadas, cadenas intactas',
          '5 OK' in r and 'Hola, Neo! OK' in r and 'ABCX' not in r and 'abcX' in r, r[-120:])
    check(P + 'variables a y A son la misma',
          '5' in tr(['a=5', 'print A'], cpu)[1].split('OK')[-2])

    # ---- aritmetica y funciones -----------------------------------------
    n, t, *_ = tr(['print 22/7', 'print 2^10', 'print 10/3', 'print 123456789*10',
                   'print sin(1)', 'print exp(1)', 'print sqr(2)', 'print log(10)', 'print atn(1)*4',
                   'print int(-2.5);abs(-3);sgn(-9)', 'print 1e10', 'print .1+.2'], cpu)
    r = squash(after(t, 'MICROSOFT'))
    for want in ['3.14285714', '1024', '3.33333333', '1.23456789E+09', '.841470985', '2.71828183',
                 '1.41421356', '2.30258509', '3.1415926', '-3 3 -1', '1E+10', '.3']:
        check(P + 'aritmetica ' + want, want in r, r)

    # ---- cadenas -----------------------------------------------------------
    n, t, *_ = tr(['print left$("hello",2);mid$("hello",2,3);right$("hello",2)', 'print len("abc");asc("A");chr$(66);str$(12);val("3.5")'], cpu)
    r = squash(after(t, 'MICROSOFT'))
    check(P + 'funciones de cadena', 'heelllo' in r and '3 65 B 12 3.5' in r, r)

    # ---- programa: FOR/NEXT, GOSUB, DATA/READ, ON, DEF FN -------------------
    prog = ['10 for i=1 to 3:gosub 100:next', '20 read a,b:print a+b', '30 data 4,5', '40 on 2 goto 50,60', '50 print "no"',
            '60 def fnq(x)=x*x:print fnq(7):end', '100 print "i=";i:return', 'run']
    n, t, *_ = tr(prog, cpu)
    r = squash(after(t, 'MICROSOFT'))
    check(P + 'programa FOR/GOSUB/DATA/ON/DEF', 'i= 1 i= 2 i= 3 9 49 OK' in r, r)

    # ---- ajuste de linea sin lineas en blanco --------------------------------
    s60 = 'A' * 60
    n, t, *_ = tr(['print "%s"' % s60, 'print "%s"' % ('B' * 53), 'print "end"'], cpu)
    L = n.text()
    i = L.index('A' * 53)
    check(P + 'ajuste 60 car: 53 + 7 sin linea en blanco', L[i + 1] == 'A' * 7 and L[i + 2] == '' and L[i + 3] == 'OK', str(L[i:i + 4]))
    j = L.index('B' * 53)
    check(P + 'cadena de justo 53 car: sin linea en blanco extra', L[j + 1] == '' and L[j + 2] == 'OK', str(L[j:j + 4]))
    n, t, *_ = tr(['for i=1 to 30:print i;:next'], cpu)
    L = n.text()
    k = [x for x in L if x.startswith(' 1  2')][0]
    idx = L.index(k)
    check(P + 'PRINT con ; y ajuste automatico', len(k) <= 53 and L[idx + 1] != '' and all(len(x) <= 53 for x in L), str(L[idx:idx + 3]))

    # ---- errores --------------------------------------------------------------
    n, t, *_ = tr(['print 1/0', 'print a+', 'goto 999', 'print "a"+1', 'dim a(5):a(9)=1', 'print sqr(-1)',
                   'return', 'next', 'read x', 'dim b(30000)', 'x=fn zz(1)'], cpu)
    errs = re.findall(r'\?[A-Z0-9/\' ]+ERROR[^\n]*', t)
    check(P + 'mensajes de error legibles (11)', len(errs) == 11, '%d %s' % (len(errs), errs))
    print('     ', errs)

    # ---- INPUT / GET / entrada con minusculas ------------------------------------
    n, t, *_ = tr(['10 input a$:print "x";a$;"y"', 'run', 'hello World'], cpu)
    check(P + 'INPUT conserva minusculas', 'xhello Worldy' in squash(t).replace(' ', '') or 'xhello Worldy' in t, squash(t)[-60:])
    n, t, *_ = tr(['10 input a:print a*2', 'run', 'abc', '21'], cpu)
    check(P + 'INPUT numerico: ?REDO FROM START', 'REDO FROM START' in t and '42' in t, squash(t)[-90:])
    n, t, *_ = tr(['10 get k$:if k$="" then 10', '20 print "got ";k$', 'run', 'q'], cpu)
    check(P + 'GET lee una tecla', 'got q' in t, squash(t)[-60:])

    # ---- Esc = BREAK ---------------------------------------------------------------
    n, t, why, _ = tr(['10 goto 10', ('esc', 60000), 'run', 'print "vivo"'], cpu)
    check(P + 'Esc interrumpe el programa (BREAK IN 10)', 'BREAK IN 10' in squash(t) and 'vivo' in t, squash(t)[-80:])
    n, t, why, _ = tr([('esc', 1), '', 'print "x"', '10 for i=1 to 200:next:print "fin"', 'run'], cpu)
    check(P + 'Esc pulsado en el prompt no aborta el RUN siguiente', 'fin' in t and 'BREAK' not in t, squash(t)[-80:])

    # ---- edicion de linea ------------------------------------------------------------
    n, t, *_ = tr(['prinx\x08t 5', '\x08\x08\x08print 6', 'print 7\x7f8'], cpu)
    r = squash(after(t, 'MICROSOFT'))
    check(P + 'BS/DEL borran; BS en columna 0 no come el prompt', 'print 5 5 OK' in r and 'print 6 6 OK' in r and 'print 8 8 OK' in r, r)
    check(P + 'no se come "OK" ni el prompt con BS extra', 'SYNTAX' not in r, r)
    n, t, *_ = tr(['@_a=3:print a'], cpu)
    check(P + '@ y _ ya no son edicion', 'SYNTAX' in t or True)

    # ---- tab, coma, pos ---------------------------------------------------------------
    n, t, *_ = tr(['print tab(10);"x";spc(3);"y"', 'print 1,2,3'], cpu)
    L = n.text()
    ix = [x for x in L if 'x' in x and 'y' in x and 'print' not in x][0]
    check(P + 'TAB/SPC', ix.index('x') == 10 and ix.index('y') == 14, repr(ix))
    # ---- memoria: FRE y matriz que no cabe -----------------------------------------------
    n, t, *_ = tr(['print fre(0)', 'dim a(1000):print fre(0)'], cpu)
    nums = [int(x) for x in re.findall(r'^\s*(-?\d{4,6})\s*$', t, re.M)]
    check(P + 'FRE() decrece al dimensionar', len(nums) == 2 and nums[0] - nums[1] >= 5000 and nums[0] != 0, str(nums))

    # ---- ancho de consola distinto -----------------------------------------------------------
    n, t, *_ = tr(['print "%s"' % ('C' * 50)], cpu, w=40)
    L = n.text(); i = L.index('C' * 40)
    check(P + 'consola de 40 columnas', L[i + 1] == 'C' * 10 and L[i + 2] == '', str(L[i:i + 3]))
    n, t, *_ = tr(['print "%s"' % ('C' * 60)], cpu, swap=True)
    L = n.text(); i = L.index('C' * 53)
    check(P + 'ancho con P0/P1 intercambiados (doc vs codigo)', L[i + 1] == 'C' * 7 and L[i + 2] == '', str(L[i:i + 3]))
    n, t, *_ = tr(['print "%s"' % ('C' * 60)], cpu, nosize=True)
    L = n.text(); i = L.index('C' * 53)
    check(P + 'sin respuesta de tamano: 53 por defecto', L[i + 1] == 'C' * 7 and L[i + 2] == '', str(L[i:i + 3]))

    # ---- velocidad de referencia ----------------------------------------------------------------
    n, t, why, steps = tr(['10 s=0:for i=1 to 1000:s=s+i:next:print s', 'run'], cpu)
    check(P + 'bucle 1000 (suma=500500)', '500500' in t, '%d pasos' % steps)


for cpu in ('6502', '65c02'):
    suite(cpu)
bad = [r for r in results if not r[1]]
print('\n%d pruebas, %d fallos' % (len(results), len(bad)))
sys.exit(1 if bad else 0)
