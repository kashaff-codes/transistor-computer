; LAYERED-DEFENSE RSA: the constant-time Montgomery ladder (rsa_ct.asm, resists
; COUNTING multiplies) PLUS the branchless loop-completion check (resists the loop-abort
; GLITCH, fault.py). What each part stops:
;   * hump counting   -> every key runs the same 32 mulmods (ladder). The swap
;                        still leaks: see template_attack.py
;   * fault injection -> an aborted loop lands in `finish` with ECNT != 0 and the
;                        output is zeroed, so no partial power leaks.
; Neither defense alone is enough, and template attacks on power are still open.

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
.equ T0L,  0x10
.equ T0H,  0x11
.equ T1L,  0x12
.equ T1H,  0x13
.equ MASK, 0x14
.equ TMPL, 0x15
.equ TMPH, 0x16

main:
    LDI R0, 1               ; R0 = 1
    LDI R3, T0L
    ST R0, [R3]
    LDI R0, 0
    LDI R3, T0H
    ST R0, [R3]
    LDI R3, M_LO            ; R1 = M
    LD R0, [R3]
    LDI R3, T1L
    ST R0, [R3]
    LDI R3, M_HI
    LD R0, [R3]
    LDI R3, T1H
    ST R0, [R3]
    LDI R0, 16
    LDI R3, ECNT
    ST R0, [R3]

loop:
    LDI R3, E_LO            ; mask = next exponent bit (MSB first) -> 0x00 or 0xFF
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
    LDI R0, 0               ; mask = 0 - carry  => 0x00 if bit 0, 0xFF if bit 1
    LDI R1, 0
    SBC R0, R1
    LDI R3, MASK
    ST R0, [R3]

    CALL cswap              ; swap R0,R1 if bit set
    ; cross = R0 * R1 mod N  (uses old R0,R1) -> stashed, becomes new R1
    LDI R3, T0L
    LD R0, [R3]
    LDI R3, A_LO
    ST R0, [R3]
    LDI R3, T0H
    LD R0, [R3]
    LDI R3, A_HI
    ST R0, [R3]
    LDI R3, T1L
    LD R0, [R3]
    LDI R3, B_LO
    ST R0, [R3]
    LDI R3, T1H
    LD R0, [R3]
    LDI R3, B_HI
    ST R0, [R3]
    CALL mulmod
    LDI R3, R_LO            ; stash product in TMP (don't clobber T1 yet)
    LD R0, [R3]
    LDI R3, TMPL
    ST R0, [R3]
    LDI R3, R_HI
    LD R0, [R3]
    LDI R3, TMPH
    ST R0, [R3]

    ; R0 = R0 * R0 mod N  (square the active register)
    LDI R3, T0L
    LD R0, [R3]
    LDI R3, A_LO
    ST R0, [R3]
    LDI R3, B_LO
    ST R0, [R3]
    LDI R3, T0H
    LD R0, [R3]
    LDI R3, A_HI
    ST R0, [R3]
    LDI R3, B_HI
    ST R0, [R3]
    CALL mulmod
    LDI R3, R_LO
    LD R0, [R3]
    LDI R3, T0L
    ST R0, [R3]
    LDI R3, R_HI
    LD R0, [R3]
    LDI R3, T0H
    ST R0, [R3]
    LDI R3, TMPL           ; the cross product becomes new R1
    LD R0, [R3]
    LDI R3, T1L
    ST R0, [R3]
    LDI R3, TMPH
    LD R0, [R3]
    LDI R3, T1H
    ST R0, [R3]

    CALL cswap             ; swap back

    LDI R3, ECNT
    LD R0, [R3]
    LDI R1, 1
    SUB R0, R1
    ST R0, [R3]
    JNZ loop

    LDI R3, T0L            ; X = R0
    LD R0, [R3]
    LDI R3, X_LO
    ST R0, [R3]
    LDI R3, T0H
    LD R0, [R3]
    LDI R3, X_HI
    ST R0, [R3]

finish:                    ; FAULT CHECK (branchless): poison X unless ECNT == 0
    LDI R3, ECNT
    LD R0, [R3]
    LDI R1, 0
    SUB R1, R0             ; C = 1  iff  ECNT != 0
    LDI R1, 0
    SBC R1, R1             ; R1 = 0xFF if ECNT != 0 else 0x00
    LDI R2, 0xFF
    XOR R1, R2            ; R1 = keep mask: 0xFF if ECNT == 0 else 0x00
    LDI R3, X_LO
    LD R0, [R3]
    AND R0, R1
    ST R0, [R3]
    LDI R3, X_HI
    LD R0, [R3]
    AND R0, R1
    ST R0, [R3]
    HLT

; branchless conditional swap of (T0,T1) under MASK (0x00 or 0xFF), per byte:
;   t = (T0 ^ T1) & mask ; T0 ^= t ; T1 ^= t
cswap:
    LDI R3, MASK
    LD R2, [R3]
    LDI R3, T0L           ; low byte
    LD R0, [R3]
    LDI R3, T1L
    LD R1, [R3]
    XOR R0, R1            ; R0 = T0L ^ T1L
    AND R0, R2            ; & mask
    LDI R3, T0L
    LD R1, [R3]
    XOR R1, R0
    ST R1, [R3]
    LDI R3, T1L
    LD R1, [R3]
    XOR R1, R0
    ST R1, [R3]
    LDI R3, T0H           ; high byte
    LD R0, [R3]
    LDI R3, T1H
    LD R1, [R3]
    XOR R0, R1
    AND R0, R2
    LDI R3, T0H
    LD R1, [R3]
    XOR R1, R0
    ST R1, [R3]
    LDI R3, T1H
    LD R1, [R3]
    XOR R1, R0
    ST R1, [R3]
    RET

; R = A*B mod N   (B consumed). Same double-and-add as rsa.asm.
mulmod:
    LDI R0, 0
    LDI R3, R_LO
    ST R0, [R3]
    LDI R3, R_HI
    ST R0, [R3]
    LDI R0, 16
    LDI R3, CNT
    ST R0, [R3]
mloop:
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
    LDI R3, N_LO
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
    LDI R3, B_LO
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
    LDI R3, R_LO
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
    LDI R3, N_LO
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
