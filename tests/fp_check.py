import math, re
from neo_harness import Neo, load
img = load()
fns = {'SIN': math.sin, 'COS': math.cos, 'TAN': math.tan, 'ATN': math.atan,
       'EXP': math.exp, 'LOG': math.log, 'SQR': math.sqrt}
args = [0.1, 0.5, 1, 1.5, 2, 3, 7.25, 10, 0.01, 0.9, 50]
worst = {}
bad = 0
for f, py in fns.items():
    prog = ['%d print "%s";%s(%r)' % (10 + i, i, f, a) for i, a in enumerate(args)] + ['run']
    n = Neo(img, h=600); n.run(prog, max_steps=8_000_000)
    t = '\n'.join(n.text())
    for i, a in enumerate(args):
        if f in ('LOG', 'SQR') and a <= 0: continue
        m = re.search(r'^%d\s*(-?[\d.]+(?:E[+-]\d+)?)\s*$' % i, t, re.M)
        if not m: print('sin salida', f, a); bad += 1; continue
        got, want = float(m.group(1)), py(a)
        err = abs(got - want) / max(abs(want), 1e-30)
        worst[f] = max(worst.get(f, 0), err)
        if err > 3e-7: print('MAL', f, a, got, want, err); bad += 1
print({k: '%.1e' % v for k, v in worst.items()}, 'fallos:', bad)
