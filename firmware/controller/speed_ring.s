; ==== the speed of the mouse as a blue left ring; the right ring goes on with its lights ====
;
; The second chip always draws both rings, so while the blue ring is there it
; draws nothing (mode 0x10 + n) and we draw both, every 30 ms.
; For the right ring this repeats what the second chip would do: same shapes, same
; colours, same light settings.
; B: blu bit 0 = wanted (LB + RB held after a change), bit 1 = is or was on the
; rings; rph = place of the rotating pattern, 0..180

; ---- r0 = 72-byte picture to fill
blue:
    push {r4, r5, r6, r7, lr}
    sub sp, #8
    mov r5, r0
    ldr r4, =S
    ldr r0, =THEME
    ldrb r0, [r0]
    mov r1, #15
    and r0, r1
    ldrb r1, [r4, #key]
    cmp r1, #0              ; the percentage that stays on, or the red breathing
    bne bu_pic
    cmp r0, #6              ; lights off
    bcs bu_pic
    add r5, #36             ; r5 = right ring
    cmp r0, #4
    beq bu_4
    cmp r0, #3
    bne bu_trace
    b bu_rot
bu_4:
    b bu_one
bu_pic:
    mov r0, r5
    bl picture
    b bu_left

; tracing: spot at the right stick, otherwise the right trigger, otherwise the
; buttons of the right hand. r6 = its colour, r7 = the rest
bu_trace:
    ldrb r0, [r4, #low]
    cmp r0, #0
    beq bt_1
    ldrb r6, [r4, #vt]
    lsl r6, r6, #16
    mov r7, #0
    b bt_3
bt_1:
    mov r0, #0x24
    bl own
    cmp r2, r3
    bne bt_2
    ldr r0, [r1, #4]
    ldr r7, [r1, #8]
    bl half
    mov r6, r0
    mov r0, r7
    bl half
    mov r7, r0
    b bt_3
bt_2:
    ldr r7, =PREF
    ldrb r0, [r7, #0]
    lsl r0, r0, #1
    add r7, r7, r0
    str r0, [sp, #0]
    ldrb r1, [r7, #4]
    bl tint
    mov r6, r0
    ldr r0, [sp, #0]
    add r0, #1
    ldrb r1, [r7, #5]
    bl tint
    mov r7, r0
bt_3:
    mov r1, r7
    bl fill
    ldr r2, =STICKR         ; (the same numbers the second chip has: it sent them)
    ldrb r0, [r2, #1]
    ldrb r1, [r2, #3]
    sub r0, #127
    sub r1, #127
    mul r0, r0
    mul r1, r1
    add r0, r0, r1          ; how far from the middle, squared
    cmp r0, #169
    bcs bt_spot
    ; the right trigger as it came in (the place for the game is empty while the mouse is on)
    ldr r2, =TRIG
    ldrb r0, [r2, #0]
    ldr r1, =RAW
    ldr r1, [r1]
    lsl r1, r1, #11         ; its lock switch: fully pressed as a button
    bmi bt_full
    cmp r0, #0x4D
    bhi bt_go
    ldr r1, =TLOCK          ; and until it really comes up again it counts as not pressed
    ldrb r1, [r1]
    cmp r1, #1
    beq bt_keys
    cmp r0, #10
    bls bt_keys
    b bt_arc
bt_full:
    mov r0, #255
bt_go:
    b bt_arc

; the buttons: three lamps at the place of each one, dark next to them
bt_keys:
    ldr r4, =bt_place
bk_1:
    ldrb r1, [r4, #0]
    ldr r0, =RAW
    ldr r0, [r0]
    lsr r0, r1
    lsl r0, r0, #31
    bpl bk_3
    mov r0, #3
    str r0, [sp, #0]
bk_2:
    ldrb r0, [r4, #1]       ; -1, 0, 1
    ldr r1, [sp, #0]
    add r0, r0, r1
    sub r0, #2
    mov r1, r6
    bl paint
    ldr r1, [sp, #0]
    sub r1, #1
    str r1, [sp, #0]
    cmp r1, #0
    bne bk_2
    ldrb r0, [r4, #1]
    add r0, #2
    mov r1, #0
    bl paint
    ldrb r0, [r4, #1]
    sub r0, #2
    mov r1, #0
    bl paint
bk_3:
    add r4, #2
    ldrb r0, [r4, #0]
    cmp r0, #0
    bne bk_1
    b bu_left0

; the stick: r0 = distance squared
bt_spot:
    mov r1, #100
    mul r0, r1
    ldr r1, =16129
    bl stock_div
    cmp r0, #100
    bls bs_1
    mov r0, #100
bs_1:
    str r0, [sp, #0]        ; brightness, percent
    ldr r2, =STICKR
    ldrb r0, [r2, #1]
    ldrb r1, [r2, #3]
    bl angle
    mov r4, #0              ; r4 = lamp before the angle, r0 = degrees beyond it
bs_2:
    cmp r0, #30
    bcc bs_3
    sub r0, #30
    add r4, #1
    b bs_2
bs_3:
    str r0, [sp, #4]
    cmp r0, #0
    beq bs_4
    mov r1, #100            ; the lamp on each side of the spot: the rest colour, a bit darker
    mul r0, r1
    mov r1, #30
    bl stock_div
    bl beside
    sub r0, r4, #2
    bl paint
bs_4:
    ldr r0, [sp, #4]
    mov r1, #100
    mul r0, r1
    mov r1, #30
    bl stock_div
    mov r1, #100
    sub r0, r1, r0
    bl beside
    add r0, r4, #3
    bl paint
    ldr r0, [sp, #4]        ; r7 = degrees from the first lamp of the spot to the angle: -60 .. 60
    mov r7, r0
    add r7, #30
    sub r4, #1
    cmp r0, #0
    bne bs_5
    add r7, #30
    sub r4, #1
bs_5:
    mov r0, r7
    cmp r0, #0
    bge bs_6
    neg r0, r0
bs_6:
    mov r1, #100
    mul r0, r1
    mov r1, #60
    bl stock_div
    mov r1, #100
    sub r1, r1, r0
    ldr r0, [sp, #0]
    mul r1, r0
    mov r0, r6
    ldr r2, =10000
    bl mix
    mov r1, r6
    bl least
    mov r1, r0
    mov r0, r4
    bl paint
    add r4, #1
    sub r7, #30
    mov r0, r7
    add r0, #60
    cmp r0, #0
    bge bs_5
    b bu_left0

; the trigger: r0 = 11..255. Seven lamps, the last one weaker
bt_arc:
    lsl r1, r0, #3
    sub r0, r1, r0
    str r0, [sp, #4]        ; x 7
    mov r4, #3
ba_1:
    cmp r0, #255
    bcc ba_2
    sub r0, #255
    str r0, [sp, #0]
    mov r0, r4
    mov r1, r6
    bl paint
    add r4, #1
    ldr r0, [sp, #0]
    b ba_1
ba_2:
    cmp r4, #10
    beq ba_3
    str r0, [sp, #0]
    mov r1, r0
    mov r0, r6
    mov r2, #255
    bl mix
    mov r1, r0
    mov r0, r4
    bl paint
    ldr r0, [sp, #0]
    mov r1, #255
    sub r1, r1, r0
    mov r0, r7
    mov r2, #255
    bl mix
    mov r1, r0
    add r0, r4, #1
    bl paint
ba_3:
    mov r0, #2
    mov r1, #0
    bl paint
    ldr r2, =1785
    ldr r0, [sp, #4]
    sub r1, r2, r0
    mov r0, r7
    bl mix
    mov r1, r0
    mov r0, #10
    bl paint
    b bu_left0
    .pool
bt_place:                   ; button, its lamp: A, B, X, Y, RB (in the order of the second chip)
    .byte 13, 0, 12, 9, 4, 3, 5, 6, 11, 6, 0, 0

; rotating: r6 = first colour, r7 = second colour, r0 = speed
bu_rot:
    ldrb r0, [r4, #low]
    cmp r0, #0
    beq br_1
    ldr r6, =RED
    mov r7, #0
    b br_2
br_1:
    mov r0, #0x30
    bl own
    cmp r2, r3
    bne br_3
    ldr r0, [r1, #4]
    ldr r7, [r1, #8]
    ldrb r4, [r1, #0x0C]
    bl half
    mov r6, r0
    mov r0, r7
    bl half
    mov r7, r0
    mov r0, r4
    b br_4
br_3:
    ldr r1, =PREF
    ldrb r0, [r1, #1]
    lsl r7, r0, #1
    add r7, #10
    mov r0, r7
    mov r1, #255
    bl tint
    mov r6, r0
    add r0, r7, #1
    mov r1, #255
    bl tint
    mov r7, r0
br_2:
    ldrb r0, [r4, #speed]
br_4:
    ldr r2, =B
    ldrb r1, [r2, #rph]
    add r0, r0, r1
    cmp r0, #180
    bls br_5
    mov r0, #0
br_5:
    strb r0, [r2, #rph]
    mov r4, #0              ; r4 = lamp, r0 = how far to the next one, of 30
br_6:
    cmp r0, #30
    bcc br_7
    cmp r4, #5
    beq br_7
    sub r0, #30
    add r4, #1
    b br_6
br_7:
    ldr r1, =1000
    mul r0, r1
    mov r1, #30
    bl stock_div
    str r0, [sp, #0]
    mov r1, r7
    bl fill
    mov r0, r6              ; first colour: leaves this lamp, comes to the next one
    bl br_out
    mov r0, r4
    bl br_two
    mov r0, r6
    bl br_in
    add r0, r4, #1
    bl br_two
    mov r0, r7              ; second colour: behind it and in front of it
    bl br_in
    add r0, r4, #5
    bl br_two
    mov r0, r7
    bl br_out
    add r0, r4, #2
    bl br_two
    b bu_left0
br_out:                     ; r0 = colour -> r1 = its part in the lamp it leaves
    ldr r2, =1000
    ldr r1, [sp, #0]
    sub r1, r2, r1
    b br_mix
br_in:                      ; and in the lamp it comes to
    ldr r1, [sp, #0]
    ldr r2, =1000
br_mix:
    push {lr}
    bl mix
    mov r1, r0
    pop {pc}
br_two:                     ; the pattern is there twice. r0 = lamp, r1 = colour
    push {r0, r1, lr}
    bl paint
    pop {r0, r1}
    add r0, #6
    bl paint
    pop {pc}

; one colour
bu_one:
    ldrb r0, [r4, #low]
    cmp r0, #0
    beq bo_1
    ldrb r1, [r4, #vs]
    lsl r1, r1, #16
    b bo_3
bo_1:
    mov r0, #0x40
    bl own
    cmp r2, r3
    bne bo_4
    mov r4, r1              ; a colour for each lamp
    add r4, #52
    mov r6, #0
bo_2:
    ldr r0, [r4]
    add r4, #4
    bl half
    mov r1, r0
    mov r0, r6
    bl paint
    add r6, #1
    cmp r6, #12
    bne bo_2
    b bu_left0
bo_4:
    ldr r2, =PREF
    ldrb r0, [r2, #2]
    add r2, r2, r0
    ldrb r1, [r2, #19]
    add r0, #20
    bl tint
    mov r1, r0
bo_3:
    bl fill
bu_left0:
    sub r5, #36
; from the top lamp clockwise: one blue lamp for each step, the others in the opposite white
bu_left:
    ldr r4, =B
    ldrb r4, [r4, #mspd]
    mov r6, #0
bl_1:
    ldr r1, =BLUE
    cmp r6, r4
    bls bl_2
    ldr r1, =WHITE_B
bl_2:
    mov r0, r6
    add r0, #6
    bl paint
    add r6, #1
    cmp r6, #12
    bne bl_1
    add sp, #8
    pop {r4, r5, r6, r7, pc}
    .pool

; ---- small parts. r5 = ring (12 lamps of 3 bytes)
fill:                       ; r1 = colour of the whole ring
    push {r4, r6, lr}
    mov r4, #11
    mov r6, r1
fi_1:
    mov r0, r4
    mov r1, r6
    bl paint
    sub r4, #1
    cmp r4, #0
    bge fi_1
    pop {r4, r6, pc}

paint:                      ; r0 = lamp, -12 or more, counts around the ring; r1 = colour
    add r0, #12
pz_1:
    cmp r0, #12
    bcc pz_2
    sub r0, #12
    b pz_1
pz_2:
    lsl r2, r0, #1
    add r0, r0, r2
    add r0, r0, r5
    strb r1, [r0, #2]
    lsr r1, r1, #8
    strb r1, [r0, #0]
    lsr r1, r1, #8
    strb r1, [r0, #1]
    bx lr

; r0 = place in the profile message -> r1 = its address; r2 = r3 when the PC
; profile has its own colours there
own:
    ldr r1, =CACHE
    add r1, r1, r0
    ldr r2, [r1]
    ldr r3, =MAGIC
    bx lr

half:                       ; the second chip halves the colours of a profile
    ldr r3, =0xFEFEFE
    and r0, r3
    lsr r0, r0, #1
    bx lr

beside:                     ; r0 = percent -> r1 = the rest colour (r7) next to a spot
    push {lr}
    mov r1, r0
    mov r0, r7
    mov r2, #100
    bl mix
    mov r1, #9
    mov r2, #10
    bl mix
    mov r1, r7
    bl least
    mov r1, r0
    pop {pc}

mix:                        ; r0 = colour -> each of its three parts x r1 / r2
    push {r4, r5, r6, r7, lr}
    mov r4, r0
    mov r5, r1
    mov r6, r2
    lsr r0, r4, #16
    mul r0, r5
    mov r1, r6
    bl stock_div
    lsl r7, r0, #16
    lsl r0, r4, #16
    lsr r0, r0, #24
    mul r0, r5
    mov r1, r6
    bl stock_div
    lsl r0, r0, #8
    orr r7, r0
    lsl r0, r4, #24
    lsr r0, r0, #24
    mul r0, r5
    mov r1, r6
    bl stock_div
    orr r0, r7
    pop {r4, r5, r6, r7, pc}

; r0 = weakened colour, r1 = the colour itself: a part that was not 0 stays at least 1
least:
    push {r4, r5}
    mov r2, #255
    ldr r3, =0x010101
ls_1:
    mov r4, r1
    and r4, r2
    cmp r4, #0
    beq ls_2
    mov r4, r0
    and r4, r2
    cmp r4, #0
    bne ls_2
    mov r4, r3
    and r4, r2
    orr r0, r4
ls_2:
    lsl r2, r2, #8
    lsr r4, r2, #24
    cmp r4, #0
    beq ls_1
    pop {r4, r5}
    bx lr

; r0 = number in the table of the company's colours, r1 = brightness in percent -> r0 = colour
tint:
    push {r4, r5, r6, lr}
    mov r6, r1
    ldr r2, =colours
    lsl r1, r0, #1
    add r0, r0, r1
    add r2, r2, r0
    ldrb r0, [r2, #0]
    ldrb r1, [r2, #1]
    ldrb r2, [r2, #2]
    mov r5, r0              ; r5 = its strongest part
    cmp r5, r1
    bcs ti_1
    mov r5, r1
ti_1:
    cmp r5, r2
    bcs ti_2
    mov r5, r2
ti_2:
    lsl r4, r0, #16
    lsl r1, r1, #8
    orr r4, r1
    orr r4, r2
    mov r0, #100
    mul r0, r5
    mov r1, #255
    bl stock_div
    cmp r6, r0              ; not darker than the colour itself (also: black)
    bcs ti_4
    cmp r6, #2
    bcs ti_3
    mov r6, #2
ti_3:
    ldr r1, =653            ; percent x 2.55
    mul r1, r6
    lsr r1, r1, #8
    mov r0, r4
    mov r2, r5
    bl mix
    mov r4, r0
ti_4:
    mov r0, r4
    pop {r4, r5, r6, pc}

; r0 = stick to the right, r1 = down (0..255, middle 128) -> r0 = whole degrees
; 0..359, clockwise, 0 = bottom
angle:
    push {r4, r5, r6, r7, lr}
    sub r0, #128
    sub r1, #128
    mov r4, r0
    mov r5, r1
    cmp r0, #0
    bge an_1
    neg r0, r0
an_1:
    cmp r1, #0
    bge an_2
    neg r1, r1
an_2:
    mov r6, #0              ; r6 = 1: steeper than 45 degrees
    cmp r1, r0
    bls an_3
    mov r2, r0
    mov r0, r1
    mov r1, r2
    mov r6, #1
an_3:
    lsl r1, r1, #15
    ldr r3, =tangents
    mov r2, #0              ; r2 = whole degrees, r7 = 0 when there is no rest
an_4:
    cmp r2, #45
    beq an_5
    ldrh r7, [r3, #0]
    mul r7, r0
    cmp r7, r1
    bhi an_5
    add r3, #2
    add r2, #1
    b an_4
an_5:
    mov r7, #1
    cmp r2, #45
    beq an_6
    cmp r1, #0
    bne an_7
an_6:
    mov r7, #0
an_7:
    mov r0, #90
    cmp r4, #0
    bge an_9
    cmp r6, #0
    bne an_8
    mov r0, #180            ; 180 - angle
    b an_10
an_8:
    add r0, r0, r2          ; 90 + angle
    b an_11
an_9:
    cmp r6, #0
    bne an_10
    mov r0, r2              ; angle
    cmp r0, #45             ; exactly 45 becomes 44 in the second chip (rounding)
    bne an_11
    sub r0, #1
    b an_11
an_10:                      ; the difference is rounded down too
    sub r0, r0, r2
    sub r0, r0, r7
an_11:
    mov r1, #90
    cmp r5, #0
    bge an_12
    add r0, r0, r1
    pop {r4, r5, r6, r7, pc}
an_12:
    sub r0, r1, r0
    cmp r0, #0
    bge an_13
    ldr r1, =360
    add r0, r0, r1
an_13:
    pop {r4, r5, r6, r7, pc}
    .pool
