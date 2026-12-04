#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
m6502_to_64tass.py  --  Microsoft BASIC M6502 8K 1.1 (MACRO-10 dialect) -> 64tass

Converts the original Microsoft source (microsoft/BASIC-M6502, m6502.asm,
written for MACRO-10 + the PDP-10 "M6502" opcode universal file) into plain
64tass source.

What it does
  * resolves ALL conditional assembly (IFE/IFN/IFDEF/IFNDEF/IF1/IF2) with a
    fixed configuration (see CONFIG), so the output is a flat, single-target
    source.  Nothing is guessed: every condition is evaluated with a small
    MACRO-10 expression evaluator (strict left-to-right, <> grouping).
  * translates the 6502 pseudo-mnemonics of the M6502 universal file
    (LDAI, LDADY, JMPD, BCCA, ...), the data pseudo-ops (ADR, DT, DC, DCI,
    DCE, EXP, XWD, BLOCK, bare numbers) and the DEFINEd macros
    (LDWD, STWD, INCW, JEQ, ...).
  * handles RADIX 8/10 (the math package is written in octal), ^O ^D ^B,
    "X" character constants, Q=Q+1 token counters, ORG.
  * everything that is page zero / page one RAM is emitted inside .virtual
    so only the real image (ROMLOC upward) ends up in the binary.

Usage:  m6502_to_64tass.py m6502.asm out.asm
"""
import re
import sys

# ----------------------------------------------------------------------------
# CONFIG: the single place that says "which BASIC is this".
# REALIO=6 is a NEW target ("Neo6502") that does not exist in the original
# source: none of the original IFE REALIO-n blocks match it, so the neutral
# (generic) code is selected; the machine-specific glue is provided by the
# Neo6502 layer (see neo6502_patches.py).
# ----------------------------------------------------------------------------
CONFIG = {
    # value forced on top of the assignment found in the source
    'REALIO': 6,
    'ROMLOC': 0x0A00,      # glue at $0800 (NEOGO), BASIC image from $0A00
    'LINLEN': 53,          # Neo6502 default console width (INIT asks the OS)
    'CLMWID': 10,          # print zone width (53 columns -> 5 zones)
}
# These are not numbers: they are assembler expressions.
CONFIG_EXPR = {
    'RAMLOC': 'LASTWR',    # BASIC program storage starts right after the code
}

# symbols that clash with 64tass reserved words / need renaming
RENAME = {}

MN_PLAIN = set('''ADC AND ASL BCC BCS BEQ BIT BMI BNE BPL BRK BVC BVS CLC CLD CLI
CLV CMP CPX CPY DEC DEX DEY EOR INC INX INY JMP JSR LDA LDX LDY LSR NOP ORA
PHA PHP PLA PLP ROL ROR RTI RTS SBC SEC SED SEI STA STX STY TAX TAY TSX TXA
TXS TYA'''.split())
MN_IMM = {'LDAI': 'lda', 'LDXI': 'ldx', 'LDYI': 'ldy', 'CMPI': 'cmp',
          'CPXI': 'cpx', 'CPYI': 'cpy', 'ADCI': 'adc', 'SBCI': 'sbc',
          'ANDI': 'and', 'ORAI': 'ora', 'EORI': 'eor'}
MN_IND = {'LDADY': 'lda', 'STADY': 'sta', 'CMPDY': 'cmp', 'ADCDY': 'adc',
          'SBCDY': 'sbc', 'ANDDY': 'and', 'ORADY': 'ora', 'EORDY': 'eor'}
MN_BRA = {'BCCA': 'bcc', 'BCSA': 'bcs', 'BEQA': 'beq', 'BNEA': 'bne',
          'BMIA': 'bmi', 'BPLA': 'bpl', 'BVCA': 'bvc', 'BVSA': 'bvs'}
MN_MACRO = {'LDWD', 'LDWDI', 'LDWX', 'LDWXI', 'LDXY', 'LDXYI', 'STWD', 'STWX',
            'STXY', 'CLR', 'COM', 'PULWD', 'PSHWD', 'JEQ', 'JNE', 'INCW',
            'SYNCHK'}
MN_ACC = {'ASL', 'LSR', 'ROL', 'ROR'}

# source lines of the original that are dropped (the DT macro definition has
# a quote inside angle brackets that confuses any scanner)
DROP_LINES = {123, 124}

PRELUDE = r'''
; ---------------------------------------------------------------------------
; Macros that the original MACRO-10 source DEFINEd (m6502.asm lines 106-189)
; ---------------------------------------------------------------------------
ldwd    .macro                  ; LDWD  wd  : A,Y <- [wd],[wd+1]
        lda \1
        ldy \1+1
        .endm
ldwdi   .macro                  ; LDWDI wd  : A,Y <- #lo(wd),#hi(wd)
        lda #<(\1)
        ldy #>(\1)
        .endm
ldwx    .macro
        lda \1
        ldx \1+1
        .endm
ldwxi   .macro
        lda #<(\1)
        ldx #>(\1)
        .endm
ldxy    .macro
        ldx \1
        ldy \1+1
        .endm
ldxyi   .macro
        ldx #<(\1)
        ldy #>(\1)
        .endm
stwd    .macro
        sta \1
        sty \1+1
        .endm
stwx    .macro
        sta \1
        stx \1+1
        .endm
stxy    .macro
        stx \1
        sty \1+1
        .endm
clr     .macro
        lda #0
        sta \1
        .endm
com     .macro
        lda \1
        eor #255
        sta \1
        .endm
pulwd   .macro
        pla
        sta \1
        pla
        sta \1+1
        .endm
pshwd   .macro
        lda \1+1
        pha
        lda \1
        pha
        .endm
jeq     .macro                  ; long BEQ
        bne *+5
        jmp \1
        .endm
jne     .macro                  ; long BNE
        beq *+5
        jmp \1
        .endm
incw    .macro                  ; 16 bit increment
        inc \1
        bne +
        inc \1+1
+
        .endm
synchk  .macro
        lda #\1
        jsr SYNCHR
        .endm
'''


class ConvError(Exception):
    pass


class Unknown(Exception):
    pass


# ----------------------------------------------------------------------------
# lexer / expression machinery
# ----------------------------------------------------------------------------
TOKEN_RE = re.compile(r'''
    (?P<ws>\s+)
  | (?P<str>"[^"]*")
  | (?P<oct>\^O[0-7]+)
  | (?P<dec>\^D[0-9]+)
  | (?P<bin>\^B[01]+)
  | (?P<num>[0-9]+)
  | (?P<sym>[A-Za-z$%.][A-Za-z0-9$%.]*)
  | (?P<op>[-+*/&!<>(),#=:])
''', re.X)


def tokenize(text):
    pos = 0
    out = []
    while pos < len(text):
        m = TOKEN_RE.match(text, pos)
        if not m:
            raise ConvError('cannot tokenize %r at %d' % (text, pos))
        kind = m.lastgroup
        if kind != 'ws':
            out.append((kind, m.group()))
        pos = m.end()
    return out


class Converter:
    def __init__(self):
        self.sym = {}            # numeric symbols known at conversion time
        self.labels = set()
        self.radix = 10
        self.out = []
        self.stack = []          # open <...> blocks
        self.virtual = False
        self.cur_lineout = 0     # number of output lines produced by this line
        self.errors = []
        self.emitted_equ = set()
        self.cur_line = 0

    # ---- expression evaluation ------------------------------------------
    def num_value(self, kind, text):
        if kind == 'oct':
            return int(text[2:], 8)
        if kind == 'dec':
            return int(text[2:], 10)
        if kind == 'bin':
            return int(text[2:], 2)
        if self.radix == 8 and re.search('[89]', text):
            # MACRO-10: a digit that does not exist in the radix makes the
            # number decimal (e.g. "8*ADDPRC+230" in the octal math package)
            return int(text, 10)
        return int(text, self.radix)

    def ev(self, text):
        toks = tokenize(text)
        self._t = toks
        self._p = 0
        v = self._ev_expr()
        if self._p != len(toks):
            raise ConvError('trailing tokens in %r' % text)
        return v

    def _ev_primary(self):
        if self._p >= len(self._t):
            raise ConvError('unexpected end of expression')
        k, s = self._t[self._p]
        self._p += 1
        if k in ('oct', 'dec', 'bin', 'num'):
            return self.num_value(k, s)
        if k == 'str':
            body = s[1:-1]
            if len(body) != 1:
                raise ConvError('string in numeric expression: %s' % s)
            return ord(body)
        if k == 'sym':
            u = self.symname(s)
            if u in self.sym:
                return self.sym[u]
            raise Unknown(u)
        if k == 'op' and s == '<':
            v = self._ev_expr()
            self._expect('>')
            return v
        if k == 'op' and s == '-':
            return -self._ev_primary()
        if k == 'op' and s == '+':
            return self._ev_primary()
        raise ConvError('bad primary %r' % s)

    def _expect(self, ch):
        if self._p >= len(self._t) or self._t[self._p] != ('op', ch):
            raise ConvError('expected %r' % ch)
        self._p += 1

    PREC = {'!': 1, '&': 2, '+': 3, '-': 3, '*': 4, '/': 4}

    def _ev_expr(self, minprec=1):
        # standard precedence (* / over + - over & over !): required by the
        # source itself, e.g. TEMPST+STRSIZ*NUMTMP or FUNDSP-2*ONEFUN+256
        v = self._ev_primary()
        while self._p < len(self._t):
            k, s = self._t[self._p]
            if not (k == 'op' and s in self.PREC and self.PREC[s] >= minprec):
                break
            self._p += 1
            r = self._ev_expr(self.PREC[s] + 1)
            if s == '+':
                v = v + r
            elif s == '-':
                v = v - r
            elif s == '*':
                v = v * r
            elif s == '/':
                v = int(v / r) if r else 0
            elif s == '&':
                v = v & r
            elif s == '!':
                v = v | r
        return v

    # ---- expression -> 64tass text ----------------------------------------
    def tx(self, text):
        toks = tokenize(text)
        out = []
        for k, s in toks:
            if k in ('oct', 'dec', 'bin', 'num'):
                v = self.num_value(k, s)
                if self.radix == 8 and k == 'num' and not re.search('[89]', s):
                    out.append('$%02X' % v if v >= 8 else str(v))
                elif v >= 256:
                    out.append('$%04X' % v)
                else:
                    out.append(str(v))
            elif k == 'str':
                out.append(s)
            elif k == 'sym':
                u = s.upper()
                if u == '.':
                    out.append('*')
                else:
                    out.append(self.symname(u))
            elif k == 'op':
                out.append({'<': '(', '>': ')', '!': '|'}.get(s, s))
        return ''.join(out)

    def lint_prec(self, text):
        """warn when & or ! are mixed with arithmetic without brackets
        (64tass ranks them differently from MACRO-10)"""
        depth = 0
        seen = set()
        for k, s in tokenize(text):
            if k == 'op' and s == '<':
                depth += 1
            elif k == 'op' and s == '>':
                depth -= 1
            elif k == 'op' and s in '+-*/&!' and depth == 0:
                seen.add(s)
        if (seen & set('&!')) and (seen & set('+-*/')):
            self.errors.append('line %d: precedence-sensitive expression %r'
                               % (self.cur_line, text))

    # ---- output helpers ---------------------------------------------------
    def active(self):
        return all(b['active'] for b in self.stack)

    def emit(self, line):
        self.out.append(line)
        self.cur_lineout += 1

    @staticmethod
    def symname(u):
        """MACRO-10 keeps only the first 6 characters of a symbol
        (the source relies on it: ADR(RESTORE-1) names label RESTOR)."""
        u = u.upper()
        return RENAME.get(u, u[:6])

    def emit_label(self, name):
        if name.startswith('$'):
            return                      # "$Z::" simulator entry symbol
        name = self.symname(name)
        self.labels.add(name)
        self.emit(name)

    def ins(self, mn, operand=''):
        self.emit('\t%s\t%s' % (mn, operand) if operand else '\t%s' % mn)

    # ---- statements ---------------------------------------------------------
    LABEL_RE = re.compile(r'^\s*([A-Za-z$%.][A-Za-z0-9$%.]*)(::?)')

    def split_labels(self, text):
        labels = []
        while True:
            m = self.LABEL_RE.match(text)
            if not m:
                break
            name = m.group(1)
            # "NAME:" is a label; "NAME=" / "NAME==" is an assignment
            labels.append(name)
            text = text[m.end():]
        return labels, text.strip()

    def statement(self, text):
        """one statement, labels included; only called when active"""
        labels, rest = self.split_labels(text)
        pending = self._pending_label
        for lb in labels:
            self.emit_label(lb)
        if not rest:
            return
        self.stmt_body(rest)

    _pending_label = None

    def assign(self, name, expr):
        name = self.symname(name)
        self.lint_prec(expr)
        if name in CONFIG:
            val = CONFIG[name]
            self.sym[name] = val
            self.emit_equ(name, str(val) if val < 256 else '$%04X' % val,
                          'was: %s' % expr.strip())
            return
        if name in CONFIG_EXPR:
            self.emit_equ(name, CONFIG_EXPR[name], 'was: %s' % expr.strip())
            self.sym.pop(name, None)
            return
        try:
            val = self.ev(expr)
            self.sym[name] = val
            if name == 'Q':
                return                       # scratch counter, never emitted
            self.emit_equ(name, self.tx(expr) if self._simple(expr) else
                          str(val))
        except Unknown:
            # address expression (depends on labels): leave to the assembler
            self.sym.pop(name, None)
            self.emit_equ(name, self.tx(expr))

    @staticmethod
    def _simple(expr):
        return False

    def emit_equ(self, name, value, comment=''):
        if name in self.emitted_equ:
            self.emit('; %s redefined: %s = %s' % (name, name, value))
            return
        self.emitted_equ.add(name)
        self.emit('%s\t= %s%s' % (name, value, '\t; ' + comment if comment else ''))

    def data_bytes(self, expr):
        self.lint_prec(expr)
        self.ins('.byte', self.tx(expr))

    def dc_text(self, kind, body):
        # DT: plain.  DC/DCI: last character has bit 7 set.  DCE: plain pair.
        if kind == 'DCI':
            self.sym['Q'] = self.sym.get('Q', 0) + 1
        if kind == 'DCE':
            self.sym['Q'] = self.sym.get('Q', 0) + 2
        if kind in ('DT', 'DCE'):
            self.ins('.text', '"%s"' % body)
            return
        if len(body) == 1:
            self.ins('.byte', '"%s"|$80' % body)
        else:
            self.ins('.text', '"%s"' % body[:-1])
            self.ins('.byte', '"%s"|$80' % body[-1])

    def stmt_body(self, rest):
        rest = rest.strip()
        up = rest.upper()
        # --- assignment  NAME = expr / NAME == expr  (not inside a string)
        m = re.match(r'^([A-Za-z$%.][A-Za-z0-9$%.]*)\s*==?\s*(.*)$', rest)
        if m and not re.match(r'^[A-Z]{3,5}\s', up):
            self.assign(m.group(1), m.group(2))
            return
        # --- text pseudo ops
        m = re.match(r'^(DT|DC|DCI|DCE)\s*"(.*)"\s*$', rest, re.I)
        if m:
            self.dc_text(m.group(1).upper(), m.group(2))
            return
        # --- directives
        m = re.match(r'^([A-Za-z][A-Za-z0-9]*)\b\s*(.*)$', rest)
        mn = m.group(1).upper() if m else ''
        arg = m.group(2).strip() if m else ''
        if mn in ('PAGE', 'XLIST', 'LIST', 'SALL', 'SEARCH', 'PURGE',
                  'PRINTX', 'TITLE', 'END'):
            return
        if rest.upper() in ('.XCREF', '.CREF'):
            return
        if mn == 'SUBTTL':
            self.emit(';')
            self.emit('; ' + '=' * 70)
            self.emit('; ' + arg)
            self.emit('; ' + '=' * 70)
            return
        if mn == 'RADIX':
            self.radix = int(arg.split()[0])
            self.emit('; (source RADIX %d from here: all literals below are '
                      'converted explicitly)' % self.radix)
            return
        if mn == 'ORG':
            self.do_org(arg)
            return
        if mn == 'BLOCK':
            self.lint_prec(arg)
            n = self.tx(arg)
            if self.virtual:
                self.ins('.fill', n)
            else:
                self.ins('* =', '* + %s' % n)
            return
        if mn == 'ADR':
            a = arg
            if a.startswith('(') and a.endswith(')'):
                a = a[1:-1]
            self.lint_prec(a)
            self.ins('.word', self.tx(a))
            return
        if mn == 'EXP':
            self.data_bytes(arg)
            return
        if mn == 'XWD':
            parts = [p.strip() for p in arg.split(',')]
            if len(parts) == 2 and self.ev(parts[0]) == 0o1000:
                # raw opcode byte (used for the BIT/LDA skip tricks)
                self.ins('.byte', '$%02X' % self.ev(parts[1]))
                return
            raise ConvError('XWD form')
        if mn in ('SKIP1', 'SKIP2'):
            self.ins('.byte', '$24' if mn == 'SKIP1' else '$2C')
            self.emit_trailing = None
            return
        if mn == 'ACRLF':
            self.ins('.byte', '13,10')
            return
        if mn in MN_IMM:
            self.lint_prec(arg)
            self.ins(MN_IMM[mn], '#' + self.tx(arg))
            return
        if mn in MN_IND:
            self.ins(MN_IND[mn], '(%s),y' % self.tx(arg))
            return
        if mn == 'JMPD':
            self.ins('jmp', '(%s)' % self.tx(arg))
            return
        if mn in MN_BRA:
            self.ins(MN_BRA[mn], self.tx(arg))
            return
        if mn in MN_MACRO:
            a = arg
            if a.startswith('<') and a.endswith('>'):
                a = a[1:-1]
            self.lint_prec(a)
            self.emit('\t#%s\t%s' % (mn.lower(), self.tx(a)) if a else
                      '\t#%s' % mn.lower())
            return
        if mn in MN_PLAIN:
            self.plain(mn, arg)
            return
        # --- bare data expression (one byte)
        if re.match(r'^[-+<"^0-9(]', rest) or re.fullmatch(
                r'[A-Za-z$%.][A-Za-z0-9$%.]*', rest):
            self.data_bytes(rest)
            return
        raise ConvError('unknown statement: %r' % rest)

    def plain(self, mn, arg):
        low = mn.lower()
        arg = arg.strip().rstrip(',').strip()
        if not arg:
            self.ins(low)
            return
        if mn in MN_ACC and arg.upper() == 'A':
            self.ins(low, 'a')
            return
        m = re.match(r'^(.*?),\s*([XY])\s*$', arg, re.I)
        if m:
            self.lint_prec(m.group(1))
            self.ins(low, '%s,%s' % (self.tx(m.group(1)), m.group(2).lower()))
            return
        self.lint_prec(arg)
        self.ins(low, self.tx(arg))

    def do_org(self, arg):
        v = self.ev(arg)
        if v < 0x200:
            if not self.virtual:
                self.emit('')
                self.emit('\t.virtual\t\t\t; RAM only: no bytes in the image')
                self.virtual = True
            self.emit('\t* = $%04X' % v)
        else:
            if self.virtual:
                self.emit('\t.endv')
                self.virtual = False
            self.emit('')
            self.emit('\t* = $%04X' % v)

    # ---- bracket-structured line processing ---------------------------------
    IF_RE = re.compile(r'^(?:\s*[A-Za-z$%.][A-Za-z0-9$%.]*::?)*\s*'
                       r'(IFE|IFN|IFDEF|IFNDEF|IFDIF|IF1|IF2|REPEAT|DEFINE|IRPC)\b(.*?),\s*$',
                       re.I)

    def events(self, code):
        """split a code fragment into ('stmt',t) ('open',hdr) ('close',)"""
        ev = []
        buf = []
        depth = 0
        i = 0
        n = len(code)
        while i < n:
            c = code[i]
            if c == '"':
                j = code.find('"', i + 1)
                if j < 0:
                    j = n - 1
                buf.append(code[i:j + 1])
                i = j + 1
                continue
            if c == '<':
                cur = ''.join(buf)
                if depth == 0 and self.IF_RE.match(cur.rstrip() ) and cur.rstrip().endswith(','):
                    ev.append(('open', cur.strip()))
                    buf = []
                else:
                    depth += 1
                    buf.append(c)
                i += 1
                continue
            if c == '>':
                if depth > 0:
                    depth -= 1
                    buf.append(c)
                else:
                    cur = ''.join(buf).strip()
                    if cur:
                        ev.append(('stmt', cur))
                    buf = []
                    ev.append(('close',))
                i += 1
                continue
            buf.append(c)
            i += 1
        cur = ''.join(buf).strip()
        if cur:
            ev.append(('stmt', cur))
        return ev

    def cond_value(self, kw, expr):
        kw = kw.upper()
        if kw == 'IF1':
            return False
        if kw == 'IF2':
            return True
        expr = expr.strip()
        if kw in ('IFDEF', 'IFNDEF'):
            name = self.symname(expr)
            known = name in self.sym or name in self.labels or name in self.emitted_equ
            return known if kw == 'IFDEF' else not known
        # the one condition that depends on a label address: does BUF cross a
        # page boundary?  With BUFPAG=0 BUF lives in page zero: never.
        if 'BUF' in expr.upper() and '256' in expr and 'BUFLEN' in expr.upper():
            assert self.sym.get('BUFPAG') == 0
            return False
        v = self.ev(expr)
        return (v == 0) if kw == 'IFE' else (v != 0)

    def open_block(self, hdr):
        labels, rest = self.split_labels(hdr)
        # IF_RE guaranteed a keyword + trailing comma
        if self.active():
            for lb in labels:
                self.emit_label(lb)
        m = re.match(r'^(IFE|IFN|IFDEF|IFNDEF|IFDIF|IF1|IF2|REPEAT|DEFINE|IRPC)\b(.*?),?$',
                     rest, re.I)
        kw = m.group(1).upper()
        expr = m.group(2).strip().rstrip(',').strip()
        if kw in ('DEFINE', 'IRPC'):
            self.stack.append({'active': False, 'kind': 'skip'})
            return
        if kw == 'REPEAT':
            n = self.ev(expr) if self.active() else 0
            self.stack.append({'active': self.active_without_top(), 'kind': 'rep',
                               'n': n, 'start': len(self.out)})
            return
        if not self.active():
            self.stack.append({'active': False, 'kind': 'cond'})
            return
        self.stack.append({'active': self.cond_value(kw, expr), 'kind': 'cond'})

    def active_without_top(self):
        return self.active()

    def close_block(self):
        if not self.stack:
            raise ConvError('unbalanced >')
        b = self.stack.pop()
        if b['kind'] == 'rep' and b['active'] and b['n'] > 1:
            body = self.out[b['start']:]
            for _ in range(b['n'] - 1):
                self.out.extend(body)

    def process_line(self, lineno, raw):
        self.cur_line = lineno
        self.cur_lineout = 0
        if lineno in DROP_LINES:
            return
        m64 = re.match(r'^;;64TASS\s?(.*)$', raw)
        if m64:                      # texto 64tass literal (capa de plataforma)
            if self.virtual:
                self.emit('\t.endv')
                self.virtual = False
            self.emit(m64.group(1))
            return
        # split off the ;comment (quote aware)
        code, comment = raw, ''
        q = False
        for i, ch in enumerate(raw):
            if ch == '"':
                q = not q
            elif ch == ';' and not q:
                code, comment = raw[:i], raw[i + 1:]
                break
        code = code.rstrip()
        for e in self.events(code):
            if e[0] == 'open':
                self.open_block(e[1])
            elif e[0] == 'close':
                self.close_block()
            else:
                if not self.active():
                    continue
                try:
                    self.statement(e[1])
                except Unknown as u:
                    self.errors.append('line %d: unknown symbol %s in %r'
                                       % (lineno, u, e[1]))
                    self.emit('; !! UNCONVERTED (line %d): %s' % (lineno, e[1]))
                except ConvError as ce:
                    self.errors.append('line %d: %s' % (lineno, ce))
                    self.emit('; !! UNCONVERTED (line %d): %s' % (lineno, e[1]))
        if self.active():
            c = comment.rstrip()
            if self.cur_lineout:
                if c:
                    self.out[-1] = self.out[-1] + '\t;' + c
            else:
                if c.strip():
                    self.out.append(';' + c)
                elif not code.strip():
                    self.out.append('')

    # ---- driver ---------------------------------------------------------------
    def run(self, text):
        lines = text.split('\n')
        i = 0
        while i < len(lines):
            raw = lines[i].replace('\r', '')
            lineno = i + 1
            m = re.match(r'^\s*COMMENT\s+(\S)(.*)$', raw)
            if m:
                delim = m.group(1)
                body = [m.group(2)]
                rest = m.group(2)
                if delim in rest:
                    i += 1
                    continue
                i += 1
                while i < len(lines) and delim not in lines[i]:
                    body.append(lines[i].replace('\r', ''))
                    i += 1
                if i < len(lines):
                    body.append(lines[i].split(delim)[0])
                for b in body:
                    self.out.append('; ' + b.rstrip() if b.strip() else ';')
                i += 1
                continue
            self.process_line(lineno, raw)
            i += 1
        if self.virtual:
            self.emit('\t.endv')
        if self.stack:
            self.errors.append('unclosed blocks at EOF: %d' % len(self.stack))


def convert(src_text):
    c = Converter()
    c.run(src_text)
    return c


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    src = open(argv[1], encoding='latin-1').read()
    c = convert(src)
    header = [
        '; ' + '=' * 76,
        '; BASIC M6502 8K VER 1.1 BY MICRO-SOFT  --  converted to 64tass',
        '; Generated by tools/m6502_to_64tass.py from microsoft/BASIC-M6502 m6502.asm',
        '; (MIT licence, Copyright (c) Microsoft).  Target: REALIO=%d' % CONFIG['REALIO'],
        '; ' + '=' * 76,
    ]
    with open(argv[2], 'w') as f:
        f.write('\n'.join(header) + '\n')
        f.write(PRELUDE)
        f.write('\n'.join(c.out) + '\n')
    for e in c.errors:
        print('WARN', e, file=sys.stderr)
    print('converted: %d output lines, %d warnings' % (len(c.out), len(c.errors)))
    return 1 if any('UNCONVERTED' in l for l in c.out) else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
