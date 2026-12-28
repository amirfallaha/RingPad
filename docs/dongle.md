# 2. The dongle

**English** · [العربية](ar/dongle.md) · [Back to the start](../README.md)

Only needed for PC keys and mouse mode **without the cable**. Do [step 1](controller.md) first.

Close the 8BitDo app, turn the controller off and plug the dongle into the PC. No button is needed on the
dongle.

## Save the original

This only reads:

```powershell
python tools/flash_dongle.py --save-stock backups/dongle-stock.bin
```

## Make the program

```powershell
python tools/make_image.py patches/ringpad-dongle.patch.json backups/dongle-stock.bin build/ringpad-dongle.bin
```

If your dongle has another version, it stops here and makes nothing.

## Install

Look first. This only reads:

```powershell
python tools/flash_dongle.py --new build/ringpad-dongle.bin --stock backups/dongle-stock.bin
```

Then install. Leave the dongle in until it is finished (about a minute):

```powershell
python tools/flash_dongle.py --new build/ringpad-dongle.bin --stock backups/dongle-stock.bin --execute
```

If the dongle is pulled out in between, it puts its original program back by itself at the next start.

With any other controller, and with a controller that has no RingPad, the dongle works as before.

## Back to the original

```powershell
python tools/flash_dongle.py --back --stock backups/dongle-stock.bin --execute
```

Next: [3. The add-on](addon.md)
