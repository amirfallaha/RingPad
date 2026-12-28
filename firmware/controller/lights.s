; ==== the light rings: percentage, red warning, settings of the light patterns ====

; ---- called instead of the stock status sender, every pass of the main loop
loop_hook:
    push {r4, r5, r6, r7, lr}
    ldr r4, =S
    ldr r5, =CMD4T
    ldr r0, [r5]
    ldr r6, =CLK
    ldr r1, [r6]
    sub r1, r1, r0
    ldr r2, =480000
    cmp r1, r2
    bls lh_send
    bl tick                 ; same 30 ms moment as the stock status message
    bl pc_prof
lh_send:
    ldr r7, =RAW
    ldr r6, [r7]
    ldrb r0, [r4, #active]
    cmp r0, #0
    beq lh_stock
    ldr r0, [r4, #fwd]
    cmp r0, #0
    bne lh_put
    mov r1, #1              ; hide Star from the second chip
    lsl r1, r1, #16
    mov r0, r6
    bic r0, r1
lh_put:
    str r0, [r7]
lh_stock:
    ldr r1, =B
    ldrb r1, [r1, #virt]
    cmp r1, #0
    bne lh_virt
    bl stock_status
    b lh_2
; reminder while switched off or in the dock: the second chip must believe "on" to light the rings
lh_virt:
    ldr r5, =PWR
    ldrb r0, [r5]
    push {r0}
    mov r1, #1
    strb r1, [r5]
    bl stock_status
    pop {r0}
    strb r0, [r5]
lh_2:
    str r6, [r7]            ; everything else still sees the real buttons
    bl send
    pop {r4, r5, r6, r7, pc}
    .pool

; ---- while starting, instead of one stock call: clear our memory, read what was saved
init_hook:
    push {r4, lr}
    bl stock_start
    ldr r4, =B
    mov r1, #0
    mov r2, #0
in_1:
    str r1, [r4, r2]
    add r2, #4
    cmp r2, #0xD8           ; (the profile copy and its mark come after this)
    bne in_1
    ldr r4, =S
    bl prefs_load
    bl rec_load
    bl pc_load
    pop {r4, pc}
    .pool

; ---- every 30 ms. r4 = state, r5 = mode, r6 = percent, r7 = B
tick:
    push {r4, r5, r6, r7, lr}
    mov r0, #0
    str r0, [r4, #fwd]
    strb r0, [r4, #sent]
    ldr r7, =B
    ldr r1, =TEST
    ldrb r1, [r1]
    cmp r1, #0
    bne tk_off
    bl alarm
    ldr r1, =PWR
    ldrb r1, [r1]
    cmp r1, #1
    beq tk_on
    ; switched off, or in the dock: only the reminder may still light the rings
    bl leave
    mov r0, #3
    strb r0, [r4, #sm]
    mov r0, #0
    strb r0, [r4, #show]
    ldrb r0, [r7, #alert]
    cmp r0, #0
    beq tk_v1
    mov r0, #1
tk_v1:
    strb r0, [r7, #virt]
    cmp r0, #0
    bne tk_act
    ldr r1, =THEME          ; afterwards the light mode still has to go back
    ldrb r1, [r1]
    cmp r1, #0x10
    bcs tk_act
tk_off:                     ; leave all to stock
    mov r0, #0
    strb r0, [r4, #active]
    strb r0, [r4, #sm]
    strb r0, [r4, #want]
    strb r0, [r4, #show]
    strb r0, [r4, #txframe]
    strb r0, [r4, #reset]
    strb r0, [r4, #low]
    strb r0, [r7, #virt]
    strb r0, [r7, #perm]
    strb r0, [r7, #page]
    strb r0, [r7, #mon]
    strb r0, [r7, #blu]
    pop {r4, r5, r6, r7, pc}
tk_on:
    mov r1, #0
    strb r1, [r7, #virt]
tk_act:
    mov r1, #1
    strb r1, [r4, #active]
    ldr r1, =THEME
    ldrb r5, [r1]
    ldrb r0, [r4, #want]    ; did the requested mode arrive?
    cmp r0, #0
    beq tk_low
    cmp r0, r5
    beq tk_drop
    ldrb r1, [r4, #wait]
    cmp r1, #0
    beq tk_low
    sub r1, #1
    strb r1, [r4, #wait]
    cmp r1, #0
    bne tk_low
    ldrb r1, [r4, #tries]
    sub r1, #1
    strb r1, [r4, #tries]
    cmp r1, #0
    bne tk_low
tk_drop:
    mov r0, #0
    strb r0, [r4, #want]
    b tk_low
    .pool
tk_low:                     ; red look at 20 % and below, when it is switched on in the settings
    ldr r1, =PCT
    ldrb r6, [r1]
    mov r0, #0
    cmp r6, #0
    beq tk_low2
    cmp r6, #20
    bhi tk_low2
    ldrb r0, [r7, #flg]
    mov r1, #1
    and r0, r1
tk_low2:
    ldrb r1, [r4, #low]
    strb r0, [r4, #low]
    cmp r0, r1
    beq tk_low3
    bl breath0
tk_low3:
    ldr r1, =DEF            ; the second chip was told to go back to the default light settings
    ldrb r0, [r1]
    cmp r0, #0
    beq tk_low5
    bl prefs_reset
tk_low5:
    ldr r1, =PWR
    ldrb r1, [r1]
    cmp r1, #1
    bne tk_view
    bl gest
    ldrb r0, [r7, #page]
    ldrb r1, [r7, #perm]
    orr r0, r1
    cmp r0, #0
    bne tk_nostar
    bl star
    ldr r7, =B
    b tk_show
; Star changes nothing on the settings pages or while the percentage stays on
tk_nostar:
    ldrb r0, [r4, #dirty]
    cmp r0, #0
    beq tk_ns1
    bl prefs_save
tk_ns1:
    mov r0, #4
    strb r0, [r4, #sm]
    mov r0, #0
    strb r0, [r4, #show]
    strb r0, [r4, #side]
tk_show:
    ldrb r0, [r4, #show]
    cmp r0, #0
    beq tk_view
    sub r0, #1
    strb r0, [r4, #show]
; what the rings show instead of the normal lights: settings, reminder, percentage
tk_view:
    ldrb r0, [r7, #page]
    cmp r0, #0
    beq tv_1
    bl page_look
    b tv_4
tv_1:
    ldrb r1, [r7, #alert]
    cmp r1, #0
    beq tv_2
    mov r0, #K_FULL
    b tv_4
tv_2:
    ldrb r1, [r4, #show]
    cmp r1, #0
    beq tv_3
    ldrb r0, [r4, #pct]
    b tv_35
tv_3:
    ldrb r1, [r7, #perm]
    cmp r1, #0
    beq tv_4
    mov r0, r6
tv_35:
    mov r1, #0x80
    orr r0, r1
tv_4:
    strb r0, [r7, #view]
    bl blue_now
    ldrb r1, [r4, #want]    ; r1 = the mode it is in or going to, r2 = the mode that belongs to it
    cmp r1, #0
    bne tv_5
    mov r1, r5
tv_5:
    mov r2, #15
    and r2, r1
    ldrb r3, [r7, #blu]
    cmp r3, #3
    beq tv_blue
    cmp r0, #0
    beq tv_none
    cmp r2, #2
    bcc tk_ov
    cmp r2, #7
    bcs tk_ov
    cmp r2, #4              ; one-colour mode can show the percentage directly
    bne tv_draw
    ldrb r3, [r7, #page]
    cmp r3, #0
    beq tk_ov
tv_draw:
    mov r3, #0x10
    orr r2, r3
    b tv_set
tv_blue:                    ; both rings are ours, in every mode that has lights
    cmp r2, #2
    bcc tk_ov
    cmp r2, #7
    bcc tv_draw
    b tk_ov
tv_none:
    cmp r2, #7              ; the fifth mode of version 7
    bne tv_set
    mov r2, #8
tv_set:
    cmp r2, r1
    beq tk_ov
    mov r0, r2
    bl set_want
tk_ov:                      ; colours for the modes the second chip draws
    ldrb r0, [r4, #low]
    cmp r5, #4
    bne tk_ov2
    ldrb r1, [r7, #page]
    cmp r1, #0
    bne tk_ov2
    ldrb r1, [r7, #view]
    cmp r1, #0
    beq tk_ov2
    mov r0, r1
tk_ov2:
    ldrb r1, [r4, #ov]
    cmp r0, r1
    beq tk_frame
    strb r0, [r4, #ov]
    mov r1, #1
    strb r1, [r4, #tx10]
    b tk_frame
    .pool
tk_frame:                   ; pictures for the modes it does not draw
    cmp r5, #7
    bcs tf_go
    mov r0, #0
    strb r0, [r4, #txframe]
    ldrb r0, [r7, #blu]     ; the blue ring is gone and the second chip draws again
    mov r1, #1
    and r0, r1
    strb r0, [r7, #blu]
    b tf_end
tf_go:
    ldrb r0, [r7, #view]
    cmp r0, #K_BREATH
    beq tf_2
    cmp r0, #0
    bne tf_key
    cmp r5, #8              ; lights off: dark, or red breathing when low and wanted
    bne tf_key
    ldrb r1, [r4, #low]
    cmp r1, #0
    beq tf_key
    ldrb r1, [r7, #flg]
    lsl r1, r1, #30
    bpl tf_key
tf_2:
    ldrb r1, [r4, #blink]   ; same breathing as the stock idle light: 20 steps, 91 rounds each way
    mov r0, r1
    cmp r1, #T_HALF
    bcc tf_3
    sub r0, #T_HALF
tf_3:
    add r0, #1
    cmp r0, #20
    bls tf_4
    mov r0, #20
tf_4:
    cmp r1, #T_HALF
    bcc tf_5
    mov r2, #20
    sub r0, r2, r0
tf_5:
    add r1, #1
    cmp r1, #T_BOTH
    bne tf_6
    mov r1, #0
tf_6:
    strb r1, [r4, #blink]
tf_key:
    ldrb r1, [r7, #blu]
    lsl r2, r1, #30
    bmi tf_blue
tf_7:
    ldrb r1, [r4, #key]
    cmp r0, r1
    bne tf_send
    ldrb r1, [r4, #ptheme]
    cmp r1, r5
    bne tf_send
    ldrb r1, [r4, #refresh]
    sub r1, #1
    strb r1, [r4, #refresh]
    cmp r1, #0
    bne tf_end
    b tf_send
tf_blue:
    mov r2, #1
    strb r2, [r4, #refresh] ; whatever comes after the blue ring is drawn at once
    cmp r1, #3
    beq tf_8
    ; it is over: the last picture stays until the second chip draws by itself
    ; again, without a dark moment
    cmp r0, #0
    bne tf_9
    cmp r5, #0x10
    bcs tf_end
tf_9:
    mov r1, #0
    strb r1, [r7, #blu]
    b tf_7
tf_8:
    strb r0, [r4, #key]     ; blue: a new picture every time
    mov r1, #2
    strb r1, [r4, #txframe]
    b tf_end
tf_send:
    strb r0, [r4, #key]
    mov r1, #1
    strb r1, [r4, #txframe]
    mov r1, #T_REFRESH
    strb r1, [r4, #refresh]
tf_end:
    strb r5, [r4, #ptheme]
    pop {r4, r5, r6, r7, pc}
    .pool

; ---- Star button. sm: 0 idle, 1 Star held alone, 2 Star + D-pad (stock
;      adjusting), 3 ignore until released,
;      4 left a combination with Square + Star still down: no percentage until one
;      of the two was let go
star:
    push {lr}
    ldr r1, =RAW
    ldr r7, [r1]
    lsl r3, r7, #15
    lsr r3, r3, #31         ; r3 = Star
    lsl r2, r7, #4
    lsr r2, r2, #31         ; r2 = Square
    ldr r0, =0x08010000
    mov r1, r7
    bic r1, r0              ; r1 = any other button
    ldrb r0, [r4, #sm]
    cmp r0, #1
    beq st_wait
    cmp r0, #2
    beq st_pass
    cmp r0, #3
    beq st_ignore
    cmp r0, #4
    beq st_left
    cmp r3, #0
    beq st_done
    cmp r1, #0
    bne st_other
    cmp r2, #0
    bne st_combo
    strh r1, [r4, #hold]
    mov r0, #1
    b st_set
st_wait:
    cmp r3, #0
    bne st_wait2
    bl tap
    mov r0, #0
    b st_set
st_wait2:
    cmp r1, #0
    bne st_other
    cmp r2, #0
    bne st_combo
    ldrh r0, [r4, #hold]
    add r0, #1
    strh r0, [r4, #hold]
    cmp r0, #T_HOLD
    bne st_done
    mov r0, #1              ; stock: very long Star = default light settings
    strb r0, [r4, #reset]
    b st_to3
st_other:
    cmp r2, #0
    bne st_to3
    mov r0, #15
    lsl r0, r0, #6
    mov r3, r1
    bic r3, r0
    cmp r3, #0
    bne st_to3
    ldrb r0, [r4, #show]
    cmp r0, #0
    bne st_to3
    cmp r5, #2
    bcc st_to3
    cmp r5, #5
    bhi st_to3
    mov r0, #2
    strb r0, [r4, #sm]
    b st_fwd
st_pass:
    cmp r3, #0
    bne st_fwd
    ldrb r0, [r4, #dirty]   ; the second chip saves at this moment too
    cmp r0, #0
    beq st_kept
    bl prefs_save
st_kept:
    mov r0, #0
    strb r0, [r4, #side]
    b st_set
st_fwd:
    mov r0, #15
    lsl r0, r0, #6
    and r0, r7
    neg r1, r0
    and r0, r1              ; one direction at a time
    bl track
    mov r1, #1
    lsl r1, r1, #16
    orr r0, r1
    str r0, [r4, #fwd]
    pop {pc}
st_left:
    mov r0, r3
    and r0, r2
    cmp r0, #0
    bne st_done
    b st_to3
st_ignore:
    mov r0, r3
    and r0, r2
    cmp r0, #0
    beq st_ig3
    ldrb r0, [r4, #show]
    cmp r0, #0
    beq st_ig2
    mov r0, #T_SHOW         ; both still held: keep showing, with the percentage of this moment
    strb r0, [r4, #show]
    strb r6, [r4, #pct]
    pop {pc}
st_ig2:
    cmp r1, #0              ; one was let go and pressed again
    beq st_combo
    pop {pc}
st_ig3:
    orr r3, r2
    cmp r3, #0
    bne st_done
    mov r0, #0
    b st_set
st_combo:
    bl combo
st_to3:
    mov r0, #3
st_set:
    strb r0, [r4, #sm]
st_done:
    pop {pc}
    .pool

breath0:                    ; breathing starts by getting brighter
    mov r1, #0
    strb r1, [r4, #blink]
    bx lr

; ---- our copy of the light settings, because the second chip never tells its own.
;      PREF+0..2 preset in use (tracing, rotating, one colour), +3 check byte, +4
;      tracing brightness (spot, rest) x5,
;      +14 rotating speed x5, +19 one-colour brightness x5
; r0 = the direction the second chip gets together with Star (0 = none), r5 =
; mode. Counts the same steps it makes. Keeps r0
track:
    push {r5, r6, r7, lr}
    mov r7, r0
    ; 0..2: a profile of the PC software is in use, then Star + D-pad does nothing
    bl stock_slot
    cmp r0, #2
    bls tr_end
    ldr r6, =PREF
    cmp r5, #5
    bne tr_1
    mov r5, #2
tr_1:
    sub r5, #2
    cmp r5, #2
    bhi tr_end
    ldrb r3, [r6, r5]
    mov r1, #0xC0
    and r1, r7
    cmp r1, #0
    beq tr_ud
    ldrb r0, [r4, #side]    ; left / right: next preset, once for each press
    strb r1, [r4, #side]
    cmp r0, #0
    bne tr_end
    cmp r1, #0x80
    bne tr_right
    cmp r3, #0
    beq tr_end
    sub r3, #1
    b tr_preset
tr_right:
    cmp r3, #4
    bcs tr_end
    add r3, #1
tr_preset:
    strb r3, [r6, r5]
    b tr_changed
tr_ud:
    strb r1, [r4, #side]
    cmp r7, #0
    beq tr_none
    cmp r5, #1
    beq tr_speed
    ldr r2, =top
    cmp r5, #0
    bne tr_solid
    lsl r3, r3, #1
    add r0, r6, r3
    add r0, #4
    add r2, r2, r3
    bl step
    add r0, #1
    add r2, #1
    bl step
    b tr_show
tr_solid:
    add r0, r6, r3
    add r0, #19
    add r2, r2, r3
    add r2, #10
    bl step
    b tr_show
tr_speed:                   ; speed: one step in every fifth round
    ldrb r1, [r4, #cnt]
    mov r0, r1
    add r0, #1
    cmp r0, #5
    bcc tr_2
    mov r0, #0
tr_2:
    strb r0, [r4, #cnt]
    cmp r1, #0
    bne tr_end
    add r0, r6, r3
    add r0, #14
    ldrb r1, [r0]
    lsl r2, r7, #22         ; up?
    bpl tr_slower
    cmp r1, #14
    bcs tr_end
    add r1, #1
    b tr_set
tr_slower:
    cmp r1, #2
    bcc tr_end
    sub r1, #1
tr_set:
    strb r1, [r0]
tr_changed:
    mov r0, #1
    strb r0, [r4, #dirty]
tr_show:
    bl derive
    b tr_end
tr_none:
    strb r1, [r4, #cnt]
tr_end:
    mov r0, r7
    pop {r5, r6, r7, pc}

; r0 = where a brightness is, r2 = where its top value is, r7 = direction. Keeps r0, r2
step:
    ldrb r1, [r0]
    ldrb r3, [r2]
    mov r5, #0
    cmp r3, #0
    beq sp_set
    mov r5, r1
    lsl r6, r7, #22
    bpl sp_down
    add r5, #1
    cmp r5, r3
    bcc sp_set
    mov r5, r3
    b sp_set
sp_down:
    sub r5, #1
    cmp r5, #2
    bhi sp_set
    mov r5, #2
sp_set:
    cmp r5, r1
    beq sp_end
    strb r5, [r0]
    mov r1, #1
    strb r1, [r4, #dirty]
sp_end:
    bx lr

derive:                     ; from the settings: brightness for tracing and one colour, speed
    push {r5, lr}
    ldr r2, =PREF
    ldrb r3, [r2, #0]
    lsl r3, r3, #1
    add r3, r3, r2
    ldrb r0, [r3, #4]
    ldrb r1, [r3, #5]
    cmp r0, r1
    bcs dv_1
    mov r0, r1
dv_1:
    ldr r5, =653            ; the settings are in percent: x 2.55
    mul r0, r5
    lsr r0, r0, #8
    ldrb r3, [r2, #1]
    add r3, r3, r2
    ldrb r1, [r3, #14]
    lsl r1, r1, #8
    orr r0, r1
    ldrb r3, [r2, #2]
    add r3, r3, r2
    ldrb r1, [r3, #19]
    mul r1, r5
    lsr r1, r1, #8
    lsl r1, r1, #16
    orr r0, r1
    ldr r1, [r4, #vt]
    cmp r0, r1
    beq dv_4
    str r0, [r4, #vt]
    mov r0, #1
    strb r0, [r4, #refresh]
    ldrb r1, [r4, #low]
    cmp r1, #0
    beq dv_4
    strb r0, [r4, #tx10]
dv_4:
    pop {r5, pc}
    .pool

prefs_default:
    push {lr}
    ldr r0, =PREF
    ldr r1, =defaults
    mov r2, #24
    bl stock_copy
    pop {pc}

prefs_reset:
    push {lr}
    ldr r1, =DEF
    mov r0, #0
    strb r0, [r1]
    bl prefs_default
    bl derive
    bl prefs_save
    pop {pc}

; r1 = settings -> r0 = their check byte (the byte itself does not count)
check:
    mov r0, #0x5A
    mov r2, #0
ck_1:
    cmp r2, #3
    beq ck_2
    ldrb r3, [r1, r2]
    add r0, r0, r3
ck_2:
    add r2, #1
    cmp r2, #24
    bne ck_1
    lsl r0, r0, #24
    lsr r0, r0, #24
    bx lr

; ---- the page holds 128 records one after the other; the last good one counts. It
;      is erased only when it is full
prefs_load:
    push {r5, r7, lr}
    sub sp, #0x20
    bl prefs_default
    ldr r1, =B
    mov r0, #100
    strb r0, [r1, #rem]
    mov r0, #3
    strb r0, [r1, #flg]
    mov r0, #5
    strb r0, [r1, #mspd]
    ldr r5, =PAGE
    mov r7, #0
pl_1:
    mov r0, r5
    add r1, sp, #0
    mov r2, #0x20
    bl stock_read
    ldr r0, [sp, #0]
    ldr r1, [sp, #0x18]
    and r0, r1
    add r0, #1
    cmp r0, #0
    beq pl_3                ; empty: the end
    ldr r0, =MARK
    cmp r0, r1
    bne pl_2
    add r1, sp, #0
    bl check
    ldrb r2, [r1, #3]
    cmp r0, r2
    bne pl_2
    ldr r0, =PREF
    mov r2, #24
    bl stock_copy
    ldr r0, [sp, #0x1C]     ; reminder, switches, and both again upside down
    mvn r1, r0
    lsr r1, r1, #16
    lsl r2, r0, #16
    lsr r2, r2, #16
    cmp r1, r2
    bne pl_2                ; a record of version 7
    ldr r1, =B
    strb r0, [r1, #rem]
    ; switches: 2 bits, above them 4 bits for the speed of the mouse (0 = as
    ; delivered, also in records of older versions)
    lsr r0, r0, #8
    mov r2, #3
    and r2, r0
    strb r2, [r1, #flg]
    lsl r0, r0, #24
    lsr r0, r0, #28
    add r0, #5
    lsl r0, r0, #28
    lsr r0, r0, #28
    cmp r0, #11
    bls pl_4
    mov r0, #5
pl_4:
    strb r0, [r1, #mspd]
pl_2:
    add r5, #0x20
    add r7, #1
    cmp r7, #128
    bne pl_1
pl_3:
    strb r7, [r4, #pos]
    bl derive
    add sp, #0x20
    pop {r5, r7, pc}

prefs_save:
    push {r5, lr}
    sub sp, #0x20
    mov r0, #0
    strb r0, [r4, #dirty]
    ldr r1, =B
    strb r0, [r1, #setd]
    ldrb r0, [r1, #mspd]
    add r0, #11
    lsl r0, r0, #28
    lsr r0, r0, #24
    ldrb r2, [r1, #flg]
    orr r0, r2
    lsl r0, r0, #8
    ldrb r1, [r1, #rem]
    orr r0, r1
    mvn r1, r0
    lsl r1, r1, #16
    orr r0, r1
    str r0, [sp, #0x1C]
    ldr r0, =MARK
    str r0, [sp, #0x18]
    ldr r5, =PREF
    mov r1, r5
    bl check
    strb r0, [r5, #3]
    add r0, sp, #0
    mov r1, r5
    mov r2, #24
    bl stock_copy
    ldrb r5, [r4, #pos]
    cmp r5, #128
    bcc ps_1
    bl stock_unlock
    ldr r0, =PAGE
    bl stock_erase
    mov r5, #0
ps_1:
    ; the same three steps as the stock save function, which refuses this empty area
    bl stock_unlock
    lsl r0, r5, #5
    ldr r1, =PAGE
    add r0, r0, r1
    mov r1, #0x20
    add r2, sp, #0
    ldr r3, =WRITER
    ldr r3, [r3]
    bl stock_bx_r3
    add r5, #1
    strb r5, [r4, #pos]
    add sp, #0x20
    pop {r5, pc}
    .pool
defaults:
    .byte 0, 0, 0, 0, 9, 15, 40, 0, 12, 22, 15, 16, 20, 22, 8, 8, 8, 8, 8, 24, 25, 20, 23, 17
top:
    .byte 9, 15, 40, 0, 12, 22, 15, 16, 20, 22, 24, 25, 20, 23, 17, 0

; ---- Square + Star: show the percentage (r6)
combo:
    strb r6, [r4, #pct]
    mov r0, #T_SHOW
    strb r0, [r4, #show]
cb_end:
    bx lr

; ---- Star tap: next mode
tap:
    ldrb r0, [r4, #want]
    cmp r0, #0
    bne tp_1
    mov r0, r5
tp_1:
    mov r1, #15
    and r0, r1
    ldr r1, =next_mode
    ldrb r0, [r1, r0]
    mov r1, #0
    strb r1, [r4, #show]
set_want:
    strb r0, [r4, #want]
    mov r1, #0
    strb r1, [r4, #wait]
    mov r1, #3
    strb r1, [r4, #tries]
    bx lr
    .pool
next_mode:
    .byte 2, 2, 3, 4, 8, 3, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2

; ---- at most one message to the second chip between two status messages, never on top of another
send:
    push {r4, r5, lr}
    sub sp, #0xB0
    ldrb r0, [r4, #active]
    cmp r0, #0
    beq sd_out
    ldrb r0, [r4, #sent]
    cmp r0, #0
    bne sd_out
    ldr r0, =CLK
    ldr r0, [r0]
    ldr r1, =CMD4T
    ldr r1, [r1]
    sub r0, r0, r1
    ldr r1, =32000
    cmp r0, r1
    bcc sd_out
    ldr r1, =384000
    cmp r0, r1
    bhi sd_out
    ldr r0, =TXDONE
    ldrb r0, [r0]
    lsl r0, r0, #31
    bpl sd_out
    ldrb r0, [r4, #want]
    cmp r0, #0
    beq sd_2
    ldrb r1, [r4, #wait]
    cmp r1, #0
    bne sd_2
    mov r1, #T_WAIT
    strb r1, [r4, #wait]
    add r1, sp, #8
    strb r0, [r1]
    mov r0, #0x19
    mov r2, #1
    b sd_go0
sd_2:
    mov r1, #0
    ldrb r0, [r4, #reset]
    cmp r0, #0
    beq sd_3
    strb r1, [r4, #reset]
    mov r2, #0
    mov r0, #0x12
    b sd_go0
sd_3:
    ldrb r0, [r4, #tx10]
    cmp r0, #0
    beq sd_4
    ldr r0, =VALID          ; no profile seen yet: nothing to send
    ldr r0, [r0]
    ldr r2, =GOOD
    cmp r0, r2
    bne sd_4
    strb r1, [r4, #tx10]
    add r0, sp, #8
    ldr r1, =CACHE
    mov r2, #0xA4
    bl stock_copy
    add r0, sp, #8
    bl overlay
    mov r0, #200
    lsl r0, r0, #1
    str r0, [sp, #0]
    add r1, sp, #8
    mov r0, #0x10
    mov r2, #0xA4
    ldr r3, =SLOT           ; use the stock resend slot only when it is free
    ldrb r3, [r3]
    cmp r3, #0
    bne sd_go0
    ldr r3, =ACK
    b sd_go
sd_4:
    ldrb r0, [r4, #txframe]
    cmp r0, #0
    beq sd_out
    strb r1, [r4, #txframe]
    cmp r0, #2
    bne sd_5
    add r0, sp, #8
    bl blue
    b sd_6
sd_5:
    add r0, sp, #8
    ldrb r1, [r4, #key]
    bl picture
sd_6:
    add r1, sp, #8
    mov r0, #5
    mov r2, #72
sd_go0:
    mov r3, #0
    str r3, [sp, #0]
sd_go:
    bl stock_send
    mov r0, #1
    strb r0, [r4, #sent]
sd_out:
    add sp, #0xB0
    pop {r4, r5, pc}
    .pool

; ---- r0 = what to show -> r0 = which of the 24 lamps, r1 = their colour, r2 = colour of the others
;      0..20 breathing level, 0x22 switch on (right ring red), 0x23 switch off (left ring green),
;      0x2E dark, 0x30..0x3A reminder 50..100 (always green), 0x80 + percent
leds:
    push {r4, lr}
    mov r4, r0
    cmp r4, #0x80
    bcs ld_pct
    cmp r4, #K_REM
    bcs ld_rem
    cmp r4, #K_ON
    beq ld_on
    cmp r4, #K_OFF
    beq ld_off
    cmp r4, #K_DARK
    beq ld_dark
    ldr r3, =S
    ldrb r1, [r3, #vs]      ; brightness saved for the one-colour mode
    mul r1, r4
    mov r3, #205
    mul r1, r3
    lsr r1, r1, #12         ; x level / 20
    lsl r1, r1, #16
    mov r2, #0
    ldr r0, =0xFFFFFF
    pop {r4, pc}
ld_on:
    ldr r0, =0xFFF000
    ldr r1, =RED
    ldr r2, =WHITE_R
    pop {r4, pc}
ld_off:
    ldr r0, =0xFFF
    ldr r1, =GREEN
    ldr r2, =WHITE_G
    pop {r4, pc}
ld_dark:
    mov r0, #0
    mov r1, #0
    mov r2, #0
    pop {r4, pc}
ld_rem:
    sub r4, #K_REM
    mov r0, #5
    mul r0, r4
    add r0, #50
    mov r4, #K_FULL         ; green, whatever the value
    b ld_val
ld_pct:
    mov r0, r4
    sub r0, #0x80
ld_val:
    mov r1, #0
    cmp r0, #100
    bcc ld_4
    ldr r0, =0xFFFFFF
    b ld_rot
ld_4:
    mov r1, #12
    mul r1, r0
    add r1, #50
    mov r2, #0
ld_5:                       ; left ring: percent x 12 / 100, rounded
    cmp r1, #100
    bcc ld_6
    sub r1, #100
    add r2, #1
    b ld_5
ld_6:
    cmp r2, #0              ; at least one lamp, and complete only at 100 %
    bne ld_7
    mov r2, #1
ld_7:
    cmp r2, #12
    bne ld_8
    mov r2, #11
ld_8:
    cmp r0, #10
    bcc ld_9
    sub r0, #10
    b ld_8
ld_9:
    ldr r3, =in_ten
    ldrb r0, [r3, r0]
    mov r3, #1
    lsl r3, r0
    sub r3, #1
    lsl r0, r3, #12         ; right ring
    mov r3, #1
    lsl r3, r2
    sub r3, #1
    orr r0, r3
ld_rot:                     ; lamp 0 is at the bottom of each ring: start from the top one
    ldr r3, =ROT
    lsl r1, r0, #6
    and r1, r3
    lsr r3, r3, #6
    lsr r0, r0, #6
    and r0, r3
    orr r0, r1
    ldr r1, =RED
    mov r2, #0
    cmp r4, #0x80
    bcc ld_end
    ldr r2, =WHITE_R
    cmp r4, #0x94           ; 20 %
    bls ld_end
    ldr r1, =YELLOW
    ldr r2, =WHITE_Y
    cmp r4, #0xB2           ; 50 %
    bls ld_end
    ldr r1, =GREEN
    ldr r2, =WHITE_G
ld_end:
    pop {r4, pc}
    .pool
in_ten:                     ; last digit x 12 / 10, rounded
    .byte 0, 1, 2, 4, 5, 6, 7, 8, 10, 11

; ---- r0 = 72-byte picture to fill, r1 = what to show
picture:
    push {r4, r5, lr}
    mov r4, r0
    mov r0, r1
    bl leds
    mov r5, #24
pc_1:
    mov r3, r2
    lsr r0, r0, #1
    bcc pc_2
    mov r3, r1
pc_2:
    strb r3, [r4, #2]
    lsr r3, r3, #8
    strb r3, [r4, #0]
    lsr r3, r3, #8
    strb r3, [r4, #1]
    add r4, #3
    sub r5, #1
    cmp r5, #0
    bne pc_1
    pop {r4, r5, pc}

; ---- r0 = 164-byte profile message: put our colours over the light part only (the
;      second chip halves them)
overlay:
    push {r4, r5, r6, lr}
    mov r5, r0
    ldr r4, =S
    ldr r6, =MAGIC
    ldrb r0, [r4, #ov]
    cmp r0, #0
    beq ov_end
    cmp r0, #1
    bne ov_pct
    mov r3, #0
    str r6, [r5, #0x24]     ; tracing: red spot, the rest dark
    ldrb r1, [r4, #vt]
    lsl r1, r1, #17
    str r1, [r5, #0x28]
    str r3, [r5, #0x2C]
    str r6, [r5, #0x30]     ; rotating: two red spots at the saved speed, the rest dark
    ldr r1, =RED            ; (this mode has no brightness setting, only speed)
    lsl r1, r1, #1
    str r1, [r5, #0x34]
    str r3, [r5, #0x38]
    ldrb r1, [r4, #speed]
    str r1, [r5, #0x3C]
    ldrb r1, [r4, #vs]      ; one colour: steady red
    lsl r1, r1, #16
    mov r2, r1
    b ov_leds
ov_pct:
    bl leds
ov_leds:
    lsl r1, r1, #1
    lsl r2, r2, #1
    str r6, [r5, #0x40]
    add r5, #0x44
    mov r4, #24
ov_1:
    mov r3, r2
    lsr r0, r0, #1
    bcc ov_2
    mov r3, r1
ov_2:
    stm r5!, {r3}
    sub r4, #1
    cmp r4, #0
    bne ov_1
ov_end:
    pop {r4, r5, r6, pc}
    .pool

; ---- inside the stock profile sender: r1 = message. Keep a copy, add our colours
profile_hook:
    push {r4, lr}
    mov r4, r1
    sub r0, r4, #4
    ldr r0, [r0]            ; which saved PC profile was used; 6 = none
    cmp r0, #6
    bne ph_0
    ; then the stock code leaves old stack contents in the light part: clear it
    mov r0, #0
    mov r2, #0x18
ph_z:
    str r0, [r4, r2]
    add r2, #4
    cmp r2, #0xA4
    bne ph_z
ph_0:
    mov r1, r4
    ldr r0, =CACHE
    mov r2, #0xA4
    bl stock_copy
    ldr r0, =VALID
    ldr r1, =GOOD
    str r1, [r0]
    ldr r0, =CMD4T
    ldr r0, [r0]
    cmp r0, #0
    beq ph_1
    mov r0, r4
    bl overlay
ph_1:
    mov r1, r4
    mov r0, #0x10
    mov r2, #0xA4
    pop {r4, pc}

; ---- inside the stock transmit function: let a message that is still going out
;      finish first (at most 2 ms)
tx_hook:
    push {r0, r1, r4}
    ldr r4, =CLK
    ldr r3, [r4]
tx_1:
    ldr r2, =TXDONE
    ldrb r2, [r2]
    lsl r2, r2, #31
    bmi tx_2
    ldr r2, [r4]
    sub r2, r2, r3
    ldr r1, =32000
    cmp r2, r1
    bcc tx_1
tx_2:
    pop {r0, r1, r4}
    ; "default light settings", from us or from the PC software: our copy follows
    ldrb r2, [r0, #1]
    cmp r2, #0x12
    bne tx_3
    ldr r3, =DEF
    strb r2, [r3]
tx_3:
    mov r3, r0
    mov r2, r1
    bx lr

; ---- PC software asks for the light mode: report our extra modes as numbers it knows
theme_hook:
    ldrb r3, [r5, #0]
    cmp r3, #0x10
    bcc th_1
    lsl r3, r3, #28
    lsr r3, r3, #28
th_1:
    cmp r3, #7
    bcc th_2
    mov r3, #6
th_2:
    strb r3, [r4, #0x11]
    bx lr
    .pool
