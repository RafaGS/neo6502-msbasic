; ============================================================================
; neo6502.inc -- capa de pegamento Olimex Neo6502 para M6502 BASIC (REALIO=6)
; Se ensambla con 64tass; instrucciones NMOS 6502 solamente (funciona en 65C02).
; Se incluye desde el volcado del fuente de Microsoft con la directiva
; ";;64TASS" justo antes de "ORG ROMLOC". Orígenes en el firmware (clon ref-neo):
;   API en $FF00..$FF0B          (kernel/kernel.asm: DCommand/DFunction/DStatus)
;   Grupo 2 fn 1  leer tecla     (group2_console.inc; 0 = sin tecla)
;   Grupo 2 fn 6  escribir car.  (group2_console.inc)
;   Grupo 2 fn 9  tamaño consola (group2_console.inc)
;   Esc => bit 7 de $FF03        (keyboard.cpp:52)
;   CONWrite: CR=col 0 + LF; salto de línea inmediato al llenar xCSize;
;             BS al inicio de línea extendida vuelve a la anterior (console.cpp)
; ============================================================================
API_CMD  = $FF00
API_FUNC = $FF01
API_STAT = $FF03
API_P0   = $FF04
API_P1   = $FF05

	* = $0800

; punto de entrada: tanto para "neo fichero@800 cold" como para la cabecera .neo
NEOGO:	cld
	jmp	INIT

; ---- espera a que el firmware esté libre ------------------------------------
; (usa A; los llamadores lo guardan si hace falta)
NEOIDLE:
-	lda	API_CMD
	bne	-
	rts

; ---- escribe A en la consola sin contabilidad. Preserva A, X, Y ---------------
NEOPUT:	pha
	jsr	NEOIDLE
	pla
	pha
	sta	API_P0
	lda	#6
	sta	API_FUNC
	lda	#2
	sta	API_CMD
	pla
	rts

; ---- lee una tecla sin bloquear. A = tecla o 0. Preserva X, Y ---------------
NEOKEY:	jsr	NEOIDLE
	lda	#1
	sta	API_FUNC
	lda	#2
	sta	API_CMD
	jsr	NEOIDLE
	lda	API_P0
	rts

; ---- OUTCH: salida de BASIC. Preserva A, X, Y -------------------------------
OUTCH:	pha
	cmp	#13
	beq	_cr
	cmp	#10
	beq	_lf
	cmp	#8
	beq	_bs
	jsr	NEOPUT			; (preserva A)
	cmp	#32
	bcc	_clr			; otros controles: sin columna
	cmp	#127
	bcc	_adv
	cmp	#192
	bcc	_clr			; 127..191 no se dibujan (128..159 = colores)
_adv:	lda	#0
	sta	NWRAP
	inc	NCOL
	lda	NCOL
	cmp	NWID
	bcc	_clr
	lda	#0			; la consola ya ha saltado de línea
	sta	NCOL
	lda	#1
	sta	NWRAP
_clr:	lda	#0
	sta	NSKIP
_done:	pla
	rts
_cr:	lda	NWRAP			; si la consola ya saltó, el CR sobra
	bne	_cr2
	lda	#13
	jsr	NEOPUT
_cr2:	lda	#0
	sta	NCOL
	sta	NWRAP
	lda	#1
	sta	NSKIP			; el LF que sigue a este CR se traga
	jmp	_done
_lf:	lda	NSKIP
	bne	_lf2
	lda	#10			; LF suelto: baja una línea
	jsr	NEOPUT
	jmp	_done
_lf2:	lda	#0
	sta	NSKIP
	jmp	_done
_bs:	lda	#0
	sta	NSKIP
	lda	NCOL
	bne	_bs1
	lda	NWRAP
	beq	_bsx			; inicio de línea real: nada que borrar
	lda	NWID			; volvemos al final de la línea anterior
	sta	NCOL
	lda	#0
	sta	NWRAP
_bs1:	dec	NCOL
	lda	#8
	jsr	NEOPUT
_bsx:	jmp	_done

; ---- NEOCHR: tecla bloqueante con cursor; el eco lo hace INLIN --------------
NEOCHR:	lda	#24			; Ctrl-X = invertir carácter bajo el cursor
	jsr	NEOPUT
_w:	jsr	NEOKEY
	beq	_w
	pha
	lda	#24
	jsr	NEOPUT
	lda	#0
	sta	API_STAT		; Esc pulsado en el prompt no debe parar el RUN
	pla
	rts

; ---- CZGETL: GET (no bloqueante, A=0 si no hay tecla) -----------------------
CZGETL:	jmp	NEOKEY

; ---- NEOBRK: A=3 si hay Esc pendiente (y lo limpia), si no A=0 --------------
NEOBRK:	lda	API_STAT
	bpl	_no
	lda	#0
	sta	API_STAT
	lda	#3
	rts
_no:	lda	#0
	rts

; ---- NEOUP: A a mayúsculas si es a..z; deja N/Z según A ---------------------
NEOUP:	cmp	#'a'
	bcc	_nu
	cmp	#'z'+1
	bcs	_nu
	and	#$DF
_nu:	ora	#0
	rts

; ---- NEOSET: estado inicial de la capa (tras TXS en INIT) -------------------
; Grupo 2 fn 9: la documentación dice P0=alto,P1=ancho pero console.cpp escribe
; P0=ancho,P1=alto; una consola de texto es siempre más ancha que alta => max().
NEOSET:	lda	#0
	sta	NCOL
	sta	NWRAP
	sta	NSKIP
	sta	API_STAT
	jsr	NEOIDLE
	lda	#9
	sta	API_FUNC
	lda	#2
	sta	API_CMD
	jsr	NEOIDLE
	lda	API_P0
	cmp	API_P1
	bcs	_m
	lda	API_P1
_m:	cmp	#16
	bcs	_ok
	lda	#53			; sin respuesta válida: modo por defecto 53x30
_ok:	sta	NWID
	rts

; ---- NEOWID: ancho de línea para INIT: A=ancho, C=1 -------------------------
NEOWID:	lda	NWID
	sec
	rts

NCOL:	.byte	0			; columna de consola (según OUTCH)
NWRAP:	.byte	0			; 1 = la consola acaba de saltar de línea sola
NSKIP:	.byte	0			; 1 = el último carácter fue CR (tragar LF)
NWID:	.byte	53			; ancho de consola
MEMTOP  = $FC00

.cerror * > $0A00, "neo6502.inc invade la imagen de BASIC (ROMLOC=$0A00)"
