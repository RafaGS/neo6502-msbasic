# M6502 BASIC (Microsoft, 1978) para Olimex Neo6502
# Requiere: python3, 64tass (CPU por defecto = 6502 NMOS; no usar --mw65c02, ver LEEME)
ORIG = src/m6502.orig.asm
.PHONY: all test clean
all: build/m6502_neo.neo

src/m6502.neo.asm: $(ORIG) tools/make_neo_asm.py
	python3 tools/make_neo_asm.py $(ORIG) $@

build/neo.asm: src/m6502.neo.asm tools/m6502_to_64tass.py
	python3 tools/m6502_to_64tass.py $< $@

build/neo.bin: build/neo.asm neo6502.inc
	cp neo6502.inc build/
	cd build && 64tass --nostart -l neo.lbl -L neo.lst -o neo.bin neo.asm

build/m6502_neo.neo: build/neo.bin tools/make_neo.py
	python3 tools/make_neo.py $< $@ 0x0800 0x0800

test: build/neo.bin
	cd tests && python3 run_tests.py

clean:
	rm -f build/neo.* build/m6502_neo.neo
