"""Every name that the .s files use and that is not a label: our memory, the original program's memory
and routines, and the constants.

Names in capitals are addresses or constants. Names in small letters are places inside one of our own
memory blocks, always written together with it: [r4, #active] with r4 = S.
"""

CODE = 0xA040  # our code: an area that is empty in the original program

# Our memory: 512 bytes taken from the top of the main stack, which has plenty to spare.
K = 0x847E00  # what the PC sees, and the macro players
B = 0x847E80  # buttons, settings, reminder, mouse
W = 0x847EA0  # talking to the dongle
M = 0x847EB0  # the mouse
R = 0x847EC0  # battery and recording
WMSG = 0x847ED8  # the message for the dongle
S = 0x847F00  # the light rings
CACHE = 0x847F5C  # copy of the light profile

KEYS_AND_MACROS = dict(
    # what the PC sees now, and movement that was not sent yet
    kmb=0x00, kdirty=0x01, kprof=0x02, kflag=0x03, kwbit=0x04, kwdir=0x05, kwt=0x06, kkb=0x08,
    kkb2=0x0C, kkbend=0x10, kmed=0x10, kmmed=0x12, kwh=0x14, khw=0x16, kx=0x18, ky=0x1C,
    # the table in use, and which buttons are down
    kbank=0x20, khash=0x24, kmap=0x28, kheld=0x2C, kseen=0x30, kign=0x34, kplay=0x38,
    # one macro player
    pdue=0x00, ppad=0x04, ppos9=0x08, pbegin=0x0A, pbtn=0x0C, pplay=0x0D, pmods=0x0E, pmb=0x0F,
    pkeys=0x10, pkeysend=0x16,
    # two places in the flash memory for the table: one is always whole
    BANK1=0x56000, BANK2=0x5B000, MARK9=0x4350394B, WORD9=0x3959454B,
    # in the original program
    HIDUP=0x84651A, EP=0x800110, NAMES9=0x8466E0,
)

DONGLE = dict(
    wheard=0x00, wlast=0x04, wmark=0x08, wroom=0x09, wseq=0x0A, wbusy=0x0B, wpath=0x0C, whello=0x0D,
    SIGN=0x39, MARK10=0x4D4B4339,
    # the sending queue of the original program
    LINK9=0x84615F, PUT9=0x8461D8, TAKEN9=0x8461D0, QUEUE9=0x847034, SLOT9=0x847086,
)

BUTTONS_AND_SETTINGS = dict(
    mask=0x00, old=0x04, hcnt=0x08, hdir=0x09, perm=0x10, page=0x11, alert=0x12, puls=0x13,
    pwait=0x14, told=0x15, g4=0x16, g3=0x17, view=0x18, rem=0x19, flg=0x1A, setd=0x1B, tq=0x1C,
    ts=0x1D, lk=0x1E, virt=0x1F,
    # times in steps of 30 ms
    T_FIRST=17, T_NEXT=7, T_LIMIT=21, T_ALERT=167, T_AGAIN=300, T_GAP=13, T_TOGETHER=100,
)

MOUSE = dict(
    mon=0x0A, g5=0x0B, mlost=0x0C, mspd=0x0D, mlast=0x00, mfx=0x04, mfy=0x08, mfw=0x0C,
    T_LOST=100, DEAD=102,  # DEAD: how far a stick moves before it counts, of 1023
)

SPEED_RING = dict(
    blu=0x0E, rph=0x0F, BLUE=100, WHITE_B=7 << 16 | 7 << 8 | 5,
    STICKR=0x846D3C, TRIG=0x846D41, TLOCK=0x845FD3,
)

BATTERY = dict(
    F=0x00, acc=0x04, rpos=0x08, again=0x0A, ppos=0x0C, state=0x0E, n=0x0F, offs=0x10, ons=0x11,
    slew=0x12, full=0x13, lowb=0x14, learned=0x15, skip=0x16, saved=0x17,
    # pages of the flash memory that the original leaves empty, and the marks in them
    RING=0x2C000, DPAGE=0x2E000, CPAGE=0x2F000, CURVE=0x30000,
    MARKD=0x31444342, MARKC=0x31434342, MARKV=0x31564342, WORD=0x3F544142,
    NEUTRAL=0x7FFF7FFF, LOWF=3440 * 32,
)

LIGHTS = dict(
    fwd=0x00, sm=0x04, active=0x05, want=0x06, wait=0x07, hold=0x08, tries=0x0A, ptheme=0x0B,
    show=0x0C, pct=0x0D, blink=0x0F, ov=0x10, tx10=0x11, key=0x12, refresh=0x13, txframe=0x14,
    reset=0x15, sent=0x16, low=0x17, pos=0x18, dirty=0x19, side=0x1A, cnt=0x1B, vt=0x1C, speed=0x1D,
    vs=0x1E,
    PREF=S + 0x20, DEF=S + 0x38, PAGE=0x2D000, MARK=0x32504238,
    IDLE=0x845FE4, K_ON=0x22, K_OFF=0x23, K_DARK=0x2E, K_BREATH=0x2F, K_REM=0x30, K_FULL=0xE4,
    # colours; the white of the unlit lamps is mixed so that it looks white beside each colour
    RED=100 << 16, YELLOW=100 << 16 | 55 << 8, GREEN=90 << 8,
    WHITE_R=5 << 16 | 7 << 8 | 7, WHITE_Y=4 << 16 | 5 << 8 | 7, WHITE_G=7 << 16 | 5 << 8 | 7,
    MAGIC=0x20200911, ROT=0xFC0FC0,
    # times in steps of 30 ms
    T_SHOW=3, T_HOLD=233, T_HALF=91, T_BOTH=182, T_WAIT=20, T_REFRESH=33,
)

# The original program's memory and the chip's registers.
ORIGINAL_MEMORY = dict(
    CLK=0x800740, TXDONE=0x80009E, PORTB=0x800588, PORTD=0x800598,
    SLOT=0x8462E8, VALID=0x847F58, GOOD=0x8B17D0B5, TXBUF=0x846D88, ACK=0xDA31, WRITER=0x84490C,
    CMD4T=0x845FF0, RAW=0x845FE8, PWR=0x846034, TEST=0x846040, THEME=0x84715C, PCT=0x845F89,
    DOCKED=0x846013, SHOWN=0x845F8C, FULLFLAG=0x845F99, FULLCNT=0x845F8E, SCANS=0x845FBC,
    PAIRCNT=0x845FC0, PROFBTN=0x845FE6,
)

ORIGINAL_ROUTINES = dict(
    stock_status=0x7B0, stock_send=0x1045C, stock_copy=0x135F0, stock_slot=0xDA74,
    stock_read=0xE99C, stock_unlock=0xE690, stock_erase=0x12774, stock_bx_r3=0xE92C,
    stock_info=0x1190C, stock_answer=0x11428, stock_reply=0x10F68, stock_radio=0x143C,
    stock_queue=0x1360, stock_vib=0x12220, stock_div=0x15C, stock_sdiv=0x154, stock_charge=0xDE34,
    stock_dockoff=0xF86C, stock_start=0xE8A4,
)

SYMBOLS = dict(K=K, B=B, W=W, M=M, R=R, WMSG=WMSG, S=S, CACHE=CACHE)
for part in (
    KEYS_AND_MACROS, DONGLE, BUTTONS_AND_SETTINGS, MOUSE, SPEED_RING, BATTERY, LIGHTS,
    ORIGINAL_MEMORY, ORIGINAL_ROUTINES,
):
    assert not SYMBOLS.keys() & part.keys(), "a name is used twice"
    SYMBOLS.update(part)
