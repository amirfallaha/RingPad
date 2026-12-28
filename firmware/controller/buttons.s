; ==== buttons, combinations, settings pages and the reminder ====

; ---- inside the stock button scan (every millisecond), after the raw buttons are
;      read and before turbo, mapping and the game.
;      r4 = raw buttons, r6 = caller's stack: [r6-0x10] right stick, [r6-0xC] left
;      stick, [r6-4] buttons, [r6] triggers
keys_hook:
    push {r4, r5, r6, r7, lr}
    ldr r7, =B
    ldr r1, =TEST
    ldrb r1, [r1]
    cmp r1, #0
    bne kh_off
    ldr r0, =PWR
    ldrb r0, [r0]
    cmp r0, #1
    beq kh_on
kh_off:
    mov r0, #0
    str r0, [r7, #mask]
    strb r0, [r7, #lk]
    b kh_end
kh_on:
    mov r0, #1
    lsl r0, r0, #27
    and r0, r4              ; r0 = Square
    mov r1, #1
    lsl r1, r1, #16
    and r1, r4              ; r1 = Star
    ldrb r2, [r7, #tq]      ; how long each of them is down, in milliseconds
    cmp r2, #250
    bcs kh_1
    add r2, #1
kh_1:
    cmp r0, #0
    bne kh_2
    mov r2, #0
kh_2:
    strb r2, [r7, #tq]
    ldrb r2, [r7, #ts]
    cmp r2, #250
    bcs kh_3
    add r2, #1
kh_3:
    cmp r1, #0
    bne kh_4
    mov r2, #0
kh_4:
    strb r2, [r7, #ts]
    cmp r0, #0
    beq kh_one
    cmp r1, #0
    beq kh_one
    ; Square + Star: from now on nothing is a game button until both are let go
    mov r2, #1
    strb r2, [r7, #lk]
    b kh_all
kh_one:
    ldrb r2, [r7, #lk]
    cmp r2, #0
    beq kh_free
    mov r2, r0
    orr r2, r1
    cmp r2, #0
    bne kh_all
    strb r2, [r7, #lk]
kh_free:
    ldrb r2, [r7, #page]
    cmp r2, #0
    bne kh_all
    ; a button that is still held from the combination stays hidden until it is let go
    ldr r2, [r7, #mask]
    and r2, r4
    str r2, [r7, #mask]
    ldrb r3, [r7, #tq]
    cmp r0, #0
    bne kh_5
    ldrb r3, [r7, #ts]
kh_5:
    ; Square or Star just pressed, together with another button: wait a moment for its partner,
    orr r0, r1
    ; otherwise four buttons pressed "at once" could start turbo or change a mapping
    cmp r0, #0
    beq kh_out
    mov r1, r4
    bic r1, r0
    cmp r1, #0
    beq kh_out
    cmp r3, #T_TOGETHER
    bcs kh_out
    orr r2, r0
    b kh_out
kh_all:
    mov r2, #0
    mvn r2, r2
    str r2, [r7, #mask]
kh_out:                     ; r2 = buttons to hide
    sub r6, #0x10
    ldr r0, [r6, #0xC]
    bic r0, r2
    str r0, [r6, #0xC]
    add r3, r2, #1
    cmp r3, #0
    bne kh_part
    strh r3, [r6, #0x10]    ; triggers not pressed
    ldrb r0, [r7, #page]
    cmp r0, #0
    beq kh_6
    ldr r0, =NEUTRAL        ; on the settings pages the sticks do nothing either
    str r0, [r6, #0]
    str r0, [r6, #4]
kh_6:
    ; and no long press may count: pairing, stick calibration, profile, option
    ldr r1, =PAIRCNT
    strb r3, [r1, #0]
    strb r3, [r1, #0xE]
    ldr r1, =PROFBTN
    strb r3, [r1, #0]
    strb r3, [r1, #0xE]
    strb r3, [r1, #0x12]
    ; a hidden button still counts as using the controller (automatic switch-off)
    cmp r4, #0
    beq kh_end
    ldr r1, =IDLE
    strh r3, [r1]
    b kh_end
kh_part:
    mov r3, #0
    lsl r0, r2, #13         ; pairing button still held
    bpl kh_7
    ldr r1, =PAIRCNT
    strb r3, [r1, #0]
kh_7:
    lsl r0, r2, #3          ; profile button still held
    bpl kh_8
    ldr r1, =PROFBTN
    strb r3, [r1, #0]
    strb r3, [r1, #0x12]
kh_8:
    lsl r0, r2, #12         ; triggers with the lock on are buttons too
    bpl kh_9
    strb r3, [r6, #0x10]
kh_9:
    lsl r0, r2, #11
    bpl kh_end
    strb r3, [r6, #0x11]
kh_end:
    ldr r6, [sp, #8]        ; version 9: keyboard and mouse
    bl pc_engine
    ldr r3, =SCANS          ; the two stock instructions that were here
    ldr r2, [r3, #0]
    pop {r4, r5, r6, r7, pc}
    .pool

buzz:
    push {lr}
    mov r0, #0x3C
    mov r1, #0x3C
    mov r2, #0x14
    bl stock_vib
    pop {pc}

; version 10: the company's own vibration for "no further" (light at its
; brightest, rings at their fastest)
limit:
    push {lr}
    mov r0, #25
    mov r1, #25
    mov r2, #20
    bl stock_vib
    pop {pc}

leave:                      ; r4 = S, r7 = B: end of settings, permanent percentage and mouse
    push {lr}
    mov r0, #0
    strb r0, [r7, #perm]
    strb r0, [r7, #page]
    strb r0, [r7, #g3]
    strb r0, [r7, #g4]
    strb r0, [r7, #g5]
    strb r0, [r7, #mon]
    strb r0, [r7, #blu]
    ldrb r0, [r7, #setd]
    ldrb r1, [r4, #dirty]
    orr r0, r1
    cmp r0, #0
    beq lv_1
    bl prefs_save
lv_1:
    pop {pc}

; ---- every 30 ms while switched on. r4 = S, r7 = B
gest:
    push {r5, r6, lr}
    ldr r1, =RAW
    ldr r5, [r1]
    ldr r6, [r7, #old]
    str r5, [r7, #old]
    ldr r2, =0x08010000
    mov r0, r5
    and r0, r2
    cmp r0, r2
    bne gs_b0               ; Square and Star are part of both combinations
    lsl r0, r5, #13         ; pairing button
    bpl gs_b0
    ldrb r0, [r7, #g3]
    cmp r0, #0
    bne gs_b1
    ldrb r0, [r7, #page]
    cmp r0, #0
    bne gs_close
    mov r0, #1
    strb r0, [r7, #page]
    b gs_buzz
gs_close:
    mov r0, #0
    strb r0, [r7, #page]
    ldrb r0, [r7, #setd]
    cmp r0, #0
    beq gs_buzz
    bl prefs_save
gs_buzz:
    bl buzz
gs_b1:
    mov r0, #4              ; counts again only after it was let go for a moment
    strb r0, [r7, #g3]
    b gs_four
gs_b0:
    ldrb r0, [r7, #g3]
    cmp r0, #0
    beq gs_four
    sub r0, #1
    strb r0, [r7, #g3]
gs_four:
    ldr r2, =0x48210000     ; Square, Star, L4, R4
    mov r0, r5
    and r0, r2
    cmp r0, r2
    bne gs_f0
    ldrb r0, [r7, #g4]
    cmp r0, #0
    bne gs_f1
    ldrb r0, [r7, #page]
    cmp r0, #0
    bne gs_f1
    ldrb r0, [r7, #perm]
    mov r1, #1
    eor r0, r1
    strb r0, [r7, #perm]
    bl buzz
gs_f1:
    mov r0, #4
    strb r0, [r7, #g4]
    b gs_page
gs_f0:
    ldrb r0, [r7, #g4]
    cmp r0, #0
    beq gs_page
    sub r0, #1
    strb r0, [r7, #g4]
gs_page:
    bl ms_keys
    ldrb r2, [r7, #page]
    cmp r2, #0
    beq gs_still
    mov r1, r5
    bic r5, r6              ; newly pressed D-pad
    lsl r0, r5, #24
    bmi gs_left
    lsl r0, r5, #25
    bmi gs_right
    mov r3, #5
    lsl r0, r5, #22
    bmi gs_first
    neg r3, r3
    lsl r0, r5, #23
    bmi gs_first
    cmp r2, #1              ; version 10: on page 1 up or down that stays pressed goes on changing
    bne gs_still
    ldrb r0, [r7, #hcnt]
    cmp r0, #0
    beq gs_end
    ldrb r3, [r7, #hdir]    ; 9 up, 8 down
    lsr r1, r3
    lsl r1, r1, #31
    bpl gs_still
    sub r0, #1
    strb r0, [r7, #hcnt]
    cmp r0, #0
    bne gs_end
    mov r0, #T_NEXT
    strb r0, [r7, #hcnt]
    sub r3, #8
    cmp r3, #0
    bne gs_up
    mov r3, #5
    neg r3, r3
    b gs_change
gs_up:
    mov r3, #5
    b gs_change
gs_still:
    mov r0, #0
    strb r0, [r7, #hcnt]
    b gs_end
gs_first:
    mov r0, #T_FIRST
    strb r0, [r7, #hcnt]
    mov r0, #9
    cmp r3, #5
    beq gs_dir
    mov r0, #8
gs_dir:
    strb r0, [r7, #hdir]
    b gs_change
gs_left:
    sub r2, #1
    cmp r2, #0
    bne gs_go
    mov r2, #3
    b gs_go
gs_right:
    add r2, #1
    cmp r2, #4
    bne gs_go
    mov r2, #1
gs_go:
    strb r2, [r7, #page]
    mov r0, #0
    strb r0, [r7, #hcnt]
    b gs_fresh
gs_change:                  ; r3 = +5 up, -5 down
    cmp r2, #1
    bne gs_switch
    ldrb r0, [r7, #rem]
    add r0, r0, r3
    cmp r0, #50
    bcc gs_limit
    cmp r0, #100
    bhi gs_limit
    strb r0, [r7, #rem]
    mov r0, #0
    strb r0, [r7, #told]
    b gs_changed
; no further: the vibration, and again every 0.63 s while the button stays
; pressed, as the company does
gs_limit:
    mov r0, #T_LIMIT
    strb r0, [r7, #hcnt]
    b gs_no
gs_switch:
    ldrb r0, [r7, #flg]
    mov r1, #1
    cmp r2, #2
    beq gs_flip
    mov r3, r0
    and r3, r1
    cmp r3, #0              ; page 3 is locked while page 2 is off
    beq gs_no
    mov r1, #2
gs_flip:
    eor r0, r1
    strb r0, [r7, #flg]
gs_changed:
    mov r0, #1
    strb r0, [r7, #setd]
gs_fresh:
    bl breath0
    b gs_end
gs_no:
    bl limit
gs_end:
    pop {r5, r6, pc}
    .pool

page_look:                  ; r0 = page, r7 = B -> r0 = its picture
    ldrb r1, [r7, #flg]
    cmp r0, #2
    beq pk_2
    bcs pk_3
    ldrb r0, [r7, #rem]
    sub r0, #50
    mov r1, #K_REM
pk_1:
    cmp r0, #5
    bcc pk_12
    sub r0, #5
    add r1, #1
    b pk_1
pk_12:
    mov r0, r1
    bx lr
pk_2:
    mov r0, #K_OFF
    lsl r1, r1, #31
    bpl pk_22
    mov r0, #K_ON
pk_22:
    bx lr
pk_3:
    mov r0, #K_DARK
    cmp r1, #3
    bne pk_32
    mov r0, #K_BREATH
pk_32:
    bx lr

; ---- every 30 ms in every power state: the three vibrations one after the other,
;      and the end of the green light. r7 = B
alarm:
    push {lr}
    ldrb r0, [r7, #alert]
    cmp r0, #0
    beq al_1
    sub r0, #1
    strb r0, [r7, #alert]
al_1:
    ldrb r0, [r7, #puls]
    cmp r0, #0
    beq al_end
    ldrb r1, [r7, #pwait]
    cmp r1, #0
    beq al_2
    sub r1, #1
    strb r1, [r7, #pwait]
    pop {pc}
al_2:
    sub r0, #1
    strb r0, [r7, #puls]
    mov r1, #T_GAP
    strb r1, [r7, #pwait]
    bl buzz
al_end:
    pop {pc}
