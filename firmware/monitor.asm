; Minimal 6850 monitor and stack bytecode VM.
; ROM is assembled at 0000; RAM: guest A000-DFFF, VM data E000-E7FF,
; return E800-EFFF, native stack FFFE downward.
        ORG 0
reset:  DI
        LD SP,65534
        LD A,3
        OUT (128),A
        LD A,21
        OUT (128),A
ready:  LD A,82
        CALL tx
        CALL rx
        CP 82
        JP Z,run_seed
        CP 76
        JP Z,load_guest
        JP trap

; Preserve AF, wait for TDRE, then write the byte in A.
tx:     PUSH AF
txwait: IN A,(128)
        AND 2
        JP Z,txwait
        POP AF
        OUT (129),A
        RET
; Poll RDRF, read and return byte in A.
rx:     IN A,(128)
        AND 1
        JP Z,rx
        IN A,(129)
        RET
; Every byte requested from host is preceded by ENQ.
getbyte: LD A,5
        CALL tx
        JP rx

run_seed:
        LD HL,seed
        LD DE,seed_end-seed
        LD (code_base),HL
        LD (code_size),DE
        CALL vm_reset
        JP vm_loop

load_guest:
        CALL getbyte
        LD (length),A
        CALL getbyte
        LD (length+1),A
        LD HL,(length)
        LD A,H
        OR A
        JP NZ,load_nonzero_hi
        LD A,L
        OR A
        JP Z,trap
        JP load_valid
load_nonzero_hi:
        CP 32
        JP C,load_valid
        JP NZ,trap
        LD A,L
        OR A
        JP NZ,trap
load_valid:
        LD HL,32768
        LD (code_base),HL
        LD DE,(length)
        LD (code_size),DE
        LD HL,32768
        LD BC,(length)
load_loop:
        CALL getbyte
        LD (HL),A
        INC HL
        DEC BC
        LD A,B
        OR C
        JP NZ,load_loop
        CALL vm_reset
        JP vm_loop

vm_reset:
        LD HL,(code_base)
        LD DE,(code_size)
        ADD HL,DE
        LD (code_limit),HL
        LD IX,(code_base)
        LD IY,57344
        EXX
        LD DE,(code_limit)
        EXX
        XOR A
        LD (ret_sp),A
        LD (ret_sp+1),A
        ; clear all guest memory before a run
        LD HL,40960
        LD DE,40961
        LD BC,16383
        LD (HL),0
        LDIR
        RET

; Fetch through IX, an absolute code pointer bounded by code_limit.
fetch:
        EXX
        PUSH IX
        POP HL
        OR A
        SBC HL,DE
        EXX
        JP NC,trap
        LD A,(IX+0)
        INC IX
        RET
; Fetch a little endian immediate into DE.
fetch16:
        EXX
        PUSH IX
        POP HL
        INC HL
        INC HL
        OR A
        SBC HL,DE
        EXX
        JP C,fetch16_valid
        JP Z,fetch16_valid
        JP trap
fetch16_valid:
        LD E,(IX+0)
        LD D,(IX+1)
        INC IX
        INC IX
        RET
; Push A (zero extended) onto checked 16-bit operand stack.
push_a:
        LD L,A
        LD H,0
        JP push_hl
push_hl:
        LD B,H
        LD C,L
        PUSH IY
        POP HL
        LD A,H
        CP 232
        JP NC,trap
        LD (HL),C
        INC HL
        LD (HL),B
        INC IY
        INC IY
        RET
; Pop a cell into DE, trapping underflow.
pop_de:
        PUSH IY
        POP HL
        LD A,H
        CP 224
        JP C,trap
        JP NZ,pop_have
        LD A,L
        OR A
        JP Z,trap
pop_have:
        DEC IY
        DEC IY
        LD E,(IY+0)
        LD D,(IY+1)
        RET

vm_loop:
        CALL fetch
        CP 24
        JP NC,trap
        LD E,A
        ADD A,A
        ADD A,E
        LD E,A
        LD D,0
        LD HL,vm_table
        ADD HL,DE
        JP (HL)
vm_table:
        JP op_ret
        JP op_lit
        JP op_jmp
        JP op_jz
        JP op_call
        JP op_dup
        JP op_drop
        JP op_swap
        JP op_over
        JP op_add
        JP op_sub
        JP op_mul
        JP op_eq
        JP op_lt
        JP op_and
        JP op_or
        JP op_xor
        JP op_cfetch
        JP op_cstore
        JP op_fetch
        JP op_store
        JP op_get
        JP op_put
        JP trap
op_ret: CALL pop_ret
        JP C,finished
        LD HL,(code_base)
        ADD HL,DE
        PUSH HL
        POP IX
        JP vm_loop
op_lit: CALL fetch16
        EX DE,HL
        CALL push_hl
        JP vm_loop
op_jmp: CALL fetch16
        LD A,D
        LD HL,(code_size)
        OR A
        SBC HL,DE
        JP C,trap
        JP Z,trap
        LD HL,(code_base)
        ADD HL,DE
        PUSH HL
        POP IX
        JP vm_loop
op_jz:  CALL fetch16
        PUSH DE
        CALL pop_de
        LD A,D
        OR E
        POP DE
        JP Z,op_jump_de
        JP vm_loop
op_jump_de:
        LD HL,(code_size)
        OR A
        SBC HL,DE
        JP C,trap
        JP Z,trap
        LD HL,(code_base)
        ADD HL,DE
        PUSH HL
        POP IX
        JP vm_loop
op_call:
        CALL fetch16
        PUSH DE
        PUSH IX
        POP HL
        LD DE,(code_base)
        OR A
        SBC HL,DE
        EX DE,HL
        CALL push_ret
        POP DE
        JP op_jump_de
; Dup and the stack permutations operate in place on the cached pointer.
op_dup: PUSH IY
        POP HL
        LD A,H
        CP 224
        JP NZ,dup_have_item
        LD A,L
        CP 2
        JP C,trap
dup_have_item:
        LD A,H
        CP 232
        JP NC,trap
        DEC HL
        DEC HL
        LD C,(HL)
        INC HL
        LD B,(HL)
        INC HL
        LD (HL),C
        INC HL
        LD (HL),B
        INC IY
        INC IY
        JP vm_loop
op_drop: PUSH IY
        POP HL
        LD A,H
        CP 224
        JP NZ,drop_have_item
        LD A,L
        OR A
        JP Z,trap
drop_have_item:
        DEC IY
        DEC IY
        JP vm_loop
op_swap: PUSH IY
        POP HL
        LD A,H
        CP 224
        JP NZ,swap_have_two
        LD A,L
        CP 4
        JP C,trap
swap_have_two:
        DEC HL
        DEC HL
        LD E,(HL)
        INC HL
        LD D,(HL)
        DEC HL
        DEC HL
        LD B,(HL)
        DEC HL
        LD C,(HL)
        LD (HL),E
        INC HL
        LD (HL),D
        INC HL
        LD (HL),C
        INC HL
        LD (HL),B
        JP vm_loop
op_over: PUSH IY
        POP HL
        LD A,H
        CP 224
        JP NZ,over_have_two
        LD A,L
        CP 4
        JP C,trap
over_have_two:
        LD A,H
        CP 232
        JP NC,trap
        DEC HL
        DEC HL
        DEC HL
        DEC HL
        LD C,(HL)
        INC HL
        LD B,(HL)
        INC HL
        INC HL
        INC HL
        LD (HL),C
        INC HL
        LD (HL),B
        INC IY
        INC IY
        JP vm_loop
op_add: CALL pop_de
        PUSH DE
        CALL pop_de
        POP HL
        ADD HL,DE
        CALL push_hl
        JP vm_loop
op_sub: CALL pop_de
        PUSH DE
        CALL pop_de
        EX DE,HL
        POP BC
        OR A
        SBC HL,BC
        CALL push_hl
        JP vm_loop
op_mul: CALL pop_de
        PUSH DE
        CALL pop_de
        POP BC
        LD HL,0
        LD A,16
mul_step:
        SRL B
        RR C
        JP NC,mul_no_add
        ADD HL,DE
mul_no_add:
        SLA E
        RL D
        DEC A
        JP NZ,mul_step
        CALL push_hl
        JP vm_loop
op_eq:  CALL pop_de
        PUSH DE
        CALL pop_de
        POP HL
        OR A
        SBC HL,DE
        JP Z,bool_true
        JP bool_false
op_lt:  CALL pop_de
        PUSH DE
        CALL pop_de
        POP HL
        EX DE,HL
        OR A
        SBC HL,DE
        JP C,bool_true
        JP bool_false
bool_true: LD HL,1
        CALL push_hl
        JP vm_loop
bool_false: LD HL,0
        CALL push_hl
        JP vm_loop
op_and: CALL binary_and
        JP vm_loop
op_or:  CALL binary_or
        JP vm_loop
op_xor: CALL binary_xor
        JP vm_loop
binary_and: CALL pop_de
        PUSH DE
        CALL pop_de
        POP HL
        LD A,L
        AND E
        LD L,A
        LD A,H
        AND D
        LD H,A
        JP push_hl
binary_or: CALL pop_de
        PUSH DE
        CALL pop_de
        POP HL
        LD A,L
        OR E
        LD L,A
        LD A,H
        OR D
        LD H,A
        JP push_hl
binary_xor: CALL pop_de
        PUSH DE
        CALL pop_de
        POP HL
        LD A,L
        XOR E
        LD L,A
        LD A,H
        XOR D
        LD H,A
        JP push_hl
; Guest address check: cell is in DE, valid 0..3fff.
check_addr: LD A,D
        AND 192
        JP NZ,trap
        RET
op_cfetch: CALL pop_de
        CALL check_addr
        LD H,D
        LD L,E
        LD BC,40960
        ADD HL,BC
        LD A,(HL)
        CALL push_a
        JP vm_loop
op_fetch: CALL pop_de
        CALL check_addr
        LD A,E
        CP 255
        JP NZ,op_fetch_valid
        LD A,D
        CP 63
        JP Z,trap
op_fetch_valid:
        LD H,D
        LD L,E
        LD BC,40960
        ADD HL,BC
        LD E,(HL)
        INC HL
        LD D,(HL)
        EX DE,HL
        CALL push_hl
        JP vm_loop
op_cstore: CALL pop_de
        CALL check_addr
        LD H,D
        LD L,E
        LD BC,40960
        ADD HL,BC
        PUSH HL
        CALL pop_de
        POP HL
        LD (HL),E
        JP vm_loop
op_store: CALL pop_de
        CALL check_addr
        LD A,E
        CP 255
        JP NZ,op_store_valid
        LD A,D
        CP 63
        JP Z,trap
op_store_valid:
        LD H,D
        LD L,E
        LD BC,40960
        ADD HL,BC
        PUSH HL
        CALL pop_de
        POP HL
        LD (HL),E
        INC HL
        LD (HL),D
        JP vm_loop
op_get: CALL getbyte
        CALL push_a
        JP vm_loop
op_put: CALL pop_de
        LD A,2
        CALL tx
        LD A,E
        CALL tx
        JP vm_loop

; Return stack holds 16-bit PCs. Carry set when root returns.
push_ret: LD HL,(ret_sp)
        LD A,H
        CP 8
        JP NC,trap
        LD BC,59392
        ADD HL,BC
        LD (HL),E
        INC HL
        LD (HL),D
        LD HL,(ret_sp)
        INC HL
        INC HL
        LD (ret_sp),HL
        RET
pop_ret: LD HL,(ret_sp)
        LD A,H
        OR L
        JP Z,ret_root
        DEC HL
        DEC HL
        LD (ret_sp),HL
        LD BC,59392
        ADD HL,BC
        LD E,(HL)
        INC HL
        LD D,(HL)
        OR A
        RET
ret_root: SCF
        RET
finished: LD A,68
        CALL tx
        JP ready
trap:  LD A,69
        CALL tx
        LD SP,65534
        JP ready

; State variables map to physical RAM at F000 and above.
code_base EQU 61440
code_size EQU 61442
ret_sp   EQU 61444
length   EQU 61446
temp_a   EQU 61448
temp_b   EQU 61450
code_limit EQU 61452
seed:
        DEFB 0
seed_end:
