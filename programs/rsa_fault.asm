; Fault-HARDENED RSA: X = M^E mod N, same square-and-multiply as rsa.asm, plus a
; branchless loop-completion check that defeats the loop-abort glitch (fault.py).
;
; The glitch skips the loop's back-branch so the loop aborts after only the top k
; exponent bits, and the chip releases X = base^(top k bits) -- a partial power the
; attacker peels bit by bit. The fix: the loop exit (natural OR glitched) lands in
; `finish`, which checks ECNT. On a full run ECNT == 0; on an aborted run ECNT != 0.
; If ECNT != 0 the output is ZEROED instead of released, so the glitch yields no
; usable partial. The check is BRANCHLESS (no JNZ to skip): it builds a keep-mask
; from ECNT with arithmetic and ANDs it into X.

.equ N_LO, 0x00
.equ N_HI, 0x01
.equ E_LO, 0x02
.equ E_HI, 0x03
.equ M_LO, 0x04
.equ M_HI, 0x05
.equ X_LO, 0x06
.equ X_HI, 0x07
.equ A_LO, 0x08
.equ A_HI, 0x09
.equ B_LO, 0x0A
.equ B_HI, 0x0B
.equ R_LO, 0x0C
.equ R_HI, 0x0D
.equ CNT,  0x0E
.equ ECNT, 0x0F

main:
    LDI R0, 1
    LDI R3, X_LO
    ST R0, [R3]
    LDI R0, 0
    LDI R3, X_HI
    ST R0, [R3]
    LDI R0, 16
    LDI R3, ECNT
    ST R0, [R3]

eloop:                      ; X = X*X mod N
    LDI R3, X_LO
    LD R0, [R3]
    LDI R3, X_HI
    LD R1, [R3]
    LDI R3, A_LO
    ST R0, [R3]
    LDI R3, A_HI
    ST R1, [R3]
    LDI R3, B_LO
    ST R0, [R3]
    LDI R3, B_HI
    ST R1, [R3]
    CALL mulmod
    LDI R3, R_LO
    LD R0, [R3]
    LDI R3, R_HI
    LD R1, [R3]
    LDI R3, X_LO
    ST R0, [R3]
    LDI R3, X_HI
    ST R1, [R3]

    LDI R3, E_LO            ; shift E left; its top bit falls into C
    LD R0, [R3]
    LDI R3, E_HI
    LD R1, [R3]
    CLC
    SHL R0
    SHL R1
    LDI R3, E_LO
    ST R0, [R3]
    LDI R3, E_HI
    ST R1, [R3]
    JNC enext

    LDI R3, X_LO            ; bit was 1: X = X*M mod N
    LD R0, [R3]
    LDI R3, X_HI
    LD R1, [R3]
    LDI R3, A_LO
    ST R0, [R3]
    LDI R3, A_HI
    ST R1, [R3]
    LDI R3, M_LO
    LD R0, [R3]
    LDI R3, M_HI
    LD R1, [R3]
    LDI R3, B_LO
    ST R0, [R3]
    LDI R3, B_HI
    ST R1, [R3]
    CALL mulmod
    LDI R3, R_LO
    LD R0, [R3]
    LDI R3, R_HI
    LD R1, [R3]
    LDI R3, X_LO
    ST R0, [R3]
    LDI R3, X_HI
    ST R1, [R3]

enext:
    LDI R3, ECNT
    LD R0, [R3]
    LDI R1, 1
    SUB R0, R1
    ST R0, [R3]
    JNZ eloop

finish:                     ; reached on the natural exit (ECNT==0) OR a skipped branch
    LDI R3, ECNT            ; FAULT CHECK (branchless): poison X unless ECNT == 0
    LD R0, [R3]
    LDI R1, 0
    SUB R1, R0              ; C = 1  iff  ECNT != 0   (borrow when 0 - ECNT < 0)
    LDI R1, 0
    SBC R1, R1              ; R1 = 0xFF if ECNT != 0 else 0x00
    LDI R2, 0xFF
    XOR R1, R2              ; R1 = keep mask: 0xFF if ECNT == 0 else 0x00
    LDI R3, X_LO
    LD R0, [R3]
    AND R0, R1             ; X_LO &= keep   (-> 0 on a glitched early exit)
    ST R0, [R3]
    LDI R3, X_HI
    LD R0, [R3]
    AND R0, R1
    ST R0, [R3]
    HLT

; R = A*B mod N   (B is consumed). Double-and-add, reducing after each step.
mulmod:
    LDI R0, 0
    LDI R3, R_LO
    ST R0, [R3]
    LDI R3, R_HI
    ST R0, [R3]
    LDI R0, 16
    LDI R3, CNT
    ST R0, [R3]

mloop:                      ; R = 2R
    LDI R3, R_LO
    LD R0, [R3]
    LDI R3, R_HI
    LD R1, [R3]
    CLC
    SHL R0
    SHL R1
    LDI R3, R_LO
    ST R0, [R3]
    LDI R3, R_HI
    ST R1, [R3]

    LDI R3, N_LO            ; if R >= N: R -= N
    LD R2, [R3]
    SUB R0, R2
    LDI R3, N_HI
    LD R2, [R3]
    SBC R1, R2
    JC red1
    LDI R3, R_LO
    ST R0, [R3]
    LDI R3, R_HI
    ST R1, [R3]
red1:

    LDI R3, B_LO            ; next bit of B into C
    LD R0, [R3]
    LDI R3, B_HI
    LD R1, [R3]
    CLC
    SHL R0
    SHL R1
    LDI R3, B_LO
    ST R0, [R3]
    LDI R3, B_HI
    ST R1, [R3]
    JNC mnext

    LDI R3, R_LO            ; R += A
    LD R0, [R3]
    LDI R3, A_LO
    LD R2, [R3]
    ADD R0, R2
    LDI R3, R_HI
    LD R1, [R3]
    LDI R3, A_HI
    LD R2, [R3]
    ADC R1, R2
    LDI R3, R_LO
    ST R0, [R3]
    LDI R3, R_HI
    ST R1, [R3]

    LDI R3, N_LO            ; if R >= N: R -= N
    LD R2, [R3]
    SUB R0, R2
    LDI R3, N_HI
    LD R2, [R3]
    SBC R1, R2
    JC mnext
    LDI R3, R_LO
    ST R0, [R3]
    LDI R3, R_HI
    ST R1, [R3]

mnext:
    LDI R3, CNT
    LD R0, [R3]
    LDI R1, 1
    SUB R0, R1
    ST R0, [R3]
    JNZ mloop
    RET
