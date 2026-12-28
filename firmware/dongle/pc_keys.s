; ==== the dongle's part: hands the controller's keys and mouse movements to the PC ====
;
; D = our own memory above everything the original uses. The queue holds 8 messages of 20 bytes:
;   0 number, 1 mouse buttons, 2 media, 4 keyboard report (8), 12 dx, 14 dy, 16 wheel, 17 side wheel
; Nothing here runs while the dongle starts or talks to the PC. The program in the flash
; memory calls us only when a controller has sent a whole message:
; d_take in the radio interrupt, d_first in the main loop. The first marked message (the
; controller's greeting) puts d_usb into the main loop, in the
; copy of the program that is in the RAM: pulling the dongle out and putting it in
; again always gives the original behaviour back.

; ---- in the radio interrupt, instead of the question "is a question of the PC
;      waiting?" when a whole message has arrived. r0 = 0: drop it
d_take:
    push {r4, r5, lr}
    ldr r4, =INBOX          ; 0 length, 4 data
    ldrb r0, [r4, #0]
    cmp r0, #24
    bne dt_stock
    ldr r0, [r4, #4]
    ldr r1, =MARK10
    cmp r0, r1
    bne dt_stock
    ldr r5, =D
    ldr r0, [r5, #dmagic]
    ldr r1, =MAGIC
    cmp r0, r1
    beq dt_on
    mov r0, #1              ; the greeting: for the main loop
    pop {r4, r5, pc}
dt_on:
    ldr r3, =CLK
    ldr r3, [r3]
    mov r1, #dany
    ldr r2, [r5, r1]
    str r3, [r5, r1]
    sub r2, r3, r2
    ldrb r0, [r4, #8]
    ; the same number again within a second: our "arrived" was lost on the way, it is here already.
    ldr r1, =16000000
    ; (that does not count as hearing from the controller: what it says may be old)
    cmp r2, r1
    bcs dt_new
    ldrb r1, [r5, #dseq]
    cmp r0, r1
    beq dt_none
dt_new:
    strb r0, [r5, #dseq]
    str r3, [r5, #dheard]
    ldrb r0, [r5, #dready]
    cmp r0, #0
    beq dt_none
    ldrb r3, [r5, #dput]
    ldrb r1, [r5, #dtaken]
    sub r1, r3, r1
    lsl r1, r1, #24
    lsr r1, r1, #24
    cmp r1, #8
    bcc dt_room
    sub r3, #1              ; full (the controller stops long before that): the newest one counts
dt_room:
    mov r0, #7
    and r0, r3
    mov r1, #20
    mul r0, r1
    add r0, #dqueue
    add r0, r0, r5
    add r4, #8
    mov r2, #0
dt_1:
    ldr r1, [r4, r2]
    str r1, [r0, r2]
    add r2, #4
    cmp r2, #20
    bne dt_1
    add r3, #1
    strb r3, [r5, #dput]
dt_none:
    mov r0, #0
    pop {r4, r5, pc}
dt_stock:
    bl stock_question
    pop {r4, r5, pc}
    .pool

; ---- in the main loop, instead of the same question for a message that the
;      interrupt left there. r0 = 0: nothing for the PC
d_first:
    push {r4, r5, lr}
    ldr r4, =INBOX
    ldrb r0, [r4, #0]
    cmp r0, #24
    bne df_stock
    ldr r0, [r4, #4]
    ldr r1, =MARK10
    cmp r0, r1
    bne df_stock
    ldr r4, =D
    ldr r0, [r4, #dmagic]
    ldr r5, =MAGIC
    cmp r0, r5
    beq df_none
    mov r0, #0              ; our memory
    mov r2, #DSIZE
df_0:
    sub r2, #4
    str r0, [r4, r2]
    cmp r2, #0
    bne df_0
    ; the original's report sender waits without end until the PC took the last
    ; keyboard report (it never sends one itself). No more waiting
    ldr r1, =RAMWAIT
    ldr r0, =NOWAIT
    strh r0, [r1, #0]
    ldr r1, =RAMCALL        ; "bl stock_usb" -> "bl d_usb"
    ldr r0, =CALL1
    strh r0, [r1, #0]
    ldr r0, =CALL2
    strh r0, [r1, #2]
    str r5, [r4, #dmagic]
df_none:
    mov r0, #0
    pop {r4, r5, pc}
df_stock:
    bl stock_question
    pop {r4, r5, pc}
    .pool

; ---- every pass of the main loop after the greeting, before the original's own USB sender
d_usb:
    push {r4, r5, r6, r7, lr}
    ldr r4, =D
    ldr r5, =EP
    ; a controller is there, the PC knows us as its game controller and keyboard, and is awake
    ldr r0, =MODE
    ldrb r0, [r0]
    cmp r0, #0
    bne du_not
    ldr r0, =HIDUP
    ldrb r0, [r0]
    cmp r0, #2
    bne du_not
    ldr r0, =ASLEEP
    ldrb r0, [r0]
    cmp r0, #1
    beq du_not
    ldrb r0, [r4, #dready]
    cmp r0, #0
    bne du_2
    ldrb r0, [r4, #dput]
    strb r0, [r4, #dtaken]
    mov r0, #1
    strb r0, [r4, #dready]
du_2:
    ldrb r0, [r4, #dput]
    ldrb r1, [r4, #dtaken]
    sub r7, r0, r1
    lsl r7, r7, #24
    lsr r7, r7, #24         ; r7 = messages that wait
    ; two bytes of every answer to the controller that the original leaves at 0:
    ; what we are, and how much still waits
    ldr r1, =ANSWER
    mov r0, #SIGN
    strb r0, [r1, #5]
    strb r7, [r1, #6]
    ldrb r0, [r5, #0x12]
    lsl r0, r0, #31
    bmi du_end              ; the PC has not taken the last report yet
    cmp r7, #0
    beq du_idle
    ldrb r0, [r4, #dtaken]
    mov r1, #7
    and r0, r1
    mov r1, #20
    mul r0, r1
    add r0, #dqueue
    add r6, r4, r0
    bl d_report
    cmp r0, #0
    bne du_end
    ldrb r0, [r4, #dtaken]
    add r0, #1
    strb r0, [r4, #dtaken]
    b du_2
; something is still held, but the controller was not heard for half a second: let go
du_idle:
    ldr r0, [r4, #ckb]
    ldr r1, [r4, #ckb2]
    orr r0, r1
    ldrh r1, [r4, #cmed]
    orr r0, r1
    ldrb r1, [r4, #cmb]
    orr r0, r1
    cmp r0, #0
    beq du_end
    ; (this one first: a message may arrive in between, and "heard" must never be later than "now")
    ldr r1, [r4, #dheard]
    ldr r0, =CLK
    ldr r0, [r0]
    sub r0, r0, r1
    ldr r1, =T_SILENT
    cmp r0, r1
    bcc du_end
    mov r6, r4
    add r6, #dzero
    bl d_report
    b du_end
du_not:                     ; no PC (any more): forget what waits
    ldrb r0, [r4, #dready]
    cmp r0, #0
    beq du_end
    ; a report was not taken, or something is held: nobody knows what the PC
    ; believes. When it is back it gets "nothing pressed" first
    ldrb r0, [r5, #0x12]
    ldr r1, [r4, #ckb]
    orr r0, r1
    ldr r1, [r4, #ckb2]
    orr r0, r1
    ldrh r1, [r4, #cmed]
    orr r0, r1
    ldrb r1, [r4, #cmb]
    orr r0, r1
    cmp r0, #0
    beq du_5
    mov r0, #1
    str r0, [r4, #ckb]
    strh r0, [r4, #cmed]
    strb r0, [r4, #cmb]
du_5:
    mov r0, #0
    strb r0, [r4, #dready]
    ldr r1, =ANSWER
    strb r0, [r1, #5]
    strb r0, [r1, #6]
    strb r0, [r5, #0x12]
    ldrb r0, [r4, #dput]
    strb r0, [r4, #dtaken]
du_end:
    bl stock_usb
    pop {r4, r5, r6, r7, pc}
    .pool

; ---- r6 = message: sends the first report that differs from what the PC knows. ->
;      r0 = 0: there is none (any more)
d_report:
    mov r3, #0
    ldrb r0, [r6, #1]
    ldrb r1, [r4, #cmb]
    eor r0, r1
    ldr r1, [r6, #12]
    orr r0, r1
    ldrh r1, [r6, #16]
    orr r0, r1
    cmp r0, #0
    beq dr_keys
    strb r3, [r5, #2]
    mov r0, #3
    strb r0, [r5, #0x0A]
    ldrb r0, [r6, #1]
    strb r0, [r4, #cmb]
    strb r0, [r5, #0x0A]
    mov r2, #12
dr_1:
    ldrb r0, [r6, r2]
    strb r0, [r5, #0x0A]
    add r2, #1
    cmp r2, #18
    bne dr_1
    str r3, [r6, #12]
    strh r3, [r6, #16]
    b dr_go
dr_keys:
    ldr r0, [r6, #4]
    ldr r1, [r4, #ckb]
    eor r0, r1
    ldr r1, [r6, #8]
    ldr r2, [r4, #ckb2]
    eor r1, r2
    orr r0, r1
    cmp r0, #0
    beq dr_media
    ldr r0, [r6, #4]
    str r0, [r4, #ckb]
    ldr r0, [r6, #8]
    str r0, [r4, #ckb2]
    strb r3, [r5, #2]
    mov r0, #1
    strb r0, [r5, #0x0A]
    mov r2, #4
dr_2:
    ldrb r0, [r6, r2]
    strb r0, [r5, #0x0A]
    add r2, #1
    cmp r2, #12
    bne dr_2
    b dr_go
dr_media:
    ldrh r0, [r6, #2]
    ldrh r1, [r4, #cmed]
    cmp r0, r1
    beq dr_none
    strh r0, [r4, #cmed]
    strb r3, [r5, #2]
    mov r1, #2
    strb r1, [r5, #0x0A]
    strb r0, [r5, #0x0A]
    lsr r0, r0, #8
    strb r0, [r5, #0x0A]
dr_go:
    mov r0, #1
    strb r0, [r5, #0x12]
    bx lr
dr_none:
    mov r0, #0
    bx lr
