; ==== percentage, charger and recording ====

pct_get:                    ; every other reader gets the percentage of this second
    ldr r0, =PCT
    ldrb r0, [r0]
    bx lr

; ---- once a second inside the stock battery routine, instead of its own
;      percentage. r4 = millivolts -> r0 = percent.
;      r7 = R, r6 = seconds on power (0 = without), r5 = percent
pct_tick:
    push {r4, r5, r6, r7, lr}
    ldr r7, =R
    ldr r0, [r7, #F]        ; smoothed voltage x 32
    cmp r0, #0
    bne pt_1
    lsl r0, r4, #5
    b pt_2
pt_1:
    lsr r1, r0, #5
    sub r0, r0, r1
    add r0, r0, r4
pt_2:
    str r0, [r7, #F]
    ldr r1, =PORTD          ; cable or dock
    ldrb r0, [r1]
    mov r3, #2
    and r0, r3
    ldr r1, =PORTB
    ldrb r1, [r1]
    mov r3, #0x80
    and r1, r3
    orr r0, r1
    cmp r0, #0
    beq pt_away
    mov r0, #0
    strb r0, [r7, #offs]
    ldrb r0, [r7, #ons]
    cmp r0, #250
    bcs pt_power
    add r0, #1
    strb r0, [r7, #ons]
    b pt_power
; the dock line drops out for a moment now and then: gone means three seconds
pt_away:
    ldrb r0, [r7, #offs]
    cmp r0, #250
    bcs pt_3
    add r0, #1
    strb r0, [r7, #offs]
pt_3:
    cmp r0, #3
    bcc pt_power
    mov r1, #0
    strb r1, [r7, #ons]
    ldrb r0, [r7, #full]
    strb r1, [r7, #full]
    cmp r0, #0
    beq pt_power
    ldrb r0, [r7, #state]
    cmp r0, #1
    bne pt_power
    bl start_d              ; taken off the charger completely full: the recording begins
pt_power:
    bl recorder
    ldrb r6, [r7, #ons]
    ldrb r0, [r7, #learned]
    cmp r0, #0
    bne pt_curve
    ldr r0, =3428           ; no curve yet: the original calculation
    mov r5, #1
    cmp r4, r0
    bls pt_out
    sub r0, r4, r0
    sub r0, #1
    mov r1, #100
    mul r0, r1
    ldr r1, =671
    bl stock_div
    cmp r0, #0
    beq pt_4
    mov r5, r0
    cmp r5, #100
    bls pt_4
    mov r5, #100
pt_4:
    cmp r6, #0
    beq pt_5
    ldrb r0, [r7, #full]
    cmp r0, #0
    beq pt_5
    mov r5, #100
pt_5:
    ldr r2, =SHOWN
    ldrb r0, [r2]
    cmp r0, #0
    beq pt_set
    mov r1, #0
    cmp r5, r0
    beq pt_keep
    ldrb r1, [r7, #slew]
    add r1, #1
    cmp r1, #10
    bls pt_keep
    mov r1, #0
    strb r1, [r7, #slew]
    cmp r6, #0
    beq pt_down
    cmp r5, r0              ; on power only up, without only down
    bcs pt_set
    b pt_keep
pt_down:
    cmp r5, r0
    bls pt_set
pt_keep:
    strb r1, [r7, #slew]
    mov r5, r0
pt_set:
    cmp r5, #100            ; on power 100 only when the charger itself says it has finished
    bne pt_store
    cmp r6, #0
    beq pt_store
    ldrb r0, [r7, #full]
    cmp r0, #0
    bne pt_store
    mov r5, #99
pt_store:
    ldr r2, =SHOWN
    strb r5, [r2]
pt_out:
    bl remind
    mov r0, r5
    pop {r4, r5, r6, r7, pc}
    .pool

pt_curve:                   ; with our own curve: one percent at a time, never a jump
    ldr r2, =SHOWN
    ldrb r5, [r2]
    cmp r5, #0
    beq pc_first
    mov r2, #30
    cmp r6, #0
    beq pc_7
    ldrb r0, [r7, #full]
    cmp r0, #0
    beq pc_7
    mov r2, #3
pc_7:
    ldrb r1, [r7, #slew]
    add r1, #1
    strb r1, [r7, #slew]
    cmp r1, r2
    bcc pt_set
    mov r1, #0
    strb r1, [r7, #slew]
    bl estimate
    cmp r6, #0
    beq pc_off
    cmp r0, r5
    bls pt_set
    add r5, #1
    b pt_set
pc_off:
    cmp r0, r5
    bcs pt_set
    sub r5, #1
    b pt_set
; just switched on: the percentage it was switched off with, as far as the voltage agrees
pc_first:
    bl estimate
    mov r5, r0
    ldrb r1, [r7, #saved]
    cmp r1, #0
    beq pt_set
    mov r2, r5              ; r2..r3 = what the voltage allows
    mov r3, r5
    cmp r6, #0
    bne pc_on
    add r3, #12
    cmp r2, #13
    bcs pc_8
    mov r2, #13
pc_8:
    sub r2, #12
    b pc_9
pc_on:
    add r3, #30             ; the voltage has only begun to rise
pc_9:
    mov r5, r1
    cmp r5, r2
    bcs pc_10
    mov r5, r2
pc_10:
    cmp r5, r3
    bls pt_set
    mov r5, r3
    cmp r5, #100
    bls pt_set
    mov r5, #100
    b pt_set
    .pool

estimate:                   ; r6 = on power, r7 = R -> r0 = percent 1..100 from the recorded curve
    push {lr}
    ldr r0, =CURVE
    add r0, #4
    cmp r6, #0
    beq es_1
    ldrb r1, [r7, #full]
    cmp r1, #0
    bne es_full
    add r0, #42
es_1:
    bl look
    cmp r0, #0
    bne es_2
    mov r0, #1
es_2:
    pop {pc}
es_full:
    mov r0, #100
    pop {pc}

; r0 = a table of 21 voltages (each x 8, for 0, 5, 10 .. 100 %), r7 = R -> r0 = percent
look:
    push {r4, r5, r6, lr}
    sub sp, #0x2C
    add r1, sp, #0
    mov r2, #42
    bl stock_read
    ldr r4, [r7, #F]
    lsr r4, r4, #2
    mov r5, #0
    add r6, sp, #0
lo_1:
    ldrh r0, [r6, #2]
    cmp r4, r0
    bcc lo_2
    add r6, #2
    add r5, #5
    cmp r5, #100
    bne lo_1
    mov r0, r5
    b lo_end
lo_2:                       ; between two of them
    ldrh r2, [r6, #0]
    mov r3, r0
    mov r0, r5
    cmp r4, r2
    bls lo_end
    sub r0, r4, r2
    sub r1, r3, r2
    mov r3, #5
    mul r0, r3
    bl stock_div
    add r0, r0, r5
lo_end:
    add sp, #0x2C
    pop {r4, r5, r6, pc}
    .pool

; ---- reminder at the chosen percentage. r5 = percent, r6 = seconds on power, r7 = R
remind:
    push {lr}
    ldr r3, =B
    mov r0, #0
    cmp r6, #5
    bcc rm_none
    ldrb r1, [r3, #rem]
    cmp r1, #100            ; 100 = no reminder at all
    bcs rm_none
    cmp r5, r1
    bcc rm_none
    ldrb r1, [r3, #page]
    cmp r1, #0
    bne rm_out
    ldrb r1, [r3, #told]
    cmp r1, #0
    beq rm_fire
    ldr r1, =DOCKED         ; in the dock only once
    ldrb r1, [r1]
    cmp r1, #0
    bne rm_out
    ldrh r1, [r7, #again]
    sub r1, #1
    strh r1, [r7, #again]
    cmp r1, #0
    bne rm_out
rm_fire:
    strb r0, [r3, #pwait]
    mov r0, #3
    strb r0, [r3, #puls]
    mov r0, #T_ALERT
    strb r0, [r3, #alert]
    mov r0, #150
    lsl r0, r0, #1          ; T_AGAIN
    strh r0, [r7, #again]
    mov r0, #1
rm_none:
    strb r0, [r3, #told]
rm_out:
    pop {pc}

; ---- instead of the stock "is it full?": only the charger's own line counts,
;      eleven seconds without a break. r0 = millivolts -> r0 = 1 full
done_hook:
    push {r4, lr}
    ldr r3, =R
    ldrb r1, [r3, #full]
    cmp r1, #0
    bne dh_yes
    ldr r2, =PORTD
    ldrb r2, [r2]
    lsl r1, r2, #29
    bpl dh_no               ; still charging
    lsl r1, r2, #30
    bmi dh_1
    ldr r1, =PORTB
    ldrb r1, [r1]
    lsl r1, r1, #24
    bpl dh_no               ; not on power
dh_1:
    ldr r1, =4050
    cmp r0, r1
    bcc dh_no
    ldr r1, =FULLCNT
    ldrh r2, [r1]
    add r2, #1
    strh r2, [r1]
    cmp r2, #11
    bcc dh_out
    mov r1, #1
    strb r1, [r3, #full]
dh_yes:
    ldr r1, =FULLFLAG
    mov r0, #1
    strb r0, [r1]
    pop {r4, pc}
dh_no:
    ldr r1, =FULLCNT
    mov r2, #0
    strh r2, [r1]
dh_out:
    mov r0, #0
    pop {r4, pc}

; ---- around the stock charge state: the light of the dock goes out at the chosen percentage
charge_hook:
    push {r4, lr}
    bl stock_charge
    mov r4, r0
    ldr r1, =DOCKED
    ldrb r1, [r1]
    cmp r1, #0
    beq ch_end
    ldr r1, =B
    ldrb r0, [r1, #rem]
    cmp r0, #100
    bcs ch_end
    ldr r1, =PCT
    ldrb r1, [r1]
    cmp r1, r0
    bcc ch_end
    mov r0, #1
    bl stock_dockoff
ch_end:
    mov r0, r4
    pop {r4, pc}
    .pool

; ---- the recording. Each page: mark, end word, void word, then one average
;      voltage (16 bit) after the other from 0x10 on.
;      state 0 curve ready, 1 waiting for "charged completely", 2 recording without
;      power (one value in 2 minutes),
;      3 waiting for empty, 4 empty: waiting for the charger, 5 recording on the
;      charger (one value a minute)
; r4 = millivolts, r7 = R
recorder:
    push {r5, r6, lr}
    ldrb r5, [r7, #state]
    cmp r5, #0
    beq rc_end
    ldrb r6, [r7, #ons]
    cmp r6, #0
    bne rc_on
    ldr r0, [r7, #F]
    ldr r1, =LOWF           ; nearly empty: the last minutes before it switches itself off
    cmp r0, r1
    bhi rc_a
    mov r0, #1
    strb r0, [r7, #lowb]
rc_a:
    cmp r5, #2
    beq rc_use
    cmp r5, #5
    bne rc_end
    ldrb r0, [r7, #offs]
    cmp r0, #120            ; charging was interrupted for two minutes: this half has to be repeated
    bcc rc_end
rc_void_c:
    ldr r0, =CPAGE
    bl put_void
    mov r0, #3
    b rc_state
rc_use:
    ldrb r0, [r7, #skip]
    cmp r0, #0
    beq rc_u1
    sub r0, #1
    strb r0, [r7, #skip]
    b rc_end
rc_u1:
    ldr r0, =DPAGE
    mov r1, #120
    bl put
    ldr r1, =2040
    cmp r0, r1
    bcs rc_void_d
    b rc_end
rc_on:
    mov r0, #30
    strb r0, [r7, #skip]
    cmp r5, #5
    beq rc_charge
    cmp r6, #5
    bcc rc_end
    cmp r5, #4
    beq rc_plug
    ldrb r0, [r7, #lowb]
    cmp r0, #0
    beq rc_b
    bl empty
    b rc_end
rc_b:
    cmp r5, #2
    bne rc_end
    cmp r6, #120            ; charged before it was empty: start again at the next full charge
    bcc rc_end
rc_void_d:
    ldr r0, =DPAGE
    bl put_void
    mov r0, #1
    b rc_state
rc_plug:
    ldr r0, =CPAGE
    ldr r1, =MARKC
    bl put_word
    bl clear
    mov r0, #5
    b rc_state
rc_charge:
    ldrb r0, [r7, #full]
    cmp r0, #0
    bne rc_done
    ldr r0, =CPAGE
    mov r1, #60
    bl put
    ldr r1, =2040
    cmp r0, r1
    bcs rc_void_c
    b rc_end
rc_done:
    bl learn
    b rc_end
rc_state:
    strb r0, [r7, #state]
    mov r0, #0
    strb r0, [r7, #lowb]
rc_end:
    pop {r5, r6, pc}
    .pool

clear:                      ; r7 = R: nothing collected yet. Keeps r0
    mov r1, #0
    str r1, [r7, #acc]
    strh r1, [r7, #rpos]
    strb r1, [r7, #n]
    bx lr

; r0 = page, r1 = seconds for one value, r4 = millivolts -> r0 = number of values so far
put:
    push {r5, r6, lr}
    sub sp, #4
    mov r5, r0
    mov r6, r1
    ldr r0, [r7, #acc]
    add r0, r0, r4
    str r0, [r7, #acc]
    ldrb r1, [r7, #n]
    add r1, #1
    strb r1, [r7, #n]
    cmp r1, r6
    bcc pu_end
    mov r1, r6
    bl stock_div
    str r0, [sp, #0]
    ldrh r6, [r7, #rpos]
    lsl r0, r6, #1
    add r0, r0, r5
    add r0, #0x10
    mov r1, #2
    add r2, sp, #0
    bl flash_write
    bl clear
    add r6, #1
    strh r6, [r7, #rpos]
pu_end:
    ldrh r0, [r7, #rpos]
    add sp, #4
    pop {r5, r6, pc}

; r0 = where, r1 = length, r2 = from: the same steps as the stock save function
flash_write:
    push {r4, r5, r6, lr}
    mov r4, r0
    mov r5, r1
    mov r6, r2
    bl stock_unlock
    mov r0, r4
    mov r1, r5
    mov r2, r6
    ldr r3, =WRITER
    ldr r3, [r3]
    bl stock_bx_r3
    pop {r4, r5, r6, pc}

flash_erase:                ; r0 = page
    push {r4, lr}
    mov r4, r0
    bl stock_unlock
    mov r0, r4
    bl stock_erase
    pop {r4, pc}

put_void:                   ; r0 = page: its recording does not count
    add r0, #8
    mov r1, #0
put_word:                   ; r0 = where, r1 = word
    push {r1, lr}
    mov r1, #4
    add r2, sp, #0
    bl flash_write
    pop {r1, pc}

start_d:                    ; r7 = R
    push {lr}
    ldr r0, =DPAGE
    bl flash_erase
    ldr r0, =DPAGE
    ldr r1, =MARKD
    bl put_word
    bl clear
    strb r1, [r7, #lowb]
    mov r0, #30
    strb r0, [r7, #skip]
    mov r0, #2
    strb r0, [r7, #state]
    pop {pc}

; r7 = R: the battery is empty. Ends the recording without power, makes room for
; the one on the charger
empty:
    push {r5, lr}
    ldrb r5, [r7, #state]
    cmp r5, #3
    beq em_c
    cmp r5, #2
    bne em_end
    ldrh r0, [r7, #rpos]
    cmp r0, #90             ; less than three hours: not a whole charge
    bcs em_d
    ldr r0, =DPAGE
    bl put_void
    mov r5, #1
    b em_set
em_d:
    ldr r0, =DPAGE
    add r0, #4
    mov r1, #0
    bl put_word
em_c:
    ldr r0, =CPAGE
    bl flash_erase
    mov r5, #4
em_set:
    strb r5, [r7, #state]
    mov r0, #0
    strb r0, [r7, #lowb]
em_end:
    pop {r5, pc}
    .pool

; ---- inside the stock power-off, when it really switches off
off_hook:
    push {r4, r5, r7, lr}
    ldr r4, =S
    ldr r7, =B
    bl leave
    ldr r7, =R
    ldrb r0, [r7, #learned]
    cmp r0, #0
    beq of_rec
    ldr r0, =SHOWN          ; remember the percentage for the next start
    ldrb r5, [r0]
    ldrb r0, [r7, #saved]
    cmp r0, r5
    beq of_end
    cmp r5, #0
    beq of_end
    ldrh r4, [r7, #ppos]
    ldr r0, =2040
    cmp r4, r0
    bcc of_1
    ldr r0, =RING
    bl flash_erase
    mov r4, #0
of_1:
    mov r0, #0xA5
    eor r0, r5
    lsl r0, r0, #8
    orr r0, r5
    push {r0}
    ldr r0, =RING
    add r0, #0x10
    lsl r1, r4, #1
    add r0, r0, r1
    mov r1, #2
    add r2, sp, #0
    bl flash_write
    pop {r0}
    add r4, #1
    strh r4, [r7, #ppos]
    strb r5, [r7, #saved]
    b of_end
of_rec:
    ldrb r0, [r7, #lowb]
    cmp r0, #0
    beq of_2
    bl empty
    b of_end
of_2:
    ldrb r0, [r7, #state]
    cmp r0, #1
    bne of_end
    ldrb r0, [r7, #full]
    cmp r0, #0
    beq of_end
    bl start_d
of_end:
    mov r0, #0x1D           ; the two stock instructions that were here
    mov r1, #0
    pop {r4, r5, r7, pc}
    .pool

scan:                       ; r0 = page -> r0 = number of values in it, r1 = the last one
    push {r4, r5, r6, r7, lr}
    sub sp, #0x10
    mov r5, r0
    add r5, #0x10
    mov r6, #0
    mov r7, #0
sc_1:
    mov r0, r5
    add r1, sp, #0
    mov r2, #0x10
    bl stock_read
    mov r4, #0
sc_2:
    add r0, sp, #0
    ldrh r0, [r0, r4]
    ldr r1, =0xFFFF
    cmp r0, r1
    beq sc_end
    mov r7, r0
    add r6, #1
    add r4, #2
    cmp r4, #0x10
    bne sc_2
    add r5, #0x10
    ldr r0, =2040
    cmp r6, r0
    bcc sc_1
sc_end:
    mov r0, r6
    mov r1, r7
    add sp, #0x10
    pop {r4, r5, r6, r7, pc}

curve_sum:                  ; r0 = 92 bytes: mark, two tables, sum -> r0 = what the sum must be
    mov r1, #0
    ldr r2, =MARKV
cs_1:
    ldrb r3, [r0, r1]
    add r2, r2, r3
    add r1, #1
    cmp r1, #88
    bne cs_1
    mov r0, r2
    bx lr

; ---- after power-on: is there a curve, or where did the recording stop?
rec_load:
    push {r5, r7, lr}
    sub sp, #0x5C
    ldr r7, =R
    ldr r0, =CURVE
    add r1, sp, #0
    mov r2, #0x5C
    bl stock_read
    ldr r0, [sp, #0]
    ldr r1, =MARKV
    cmp r0, r1
    bne rl_rec
    add r0, sp, #0
    bl curve_sum
    ldr r1, [sp, #0x58]
    cmp r0, r1
    bne rl_rec
    mov r0, #1
    strb r0, [r7, #learned]
    ldr r0, =RING
    bl scan
    strh r0, [r7, #ppos]
    lsr r0, r1, #8
    mov r2, #0xA5
    eor r0, r2
    lsl r1, r1, #24
    lsr r1, r1, #24
    cmp r0, r1
    bne rl_end
    cmp r1, #100
    bhi rl_end
    strb r1, [r7, #saved]
    b rl_end
rl_rec:
    mov r5, #1
    ldr r0, =DPAGE
    add r1, sp, #0
    mov r2, #12
    bl stock_read
    ldr r0, [sp, #0]
    ldr r1, =MARKD
    cmp r0, r1
    bne rl_state
    ldr r0, [sp, #8]
    add r0, #1
    cmp r0, #0
    bne rl_state            ; void
    ldr r0, [sp, #4]
    add r0, #1
    cmp r0, #0
    bne rl_c
    mov r5, #2
    ldr r0, =DPAGE
    b rl_scan
rl_c:
    ldr r0, =CPAGE
    add r1, sp, #0
    mov r2, #12
    bl stock_read
    mov r5, #4
    ldr r0, [sp, #0]
    add r1, r0, #1
    cmp r1, #0
    beq rl_state
    mov r5, #3
    ldr r1, =MARKC
    cmp r0, r1
    bne rl_state
    ldr r1, [sp, #8]
    add r1, #1
    cmp r1, #0
    bne rl_state            ; void: this half has to be repeated
    ldr r0, [sp, #4]
    add r0, #1
    cmp r0, #0
    bne rl_again
    mov r5, #5
    ldr r0, =CPAGE
rl_scan:
    bl scan
    strh r0, [r7, #rpos]
rl_state:
    strb r5, [r7, #state]
rl_end:
    add sp, #0x5C
    pop {r5, r7, pc}
; both halves are there but no curve: power was lost while it was being written
rl_again:
    ldr r0, =CPAGE
    bl scan
    strh r0, [r7, #rpos]
    bl learn
    b rl_end
    .pool

; ---- both recordings are complete: work out the two voltage tables, check them, keep them. r7 = R
learn:
    push {r4, r5, r6, lr}
    sub sp, #0x5C
    ldr r0, =CPAGE
    add r0, #4
    mov r1, #0
    bl put_word
    ldr r0, =DPAGE
    bl scan
    mov r1, r0
    ldr r0, =DPAGE
    mov r2, #0
    add r3, sp, #4
    bl curve
    mov r4, r0
    ldrh r1, [r7, #rpos]
    cmp r1, #40             ; charged from empty in less than 40 minutes: something was wrong
    bcc le_bad
    ldr r0, =CPAGE
    mov r2, #1
    add r3, sp, #0x2C
    add r3, #2
    bl curve
    and r0, r4
    cmp r0, #0
    beq le_bad
    add r5, sp, #4          ; at the same charge the voltage on the charger must be the higher one
    add r6, r5, #4
    add r5, #42
    add r5, #4
    mov r4, #17
le_1:
    ldrh r0, [r5]
    ldrh r1, [r6]
    add r0, #80
    cmp r0, r1
    bcc le_bad
    add r5, #2
    add r6, #2
    sub r4, #1
    cmp r4, #0
    bne le_1
    ldr r0, =MARKV
    str r0, [sp, #0]
    add r0, sp, #0
    bl curve_sum
    str r0, [sp, #0x58]
    ldr r0, =CURVE
    bl flash_erase
    ldr r0, =CURVE
    mov r1, #0x5C
    add r2, sp, #0
    bl flash_write
    ldr r0, =RING
    bl flash_erase
    mov r0, #1
    strb r0, [r7, #learned]
    mov r0, #0
    strb r0, [r7, #slew]
    strb r0, [r7, #saved]
    strh r0, [r7, #ppos]
    b le_end
; not believable: everything stays as it was, and it tries again from the next full charge
le_bad:
    ldr r0, =DPAGE
    bl put_void
    mov r0, #1
le_end:
    strb r0, [r7, #state]
    mov r0, #0
    strb r0, [r7, #lowb]
    add sp, #0x5C
    pop {r4, r5, r6, pc}
    .pool

; ---- r0 = page, r1 = number of values, r2 = 0 without power / 1 on the charger,
;      r3 = where the 21 voltages go -> r0 = 1 believable
;      The share of the time spent below a voltage is the charge left at that
;      voltage. On the charger the current gets smaller
;      over the last 60 mV, so those minutes count less.
;      stack: 0 how often each 8 mV step from 3232 mV on, 0x100 values read, 0x110 where,
;      0x114 left, 0x118 r2, 0x11C r3, 0x120 highest step, 0x124 sum
curve:
    push {r4, r5, r6, r7, lr}
    sub sp, #0x128
    add r0, #0x10
    str r0, [sp, #0x110]
    str r1, [sp, #0x114]
    str r2, [sp, #0x118]
    str r3, [sp, #0x11C]
    mov r0, #0
    add r1, sp, #0
    mov r2, #64
cv_1:
    stm r1!, {r0}
    sub r2, #1
    cmp r2, #0
    bne cv_1
cv_read:
    ldr r0, [sp, #0x110]
    add r1, sp, #0x100
    mov r2, #0x10
    bl stock_read
    ldr r0, [sp, #0x110]
    add r0, #0x10
    str r0, [sp, #0x110]
    mov r6, #0
cv_item:
    ldr r5, [sp, #0x114]
    cmp r5, #0
    beq cv_top
    sub r5, #1
    str r5, [sp, #0x114]
    add r0, sp, #0x100
    ldrh r0, [r0, r6]
    ldr r1, =4400           ; a damaged value (power lost while writing)
    cmp r0, r1
    bhi cv_next
    ldr r1, =3000
    cmp r0, r1
    bcc cv_next
    ldr r1, =3232
    cmp r0, r1
    bcs cv_2
    mov r0, r1
cv_2:
    sub r0, r0, r1
    lsr r0, r0, #3
    cmp r0, #127
    bls cv_3
    mov r0, #127
cv_3:
    lsl r0, r0, #1
    add r1, sp, #0
    ldrh r2, [r1, r0]
    add r2, #1
    strh r2, [r1, r0]
cv_next:
    add r6, #2
    cmp r6, #0x10
    bne cv_item
    b cv_read
cv_top:                     ; highest step in use
    mov r5, #127
cv_4:
    lsl r0, r5, #1
    add r1, sp, #0
    ldrh r0, [r1, r0]
    cmp r0, #0
    bne cv_5
    cmp r5, #0
    beq cv_bad
    sub r5, #1
    b cv_4
cv_bad:
    mov r0, #0
    b cv_end
cv_5:
    str r5, [sp, #0x120]
    mov r6, #0
cv_6:
    bl cv_weight
    add r6, r6, r0
    cmp r5, #0
    beq cv_7
    sub r5, #1
    b cv_6
cv_7:
    str r6, [sp, #0x124]
    mov r4, #0              ; r4 = 0..20, r5 = step, r6 = sum below it, r7 = sum wanted
    mov r6, #0
cv_k:
    ldr r0, [sp, #0x124]
    mul r0, r4
    mov r1, #20
    bl stock_div
    mov r7, r0
cv_8:
    bl cv_weight
    cmp r0, #0
    beq cv_9
    add r1, r6, r0
    cmp r1, r7
    bcs cv_10
cv_9:
    add r6, r6, r0
    add r5, #1
    b cv_8
cv_10:                      ; place inside this step
    mov r1, r0
    sub r0, r7, r6
    lsl r0, r0, #6
    bl stock_div
    lsl r1, r5, #3
    ldr r2, =3232
    add r1, r1, r2
    lsl r1, r1, #3
    add r0, r0, r1
    ldr r2, [sp, #0x11C]
    lsl r1, r4, #1
    strh r0, [r2, r1]
    add r4, #1
    cmp r4, #21
    bne cv_k
    ldr r1, =32400          ; ends at 4050 mV or more
    cmp r0, r1
    bcc cv_bad
    ldrh r0, [r2]
    ldr r1, =30000          ; begins at 3750 mV or less
    cmp r0, r1
    bhi cv_bad
    mov r0, #1
cv_end:
    add sp, #0x128
    pop {r4, r5, r6, r7, pc}

cv_weight:                  ; r5 = step (same stack as curve) -> r0 = how much charge belongs to it
    lsl r1, r5, #1
    add r0, sp, #0
    ldrh r0, [r0, r1]
    ldr r1, [sp, #0x118]
    cmp r1, #0
    beq cw_1
    ldr r1, [sp, #0x120]
    sub r1, r1, r5
    lsl r1, r1, #3
    add r1, #6
    cmp r1, #60
    bls cw_2
    mov r1, #60
cw_2:
    mul r0, r1
cw_1:
    bx lr
    .pool

; ---- r0 = the answer to the PC's battery question (63 bytes), just before it goes out.
;      Only for a question with "BAT?" in it: voltage and recording
info_hook:
    ldr r2, [r0, #8]
    ldr r3, =WORD
    cmp r2, r3
    bne ih_out
    add r0, #0x18
    ldr r3, =B
    mov r1, #0xB8
    strb r1, [r0, #0]
    ldrb r1, [r3, #rem]
    strb r1, [r0, #1]
    ldrb r1, [r3, #flg]
    strb r1, [r0, #2]
    ldr r3, =SHOWN
    ldrb r1, [r3]
    strb r1, [r0, #3]
    ldr r3, =R
    mov r2, #0
ih_1:
    ldrb r1, [r3, r2]
    add r0, #4
    strb r1, [r0, #0]
    sub r0, #3
    add r2, #1
    cmp r2, #0x18
    bne ih_1
ih_out:
    bx lr
    .pool
