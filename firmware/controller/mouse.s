; ==== mouse mode. Square + Star + PR + PL = on / off ====
;
; While it is on, the game sees nothing (except Home). Left stick = cursor, right stick =
; wheel, the buttons have the jobs in ms_jobs (list in tables.py).
; LB held = slow, RB held = fast, both held + D-pad up / down = change the normal
; speed (12 steps, kept in the flash memory)
; and show it as a blue left ring (speed_ring.s) until one of the two is let go.
; B: mon on, g5 combination still down, mlost how long no PC, mspd speed 0..11
; M: mlast clock of the last round, mfx, mfy, mfw = part of a pixel / wheel step
; not given yet (a whole one = 2^24)

; ---- every 30 ms, after the other combinations. r4 = S, r5 = real buttons, r6 =
;      those of 30 ms ago, r7 = B
ms_keys:
    push {lr}
    ldr r2, =0x0E010000     ; Square, Star, PR, PL
    mov r0, r5
    and r0, r2
    cmp r0, r2
    bne mk_2
    ldrb r0, [r7, #g5]
    cmp r0, #0
    bne mk_1
    ldrb r0, [r7, #page]
    cmp r0, #0
    bne mk_1
    ldrb r0, [r7, #mon]
    mov r1, #1
    eor r0, r1
    bl ms_set
    mov r0, #4              ; and no percentage until Square and Star are pressed anew
    strb r0, [r4, #sm]
    mov r0, #0
    strb r0, [r4, #show]
    bl buzz
mk_1:
    mov r0, #4              ; counts again only after it was let go for a moment
    strb r0, [r7, #g5]
    b mk_watch
mk_2:
    ldrb r0, [r7, #g5]
    cmp r0, #0
    beq mk_watch
    sub r0, #1
    strb r0, [r7, #g5]
mk_watch:
    ldrb r1, [r7, #mon]
    cmp r1, #0
    beq mk_dark
    ldr r0, =0x08010C00
    and r0, r5
    mov r2, #3
    lsl r2, r2, #10
    cmp r0, r2
    beq mk_held
mk_dark:                    ; LB or RB was let go: the blue ring ends
    ldrb r0, [r7, #blu]
    mov r2, #2
    and r0, r2
    strb r0, [r7, #blu]
mk_held:
    cmp r1, #0
    beq mk_out
    ldr r1, =W
    ldrb r1, [r1, #wpath]
    cmp r1, #0
    bne mk_speed
    ; no PC that takes a mouse for three seconds: off, otherwise the controller
    ; would do nothing at all
    ldrb r0, [r7, #mlost]
    add r0, #1
    strb r0, [r7, #mlost]
    cmp r0, #T_LOST
    bne mk_out
    mov r0, #0
    bl ms_set
    bl limit
    b mk_out
mk_speed:
    mov r0, #0
    strb r0, [r7, #mlost]
    ldr r0, =0x08010C00     ; LB and RB, without Square and Star
    and r0, r5
    mov r1, #3
    lsl r1, r1, #10
    cmp r0, r1
    bne mk_out
    mov r1, r5
    bic r1, r6
    mov r3, #1
    lsl r0, r1, #22         ; up
    bmi mk_3
    neg r3, r3
    lsl r0, r1, #23         ; down
    bpl mk_out
mk_3:
    ldrb r0, [r7, #blu]     ; the blue ring, also when it goes no further
    mov r1, #1
    orr r0, r1
    strb r0, [r7, #blu]
    ldrb r0, [r7, #mspd]
    add r0, r0, r3
    cmp r0, #11             ; (below 0 is a very big number)
    bhi mk_4
    strb r0, [r7, #mspd]
    mov r0, #1
    strb r0, [r7, #setd]
    b mk_out
mk_4:
    bl limit
mk_out:
    pop {pc}
    .pool

; does the blue ring show now? The settings pages, the percentage of Square + Star
; and the green light go first. Keeps r0
blue_now:
    push {r0, lr}
    ldrb r1, [r7, #blu]
    lsl r2, r1, #31
    bpl bn_2
    ldrb r0, [r7, #page]
    ldrb r2, [r7, #alert]
    orr r0, r2
    ldrb r2, [r4, #show]
    orr r0, r2
    mov r1, #1
    cmp r0, #0
    bne bn_1
    mov r1, #3
bn_1:
    strb r1, [r7, #blu]
bn_2:
    pop {r0, pc}

; r0 = 1 on, 0 off. r4 = S, r7 = B. A new speed is saved when it goes off
ms_set:
    push {lr}
    strb r0, [r7, #mon]
    mov r1, #0
    strb r1, [r7, #mlost]
    cmp r0, #0
    bne mt_1
    ldrb r0, [r7, #setd]
    cmp r0, #0
    beq mt_1
    bl prefs_save
mt_1:
    pop {pc}

; ---- every millisecond while the PC listens. r4 = real buttons, r6 = caller's
;      stack: [r6-0x10] right stick, [r6-0xC] left stick, r7 = K
ms_move:
    push {r4, r5, r6, lr}
    sub sp, #4
    ldr r5, =B
    ldrb r0, [r5, #mon]
    cmp r0, #0
    beq mv_out
    ldr r3, =M
    ldr r0, =CLK
    ldr r0, [r0]
    ldr r1, [r3, #mlast]
    str r0, [r3, #mlast]
    sub r0, r0, r1
    lsr r0, r0, #4          ; time since the last round in millionths of a second, at most 8 ms
    ldr r1, =8000
    cmp r0, r1
    bls mv_1
    mov r0, r1
mv_1:
    str r0, [sp, #0]
    ldrb r1, [r5, #mspd]
    lsl r1, r1, #1
    ldr r0, =ms_speed
    ldrh r3, [r0, r1]
    lsr r0, r4, #10
    mov r1, #3
    and r0, r1              ; 1 = LB, 2 = RB
    cmp r0, #0
    beq mv_4
    cmp r0, #3
    beq mv_5
    mov r1, #77             ; x 0.3
    cmp r0, #1
    beq mv_3
    ldr r1, =461            ; x 1.8
mv_3:
    mul r3, r1
    lsr r3, r3, #8
    b mv_4
; both: the D-pad changes the speed now, no arrow keys until it is let go
mv_5:
    lsl r0, r1, #2
    add r0, r0, r1
    lsl r0, r0, #6
    and r0, r4
    ldr r1, [r7, #kign]
    orr r1, r0
    str r1, [r7, #kign]
mv_4:
    sub r6, #0x10
    ldr r0, [r6, #4]
    bl ms_stick
    mov r4, r0
    orr r4, r1
    mov r5, r1
    mov r1, #mfx
    mov r2, #kx
    ldr r3, [sp, #0]
    bl ms_add
    mov r0, r5
    mov r1, #mfy
    mov r2, #ky
    ldr r3, [sp, #0]
    bl ms_add
    ldr r3, =WGAIN
    ldr r0, [r6, #0]
    bl ms_stick             ; r1 = down
    orr r4, r1
    ldr r3, =M
    ldr r2, [r3, #mfw]
    cmp r1, #0
    bne mv_6
    str r1, [r3, #mfw]
    b mv_10
mv_6:
    cmp r2, #0              ; just pushed: the first step comes early
    bne mv_7
    mov r2, #12
    lsl r2, r2, #20
    cmp r1, #0
    bgt mv_7
    neg r2, r2
mv_7:
    ldr r0, [sp, #0]
    mul r1, r0
    asr r1, r1, #8
    add r2, r2, r1
    mov r0, r2              ; whole steps, towards zero
    cmp r0, #0
    bge mv_8
    neg r0, r0
    lsr r0, r0, #24
    neg r0, r0
    b mv_9
mv_8:
    lsr r0, r0, #24
mv_9:
    lsl r1, r0, #24
    sub r2, r2, r1
    str r2, [r3, #mfw]
    ldrh r1, [r7, #kwh]
    lsl r1, r1, #16
    asr r1, r1, #16
    sub r1, r1, r0
    mov r2, #4              ; when the PC does not take them they do not pile up
    cmp r1, r2
    bgt mv_10
    neg r2, r2
    cmp r1, r2
    blt mv_10
    strh r1, [r7, #kwh]
mv_10:
    cmp r4, #0              ; a pushed stick counts as using the controller (automatic switch-off)
    beq mv_out
    ldr r1, =IDLE
    mov r0, #0
    strh r0, [r1]
mv_out:
    add sp, #4
    pop {r4, r5, r6, pc}
    .pool

; ---- r0 = speed, r1 = where its rest lies in M, r2 = which movement in K, r3 = time, r7 = K
ms_add:
    push {r4, r5}
    mul r0, r3
    ldr r5, =M
    ldr r4, [r5, r1]
    add r4, r4, r0
    asr r0, r4, #24
    lsl r3, r0, #24
    sub r4, r4, r3
    str r4, [r5, r1]
    ldr r4, [r7, r2]
    add r4, r4, r0
    mov r0, #200            ; more than this never waits for the PC: no jump after a bad connection
    cmp r4, r0
    ble ma_1
    mov r4, r0
ma_1:
    neg r0, r0
    cmp r4, r0
    bge ma_2
    mov r4, r0
ma_2:
    str r4, [r7, r2]
    pop {r4, r5}
    bx lr
    .pool

; ---- r0 = stick (low half: 0 right .. 0xFFFF left, high half: 0 up .. 0xFFFF
;      down), r3 = gain -> r0 = speed to the right, r1 = speed down.
;      Speed = gain x (how far beyond the first tenth)^2, the same in every direction
ms_stick:
    push {r4, r5, r6, r7, lr}
    ldr r2, =0x7FFF
    lsl r1, r0, #16
    lsr r1, r1, #16
    lsr r0, r0, #16
    sub r4, r2, r1
    sub r5, r0, r2
    asr r4, r4, #5
    asr r5, r5, #5
    mov r0, r4
    mul r0, r4
    mov r1, r5
    mul r1, r5
    add r0, r0, r1
    mov r6, #0              ; r6 = square root: distance from the middle, 0..1023 (1448 in a corner)
    mov r7, #1
    lsl r7, r7, #10
mq_1:
    add r1, r6, r7
    mov r2, r1
    mul r2, r1
    cmp r2, r0
    bhi mq_2
    mov r6, r1
mq_2:
    lsr r7, r7, #1
    cmp r7, #0
    bne mq_1
    mov r0, r6
    sub r0, #DEAD
    cmp r0, #0
    ble mq_4
    ldr r1, =921
    cmp r0, r1
    bls mq_3
    mov r0, r1
mq_3:
    mov r1, r0
    mul r0, r1
    lsr r0, r0, #4
    mul r0, r3
    lsr r7, r0, #12
    mov r0, r7
    mul r0, r4
    mov r1, r6
    bl stock_sdiv           ; (left and up are negative: the dividing routine with sign)
    mov r4, r0
    mov r0, r7
    mul r0, r5
    mov r1, r6
    bl stock_sdiv           ; (left and up are negative: the dividing routine with sign)
    mov r1, r0
    mov r0, r4
    pop {r4, r5, r6, r7, pc}
mq_4:
    mov r0, #0
    mov r1, #0
    pop {r4, r5, r6, r7, pc}
    .pool

; ---- end of every round, r6 = caller's stack: the game sees a controller nobody touches
ms_hide:
    ldr r1, =B
    ldrb r0, [r1, #mon]
    cmp r0, #0
    beq mh_1
    mov r1, r6
    sub r1, #0x10
    ldr r0, =NEUTRAL
    str r0, [r1, #0]
    str r0, [r1, #4]
    ldr r0, [r1, #0x0C]
    ldr r2, =MHIDE
    bic r0, r2
    str r0, [r1, #0x0C]
    mov r0, #0
    strh r0, [r6, #0]
mh_1:
    bx lr

; ---- inside the stock status message to the second chip: the three profile lights
;      show the number of the settings page
status_slot:
    push {lr}
    bl stock_slot
    ldr r1, =B
    ldrb r1, [r1, #page]
    cmp r1, #0
    beq mu_1
    sub r0, r1, #1
mu_1:
    pop {pc}
    .pool
