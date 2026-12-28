; ==== PC keys and macros: by cable, or through a dongle with RingPad ====
;
; K = our 128 bytes of memory: what the PC sees now (kkb, kmed, kmb), movement that was not sent
; yet (kx, ky, kwh, khw), and three macro players.
;
; What each button does lies in the flash memory, in one of two places of 20 KB (a "bank"):
;    0  mark, length, sum, number (4 bytes each)
;   16  how many profiles, how many macros, where the macro list begins (2 bytes)
;   20  profiles of 160 bytes: name (32), then 4 bytes for each of the 32 button bits:
;       kind (1 key, 2 media, 3 mouse button, 4 wheel, 5 macro), modifiers, code (2 bytes)
;   ..  macro list: where it is (2 bytes), play (0 once, 1 while held, 2 on / off), 0
;
; The steps of a macro:
;    0  end
;    1  key down, 2 key up: modifiers, code
;    3  media key: code (2 bytes, 0 = let go)
;    4  mouse button down, 5 up: mask
;    6  wheel: direction
;    7  button of the controller down, 8 up: bit
;    9  wait: ms (2 bytes)
;   10  move and 8 ms: dx, dy (1 byte each)
;   11  move and 8 ms: dx, dy (2 bytes each)

; ---- every millisecond, inside the button scan. r4 = real buttons, r6 = caller's
;      stack: [r6-4] buttons for the game, [r6] triggers
pc_engine:
    push {r4, r5, r6, r7, lr}
    ldr r7, =K
    ldr r5, =W
    ldr r0, =HIDUP
    ldrb r1, [r0, #0]       ; did the PC read our description?
    cmp r1, #2
    bne pe_radio
    ldrb r1, [r0, #0x0A]    ; cable in use
    cmp r1, #0
    beq pe_radio
    mov r1, #0
    strb r1, [r5, #whello]
    add r0, #0x20
    ldrb r1, [r0, #4]       ; PC asleep
    cmp r1, #0
    bne pe_lost
    mov r1, #1
    b pe_path
; no cable: is there a dongle that takes PC keys, and a PC behind it that is awake?
pe_radio:
    ldr r0, =LINK9
    ldrb r0, [r0]
    cmp r0, #1
    beq pe_link
    mov r1, #0
    strb r1, [r5, #whello]
    strb r1, [r5, #wmark]
    b pe_lost
pe_link:
    ldrb r0, [r5, #wmark]
    cmp r0, #SIGN
    beq pe_sign
    ; a dongle that does not say what it is: greet it, then ours will say it. An
    ; original one ignores that. (Not when no button has a PC job)
    ldrb r0, [r7, #kprof]
    cmp r0, #0xFF
    bne pe_ask
    ldr r0, =B
    ldrb r0, [r0, #mon]
    cmp r0, #0
    beq pe_lost
pe_ask:
    ; at most 4 times, a second apart, should one get lost: odd = waits for room, even = sent
    ldrb r1, [r5, #whello]
    cmp r1, #0
    beq pe_greet
    cmp r1, #8
    bcs pe_lost
    lsl r0, r1, #31
    bmi pe_lost
    ldr r0, =CLK
    ldr r0, [r0]
    ldr r2, [r5, #wlast]
    sub r0, r0, r2
    ldr r2, =16000000
    cmp r0, r2
    bcc pe_lost
pe_greet:
    add r1, #1
    strb r1, [r5, #whello]
    b pe_lost
pe_sign:
    mov r0, #0
    strb r0, [r5, #whello]
    ldr r0, =CLK
    ldr r0, [r0]
    ldr r1, [r5, #wheard]
    sub r0, r0, r1
    ldr r1, =16000000       ; not heard for a second
    cmp r0, r1
    bcs pe_lost
    mov r1, #2
pe_path:
    ldrb r0, [r5, #wpath]
    cmp r0, r1
    beq pe_1
    b pe_new                ; another way to the PC: there nothing is pressed yet
pe_lost:
    mov r1, #0
pe_new:
    strb r1, [r5, #wpath]
    mov r1, #0
    strb r1, [r5, #wbusy]
    bl pc_lost
    ldr r5, =W
    ldrb r0, [r5, #wpath]
    cmp r0, #0
    bne pe_out
    ldrb r0, [r5, #whello]
    lsl r0, r0, #31
    bpl pe_out
    bl ws_hello
    mov r0, #7
    strb r0, [r7, #kdirty]  ; (the next way to the PC still has to hear "nothing pressed")
    ldrb r0, [r5, #wbusy]
    cmp r0, #0
    beq pe_out              ; no room yet
    mov r0, #0
    strb r0, [r5, #wbusy]
    ldrb r0, [r5, #whello]
    add r0, #1
    strb r0, [r5, #whello]
    b pe_out
pe_1:
    ldr r0, =PWR
    ldrb r0, [r0]
    cmp r0, #1
    bne pe_quiet
    ldr r0, =TEST
    ldrb r0, [r0]
    cmp r0, #0
    bne pe_quiet
    ldr r5, =B
    ldrb r0, [r5, #mon]
    cmp r0, #0
    bne pe_mouse
    ldrb r0, [r7, #kprof]
    cmp r0, #0xFF
    beq pe_quiet
pe_mouse:
    ldr r5, [r5, #mask]     ; buttons that belong to our own combinations
    add r0, r5, #1
    cmp r0, #0
    bne pe_2
pe_quiet:
    bl pc_quiet
    bl pc_send
    b pe_out
pe_2:
    bl ms_move
    bl pc_down
    ldr r0, [r7, #kseen]    ; a short press is remembered while an earlier report still waits
    orr r0, r4
    str r0, [r7, #kseen]
    bl pc_send
    cmp r0, #0
    bne pe_pad
    ldr r0, [r7, #kseen]
    mov r1, #0
    str r1, [r7, #kseen]
    bl pc_edges
    bl pc_repeat
    push {r6}
    mov r6, r7
    add r6, #kplay
    bl pc_run
    add r6, #24
    bl pc_run
    add r6, #24
    bl pc_run
    pop {r6}
    bl pc_send
pe_pad:
    bl pc_pad
pe_out:
    bl ms_hide
    pop {r4, r5, r6, r7, pc}
    .pool

; ---- r4 = real buttons, r5 = hidden ones -> r4 = the ones with a PC job that are
;      down; takes them away from the game
pc_down:
    ldr r1, =0xC000         ; the triggers are buttons for us from about a quarter of the way
    bic r4, r1
    ldrb r3, [r7, #kflag]
    ldrb r0, [r6, #0]
    mov r1, #60
    lsl r2, r3, #30
    bpl pd_1
    mov r1, #40
pd_1:
    mov r2, #2
    bic r3, r2
    cmp r0, r1
    bcs pd_2
    lsl r0, r4, #12         ; or with the switch of the trigger lock
    bpl pd_3
pd_2:
    orr r3, r2
    lsl r0, r2, #13
    orr r4, r0
pd_3:
    ldrb r0, [r6, #1]
    mov r1, #60
    lsl r2, r3, #29
    bpl pd_4
    mov r1, #40
pd_4:
    mov r2, #4
    bic r3, r2
    cmp r0, r1
    bcs pd_5
    lsl r0, r4, #11
    bpl pd_6
pd_5:
    orr r3, r2
    lsl r0, r2, #13
    orr r4, r0
pd_6:
    bic r4, r5
    lsl r0, r3, #31
    bmi pd_7
    ; just became active: what is held already counts only after it was let go
    str r4, [r7, #kign]
    mov r0, #1
    orr r3, r0
pd_7:
    strb r3, [r7, #kflag]
    ldr r0, [r7, #kign]
    and r0, r4
    str r0, [r7, #kign]
    bic r4, r0
    ldr r1, [r7, #kmap]
    ldr r0, =B
    ldrb r0, [r0, #mon]
    cmp r0, #0
    beq pd_job
    ldr r1, =MMAP
pd_job:
    and r4, r1
    sub r6, #4
    ldr r0, [r6, #0]
    bic r0, r1
    mov r3, #0
    lsl r2, r1, #17
    bpl pd_8
    strb r3, [r6, #4]
    mov r2, #1
    lsl r2, r2, #19
    bic r0, r2
pd_8:
    lsl r2, r1, #16
    bpl pd_9
    strb r3, [r6, #5]
    mov r2, #1
    lsl r2, r2, #20
    bic r0, r2
pd_9:
    str r0, [r6, #0]
    add r6, #4
    ; such a button also counts as using the controller (automatic switch-off)
    cmp r4, #0
    beq pd_10
    ldr r1, =IDLE
    strh r3, [r1]
pd_10:
    bx lr
    .pool

; ---- no PC any more, or it sleeps: forget all; when it comes back it gets "nothing pressed" first
pc_lost:
    push {r4, lr}
    ldr r4, =EP
    ldrb r0, [r4, #0x12]
    mov r1, #1
    and r0, r1
    ldr r1, [r7, #kkb]
    orr r0, r1
    ldr r1, [r7, #kkb2]
    orr r0, r1
    ldrh r1, [r7, #kmed]
    orr r0, r1
    ldrb r1, [r7, #kmb]
    orr r0, r1
    cmp r0, #0
    beq pl9_1
    mov r0, #0
    strb r0, [r4, #0x12]
    str r0, [r7, #kkb]
    str r0, [r7, #kkb2]
    strh r0, [r7, #kmed]
    strb r0, [r7, #kmb]
    mov r0, #7
    strb r0, [r7, #kdirty]
pl9_1:
    ldrb r0, [r7, #kflag]
    lsl r0, r0, #31
    bpl pl9_2
    mov r0, #0
    strb r0, [r7, #kflag]
    bl pc_clear
pl9_2:
    pop {r4, pc}
    .pool

; stops every macro and lets everything go (the reports come from pc_build)
pc_clear:
    mov r0, #0
    str r0, [r7, #kheld]
    str r0, [r7, #kseen]
    str r0, [r7, #kx]
    str r0, [r7, #ky]
    str r0, [r7, #kwh]      ; both wheels
    strh r0, [r7, #kmmed]
    strb r0, [r7, #kwbit]
    mov r1, r7
    add r1, #kplay
    mov r2, #72
pq_1:
    sub r2, #4
    str r0, [r1, r2]
    cmp r2, #0
    bne pq_1
    bx lr

pc_quiet:                   ; our buttons have no PC job at this moment
    push {lr}
    ldrb r0, [r7, #kflag]
    lsl r0, r0, #31
    bpl pq_2
    mov r0, #0
    strb r0, [r7, #kflag]
    bl pc_clear
    bl pc_build
pq_2:
    pop {pc}

; ---- r0 = button bit, r1 = where to: the four bytes that say what this button does
pc_assign:
    ldr r2, =B
    ldrb r2, [r2, #mon]
    cmp r2, #0
    beq pc_job
    lsl r0, r0, #2          ; the mouse has its own fixed list
    ldr r2, =ms_jobs
    ldr r0, [r2, r0]
    str r0, [r1, #0]
    bx lr
    .pool
pc_job:                     ; the same, always from the profile
    push {lr}
    ldrb r2, [r7, #kprof]
    mov r3, #160
    mul r2, r3
    lsl r0, r0, #2
    add r0, r0, r2
    add r0, #52
    ldr r2, [r7, #kbank]
    add r0, r0, r2
    mov r2, #4
    bl stock_read
    pop {pc}

pc_addkey:                  ; r0 = key, r1 = keyboard report
    cmp r0, #0
    beq pa_2
    mov r3, #2
pa_1:
    ldrb r2, [r1, r3]
    cmp r2, r0
    beq pa_2
    cmp r2, #0
    beq pa_3
    add r3, #1
    cmp r3, #8
    bne pa_1
pa_2:
    bx lr
pa_3:
    strb r0, [r1, r3]
    bx lr

; ---- what the PC should see now: held buttons and running macros together. Notes
;      which report has to go out
pc_build:
    push {r4, r5, r6, lr}
    sub sp, #20             ; 0 keyboard report, 8 media, 12 mouse buttons, 16 one button's job
    mov r0, #0
    str r0, [sp, #0]
    str r0, [sp, #4]
    str r0, [sp, #12]
    ldrh r0, [r7, #kmmed]
    str r0, [sp, #8]
    ldr r4, [r7, #kheld]
    mov r5, #0
pb_1:
    cmp r4, #0
    beq pb_play
    lsl r0, r4, #31
    bpl pb_next
    mov r0, r5
    add r1, sp, #16
    bl pc_assign
    add r3, sp, #16
    ldrb r0, [r3, #0]
    ldrh r1, [r3, #2]
    cmp r0, #1
    beq pb_key
    cmp r0, #2
    beq pb_media
    cmp r0, #3
    bne pb_next
    ldr r2, [sp, #12]
    orr r2, r1
    str r2, [sp, #12]
    b pb_next
pb_media:
    str r1, [sp, #8]
    b pb_next
pb_key:
    ldrb r2, [r3, #1]
    ldr r0, [sp, #0]
    orr r0, r2
    str r0, [sp, #0]
    mov r0, r1
    add r1, sp, #0
    bl pc_addkey
pb_next:
    lsr r4, r4, #1
    add r5, #1
    b pb_1
pb_play:
    mov r6, r7
    add r6, #kplay
    mov r5, #3
pb_2:
    ldrh r0, [r6, #ppos9]
    cmp r0, #0
    beq pb_4
    ldrb r0, [r6, #pmods]
    ldr r1, [sp, #0]
    orr r1, r0
    str r1, [sp, #0]
    ldrb r0, [r6, #pmb]
    ldr r1, [sp, #12]
    orr r1, r0
    str r1, [sp, #12]
    mov r4, #pkeys
pb_3:
    ldrb r0, [r6, r4]
    add r1, sp, #0
    bl pc_addkey
    add r4, #1
    cmp r4, #pkeysend
    bne pb_3
pb_4:
    add r6, #24
    sub r5, #1
    cmp r5, #0
    bne pb_2
    ldrb r3, [r7, #kdirty]
    mov r2, #1
    ldr r0, [sp, #0]
    ldr r1, [r7, #kkb]
    cmp r0, r1
    beq pb_5
    str r0, [r7, #kkb]
    orr r3, r2
pb_5:
    ldr r0, [sp, #4]
    ldr r1, [r7, #kkb2]
    cmp r0, r1
    beq pb_6
    str r0, [r7, #kkb2]
    orr r3, r2
pb_6:
    mov r2, #2
    ldr r0, [sp, #8]
    ldrh r1, [r7, #kmed]
    cmp r0, r1
    beq pb_7
    strh r0, [r7, #kmed]
    orr r3, r2
pb_7:
    mov r2, #4
    ldr r0, [sp, #12]
    ldrb r1, [r7, #kmb]
    cmp r0, r1
    beq pb_8
    strb r0, [r7, #kmb]
    orr r3, r2
pb_8:
    strb r3, [r7, #kdirty]
    add sp, #20
    pop {r4, r5, r6, pc}

; ---- r0 = our buttons that are down now: what changed starts or ends its job
pc_edges:
    push {r4, r5, r6, lr}
    sub sp, #4
    ldr r4, [r7, #kheld]
    str r0, [r7, #kheld]
    mov r6, r0
    eor r4, r0
    cmp r4, #0
    beq pg_out
    mov r5, #0
pg_1:
    lsl r0, r4, #31
    bpl pg_next
    mov r0, r5
    add r1, sp, #0
    bl pc_assign
    add r3, sp, #0
    ldrb r0, [r3, #0]
    ldrh r1, [r3, #2]
    cmp r0, #4
    beq pg_wheel
    cmp r0, #5
    bne pg_next
    mov r0, r5
    lsl r2, r6, #31
    bpl pg_up
    bl pc_start
    b pg_next
pg_up:
    bl pc_letgo
    b pg_next
pg_wheel:
    lsl r2, r6, #31
    bpl pg_next
    strb r1, [r7, #kwdir]
    add r0, r5, #1
    strb r0, [r7, #kwbit]
    mov r0, #0
    strh r0, [r7, #kwt]
    mov r0, r1
    bl pc_notch
pg_next:
    lsr r4, r4, #1
    lsr r6, r6, #1
    add r5, #1
    cmp r4, #0
    bne pg_1
    bl pc_build
pg_out:
    add sp, #4
    pop {r4, r5, r6, pc}

pc_notch:                   ; r0 = 0 up, 1 down, 2 left, 3 right: one step of the wheel
    mov r1, #1
    cmp r0, #0
    beq pn_1
    cmp r0, #3
    beq pn_1
    neg r1, r1
pn_1:
    cmp r0, #2
    bcs pn_2
    ldrh r0, [r7, #kwh]
    add r0, r0, r1
    strh r0, [r7, #kwh]
    bx lr
pn_2:
    ldrh r0, [r7, #khw]
    add r0, r0, r1
    strh r0, [r7, #khw]
    bx lr

pc_repeat:                  ; a wheel button that stays down goes on turning
    ldrb r2, [r7, #kwbit]
    cmp r2, #0
    beq kpt_out
    ldr r0, [r7, #kheld]
    sub r2, #1
    lsr r0, r2
    lsl r0, r0, #31
    bmi kpt_1
    mov r0, #0
    strb r0, [r7, #kwbit]
kpt_out:
    bx lr
kpt_1:
    ldrh r0, [r7, #kwt]
    add r0, #1
    strh r0, [r7, #kwt]
    ldr r1, =400
    cmp r0, r1
    bcc kpt_out
    sub r0, #50
    strh r0, [r7, #kwt]
    push {lr}
    ldrb r0, [r7, #kwdir]
    bl pc_notch
    pop {pc}
    .pool

; ---- macros. r0 = button bit
pc_find:                    ; r0 = button bit -> r3 = its running player or 0
    mov r3, r7
    add r3, #kplay
    mov r2, #3
pf_1:
    push {r2}
    ldrh r2, [r3, #ppos9]
    cmp r2, #0
    beq pf_2
    ldrb r2, [r3, #pbtn]
    cmp r2, r0
    bne pf_2
    pop {r2}
    bx lr
pf_2:
    pop {r2}
    add r3, #24
    sub r2, #1
    cmp r2, #0
    bne pf_1
    mov r3, #0
    bx lr

pc_letgo:                   ; "while held" ends with the button
    push {r6, lr}
    bl pc_find
    cmp r3, #0
    beq pc9_2
    ldrb r0, [r3, #pplay]
    cmp r0, #1
    bne pc9_2
pc9_1:
    mov r6, r3
    bl pc_stop
pc9_2:
    pop {r6, pc}

pc_stop:                    ; r6 = player: ends, everything it holds is let go
    push {lr}
    mov r0, #0
    mov r1, #24
kps_1:
    sub r1, #4
    str r0, [r6, r1]
    cmp r1, #0
    bne kps_1
    strh r0, [r7, #kmmed]
    bl pc_build
    pop {pc}

pc_start:                   ; r0 = button bit, r1 = number of the macro
    push {r4, r5, r6, lr}
    sub sp, #8
    mov r4, r0
    mov r5, r1
    bl pc_find
    cmp r3, #0
    beq pc9_3
    ; runs already: the second press ends an on / off macro, others are not disturbed
    ldrb r0, [r3, #pplay]
    cmp r0, #2
    bne pc9_6
    mov r6, r3
    bl pc_stop
    b pc9_6
pc9_3:
    mov r6, r7
    add r6, #kplay
    mov r1, #3
pc9_4:
    ldrh r0, [r6, #ppos9]
    cmp r0, #0
    beq pc9_5
    add r6, #24
    sub r1, #1
    cmp r1, #0
    bne pc9_4
    b pc9_6                 ; three run already
pc9_5:
    ldr r0, [r7, #kbank]
    add r0, #16
    add r1, sp, #0
    mov r2, #4
    bl stock_read
    add r3, sp, #0
    ldrb r0, [r3, #1]
    cmp r5, r0
    bcs pc9_6
    ldrh r0, [r3, #2]
    lsl r1, r5, #2
    add r0, r0, r1
    ldr r1, [r7, #kbank]
    add r0, r0, r1
    add r1, sp, #0
    mov r2, #4
    bl stock_read
    add r3, sp, #0
    ldrh r0, [r3, #0]
    strh r0, [r6, #ppos9]
    strh r0, [r6, #pbegin]
    ldrb r0, [r3, #2]
    strb r0, [r6, #pplay]
    strb r4, [r6, #pbtn]
    ldr r0, =CLK
    ldr r0, [r0]
    str r0, [r6, #pdue]
pc9_6:
    add sp, #8
    pop {r4, r5, r6, pc}
    .pool

; r0 = milliseconds after the planned moment of the last step, so small delays do not add up
pc_wait:
    ldr r1, =CLK
    ldr r1, [r1]
    ldr r2, [r6, #pdue]
    sub r3, r1, r2
    lsr r3, r3, #20         ; 65 ms
    cmp r3, #0
    beq pw_1
    mov r2, r1              ; too late (the PC did not take the reports): go on from now
pw_1:
    ldr r1, =16000
    mul r0, r1
    add r0, r0, r2
    str r0, [r6, #pdue]
    bx lr
    .pool

; ---- r6 = player: does the steps whose moment has come. A change of a key or
;      button waits until the one before it is on its way
pc_run:
    push {r4, r5, lr}
    sub sp, #8
    mov r4, #12
    add r5, sp, #0
pr_1:
    ldrh r1, [r6, #ppos9]
    cmp r1, #0
    beq pr_out
    ldrb r0, [r7, #kdirty]
    cmp r0, #0
    bne pr_out
    sub r4, #1
    cmp r4, #0
    beq pr_out
    ldr r0, =CLK
    ldr r0, [r0]
    ldr r2, [r6, #pdue]
    sub r0, r0, r2
    cmp r0, #0
    blt pr_out
    ldr r0, =0x4FF8
    cmp r1, r0
    bhi pr_stop
    ldr r0, [r7, #kbank]
    add r0, r0, r1
    mov r1, r5
    mov r2, #8
    bl stock_read
    ldrb r0, [r5, #0]
    cmp r0, #0
    beq pr_end
    cmp r0, #11
    bhi pr_stop
    ldr r1, =pc_len
    ldrb r1, [r1, r0]
    ldrh r2, [r6, #ppos9]
    add r2, r2, r1
    strh r2, [r6, #ppos9]
    ldrb r1, [r5, #1]
    ldrb r2, [r5, #2]
    cmp r0, #9
    bcs pr_time
    bl pc_step
    b pr_1
pr_out:
    add sp, #8
    pop {r4, r5, pc}
pr_end:
    ldrb r0, [r6, #pplay]
    cmp r0, #0
    beq pr_stop
    ldrh r0, [r6, #pbegin]
    strh r0, [r6, #ppos9]
    b pr_1
pr_stop:
    bl pc_stop
    b pr_out
pr_time:
    bne pr_move
    lsl r2, r2, #8
    orr r1, r2
    mov r0, r1
    bl pc_wait
    b pr_1
pr_move:
    cmp r0, #10
    bne pr_far
    lsl r1, r1, #24
    asr r1, r1, #24
    lsl r2, r2, #24
    asr r2, r2, #24
    b pr_add
pr_far:
    lsl r2, r2, #24
    asr r2, r2, #16
    orr r1, r2
    ldrb r0, [r5, #3]
    ldrb r2, [r5, #4]
    lsl r2, r2, #24
    asr r2, r2, #16
    orr r2, r0
pr_add:
    ldr r0, [r7, #kx]
    add r0, r0, r1
    str r0, [r7, #kx]
    ldr r0, [r7, #ky]
    add r0, r0, r2
    str r0, [r7, #ky]
    mov r0, #8
    bl pc_wait
    b pr_1
    .pool
pc_len:
    .byte 0, 3, 3, 3, 2, 2, 2, 2, 2, 3, 3, 5

pc_step:                    ; r6 = player, r0 = step 1..8, r1 and r2 = its values
    push {r4, lr}
    cmp r0, #6
    beq px_wheel
    cmp r0, #7
    beq px_down
    cmp r0, #8
    beq px_up
    cmp r0, #4
    beq px_click
    cmp r0, #5
    beq px_unclick
    cmp r0, #3
    beq px_media
    cmp r0, #2
    beq px_keyup
    ldrb r0, [r6, #pmods]
    orr r0, r1
    strb r0, [r6, #pmods]
    cmp r2, #0
    beq px_build
    mov r0, r2
    mov r1, r6
    add r1, #pkeys
    sub r1, #2              ; the same search as in a report
    bl pc_addkey
px_build:
    bl pc_build
px_out:
    pop {r4, pc}
px_keyup:
    ldrb r0, [r6, #pmods]
    bic r0, r1
    strb r0, [r6, #pmods]
    cmp r2, #0
    beq px_build
    mov r3, #pkeys
    mov r4, #0
px_1:
    ldrb r0, [r6, r3]
    cmp r0, r2
    bne px_2
    strb r4, [r6, r3]
px_2:
    add r3, #1
    cmp r3, #pkeysend
    bne px_1
    b px_build
px_media:
    lsl r2, r2, #8
    orr r1, r2
    strh r1, [r7, #kmmed]
    b px_build
px_click:
    ldrb r0, [r6, #pmb]
    orr r0, r1
    strb r0, [r6, #pmb]
    b px_build
px_unclick:
    ldrb r0, [r6, #pmb]
    bic r0, r1
    strb r0, [r6, #pmb]
    b px_build
px_wheel:
    mov r0, r1
    bl pc_notch
    b px_out
px_down:
    mov r0, #1
    lsl r0, r1
    ldr r2, [r6, #ppad]
    orr r2, r0
    str r2, [r6, #ppad]
    b px_out
px_up:
    mov r0, #1
    lsl r0, r1
    ldr r2, [r6, #ppad]
    bic r2, r0
    str r2, [r6, #ppad]
    b px_out

; ---- controller buttons that macros hold: the game sees them like real ones
pc_pad:
    mov r3, r7
    add r3, #kplay
    ldr r0, [r3, #ppad]
    add r3, #24
    ldr r1, [r3, #ppad]
    orr r0, r1
    add r3, #24
    ldr r1, [r3, #ppad]
    orr r0, r1
    cmp r0, #0
    beq pj_2
    mov r3, #0xFF
    lsl r2, r0, #17
    bpl pj_1
    strb r3, [r6, #0]
pj_1:
    lsl r2, r0, #16
    bpl pj_3
    strb r3, [r6, #1]
pj_3:
    ldr r1, =0xC000
    bic r0, r1
    sub r6, #4
    ldr r1, [r6, #0]
    orr r1, r0
    str r1, [r6, #0]
    add r6, #4
    ldr r1, =IDLE
    mov r3, #0
    strh r3, [r1]
pj_2:
    bx lr
    .pool

; ---- one report, when the PC has taken the one before. -> r0 = 0: no change of a
;      key or button waits any more
pc_send:
    push {r4, r5, lr}
    ldr r4, =W
    ldrb r0, [r4, #wpath]
    cmp r0, #2
    beq ws_send
    ldr r4, =EP
    ldrb r0, [r4, #0x12]
    lsl r0, r0, #31
    bmi sn_out
    ldrb r5, [r7, #kdirty]
    lsl r0, r5, #29
    bmi sn_mouse
    lsl r0, r5, #30
    cmp r0, #0
    beq sn_moves
    ; a cursor that never stops must not keep the keys waiting (a macro keeps its
    ; order: movement first)
    ldr r0, =B
    ldrb r0, [r0, #mon]
    cmp r0, #0
    bne sn_first
sn_moves:
    ldr r0, [r7, #kx]
    ldr r1, [r7, #ky]
    orr r0, r1
    ldr r1, [r7, #kwh]
    orr r0, r1
    cmp r0, #0
    bne sn_mouse
sn_first:
    mov r3, #0
    lsl r0, r5, #31
    bmi sn_keys
    lsl r0, r5, #30
    bpl sn_out
    strb r3, [r4, #2]
    mov r5, #2
    strb r5, [r4, #0x0A]
    ldrh r0, [r7, #kmed]
    strb r0, [r4, #0x0A]
    lsr r0, r0, #8
    strb r0, [r4, #0x0A]
    b sn_go
sn_keys:
    strb r3, [r4, #2]
    mov r5, #1
    strb r5, [r4, #0x0A]
    mov r2, #kkb
sn_1:
    ldrb r0, [r7, r2]
    strb r0, [r4, #0x0A]
    add r2, #1
    cmp r2, #kkbend
    bne sn_1
    b sn_go
sn_mouse:
    mov r3, #0
    strb r3, [r4, #2]
    mov r0, #3
    strb r0, [r4, #0x0A]
    ldrb r0, [r7, #kmb]
    strb r0, [r4, #0x0A]
    mov r5, #kx
    bl sn_axis
    mov r5, #ky
    bl sn_axis
    mov r5, #kwh
    bl sn_wheel
    mov r5, #khw
    bl sn_wheel
    mov r5, #4
sn_go:
    mov r0, #1
    strb r0, [r4, #0x12]
    ldrb r0, [r7, #kdirty]
    bic r0, r5
    strb r0, [r7, #kdirty]
sn_out:
    ldrb r0, [r7, #kdirty]
    pop {r4, r5, pc}
sn_axis:                    ; r5 = which movement: as much as fits, the rest next time
    push {lr}
    bl sn_far
    strb r1, [r4, #0x0A]
    lsr r1, r1, #8
    strb r1, [r4, #0x0A]
    pop {pc}
sn_wheel:
    push {lr}
    bl sn_near
    strb r1, [r4, #0x0A]
    pop {pc}
sn_far:                     ; -> r1
    ldr r0, [r7, r5]
    mov r1, r0
    ldr r2, =32767
    cmp r1, r2
    ble sn_2
    mov r1, r2
sn_2:
    neg r2, r2
    cmp r1, r2
    bge sn_3
    mov r1, r2
sn_3:
    sub r0, r0, r1
    str r0, [r7, r5]
    bx lr
sn_near:                    ; -> r1
    ldrh r0, [r7, r5]
    lsl r0, r0, #16
    asr r0, r0, #16
    mov r1, r0
    mov r2, #127
    cmp r1, r2
    ble sn_4
    mov r1, r2
sn_4:
    neg r2, r2
    cmp r1, r2
    bge sn_5
    mov r1, r2
sn_5:
    sub r0, r0, r1
    strh r0, [r7, r5]
    bx lr
    .pool

; ---- the same without the cable: one message for the dongle, when the one before
;      has arrived there. Rest of pc_send, r4 = W
;      0 mark, 4 number, 5 mouse buttons, 6 media, 8 keyboard report, 16 dx, 18 dy, 20 wheel, 21
;      side wheel. The levels are always complete, only movement adds up
ws_hello:                   ; the greeting is a message like the others, with nothing pressed
    push {r4, r5, lr}
    ldr r4, =W
    b ws_2
ws_send:
    ldrb r0, [r4, #wbusy]
    cmp r0, #0
    beq ws_new
    ldr r2, =PUT9
    ldr r0, [r2, #0]
    ldr r1, [r2, #4]
    cmp r0, r1
    bne ws_out              ; still waiting to be sent
    cmp r0, #0
    beq ws_again            ; the connection was lost in between, and with it the message
    ldr r2, =SLOT9          ; is it ours that was sent, or did an answer for the PC take its place?
    ldr r3, =WMSG
    mov r1, #0
ws_1:
    ldrb r0, [r2, r1]
    ldrb r5, [r3, r1]
    cmp r0, r5
    bne ws_again
    add r1, #1
    cmp r1, #5
    bne ws_1
    mov r0, #0
    strb r0, [r4, #wbusy]
    ; one more waits in the dongle, until its next answer says how many really do
    ldrb r0, [r4, #wroom]
    add r0, #1
    strb r0, [r4, #wroom]
ws_new:
    ldrb r5, [r7, #kdirty]
    cmp r5, #0
    bne ws_any
    ; the cursor alone: only when the PC took the last movement. Messages without a
    ; break would leave no room for the
    ldr r0, =B
    ; dongle's answers, pile up there and get lost. What moves meanwhile goes with the next one
    ldrb r0, [r0, #mon]
    cmp r0, #0
    beq ws_any
    ldrb r0, [r4, #wroom]
    cmp r0, #0
    bne ws_out
ws_any:
    ldr r0, [r7, #kx]
    orr r5, r0
    ldr r0, [r7, #ky]
    orr r5, r0
    ldr r0, [r7, #kwh]
    orr r5, r0
    cmp r5, #0
    bne ws_2
    ; nothing new. While something is held the dongle hears it again ten times a
    ; second, otherwise it would let go
    ldr r5, [r7, #kkb]
    ldr r0, [r7, #kkb2]
    orr r5, r0
    ldrh r0, [r7, #kmed]
    orr r5, r0
    ldrb r0, [r7, #kmb]
    orr r5, r0
    cmp r5, #0
    beq ws_out
    ldr r0, =CLK
    ldr r0, [r0]
    ldr r1, [r4, #wlast]
    sub r0, r0, r1
    ldr r1, =1600000
    cmp r0, r1
    bcc ws_out
ws_2:
    bl ws_free
    cmp r0, #0
    beq ws_out
    ldr r3, =WMSG
    ldr r0, =MARK10
    str r0, [r3, #0]
    ldrb r0, [r4, #wseq]
    add r0, #1
    strb r0, [r4, #wseq]
    strb r0, [r3, #4]
    ldrb r0, [r7, #kmb]
    strb r0, [r3, #5]
    ldrh r0, [r7, #kmed]
    strh r0, [r3, #6]
    ldr r0, [r7, #kkb]
    str r0, [r3, #8]
    ldr r0, [r7, #kkb2]
    str r0, [r3, #12]
    mov r5, #kx
    bl sn_far
    strh r1, [r3, #16]
    mov r5, #ky
    bl sn_far
    strh r1, [r3, #18]
    mov r5, #kwh
    bl sn_near
    strb r1, [r3, #20]
    mov r5, #khw
    bl sn_near
    strb r1, [r3, #21]
    mov r0, #0
    strh r0, [r3, #22]
    strb r0, [r7, #kdirty]
    b ws_post
ws_again:
    bl ws_free
    cmp r0, #0
    beq ws_out
ws_post:
    mov r0, #1
    strb r0, [r4, #wbusy]
    ldr r0, =CLK
    ldr r0, [r0]
    str r0, [r4, #wlast]
    mov r0, #24
    ldr r1, =WMSG
    bl stock_radio
    mov r0, #4
    mov r1, #0
    mov r2, #0
    mov r3, #0
    bl stock_queue
ws_out:
    ldrb r0, [r7, #kdirty]
    pop {r4, r5, pc}
    .pool

; ---- r4 = W -> r0 = 1: a message can go out now. Never while a question or an answer
;      of the PC is on its way: both use the same single place,
;      and a second "send it" without a message in that place would stop all later answers
ws_free:
    push {r5, lr}
    ldrb r0, [r4, #wroom]   ; how many of our messages the dongle could not hand to the PC yet
    cmp r0, #3
    bcs wf_no
    ldr r2, =PUT9
    ldr r0, [r2, #0]
    ldr r1, [r2, #4]
    cmp r0, r1
    bne wf_no
    ldr r2, =TAKEN9
    ldr r1, [r2, #0]
    ldr r2, [r2, #4]        ; the list of what goes out next: 4 places of 20 bytes
    sub r0, r2, r1
    cmp r0, #3
    bhi wf_no
    ldr r3, =QUEUE9
wf_1:
    cmp r1, r2
    beq wf_yes
    mov r0, #3
    and r0, r1
    mov r5, #20
    mul r0, r5
    ldrb r0, [r3, r0]
    cmp r0, #3
    beq wf_no
    cmp r0, #4
    beq wf_no
    add r1, #1
    b wf_1
wf_yes:
    mov r0, #1
    pop {r5, pc}
wf_no:
    mov r0, #0
    pop {r5, pc}
    .pool

; ---- inside the stock handler for the dongle's answers, after their sum was
;      checked: r4 = answer. The original leaves [5] and [6] at 0
rx_hook:
    push {r0, r1, lr}
    ldr r1, =W
    ldrb r0, [r4, #5]
    strb r0, [r1, #wmark]
    ldrb r0, [r4, #6]
    strb r0, [r1, #wroom]
    ldr r0, =CLK
    ldr r0, [r0]
    str r0, [r1, #wheard]
    ldrb r2, [r4, #1]       ; the two stock instructions that were here
    ldr r3, =0x846189
    pop {r0, r1, pc}
    .pool

; ---- every 30 ms: which profile is in use, and is there something for it in our
;      memory? (found by its name, wherever the app puts it)
pc_prof:
    push {r4, r5, r6, r7, lr}
    sub sp, #36
    ldr r7, =K
    ldr r0, [r7, #kbank]
    cmp r0, #0
    beq po_none
    bl stock_slot
    lsl r0, r0, #24
    lsr r0, r0, #24
    cmp r0, #3
    bcs po_none
    ldr r4, =NAMES9
    lsl r0, r0, #5
    add r4, r4, r0
    mov r1, #0
    mov r2, #0
po_1:
    ldr r3, [r4, r2]
    lsl r0, r1, #5
    add r1, r1, r0
    add r1, r1, r3
    add r2, #4
    cmp r2, #32
    bne po_1
    ldr r0, [r7, #khash]
    cmp r0, r1
    beq po_out
    mov r6, r1
    bl po_drop
    str r6, [r7, #khash]
    ldr r0, [r7, #kbank]
    add r0, #16
    add r1, sp, #0
    mov r2, #4
    bl stock_read
    add r3, sp, #0
    ldrb r5, [r3, #0]       ; number of profiles
    mov r6, #0
po_2:
    cmp r6, r5
    bcs po_out
    mov r0, #160
    mul r0, r6
    add r0, #20
    ldr r1, [r7, #kbank]
    add r0, r0, r1
    add r1, sp, #0
    mov r2, #32
    bl stock_read
    add r3, sp, #0
    mov r2, #0
po_3:
    ldr r0, [r3, r2]
    ldr r1, [r4, r2]
    cmp r0, r1
    bne po_4
    add r2, #4
    cmp r2, #32
    bne po_3
    b po_found
po_4:
    add r6, #1
    b po_2
po_none:
    ldrb r0, [r7, #kprof]
    cmp r0, #0xFF
    beq po_none2
    bl po_drop
po_none2:
    mov r0, #0
    str r0, [r7, #khash]
po_out:
    add sp, #36
    pop {r4, r5, r6, r7, pc}
po_found:
    strb r6, [r7, #kprof]
    mov r4, #0
    mov r5, #0
po_5:
    mov r0, r5
    add r1, sp, #0
    bl pc_job
    add r3, sp, #0
    ldrb r0, [r3, #0]
    cmp r0, #0
    beq po_6
    cmp r0, #5
    bhi po_6
    mov r0, #1
    lsl r0, r5
    orr r4, r0
po_6:
    add r5, #1
    cmp r5, #32
    bne po_5
    str r4, [r7, #kmap]
    b po_out
po_drop:                    ; the profile in use so far ends
    push {lr}
    bl pc_quiet
    mov r0, #0xFF
    strb r0, [r7, #kprof]
    mov r0, #0
    str r0, [r7, #kmap]
    pop {pc}
    .pool

; ---- while starting: the newest whole bank
pc_load:
    push {r4, r5, r6, r7, lr}
    ldr r7, =K
    mov r0, #0
    mov r1, #0
klo_1:
    str r0, [r7, r1]
    add r1, #4
    cmp r1, #0x80
    bne klo_1
    mov r0, #0xFF
    strb r0, [r7, #kprof]
    ldr r0, =BANK1
    bl bank_check
    mov r4, r0
    mov r5, r1
    ldr r0, =BANK2
    bl bank_check
    mov r6, r1
    cmp r0, #0
    beq klo_2
    ldr r0, =BANK2
    cmp r4, #0
    beq lo_3
    sub r6, r6, r5
    cmp r6, #0
    bgt lo_3
klo_2:
    cmp r4, #0
    beq lo_4
    ldr r0, =BANK1
lo_3:
    str r0, [r7, #kbank]
lo_4:
    pop {r4, r5, r6, r7, pc}
    .pool

bank_check:                 ; r0 = bank -> r0 = 1: whole and undamaged, r1 = its number
    push {r4, r5, r6, r7, lr}
    sub sp, #36
    mov r4, r0
    add r1, sp, #0
    mov r2, #16
    bl stock_read
    ldr r0, [sp, #0]
    ldr r1, =MARK9
    cmp r0, r1
    bne bc_bad
    ldr r5, [sp, #4]
    lsl r0, r5, #30
    cmp r0, #0
    bne bc_bad
    cmp r5, #4
    bcc bc_bad
    ldr r0, =0x4FF0
    cmp r5, r0
    bhi bc_bad
    ldr r7, [sp, #8]
    ldr r6, [sp, #12]
    str r6, [sp, #32]
    lsl r0, r6, #5
    add r6, r6, r0
    add r6, r6, r5
    add r4, #16
bc_1:
    mov r0, r4
    add r1, sp, #0
    mov r2, #32
    bl stock_read
    mov r3, #0
bc_2:
    add r0, sp, #0
    ldr r1, [r0, r3]
    lsl r2, r6, #5
    add r6, r6, r2
    add r6, r6, r1
    add r3, #4
    sub r5, #4
    cmp r5, #0
    beq bc_3
    cmp r3, #32
    bne bc_2
    add r4, #32
    b bc_1
bc_3:
    cmp r6, r7
    bne bc_bad
    mov r0, #1
    ldr r1, [sp, #32]
    b bc_out
bc_bad:
    mov r0, #0
    mov r1, #0
bc_out:
    add sp, #36
    pop {r4, r5, r6, r7, pc}
    .pool

; ---- instead of one stock command handler: r0 = the 16 bytes at the front, r1 =
;      the whole message, r2 = 0 cable, 1 radio.
;      Only messages with the word KEY9 are ours: [6] what to do, [7] word, [0xB] choice /
;      result, [0xC] where, [4] how many bytes, data from [0x10]
cmd_hook:
    push {r4, r5, r6, r7, lr}
    sub sp, #8              ; 0 word, 4 radio?
    mov r4, r0
    mov r5, r1
    str r2, [sp, #4]
    ldrh r0, [r4, #0]
    ldr r1, =0x121
    cmp r0, r1
    bne cm_stock
    add r0, sp, #0
    add r1, r4, #7
    mov r2, #4
    bl stock_copy
    ldr r0, [sp, #0]
    ldr r1, =WORD9
    cmp r0, r1
    beq cm_ours
cm_stock:
    mov r0, r4
    mov r1, r5
    ldr r2, [sp, #4]
    bl stock_info
    b cm_out
cm_ours:
    ldr r7, =K
    ldrb r6, [r4, #6]
    bl cm_do
cm_out:
    add sp, #8
    pop {r4, r5, r6, r7, pc}
    .pool

; r4 = front, r5 = message, r6 = what to do, r7 = K. [caller's sp+4] = radio?
cm_do:
    push {lr}
    ; 0 answer (0x40), 0x40 data (0x28), 0x68 where, 0x6C how many, 0x70 result
    sub sp, #0x74
    mov r0, #0
    mov r1, #0x40
cd_1:
    add r2, sp, #0
    str r0, [r2, r1]
    add r1, #4
    cmp r1, #0x68
    bne cd_1
    ldrh r0, [r4, #0x0C]
    str r0, [sp, #0x68]
    ldrh r1, [r4, #4]
    str r1, [sp, #0x6C]
    mov r2, #1              ; result 1 = refused
    str r2, [sp, #0x70]
    cmp r1, #0x28
    bhi cd_none
    add r2, r0, r1          ; never outside the bank
    mov r3, #5
    lsl r3, r3, #12
    cmp r2, r3
    bhi cd_none
    cmp r6, #0
    beq cd_state
    cmp r6, #1
    beq cd_erase
    cmp r6, #2
    beq cd_write
    cmp r6, #3
    beq cd_read
    cmp r6, #4
    beq cd_commit
cd_none:
    mov r0, #0
    str r0, [sp, #0x6C]
    b cd_answer

; version, active, profile, slot | the 16 bytes at the front of the bank in use |
; way to the PC: 0 none, 1 cable, 2 dongle; the dongle's sign
cd_state:
    add r1, sp, #0x40
    mov r0, #11
    strb r0, [r1, #0]
    ldrb r0, [r7, #kflag]
    strb r0, [r1, #1]
    ldrb r0, [r7, #kprof]
    strb r0, [r1, #2]
    bl stock_slot
    add r1, sp, #0x40
    strb r0, [r1, #3]
    ldr r0, [r7, #kbank]
    cmp r0, #0
    beq cd_2
    add r1, sp, #0x44
    mov r2, #16
    bl stock_read
cd_2:
    ldr r2, =W
    add r1, sp, #0x54
    ldrb r0, [r2, #wpath]
    strb r0, [r1, #0]
    ldrb r0, [r2, #wmark]
    strb r0, [r1, #1]
    mov r0, #24
    str r0, [sp, #0x6C]
    b cd_good

cd_erase:                   ; "where" = 0..4: one 4 KB page of the bank that is not in use
    ldr r0, [sp, #0x68]
    cmp r0, #5
    bcs cd_none
    lsl r1, r0, #12
    bl cm_other
    add r0, r0, r1
    bl flash_erase
    mov r0, #0
    str r0, [sp, #0x6C]
    b cd_good

cd_write:
    ldr r2, [sp, #0x6C]
    cmp r2, #0
    beq cd_none
    ldr r0, [sp, #0x68]     ; a piece must not cross a border of 256 bytes
    lsl r1, r0, #24
    lsr r1, r1, #24
    add r1, r1, r2
    mov r3, #1
    lsl r3, r3, #8
    cmp r1, r3
    bhi cd_none
    add r0, sp, #0x40
    mov r1, r5
    add r1, #0x10
    bl stock_copy
    bl cm_other
    ldr r1, [sp, #0x68]
    add r0, r0, r1
    ldr r1, [sp, #0x6C]
    add r2, sp, #0x40
    bl flash_write
    b cd_back               ; the answer carries what is really there now

cd_read:
    ldrb r0, [r4, #0x0B]
    cmp r0, #1
    bne cd_back
    ldr r0, [r7, #kbank]
    cmp r0, #0
    beq cd_none
    b cd_3
cd_back:
    bl cm_other
cd_3:
    ldr r1, [sp, #0x68]
    add r0, r0, r1
    add r1, sp, #0x40
    ldr r2, [sp, #0x6C]
    cmp r2, #0
    beq cd_good
    bl stock_read
    b cd_good

cd_commit:                  ; use the other bank from now on, if it is whole and newer
    bl cm_other
    bl bank_check
    cmp r0, #0
    beq cd_none
    mov r6, r1
    ldr r0, [r7, #kbank]
    cmp r0, #0
    beq cd_4
    add r0, #12
    add r1, sp, #0x40
    mov r2, #4
    bl stock_read
    ldr r0, [sp, #0x40]
    mov r1, #0
    str r1, [sp, #0x40]
    sub r0, r6, r0
    cmp r0, #0
    ble cd_none
cd_4:
    bl po_drop
    mov r0, #0
    str r0, [r7, #khash]
    bl cm_other
    str r0, [r7, #kbank]
    mov r0, #0
    str r0, [sp, #0x6C]
cd_good:
    mov r0, #0
    str r0, [sp, #0x70]
cd_answer:
    ldr r0, [sp, #0x70]
    strb r0, [r4, #0x0B]
    ldr r0, [sp, #0x6C]
    strh r0, [r4, #4]
    mov r0, r4
    add r1, sp, #0
    bl stock_answer
    add r0, sp, #0x10
    add r0, #1
    add r1, sp, #0x40
    mov r2, #0x28
    bl stock_copy
    ldr r2, [sp, #0x7C]     ; 0x74 + 4 + 4: came by radio?
    lsl r2, r2, #24
    cmp r2, #0
    bne cd_radio
    add r0, sp, #0
    mov r1, #0x3F
    mov r2, #2
    bl stock_reply
    b cd_end
cd_radio:
    ldr r0, [sp, #0x6C]
    add r0, #0x11
    add r1, sp, #0
    bl stock_radio
cd_end:
    add sp, #0x74
    pop {pc}
cm_other:                   ; -> r0 = the bank that is not in use (keeps r1)
    push {r1}
    ldr r0, [r7, #kbank]
    ldr r1, =BANK1
    cmp r0, r1
    beq co_1
    mov r0, r1
    pop {r1}
    bx lr
co_1:
    ldr r0, =BANK2
    pop {r1}
    bx lr
    .pool
